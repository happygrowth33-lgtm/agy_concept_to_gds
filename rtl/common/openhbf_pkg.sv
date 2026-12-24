// OpenHBF-NPU common package: UCIe 4.0 (UCIe.mem) 256-bit flit format & enums.
package openhbf_pkg;

    localparam int RDI_W       = 256;
    localparam int RETRY_DEPTH = 64;
    localparam int NUM_VCS     = 4;
    localparam int VC_FIFO_DEPTH = 16;
    localparam int MAX_RETRIES = 8;

    // 256-bit RDI beat layout (16 beats x 256b? Spec architecture flit = 256B,
    // RTL RDI simulation bus width = 256 bits / 32 bytes per beat):
    //   [255:252] flit_type (4b)
    //   [251:248] vc_id     (4b)
    //   [247:240] subop     (8b: CTRL_SUBOP_* for CTRL/RETRY, meta for DATA)
    //   [239:232] opcode    (8b: hbf_opcode_e)
    //   [231:216] txn_id    (16b)
    //   [215:208] seq_num   (8b)
    //   [207:200] ack_seq   (8b)
    //   [199:192] crdt_rtn  (8b: bit[3:0] 1-credit mask; CTRL_SUBOP_CREDIT uses [47:32] 4x4b)
    //   [191:176] beat_info (16b: [15:8] total beats, [7:0] beat idx)
    //   [175:32]  payload   (144b = 18B)
    //   [31:0]    crc32c    (32b: Castagnoli reflected over [255:32])
    localparam int FLIT_TYPE_MSB = 255;
    localparam int FLIT_TYPE_LSB = 252;
    localparam int VC_ID_MSB     = 251;
    localparam int VC_ID_LSB     = 248;
    localparam int SUBOP_MSB     = 247;
    localparam int SUBOP_LSB     = 240;
    localparam int OPCODE_MSB    = 239;
    localparam int OPCODE_LSB    = 232;
    /* verilator lint_off UNUSEDPARAM */
    localparam int TXN_ID_MSB    = 231;
    localparam int TXN_ID_LSB    = 216;
    localparam int SEQ_MSB       = 215;
    localparam int SEQ_LSB       = 208;
    localparam int ACK_MSB       = 207;
    localparam int ACK_LSB       = 200;
    localparam int CRDT_MSB      = 199;
    localparam int CRDT_LSB      = 192;
    localparam int BEAT_MSB      = 191;
    localparam int BEAT_LSB      = 176;
    localparam int PAYLOAD_MSB   = 175;
    localparam int PAYLOAD_LSB   = 32;
    /* verilator lint_on UNUSEDPARAM */
    localparam int CRC_MSB       = 31;
    localparam int CRC_LSB       = 0;

    typedef enum logic [3:0] {
        FLIT_DATA  = 4'h1,
        FLIT_CTRL  = 4'h2,
        FLIT_RETRY = 4'h3,
        FLIT_IDLE  = 4'h4
    } flit_type_e;

    typedef enum logic [3:0] {
        VC0_KV_PREFETCH = 4'h0,
        VC1_EXPERT_STRM = 4'h1,
        VC2_KV_WRITE    = 4'h2,
        VC3_MGMT        = 4'h3
    } vc_id_e;

    typedef enum logic [7:0] {
        HBF_NOP               = 8'h00,
        HBF_KV_PREFETCH_BATCH = 8'h10,
        HBF_KV_DEMAND_RD      = 8'h11,
        HBF_KV_APPEND_WR      = 8'h12,
        HBF_EXPERT_STREAM_RD  = 8'h20,
        HBF_READ_RESP         = 8'h30,
        HBF_WR_CPL            = 8'h31,
        HBF_STATUS_CREDITS    = 8'h40
    } hbf_opcode_e;

    typedef enum logic [2:0] {
        ST_RESET        = 3'd0,
        ST_SB_INIT      = 3'd1,
        ST_MB_TRAIN     = 3'd2,
        ST_LINK_ACTIVE  = 3'd3,
        ST_RETRY_REPLAY = 3'd4,
        ST_L1_LOWPWR    = 3'd5
    } link_state_e;

    localparam logic [7:0] CTRL_SUBOP_ACK    = 8'h01;
    localparam logic [7:0] CTRL_SUBOP_NAK    = 8'h02;
    localparam logic [7:0] CTRL_SUBOP_CREDIT = 8'h03;

    // RDI lp_state_req / pl_state_sts encoding
    localparam logic [3:0] RDI_ST_ACTIVE = 4'h0;
    localparam logic [3:0] RDI_ST_L1     = 4'h1;
    localparam logic [3:0] RDI_ST_RESET  = 4'h2;
    localparam logic [3:0] RDI_ST_TRAIN  = 4'h3;

    // 32-bit Sideband training/wakeup tokens
    localparam logic [31:0] SB_TOK_INIT  = 32'h5A11_0001;
    localparam logic [31:0] SB_TOK_TRAIN = 32'h5A11_0002;
    localparam logic [31:0] SB_TOK_WAKE  = 32'h5A11_0003;

endpackage : openhbf_pkg
