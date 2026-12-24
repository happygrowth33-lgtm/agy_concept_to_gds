// OpenHBF-NPU Milestone 1 RTL: UCIe 4.0 (UCIe.mem) D2D Adapter
// Implements:
//   - 4-VC TX/RX FIFOs (depth 16 each) with credit-based flow control (no HoL blocking)
//   - Strict VC priority arbiter (VC0 > VC1 > VC2 > VC3, VC0 burst cap = 16)
//   - Preemptive control-flit injector (NAK / ACK / Credit Return never blocked)
//   - CRC-32C (Castagnoli) generation on TX and checking on RX
//   - 64-entry Retry/Replay buffer (MAX_RETRIES = 8)
//   - 6-state Link FSM (RESET -> SB_INIT -> MB_TRAIN -> LINK_ACTIVE <-> RETRY_REPLAY / L1_LOWPWR)
//   - RDI (Raw Die-to-Die Interface) & 32-bit Sideband ports
module ucie_d2d_adapter
    import openhbf_pkg::*;
#(
    parameter int RETRY_ENTRIES = RETRY_DEPTH,
    parameter int VC_DEPTH      = VC_FIFO_DEPTH,
    parameter int MAX_RETRY_CNT = MAX_RETRIES,
    parameter int VC0_BURST_CAP = 16
) (
    input  logic         clk,
    input  logic         rst_n,
    input  logic         power_good,

    // Host TX Virtual Channel interfaces (4 independent VCs)
    input  logic         tx_vc0_valid,
    output logic         tx_vc0_ready,
    input  logic [255:0] tx_vc0_data,
    input  logic         tx_vc1_valid,
    output logic         tx_vc1_ready,
    input  logic [255:0] tx_vc1_data,
    input  logic         tx_vc2_valid,
    output logic         tx_vc2_ready,
    input  logic [255:0] tx_vc2_data,
    input  logic         tx_vc3_valid,
    output logic         tx_vc3_ready,
    input  logic [255:0] tx_vc3_data,

    // Host RX Virtual Channel interfaces (4 independent VCs)
    output logic         rx_vc0_valid,
    input  logic         rx_vc0_ready,
    output logic [255:0] rx_vc0_data,
    output logic         rx_vc1_valid,
    input  logic         rx_vc1_ready,
    output logic [255:0] rx_vc1_data,
    output logic         rx_vc2_valid,
    input  logic         rx_vc2_ready,
    output logic [255:0] rx_vc2_data,
    output logic         rx_vc3_valid,
    input  logic         rx_vc3_ready,
    output logic [255:0] rx_vc3_data,

    // RDI Mainband interface (per docs/architecture/02_ucie_protocol_spec.md)
    output logic         lp_irdy,
    output logic         lp_valid,
    output logic [255:0] lp_data,
    input  logic         pl_trdy,
    input  logic         pl_valid,
    input  logic [255:0] pl_data,
    input  logic         pl_error,
    input  logic [3:0]   lp_state_req,
    output logic [3:0]   pl_state_sts,

    // 32-bit Sideband interface (800 MT/s abstraction)
    output logic         sb_tx_valid,
    input  logic         sb_tx_ready,
    output logic [31:0]  sb_tx_data,
    input  logic         sb_rx_valid,
    output logic         sb_rx_ready,
    input  logic [31:0]  sb_rx_data,

    // Telemetry & Debug
    output logic [2:0]   link_state_dbg,
    output logic [31:0]  stat_tx_flits,
    output logic [31:0]  stat_rx_flits,
    output logic [31:0]  stat_crc_errors,
    output logic [31:0]  stat_replays,
    output logic [31:0]  stat_vc0_flits,
    output logic [31:0]  stat_vc1_flits,
    output logic [7:0]   tx_next_seq_dbg,
    output logic [7:0]   rx_exp_seq_dbg
);
    localparam int RETRY_AW  = $clog2(RETRY_ENTRIES);
    localparam int FIFO_CNTW = $clog2(VC_DEPTH + 1);

    // -------------------------------------------------------------------------
    // Sequence-window helper (modulo 256): checks start_excl < seq <= end_incl
    // -------------------------------------------------------------------------
    function automatic logic seq_in_window(
        input logic [7:0] seq,
        input logic [7:0] start_excl,
        input logic [7:0] end_incl
    );
        logic [7:0] d_seq;
        logic [7:0] d_end;
        d_seq = seq - start_excl;
        d_end = end_incl - start_excl;
        return (d_seq != 8'd0) && (d_seq <= d_end);
    endfunction

    // -------------------------------------------------------------------------
    // Link FSM & Handshake Registers
    // -------------------------------------------------------------------------
    link_state_e link_state;
    logic sb_init_sent, sb_init_rx;
    logic sb_train_sent, sb_train_rx;
    logic wake_sent, wake_rx;
    logic wake_req_seen;

    logic sb_tx_fire;
    logic sb_rx_fire;
    assign sb_rx_ready = 1'b1;
    assign sb_tx_fire  = sb_tx_valid && sb_tx_ready;
    assign sb_rx_fire  = sb_rx_valid && sb_rx_ready;

    always_comb begin
        sb_tx_valid = 1'b0;
        sb_tx_data  = 32'd0;
        case (link_state)
            ST_SB_INIT: begin
                if (!sb_init_sent) begin
                    sb_tx_valid = 1'b1;
                    sb_tx_data  = SB_TOK_INIT;
                end
            end
            ST_MB_TRAIN: begin
                if (!sb_train_sent) begin
                    sb_tx_valid = 1'b1;
                    sb_tx_data  = SB_TOK_TRAIN;
                end
            end
            ST_L1_LOWPWR: begin
                if ((lp_state_req == RDI_ST_ACTIVE || wake_req_seen) && !wake_sent) begin
                    sb_tx_valid = 1'b1;
                    sb_tx_data  = SB_TOK_WAKE;
                end
            end
            default: begin
                sb_tx_valid = 1'b0;
                sb_tx_data  = 32'd0;
            end
        endcase
    end

    always_comb begin
        link_state_dbg = link_state;
        case (link_state)
            ST_RESET:        pl_state_sts = RDI_ST_RESET;
            ST_SB_INIT:      pl_state_sts = RDI_ST_TRAIN;
            ST_MB_TRAIN:     pl_state_sts = RDI_ST_TRAIN;
            ST_LINK_ACTIVE:  pl_state_sts = RDI_ST_ACTIVE;
            ST_RETRY_REPLAY: pl_state_sts = RDI_ST_ACTIVE;
            ST_L1_LOWPWR:    pl_state_sts = RDI_ST_L1;
            default:         pl_state_sts = RDI_ST_RESET;
        endcase
    end

    // -------------------------------------------------------------------------
    // TX & RX Per-VC FIFOs
    // -------------------------------------------------------------------------
    logic [3:0]   tx_fifo_full;
    logic [3:0]   tx_fifo_empty;
    logic [3:0]   tx_fifo_rd_en;
    logic [255:0] tx_fifo_rd_data [0:3];
    logic [FIFO_CNTW-1:0] tx_fifo_cnt_unused [0:3];

    logic [3:0]   rx_fifo_full;
    logic [3:0]   rx_fifo_empty;
    logic [3:0]   rx_fifo_wr_en;
    logic [255:0] rx_fifo_wr_data;
    logic [FIFO_CNTW-1:0] rx_fifo_cnt_unused [0:3];

    logic [3:0]   tx_host_valid;
    logic [255:0] tx_host_data [0:3];
    logic [3:0]   rx_host_ready;
    logic [255:0] rx_fifo_rd_data [0:3];

    assign tx_host_valid   = {tx_vc3_valid, tx_vc2_valid, tx_vc1_valid, tx_vc0_valid};
    assign tx_host_data[0] = tx_vc0_data;
    assign tx_host_data[1] = tx_vc1_data;
    assign tx_host_data[2] = tx_vc2_data;
    assign tx_host_data[3] = tx_vc3_data;

    assign tx_vc0_ready = !tx_fifo_full[0];
    assign tx_vc1_ready = !tx_fifo_full[1];
    assign tx_vc2_ready = !tx_fifo_full[2];
    assign tx_vc3_ready = !tx_fifo_full[3];

    assign rx_vc0_valid = !rx_fifo_empty[0];
    assign rx_vc1_valid = !rx_fifo_empty[1];
    assign rx_vc2_valid = !rx_fifo_empty[2];
    assign rx_vc3_valid = !rx_fifo_empty[3];
    assign rx_vc0_data  = rx_fifo_rd_data[0];
    assign rx_vc1_data  = rx_fifo_rd_data[1];
    assign rx_vc2_data  = rx_fifo_rd_data[2];
    assign rx_vc3_data  = rx_fifo_rd_data[3];
    assign rx_host_ready = {rx_vc3_ready, rx_vc2_ready, rx_vc1_ready, rx_vc0_ready};

    generate
        for (genvar v = 0; v < NUM_VCS; v++) begin : gen_vc_fifos
            sync_fifo #(.DATA_W(RDI_W), .DEPTH(VC_DEPTH)) u_tx_fifo (
                .clk    (clk),
                .rst_n  (rst_n),
                .wr_en  (tx_host_valid[v]),
                .wr_data(tx_host_data[v]),
                .full   (tx_fifo_full[v]),
                .rd_en  (tx_fifo_rd_en[v]),
                .rd_data(tx_fifo_rd_data[v]),
                .empty  (tx_fifo_empty[v]),
                .count  (tx_fifo_cnt_unused[v])
            );

            sync_fifo #(.DATA_W(RDI_W), .DEPTH(VC_DEPTH)) u_rx_fifo (
                .clk    (clk),
                .rst_n  (rst_n),
                .wr_en  (rx_fifo_wr_en[v]),
                .wr_data(rx_fifo_wr_data),
                .full   (rx_fifo_full[v]),
                .rd_en  (rx_host_ready[v]),
                .rd_data(rx_fifo_rd_data[v]),
                .empty  (rx_fifo_empty[v]),
                .count  (rx_fifo_cnt_unused[v])
            );
        end
    endgenerate

    // -------------------------------------------------------------------------
    // Retry Buffer, Sequence Counters & Credit Tracking
    // -------------------------------------------------------------------------
    logic [255:0] retry_buf [0:RETRY_ENTRIES-1];
    logic [7:0]   tx_unacked_seq;
    logic [7:0]   tx_next_seq;
    logic [7:0]   replay_ptr;
    logic [7:0]   rx_exp_seq;
    logic [3:0]   retry_count;

    logic [7:0]   tx_outstanding;
    logic         retry_buf_space;
    assign tx_outstanding  = tx_next_seq - tx_unacked_seq;
    assign retry_buf_space = (tx_outstanding < 8'(RETRY_ENTRIES - 1));

    assign tx_next_seq_dbg = tx_next_seq;
    assign rx_exp_seq_dbg  = rx_exp_seq;

    logic [4:0] remote_credits [0:3];
    logic [4:0] pend_crdt_rtn  [0:3];
    logic [3:0] credit_ok;
    logic       any_pend_crdt;

    always_comb begin
        for (int i = 0; i < NUM_VCS; i++) begin
            credit_ok[i] = (remote_credits[i] != 5'd0);
        end
        any_pend_crdt = (pend_crdt_rtn[0] != 5'd0)
                     || (pend_crdt_rtn[1] != 5'd0)
                     || (pend_crdt_rtn[2] != 5'd0)
                     || (pend_crdt_rtn[3] != 5'd0);
    end

    logic ack_pending;
    logic nak_pending;
    logic nak_sent;

    // -------------------------------------------------------------------------
    // 4-VC Strict Priority Arbiter
    // -------------------------------------------------------------------------
    logic       arb_gnt_valid;
    logic [1:0] arb_gnt_vc;
    logic [3:0] arb_gnt_onehot;
    logic       arb_accept;

    prio_arbiter_4vc #(.VC0_MAX_BURST(VC0_BURST_CAP)) u_arb (
        .clk       (clk),
        .rst_n     (rst_n),
        .req       (~tx_fifo_empty),
        .credit_ok (credit_ok),
        .accept    (arb_accept),
        .gnt_valid (arb_gnt_valid),
        .gnt_vc    (arb_gnt_vc),
        .gnt_onehot(arb_gnt_onehot)
    );

    // -------------------------------------------------------------------------
    // TX Flit Assembly & CRC-32C Generation
    // -------------------------------------------------------------------------
    typedef enum logic [2:0] {
        TX_NONE   = 3'd0,
        TX_NAK    = 3'd1,
        TX_ACK    = 3'd2,
        TX_CREDIT = 3'd3,
        TX_REPLAY = 3'd4,
        TX_NEW    = 3'd5
    } tx_sel_e;

    tx_sel_e       tx_sel;
    logic [255:32] tx_body;
    logic [31:0]   tx_crc;
    logic          tx_fire;
    logic [255:32] tx_new_body;
    logic [255:32] tx_replay_body;
    logic [255:0]  tx_assembled;

    crc32c_256b u_tx_crc (
        .data_in(tx_body),
        .crc_out(tx_crc)
    );

    assign tx_new_body    = tx_fifo_rd_data[arb_gnt_vc][255:32];
    assign tx_replay_body = retry_buf[replay_ptr[RETRY_AW-1:0]][255:32];

    always_comb begin
        tx_sel  = TX_NONE;
        tx_body = '0;

        if (link_state == ST_LINK_ACTIVE || link_state == ST_RETRY_REPLAY) begin
            if (nak_pending) begin
                tx_sel = TX_NAK;
                tx_body[FLIT_TYPE_MSB:FLIT_TYPE_LSB] = FLIT_RETRY;
                tx_body[VC_ID_MSB:VC_ID_LSB]         = VC3_MGMT;
                tx_body[SUBOP_MSB:SUBOP_LSB]         = CTRL_SUBOP_NAK;
                tx_body[OPCODE_MSB:OPCODE_LSB]       = HBF_STATUS_CREDITS;
                tx_body[SEQ_MSB:SEQ_LSB]             = rx_exp_seq;
                tx_body[ACK_MSB:ACK_LSB]             = rx_exp_seq;
            end else if (ack_pending) begin
                tx_sel = TX_ACK;
                tx_body[FLIT_TYPE_MSB:FLIT_TYPE_LSB] = FLIT_CTRL;
                tx_body[VC_ID_MSB:VC_ID_LSB]         = VC3_MGMT;
                tx_body[SUBOP_MSB:SUBOP_LSB]         = CTRL_SUBOP_ACK;
                tx_body[OPCODE_MSB:OPCODE_LSB]       = HBF_STATUS_CREDITS;
                tx_body[ACK_MSB:ACK_LSB]             = rx_exp_seq;
            end else if (any_pend_crdt) begin
                tx_sel = TX_CREDIT;
                tx_body[FLIT_TYPE_MSB:FLIT_TYPE_LSB] = FLIT_CTRL;
                tx_body[VC_ID_MSB:VC_ID_LSB]         = VC3_MGMT;
                tx_body[SUBOP_MSB:SUBOP_LSB]         = CTRL_SUBOP_CREDIT;
                tx_body[OPCODE_MSB:OPCODE_LSB]       = HBF_STATUS_CREDITS;
                tx_body[ACK_MSB:ACK_LSB]             = rx_exp_seq;
                tx_body[36:32]                       = pend_crdt_rtn[0];
                tx_body[41:37]                       = pend_crdt_rtn[1];
                tx_body[46:42]                       = pend_crdt_rtn[2];
                tx_body[51:47]                       = pend_crdt_rtn[3];
            end else if (link_state == ST_RETRY_REPLAY && replay_ptr != tx_next_seq) begin
                tx_sel  = TX_REPLAY;
                tx_body = tx_replay_body;
            end else if (link_state == ST_LINK_ACTIVE && arb_gnt_valid && retry_buf_space) begin
                tx_sel  = TX_NEW;
                tx_body = tx_new_body;
                tx_body[FLIT_TYPE_MSB:FLIT_TYPE_LSB] = FLIT_DATA;
                tx_body[VC_ID_MSB:VC_ID_LSB]         = {2'b00, arb_gnt_vc};
                tx_body[SEQ_MSB:SEQ_LSB]             = tx_next_seq;
                tx_body[ACK_MSB:ACK_LSB]             = rx_exp_seq;
            end
        end
    end

    assign tx_assembled  = {tx_body, tx_crc};
    assign lp_valid      = (tx_sel != TX_NONE);
    assign lp_irdy       = lp_valid;
    assign lp_data       = tx_assembled;
    assign tx_fire       = lp_valid && pl_trdy;
    assign arb_accept    = tx_fire && (tx_sel == TX_NEW);
    assign tx_fifo_rd_en = arb_accept ? arb_gnt_onehot : 4'b0000;

    // -------------------------------------------------------------------------
    // RX Validation & CRC-32C Check
    // -------------------------------------------------------------------------
    logic [31:0] rx_crc_calc;
    logic        rx_crc_ok;
    logic [3:0]  rx_flit_type;
    logic [7:0]  rx_subop;
    logic [7:0]  rx_seq;
    logic [7:0]  rx_ack;
    logic        rx_active;
    logic        rx_data_good;
    logic        rx_data_bad;
    logic        rx_data_ooo;
    logic        rx_ctrl_good;
    logic        rx_ack_good;
    logic        rx_nak_good;
    logic        rx_crdt_good;
    logic [4:0]  rx_crdt_delta [0:3];
    logic [1:0]  rx_vc_idx;

    crc32c_256b u_rx_crc (
        .data_in(pl_data[255:32]),
        .crc_out(rx_crc_calc)
    );

    assign rx_active    = (link_state == ST_LINK_ACTIVE || link_state == ST_RETRY_REPLAY);
    assign rx_flit_type = pl_data[FLIT_TYPE_MSB:FLIT_TYPE_LSB];
    assign rx_vc_idx    = pl_data[VC_ID_LSB+1:VC_ID_LSB];
    assign rx_subop     = pl_data[SUBOP_MSB:SUBOP_LSB];
    assign rx_seq       = pl_data[SEQ_MSB:SEQ_LSB];
    assign rx_ack       = pl_data[ACK_MSB:ACK_LSB];
    assign rx_crc_ok    = !pl_error && (rx_crc_calc == pl_data[CRC_MSB:CRC_LSB]);

    assign rx_crdt_delta[0] = pl_data[36:32];
    assign rx_crdt_delta[1] = pl_data[41:37];
    assign rx_crdt_delta[2] = pl_data[46:42];
    assign rx_crdt_delta[3] = pl_data[51:47];

    assign rx_data_good = rx_active && pl_valid && (rx_flit_type == FLIT_DATA)
                       && rx_crc_ok && (rx_seq == rx_exp_seq) && !rx_fifo_full[rx_vc_idx];
    assign rx_data_bad  = rx_active && pl_valid && (rx_flit_type == FLIT_DATA) && !rx_crc_ok;
    assign rx_data_ooo  = rx_active && pl_valid && (rx_flit_type == FLIT_DATA)
                       && rx_crc_ok && (rx_seq != rx_exp_seq);

    assign rx_ctrl_good = rx_active && pl_valid && rx_crc_ok;
    assign rx_ack_good  = rx_ctrl_good && (rx_flit_type == FLIT_CTRL)  && (rx_subop == CTRL_SUBOP_ACK);
    assign rx_nak_good  = rx_ctrl_good && (rx_flit_type == FLIT_RETRY) && (rx_subop == CTRL_SUBOP_NAK);
    assign rx_crdt_good = rx_ctrl_good && (rx_flit_type == FLIT_CTRL)  && (rx_subop == CTRL_SUBOP_CREDIT);

    assign rx_fifo_wr_data = pl_data;
    always_comb begin
        rx_fifo_wr_en = 4'b0000;
        if (rx_data_good) begin
            rx_fifo_wr_en[rx_vc_idx] = 1'b1;
        end
    end

    // -------------------------------------------------------------------------
    // Sequential State Update
    // -------------------------------------------------------------------------
    logic [7:0] next_tx_seq_w;
    logic       pop_vc [0:3];
    logic       tx_sent_vc [0:3];
    logic [4:0] sent_crdt_w [0:3];
    logic [4:0] recv_crdt_w [0:3];
    logic       idle_for_l1;

    always_comb begin
        next_tx_seq_w = (tx_fire && tx_sel == TX_NEW) ? (tx_next_seq + 8'd1) : tx_next_seq;
        idle_for_l1   = (lp_state_req == RDI_ST_L1)
                     && !nak_pending && !ack_pending && !any_pend_crdt
                     && (tx_outstanding == 8'd0) && !arb_gnt_valid;
        for (int i = 0; i < NUM_VCS; i++) begin
            pop_vc[i]      = rx_host_ready[i] && !rx_fifo_empty[i];
            tx_sent_vc[i]  = tx_fire && (tx_sel == TX_NEW) && (arb_gnt_vc == 2'(i));
            sent_crdt_w[i] = (tx_fire && tx_sel == TX_CREDIT) ? pend_crdt_rtn[i] : 5'd0;
            recv_crdt_w[i] = rx_crdt_good ? rx_crdt_delta[i] : 5'd0;
        end
    end

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            link_state      <= ST_RESET;
            sb_init_sent    <= 1'b0;
            sb_init_rx      <= 1'b0;
            sb_train_sent   <= 1'b0;
            sb_train_rx     <= 1'b0;
            wake_sent       <= 1'b0;
            wake_rx         <= 1'b0;
            wake_req_seen   <= 1'b0;
            tx_unacked_seq  <= 8'd0;
            tx_next_seq     <= 8'd0;
            replay_ptr      <= 8'd0;
            rx_exp_seq      <= 8'd0;
            retry_count     <= 4'd0;
            ack_pending     <= 1'b0;
            nak_pending     <= 1'b0;
            nak_sent        <= 1'b0;
            stat_tx_flits   <= 32'd0;
            stat_rx_flits   <= 32'd0;
            stat_crc_errors <= 32'd0;
            stat_replays    <= 32'd0;
            stat_vc0_flits  <= 32'd0;
            stat_vc1_flits  <= 32'd0;
            for (int i = 0; i < NUM_VCS; i++) begin
                remote_credits[i] <= 5'(VC_DEPTH);
                pend_crdt_rtn[i]  <= 5'd0;
            end
        end else begin
            // Clear sent flags on control flit acceptance
            if (tx_fire && tx_sel == TX_NAK) begin
                nak_pending <= 1'b0;
            end
            if (tx_fire && tx_sel == TX_ACK) begin
                ack_pending <= 1'b0;
            end

            // Update credit return and remote credit counters
            for (int i = 0; i < NUM_VCS; i++) begin
                pend_crdt_rtn[i]  <= pend_crdt_rtn[i] + (pop_vc[i] ? 5'd1 : 5'd0) - sent_crdt_w[i];
                remote_credits[i] <= remote_credits[i] + recv_crdt_w[i] - (tx_sent_vc[i] ? 5'd1 : 5'd0);
            end

            // Record newly transmitted data flit in Retry Buffer
            if (tx_fire && tx_sel == TX_NEW) begin
                retry_buf[tx_next_seq[RETRY_AW-1:0]] <= tx_assembled;
                tx_next_seq                          <= tx_next_seq + 8'd1;
                stat_tx_flits                        <= stat_tx_flits + 32'd1;
                if (arb_gnt_vc == 2'd0) begin
                    stat_vc0_flits <= stat_vc0_flits + 32'd1;
                end else if (arb_gnt_vc == 2'd1) begin
                    stat_vc1_flits <= stat_vc1_flits + 32'd1;
                end
            end

            // Advance replay pointer during ST_RETRY_REPLAY
            if (tx_fire && tx_sel == TX_REPLAY) begin
                replay_ptr <= replay_ptr + 8'd1;
            end

            // RX data handling
            if (rx_data_good) begin
                rx_exp_seq    <= rx_exp_seq + 8'd1;
                stat_rx_flits <= stat_rx_flits + 32'd1;
                ack_pending   <= 1'b1;
                nak_sent      <= 1'b0;
            end else if (rx_data_bad) begin
                stat_crc_errors <= stat_crc_errors + 32'd1;
                if (!nak_sent) begin
                    nak_pending <= 1'b1;
                    nak_sent    <= 1'b1;
                end
            end else if (rx_data_ooo) begin
                if (!nak_sent) begin
                    nak_pending <= 1'b1;
                    nak_sent    <= 1'b1;
                end
            end

            // RX corrupt non-data flit still increments CRC error count
            if (rx_active && pl_valid && (rx_flit_type != FLIT_DATA) && !rx_crc_ok) begin
                stat_crc_errors <= stat_crc_errors + 32'd1;
            end

            // Cumulative ACK from peer
            if (rx_ack_good && seq_in_window(rx_ack, tx_unacked_seq, next_tx_seq_w)) begin
                tx_unacked_seq <= rx_ack;
                retry_count    <= 4'd0;
            end

            // Link State Machine transitions
            case (link_state)
                ST_RESET: begin
                    sb_init_sent   <= 1'b0;
                    sb_init_rx     <= 1'b0;
                    sb_train_sent  <= 1'b0;
                    sb_train_rx    <= 1'b0;
                    wake_sent      <= 1'b0;
                    wake_rx        <= 1'b0;
                    wake_req_seen  <= 1'b0;
                    tx_unacked_seq <= 8'd0;
                    tx_next_seq    <= 8'd0;
                    replay_ptr     <= 8'd0;
                    rx_exp_seq     <= 8'd0;
                    retry_count    <= 4'd0;
                    ack_pending    <= 1'b0;
                    nak_pending    <= 1'b0;
                    nak_sent       <= 1'b0;
                    for (int i = 0; i < NUM_VCS; i++) begin
                        remote_credits[i] <= 5'(VC_DEPTH);
                        pend_crdt_rtn[i]  <= 5'd0;
                    end
                    if (power_good && (lp_state_req != RDI_ST_RESET)) begin
                        link_state <= ST_SB_INIT;
                    end
                end

                ST_SB_INIT: begin
                    if (lp_state_req == RDI_ST_RESET) begin
                        link_state <= ST_RESET;
                    end else begin
                        if (sb_tx_fire && sb_tx_data == SB_TOK_INIT) begin
                            sb_init_sent <= 1'b1;
                        end
                        if (sb_rx_fire && sb_rx_data == SB_TOK_INIT) begin
                            sb_init_rx <= 1'b1;
                        end
                        if ((sb_init_sent || (sb_tx_fire && sb_tx_data == SB_TOK_INIT))
                         && (sb_init_rx   || (sb_rx_fire && sb_rx_data == SB_TOK_INIT))) begin
                            link_state <= ST_MB_TRAIN;
                        end
                    end
                end

                ST_MB_TRAIN: begin
                    if (lp_state_req == RDI_ST_RESET) begin
                        link_state <= ST_RESET;
                    end else begin
                        if (sb_tx_fire && sb_tx_data == SB_TOK_TRAIN) begin
                            sb_train_sent <= 1'b1;
                        end
                        if (sb_rx_fire && sb_rx_data == SB_TOK_TRAIN) begin
                            sb_train_rx <= 1'b1;
                        end
                        if ((sb_train_sent || (sb_tx_fire && sb_tx_data == SB_TOK_TRAIN))
                         && (sb_train_rx   || (sb_rx_fire && sb_rx_data == SB_TOK_TRAIN))) begin
                            link_state <= ST_LINK_ACTIVE;
                        end
                    end
                end

                ST_LINK_ACTIVE: begin
                    if (lp_state_req == RDI_ST_RESET) begin
                        link_state <= ST_RESET;
                    end else if (rx_nak_good
                              && (seq_in_window(rx_seq, tx_unacked_seq, next_tx_seq_w)
                                  || (rx_seq == tx_unacked_seq))) begin
                        tx_unacked_seq <= rx_seq;
                        if (rx_seq != next_tx_seq_w) begin
                            if (retry_count >= 4'(MAX_RETRY_CNT)) begin
                                link_state <= ST_RESET;
                            end else begin
                                replay_ptr   <= rx_seq;
                                retry_count  <= retry_count + 4'd1;
                                stat_replays <= stat_replays + 32'd1;
                                link_state   <= ST_RETRY_REPLAY;
                            end
                        end
                    end else if (idle_for_l1) begin
                        wake_sent     <= 1'b0;
                        wake_rx       <= 1'b0;
                        wake_req_seen <= 1'b0;
                        link_state    <= ST_L1_LOWPWR;
                    end
                end

                ST_RETRY_REPLAY: begin
                    if (lp_state_req == RDI_ST_RESET) begin
                        link_state <= ST_RESET;
                    end else if (rx_nak_good
                              && (seq_in_window(rx_seq, tx_unacked_seq, next_tx_seq_w)
                                  || (rx_seq == tx_unacked_seq))) begin
                        tx_unacked_seq <= rx_seq;
                        if (rx_seq != next_tx_seq_w) begin
                            if (retry_count >= 4'(MAX_RETRY_CNT)) begin
                                link_state <= ST_RESET;
                            end else begin
                                replay_ptr   <= rx_seq;
                                retry_count  <= retry_count + 4'd1;
                                stat_replays <= stat_replays + 32'd1;
                            end
                        end else begin
                            link_state <= ST_LINK_ACTIVE;
                        end
                    end else if (tx_fire && tx_sel == TX_REPLAY
                              && (replay_ptr + 8'd1) == tx_next_seq) begin
                        link_state <= ST_LINK_ACTIVE;
                    end else if (replay_ptr == tx_next_seq) begin
                        link_state <= ST_LINK_ACTIVE;
                    end
                end

                ST_L1_LOWPWR: begin
                    if (lp_state_req == RDI_ST_RESET) begin
                        link_state <= ST_RESET;
                    end else begin
                        if (sb_rx_fire && sb_rx_data == SB_TOK_WAKE) begin
                            wake_rx       <= 1'b1;
                            wake_req_seen <= 1'b1;
                        end
                        if (sb_tx_fire && sb_tx_data == SB_TOK_WAKE) begin
                            wake_sent <= 1'b1;
                        end
                        if ((wake_sent || (sb_tx_fire && sb_tx_data == SB_TOK_WAKE))
                         && (wake_rx   || (sb_rx_fire && sb_rx_data == SB_TOK_WAKE))) begin
                            wake_sent     <= 1'b0;
                            wake_rx       <= 1'b0;
                            wake_req_seen <= 1'b0;
                            link_state    <= ST_LINK_ACTIVE;
                        end
                    end
                end

                default: link_state <= ST_RESET;
            endcase
        end
    end

endmodule : ucie_d2d_adapter
