#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <vector>
#include "Vucie_d2d_adapter.h"
#include "verilated.h"

struct Flit256 {
    uint32_t w[8] = {0};
};

static inline void set_field_bits(Flit256& f, int lsb, int width, uint64_t val) {
    for (int i = 0; i < width; ++i) {
        int bit = lsb + i;
        int wi = bit >> 5;
        int bi = bit & 31;
        if ((val >> i) & 1ULL) f.w[wi] |= (1U << bi);
        else f.w[wi] &= ~(1U << bi);
    }
}

static inline uint64_t get_field_bits(const Flit256& f, int lsb, int width) {
    uint64_t val = 0;
    for (int i = 0; i < width; ++i) {
        int bit = lsb + i;
        int wi = bit >> 5;
        int bi = bit & 31;
        if ((f.w[wi] >> bi) & 1U) val |= (1ULL << i);
    }
    return val;
}

static Flit256 make_data_flit(uint8_t vc, uint8_t opcode, uint16_t txn_id,
                              uint16_t beat_info, uint64_t payload_lo, uint64_t payload_hi) {
    Flit256 f;
    set_field_bits(f, 252, 4, 0x1); // FLIT_DATA
    set_field_bits(f, 248, 4, vc);
    set_field_bits(f, 232, 8, opcode);
    set_field_bits(f, 216, 16, txn_id);
    set_field_bits(f, 176, 16, beat_info);
    set_field_bits(f, 32, 64, payload_lo);
    set_field_bits(f, 96, 64, payload_hi);
    return f;
}

static void write_wide(VlWide<8>& dst, const Flit256& src) {
    for (int i = 0; i < 8; ++i) dst[i] = src.w[i];
}

static Flit256 read_wide(const VlWide<8>& src) {
    Flit256 f;
    for (int i = 0; i < 8; ++i) f.w[i] = src[i];
    return f;
}

static void flip_bit(VlWide<8>& v, int bit) {
    v[bit >> 5] ^= (1U << (bit & 31));
}

struct WireReg {
    bool valid = false;
    bool err = false;
    VlWide<8> data = {0};
    bool sb_valid = false;
    uint32_t sb_data = 0;
};

struct PeerLink {
    Vucie_d2d_adapter* a;
    Vucie_d2d_adapter* b;
    WireReg a2b, b2a;
    bool inject_flip_on_a2b = false;
    int inject_target_seq = -1;
    bool inject_done = false;
    uint64_t cycle = 0;

    // Host receive logs (flit + arrival cycle)
    struct RxEvt {
        uint8_t vc;
        Flit256 flit;
        uint64_t cyc;
    };
    std::vector<RxEvt> b_rx_all;
    std::deque<Flit256> b_rx_vc[4];

    void init_signals(Vucie_d2d_adapter* d) {
        d->clk = 0; d->rst_n = 0; d->power_good = 0;
        d->tx_vc0_valid = 0; d->tx_vc1_valid = 0; d->tx_vc2_valid = 0; d->tx_vc3_valid = 0;
        d->rx_vc0_ready = 1; d->rx_vc1_ready = 1; d->rx_vc2_ready = 1; d->rx_vc3_ready = 1;
        d->pl_trdy = 1; d->pl_valid = 0; d->pl_error = 0; d->lp_state_req = 0;
        d->sb_tx_ready = 1; d->sb_rx_valid = 0; d->sb_rx_data = 0;
    }

    void reset() {
        init_signals(a);
        init_signals(b);
        a2b = {}; b2a = {};
        b_rx_all.clear();
        for (int v = 0; v < 4; ++v) b_rx_vc[v].clear();
        for (int i = 0; i < 4; ++i) step_raw();
        a->rst_n = 1; b->rst_n = 1;
        a->power_good = 1; b->power_good = 1;
        step_raw();
    }

    void step_raw() {
        // Drive incoming wires from previous cycle's registers
        a->pl_valid = b2a.valid ? 1 : 0;
        a->pl_error = b2a.err ? 1 : 0;
        a->pl_data  = b2a.data;
        a->sb_rx_valid = b2a.sb_valid ? 1 : 0;
        a->sb_rx_data  = b2a.sb_data;

        b->pl_valid = a2b.valid ? 1 : 0;
        b->pl_error = a2b.err ? 1 : 0;
        b->pl_data  = a2b.data;
        b->sb_rx_valid = a2b.sb_valid ? 1 : 0;
        b->sb_rx_data  = a2b.sb_data;

        // Evaluate combinational before posedge
        a->clk = 0; b->clk = 0;
        a->eval(); b->eval();

        // Capture RX events that will fire on posedge at B
        if (b->rx_vc0_valid && b->rx_vc0_ready) {
            Flit256 f = read_wide(b->rx_vc0_data);
            b_rx_vc[0].push_back(f); b_rx_all.push_back({0, f, cycle});
        }
        if (b->rx_vc1_valid && b->rx_vc1_ready) {
            Flit256 f = read_wide(b->rx_vc1_data);
            b_rx_vc[1].push_back(f); b_rx_all.push_back({1, f, cycle});
        }
        if (b->rx_vc2_valid && b->rx_vc2_ready) {
            Flit256 f = read_wide(b->rx_vc2_data);
            b_rx_vc[2].push_back(f); b_rx_all.push_back({2, f, cycle});
        }
        if (b->rx_vc3_valid && b->rx_vc3_ready) {
            Flit256 f = read_wide(b->rx_vc3_data);
            b_rx_vc[3].push_back(f); b_rx_all.push_back({3, f, cycle});
        }

        // Capture outgoing RDI & SB onto wire pipeline registers
        WireReg next_a2b, next_b2a;
        next_a2b.valid = a->lp_valid && a->pl_trdy;
        next_a2b.data  = a->lp_data;
        next_a2b.sb_valid = a->sb_tx_valid && a->sb_tx_ready;
        next_a2b.sb_data  = a->sb_tx_data;

        if (inject_flip_on_a2b && !inject_done && next_a2b.valid) {
            Flit256 f = read_wide(next_a2b.data);
            uint8_t ftype = static_cast<uint8_t>(get_field_bits(f, 252, 4));
            uint8_t seq   = static_cast<uint8_t>(get_field_bits(f, 208, 8));
            if (ftype == 0x1 && static_cast<int>(seq) == inject_target_seq) {
                flip_bit(next_a2b.data, 77); // single-bit flip in payload
                inject_done = true;
            }
        }

        next_b2a.valid = b->lp_valid && b->pl_trdy;
        next_b2a.data  = b->lp_data;
        next_b2a.sb_valid = b->sb_tx_valid && b->sb_tx_ready;
        next_b2a.sb_data  = b->sb_tx_data;

        // Rising edge
        a->clk = 1; b->clk = 1;
        a->eval(); b->eval();

        a2b = next_a2b;
        b2a = next_b2a;
        ++cycle;
    }

    void send_a_vc(int vc, const Flit256& f) {
        VlWide<8> w;
        write_wide(w, f);
        if (vc == 0) { a->tx_vc0_valid = 1; a->tx_vc0_data = w; }
        else if (vc == 1) { a->tx_vc1_valid = 1; a->tx_vc1_data = w; }
        else if (vc == 2) { a->tx_vc2_valid = 1; a->tx_vc2_data = w; }
        else { a->tx_vc3_valid = 1; a->tx_vc3_data = w; }
    }

    void clear_a_tx() {
        a->tx_vc0_valid = 0; a->tx_vc1_valid = 0; a->tx_vc2_valid = 0; a->tx_vc3_valid = 0;
    }
};

static void fail(const char* msg) {
    std::fprintf(stderr, "[FAIL] %s\n", msg);
    std::exit(1);
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    PeerLink link;
    link.a = new Vucie_d2d_adapter;
    link.b = new Vucie_d2d_adapter;

    // -------------------------------------------------------------------------
    // Test 1: Link FSM Training (RESET -> SB_INIT -> MB_TRAIN -> LINK_ACTIVE)
    // -------------------------------------------------------------------------
    link.reset();
    bool active = false;
    for (int i = 0; i < 32; ++i) {
        link.step_raw();
        if (link.a->link_state_dbg == 3 && link.b->link_state_dbg == 3) {
            active = true;
            break;
        }
    }
    if (!active) fail("Test 1: Adapters did not reach ST_LINK_ACTIVE");
    if (link.a->pl_state_sts != 0 || link.b->pl_state_sts != 0) fail("Test 1: Bad pl_state_sts");
    std::printf("[PASS] Test 1: Link FSM Training (cycle %llu)\n",
        static_cast<unsigned long long>(link.cycle));

    // -------------------------------------------------------------------------
    // Test 2: Strict VC Priority (VC0 > VC1 > VC2 > VC3)
    // -------------------------------------------------------------------------
    link.b_rx_all.clear();
    link.a->pl_trdy = 0; // Hold RDI so all 4 VCs enqueue simultaneously
    link.send_a_vc(3, make_data_flit(3, 0x40, 0x3003, 0x0100, 0xD3, 0));
    link.send_a_vc(2, make_data_flit(2, 0x12, 0x2002, 0x0100, 0xC2, 0));
    link.send_a_vc(1, make_data_flit(1, 0x20, 0x1001, 0x0100, 0xB1, 0));
    link.send_a_vc(0, make_data_flit(0, 0x10, 0x0000, 0x0100, 0xA0, 0));
    link.step_raw();
    link.clear_a_tx();
    link.step_raw(); // Ensure all 4 sit at FIFO heads
    link.a->pl_trdy = 1;
    for (int i = 0; i < 24 && link.b_rx_all.size() < 4; ++i) link.step_raw();
    if (link.b_rx_all.size() != 4) fail("Test 2: Expected 4 received flits");
    for (int i = 0; i < 4; ++i) {
        if (link.b_rx_all[i].vc != i) {
            std::fprintf(stderr, "Test 2 mismatch idx=%d got_vc=%d exp_vc=%d\n",
                i, link.b_rx_all[i].vc, i);
            return 1;
        }
    }
    std::printf("[PASS] Test 2: Strict VC Priority (VC0 > VC1 > VC2 > VC3)\n");

    // -------------------------------------------------------------------------
    // Test 3: 16-beat 4 KiB KV Burst on VC0
    // -------------------------------------------------------------------------
    link.b_rx_vc[0].clear();
    for (int i = 0; i < 16; ++i) {
        Flit256 f = make_data_flit(0, 0x30, static_cast<uint16_t>(0x4400 + i),
                                   static_cast<uint16_t>((16 << 8) | i),
                                   0xCAFE000000000000ULL + i,
                                   0xBEEF000000000000ULL + i);
        link.send_a_vc(0, f);
        link.step_raw();
    }
    link.clear_a_tx();
    for (int i = 0; i < 64 && link.b_rx_vc[0].size() < 16; ++i) link.step_raw();
    if (link.b_rx_vc[0].size() != 16) fail("Test 3: Incomplete 16-beat KV burst");
    for (int i = 0; i < 16; ++i) {
        auto& f = link.b_rx_vc[0][i];
        if (get_field_bits(f, 216, 16) != static_cast<uint64_t>(0x4400 + i) ||
            get_field_bits(f, 32, 64) != (0xCAFE000000000000ULL + i)) {
            fail("Test 3: KV burst payload mismatch");
        }
    }
    std::printf("[PASS] Test 3: 16-beat 4 KiB KV Burst (VC0)\n");

    // Drain any pending ACKs/credits so Test 4 starts clean
    for (int i = 0; i < 20; ++i) link.step_raw();

    // -------------------------------------------------------------------------
    // Test 4: CRC-32C Single-Bit-Flip Injection & Lossless Retry/Replay
    // -------------------------------------------------------------------------
    link.b_rx_vc[1].clear();
    uint32_t crc_before = link.b->stat_crc_errors;
    uint32_t rep_before = link.a->stat_replays;
    int start_seq = static_cast<int>(link.a->tx_next_seq_dbg);
    link.inject_flip_on_a2b = true;
    link.inject_done = false;
    link.inject_target_seq = (start_seq + 12) & 0xFF;

    int sent = 0;
    for (int cyc = 0; cyc < 250 && (sent < 40 || link.b_rx_vc[1].size() < 40); ++cyc) {
        if (sent < 40 && link.a->tx_vc1_ready) {
            Flit256 f = make_data_flit(1, 0x30, static_cast<uint16_t>(0x5000 + sent),
                                       static_cast<uint16_t>((40 << 8) | sent),
                                       0x1122334400000000ULL + sent,
                                       0x5566778800000000ULL + sent);
            link.send_a_vc(1, f);
            ++sent;
        } else {
            link.clear_a_tx();
        }
        link.step_raw();
    }
    link.clear_a_tx();
    link.inject_flip_on_a2b = false;

    if (!link.inject_done) fail("Test 4: Bit-flip was never injected");
    if (link.b->stat_crc_errors != crc_before + 1) {
        std::fprintf(stderr, "Test 4: crc_errors delta=%u (exp 1)\n",
            link.b->stat_crc_errors - crc_before);
        return 1;
    }
    if (link.a->stat_replays < rep_before + 1) fail("Test 4: No replay triggered");
    if (link.b_rx_vc[1].size() != 40) {
        std::fprintf(stderr, "Test 4: got %zu / 40 flits after replay\n", link.b_rx_vc[1].size());
        return 1;
    }
    for (int i = 0; i < 40; ++i) {
        auto& f = link.b_rx_vc[1][i];
        if (get_field_bits(f, 216, 16) != static_cast<uint64_t>(0x5000 + i) ||
            get_field_bits(f, 32, 64) != (0x1122334400000000ULL + i)) {
            fail("Test 4: Replay stream order/data mismatch");
        }
    }
    std::printf("[PASS] Test 4: CRC-32C Bit-Flip & Lossless Retry/Replay (crc_err=%u, replays=%u)\n",
        link.b->stat_crc_errors - crc_before, link.a->stat_replays - rep_before);

    // Let credits/ACKs settle
    for (int i = 0; i < 20; ++i) link.step_raw();

    // -------------------------------------------------------------------------
    // Test 5: Credit Flow Control & No HoL Blocking (VC1 stalled, VC0 flows)
    // -------------------------------------------------------------------------
    link.b_rx_vc[0].clear();
    link.b_rx_vc[1].clear();
    link.b->rx_vc1_ready = 0; // Backpressure VC1 completely

    int vc1_sent = 0;
    for (int i = 0; i < 20; ++i) {
        Flit256 f = make_data_flit(1, 0x20, static_cast<uint16_t>(0x6100 + i),
                                   0x0100, 0xAAAA000000000000ULL + i, 0);
        link.send_a_vc(1, f);
        link.step_raw();
        ++vc1_sent;
    }
    link.clear_a_tx();
    // Wait until first 16 VC1 flits occupy B's RX VC1 FIFO and credits hit 0
    for (int i = 0; i < 24; ++i) link.step_raw();

    // Send 4 VC0 flits while VC1 is completely stalled
    for (int i = 0; i < 4; ++i) {
        Flit256 f = make_data_flit(0, 0x11, static_cast<uint16_t>(0x6000 + i),
                                   0x0100, 0x9999000000000000ULL + i, 0);
        link.send_a_vc(0, f);
        link.step_raw();
    }
    link.clear_a_tx();
    for (int i = 0; i < 24 && link.b_rx_vc[0].size() < 4; ++i) link.step_raw();
    if (link.b_rx_vc[0].size() != 4) fail("Test 5: VC0 was HoL-blocked by stalled VC1");

    // Release VC1 backpressure and verify all 20 VC1 flits drain via returned credits
    link.b->rx_vc1_ready = 1;
    for (int i = 0; i < 100 && link.b_rx_vc[1].size() < static_cast<size_t>(vc1_sent); ++i) {
        link.step_raw();
    }
    if (link.b_rx_vc[1].size() != static_cast<size_t>(vc1_sent)) {
        std::fprintf(stderr, "Test 5: got %zu / %d VC1 flits after release\n",
            link.b_rx_vc[1].size(), vc1_sent);
        return 1;
    }
    std::printf("[PASS] Test 5: Credit Flow Control & Zero HoL Blocking\n");

    // -------------------------------------------------------------------------
    // Test 6: L1 Low-Power Entry & Sideband Wakeup
    // -------------------------------------------------------------------------
    for (int i = 0; i < 20; ++i) link.step_raw();
    link.a->lp_state_req = 1; // RDI_ST_L1
    link.b->lp_state_req = 1;
    bool entered_l1 = false;
    for (int i = 0; i < 40; ++i) {
        link.step_raw();
        if (link.a->link_state_dbg == 5 && link.b->link_state_dbg == 5) {
            entered_l1 = true;
            break;
        }
    }
    if (!entered_l1) fail("Test 6: Failed to enter ST_L1_LOWPWR");
    if (link.a->pl_state_sts != 1 || link.b->pl_state_sts != 1) fail("Test 6: Bad L1 pl_state_sts");

    link.a->lp_state_req = 0; // RDI_ST_ACTIVE -> SB_TOK_WAKE
    link.b->lp_state_req = 0;
    bool woke = false;
    for (int i = 0; i < 40; ++i) {
        link.step_raw();
        if (link.a->link_state_dbg == 3 && link.b->link_state_dbg == 3) {
            woke = true;
            break;
        }
    }
    if (!woke) fail("Test 6: Failed to wake from L1 to ST_LINK_ACTIVE");

    // Verify sanity flit after wakeup
    link.b_rx_vc[0].clear();
    link.send_a_vc(0, make_data_flit(0, 0x10, 0x7777, 0x0100, 0x123456789ABCDEF0ULL, 0));
    link.step_raw();
    link.clear_a_tx();
    for (int i = 0; i < 20 && link.b_rx_vc[0].empty(); ++i) link.step_raw();
    if (link.b_rx_vc[0].size() != 1 ||
        get_field_bits(link.b_rx_vc[0][0], 216, 16) != 0x7777) {
        fail("Test 6: Post-wakeup flit failed");
    }
    std::printf("[PASS] Test 6: L1 Low-Power & Sideband Wakeup + Sanity Flit\n");

    std::printf("[PASS] ALL 6 UCIe 4.0 D2D Adapter Verilator Tests Passed! (tx=%u, rx=%u, crc_err=%u, replays=%u)\n",
        link.a->stat_tx_flits, link.b->stat_rx_flits, link.b->stat_crc_errors, link.a->stat_replays);

    delete link.a;
    delete link.b;
    return 0;
}
