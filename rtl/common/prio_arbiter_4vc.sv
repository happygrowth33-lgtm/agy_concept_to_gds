// Strict 4-VC priority arbiter: VC0 > VC1 > VC2 > VC3 gated by credit_ok.
// Optional VC0 burst cap (default 16 beats) prevents complete starvation when
// VC0 is continuously saturated and a lower-priority VC is waiting.
module prio_arbiter_4vc #(
    parameter int VC0_MAX_BURST = 16
) (
    input  logic       clk,
    input  logic       rst_n,
    input  logic [3:0] req,
    input  logic [3:0] credit_ok,
    input  logic       accept,
    output logic       gnt_valid,
    output logic [1:0] gnt_vc,
    output logic [3:0] gnt_onehot
);
    localparam int CNT_W = (VC0_MAX_BURST <= 1) ? 1 : $clog2(VC0_MAX_BURST + 1);

    logic [3:0]       elig;
    logic [CNT_W-1:0] vc0_burst_cnt;
    logic             vc0_yield;

    assign elig      = req & credit_ok;
    assign vc0_yield = (VC0_MAX_BURST > 0)
                    && (vc0_burst_cnt >= CNT_W'(VC0_MAX_BURST))
                    && (elig[3:1] != 3'b000);

    always_comb begin
        gnt_valid  = 1'b0;
        gnt_vc     = 2'd0;
        gnt_onehot = 4'b0000;

        if (elig[0] && !vc0_yield) begin
            gnt_valid  = 1'b1;
            gnt_vc     = 2'd0;
            gnt_onehot = 4'b0001;
        end else if (elig[1]) begin
            gnt_valid  = 1'b1;
            gnt_vc     = 2'd1;
            gnt_onehot = 4'b0010;
        end else if (elig[2]) begin
            gnt_valid  = 1'b1;
            gnt_vc     = 2'd2;
            gnt_onehot = 4'b0100;
        end else if (elig[3]) begin
            gnt_valid  = 1'b1;
            gnt_vc     = 2'd3;
            gnt_onehot = 4'b1000;
        end else if (elig[0]) begin
            gnt_valid  = 1'b1;
            gnt_vc     = 2'd0;
            gnt_onehot = 4'b0001;
        end
    end

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            vc0_burst_cnt <= '0;
        end else if (accept && gnt_valid) begin
            if (gnt_vc == 2'd0) begin
                if (vc0_burst_cnt < CNT_W'(VC0_MAX_BURST)) begin
                    vc0_burst_cnt <= vc0_burst_cnt + CNT_W'(1);
                end
            end else begin
                vc0_burst_cnt <= '0;
            end
        end
    end

endmodule : prio_arbiter_4vc
