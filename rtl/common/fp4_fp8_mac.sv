// Mixed-precision FP4 (E2M1) / FP8 (E4M3) x FP8 (E4M3) MAC with 4-bit block
// shared exponent scaling, accumulating into signed 32-bit fixed-point output.
//
// Exact scaling contract (Q12.20-equivalent shifted integer units, LSB = 2^-10):
//   - FP4 E2M1 decoded to signed integer scaled by 2^1 (values: 0, +-1, +-2, +-3, +-4, +-6, +-8, +-12)
//   - FP8 E4M3 decoded to signed integer scaled by 2^9 (exact for all finite E4M3 values)
//   - Product (weight * act) scaled by 2^10; shifted left by shared_exp[3:0]
//   - Result is accumulated into signed 32-bit acc_out (saturates on overflow).
// Note: FP8 E4M3 NaN (exp=4'hF, mant=3'b111) outputs 0 in this datapath primitive.
module fp4_fp8_mac (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        valid_in,
    input  logic        clear_acc,
    input  logic        mode_fp4,   // 1 = FP4 E2M1 weight (w_bits[3:0]), 0 = FP8 E4M3 weight (w_bits[7:0])
    input  logic [7:0]  w_bits,
    input  logic [7:0]  act_bits,
    input  logic [3:0]  shared_exp, // unsigned block shared exponent shift [0..15]
    output logic        valid_out,
    output logic signed [31:0] acc_out
);
    // Decode FP4 E2M1 to signed value * 2 (range [-12, +12]).
    function automatic logic signed [15:0] decode_fp4_x2(input logic [3:0] f);
        logic s;
        logic [2:0] mag;
        logic signed [15:0] abs_x2;
        s   = f[3];
        mag = f[2:0];
        unique case (mag)
            3'd0: abs_x2 = 16'sd0;   // 0.0 * 2
            3'd1: abs_x2 = 16'sd1;   // 0.5 * 2
            3'd2: abs_x2 = 16'sd2;   // 1.0 * 2
            3'd3: abs_x2 = 16'sd3;   // 1.5 * 2
            3'd4: abs_x2 = 16'sd4;   // 2.0 * 2
            3'd5: abs_x2 = 16'sd6;   // 3.0 * 2
            3'd6: abs_x2 = 16'sd8;   // 4.0 * 2
            3'd7: abs_x2 = 16'sd12;  // 6.0 * 2
        endcase
        return s ? -abs_x2 : abs_x2;
    endfunction

    // Decode FP8 E4M3 (bias=7) to signed value * 512 (2^9).
    // Subnormal (e=0): (m / 8) * 2^-6 * 512 = m
    // Normal (1<=e<=14, or e=15 & m<7): ((8 + m) / 8) * 2^(e-7) * 512 = (8 + m) * 2^(e-1)
    function automatic logic signed [23:0] decode_fp8_x512(input logic [7:0] f);
        logic s;
        logic [3:0] e;
        logic [2:0] m;
        logic [23:0] abs_x512;
        s = f[7];
        e = f[6:3];
        m = f[2:0];
        if (e == 4'd0) begin
            abs_x512 = {21'd0, m};
        end else if (e == 4'd15 && m == 3'd7) begin
            abs_x512 = 24'd0; // NaN mapped to 0
        end else begin
            abs_x512 = ({20'd0, 1'b1, m}) << (e - 4'd1);
        end
        return s ? -$signed(abs_x512) : $signed(abs_x512);
    endfunction

    logic signed [23:0] w_dec_x512;
    logic signed [23:0] a_dec_x512;
    logic signed [47:0] prod_raw;
    logic signed [47:0] prod_scaled_x1024;
    logic signed [47:0] sum_wide;
    logic signed [31:0] sum_sat;

    always_comb begin
        // Scale FP4 (*2) up by 2^8 so both modes share 2^9 fixed scaling for w.
        w_dec_x512 = mode_fp4
            ? (24'(decode_fp4_x2(w_bits[3:0])) <<< 8)
            : decode_fp8_x512(w_bits);
        a_dec_x512 = decode_fp8_x512(act_bits);

        // (w*2^9) * (a*2^9) = w*a * 2^18 -> arithmetic shift right 8 => w*a * 2^10.
        prod_raw          = w_dec_x512 * a_dec_x512;
        prod_scaled_x1024 = (prod_raw >>> 8) <<< shared_exp;

        sum_wide = (clear_acc ? 48'sd0 : 48'(acc_out)) + prod_scaled_x1024;

        if (sum_wide > 48'sd2147483647) begin
            sum_sat = 32'sh7FFF_FFFF;
        end else if (sum_wide < -48'sd2147483648) begin
            sum_sat = 32'sh8000_0000;
        end else begin
            sum_sat = sum_wide[31:0];
        end
    end

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc_out   <= 32'sd0;
            valid_out <= 1'b0;
        end else begin
            valid_out <= valid_in;
            if (valid_in) begin
                acc_out <= sum_sat;
            end else if (clear_acc) begin
                acc_out <= 32'sd0;
            end
        end
    end

endmodule : fp4_fp8_mac
