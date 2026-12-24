#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include "Vfp4_fp8_mac.h"
#include "verilated.h"

static int32_t golden_fp4_x2(uint8_t f) {
    static const int32_t lut[8] = {0, 1, 2, 3, 4, 6, 8, 12};
    int32_t mag = lut[f & 0x7];
    return (f & 0x8) ? -mag : mag;
}

static int32_t golden_fp8_x512(uint8_t f) {
    int s = (f >> 7) & 1;
    int e = (f >> 3) & 0xF;
    int m = f & 0x7;
    int32_t mag = 0;
    if (e == 0) {
        mag = m;
    } else if (e == 15 && m == 7) {
        mag = 0; // NaN mapped to 0
    } else {
        mag = (8 + m) << (e - 1);
    }
    return s ? -mag : mag;
}

static int32_t golden_sat32(int64_t v) {
    if (v > 2147483647LL) return INT32_MAX;
    if (v < -2147483648LL) return INT32_MIN;
    return static_cast<int32_t>(v);
}

static void tick(Vfp4_fp8_mac* dut) {
    dut->clk = 0;
    dut->eval();
    dut->clk = 1;
    dut->eval();
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    auto* dut = new Vfp4_fp8_mac;

    dut->rst_n = 0;
    dut->valid_in = 0;
    dut->clear_acc = 0;
    dut->mode_fp4 = 0;
    dut->w_bits = 0;
    dut->act_bits = 0;
    dut->shared_exp = 0;
    tick(dut);
    tick(dut);
    dut->rst_n = 1;

    uint64_t checks = 0;

    // 1. Exhaustive FP4 E2M1 x FP8 E4M3 single-MAC check (16 x 256 x 4 shared_exp)
    for (int se : {0, 1, 3, 7}) {
        for (int w = 0; w < 16; ++w) {
            for (int a = 0; a < 256; ++a) {
                int64_t wx = static_cast<int64_t>(golden_fp4_x2(w)) << 8;
                int64_t ax = static_cast<int64_t>(golden_fp8_x512(a));
                int64_t prod = ((wx * ax) >> 8) << se;
                int32_t exp = golden_sat32(prod);

                dut->valid_in = 1;
                dut->clear_acc = 1;
                dut->mode_fp4 = 1;
                dut->w_bits = static_cast<uint8_t>(w);
                dut->act_bits = static_cast<uint8_t>(a);
                dut->shared_exp = static_cast<uint8_t>(se);
                tick(dut);

                if (!dut->valid_out || static_cast<int32_t>(dut->acc_out) != exp) {
                    std::fprintf(stderr,
                        "FAIL FP4 w=0x%x a=0x%x se=%d got=%d exp=%d\n",
                        w, a, se, static_cast<int32_t>(dut->acc_out), exp);
                    return 1;
                }
                ++checks;
            }
        }
    }

    // 2. Exhaustive FP8 E4M3 x FP8 E4M3 single-MAC check (256 x 256, shared_exp=0)
    for (int w = 0; w < 256; ++w) {
        for (int a = 0; a < 256; ++a) {
            int64_t wx = static_cast<int64_t>(golden_fp8_x512(w));
            int64_t ax = static_cast<int64_t>(golden_fp8_x512(a));
            int64_t prod = (wx * ax) >> 8;
            int32_t exp = golden_sat32(prod);

            dut->valid_in = 1;
            dut->clear_acc = 1;
            dut->mode_fp4 = 0;
            dut->w_bits = static_cast<uint8_t>(w);
            dut->act_bits = static_cast<uint8_t>(a);
            dut->shared_exp = 0;
            tick(dut);

            if (!dut->valid_out || static_cast<int32_t>(dut->acc_out) != exp) {
                std::fprintf(stderr,
                    "FAIL FP8 w=0x%x a=0x%x got=%d exp=%d\n",
                    w, a, static_cast<int32_t>(dut->acc_out), exp);
                return 1;
            }
            ++checks;
        }
    }

    // 3. Multi-cycle accumulation + positive/negative saturation check
    int32_t acc = 0;
    for (int i = 0; i < 64; ++i) {
        uint8_t w = static_cast<uint8_t>((i * 5 + 3) & 0xF);
        uint8_t a = static_cast<uint8_t>((i * 17 + 11) & 0x7F); // moderate positive
        uint8_t se = static_cast<uint8_t>(i & 0x3);
        int64_t wx = static_cast<int64_t>(golden_fp4_x2(w)) << 8;
        int64_t ax = static_cast<int64_t>(golden_fp8_x512(a));
        int64_t prod = ((wx * ax) >> 8) << se;
        acc = golden_sat32((i == 0 ? 0LL : static_cast<int64_t>(acc)) + prod);

        dut->valid_in = 1;
        dut->clear_acc = (i == 0) ? 1 : 0;
        dut->mode_fp4 = 1;
        dut->w_bits = w;
        dut->act_bits = a;
        dut->shared_exp = se;
        tick(dut);

        if (static_cast<int32_t>(dut->acc_out) != acc) {
            std::fprintf(stderr, "FAIL ACC i=%d got=%d exp=%d\n",
                i, static_cast<int32_t>(dut->acc_out), acc);
            return 1;
        }
        ++checks;
    }

    // Saturation check: max finite FP8 (0x7E) * max finite FP8 (0x7E) << 15
    dut->valid_in = 1;
    dut->clear_acc = 1;
    dut->mode_fp4 = 0;
    dut->w_bits = 0x7E;
    dut->act_bits = 0x7E;
    dut->shared_exp = 15;
    tick(dut);
    if (static_cast<int32_t>(dut->acc_out) != INT32_MAX) {
        std::fprintf(stderr, "FAIL +SAT got=%d\n", static_cast<int32_t>(dut->acc_out));
        return 1;
    }
    dut->w_bits = 0xFE;
    tick(dut);
    if (static_cast<int32_t>(dut->acc_out) != INT32_MIN) {
        std::fprintf(stderr, "FAIL -SAT got=%d\n", static_cast<int32_t>(dut->acc_out));
        return 1;
    }
    checks += 2;

    std::printf("[PASS] fp4_fp8_mac exhaustive verification (%llu checks)\n",
        static_cast<unsigned long long>(checks));
    delete dut;
    return 0;
}
