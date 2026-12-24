// Combinational IEEE/iSCSI CRC-32C (Castagnoli, reflected poly 32'h82F6_3B78)
// computed over data_in[255:32] (28 bytes, LSB-first per byte starting at
// byte 0 = data_in[39:32] through byte 27 = data_in[255:248]).
module crc32c_256b (
    input  logic [255:32] data_in,
    output logic [31:0]   crc_out
);
    localparam logic [31:0] POLY_REV = 32'h82F6_3B78;

    always_comb begin
        logic [31:0] c;
        logic [7:0]  b;
        c = 32'hFFFF_FFFF;
        for (int byte_idx = 0; byte_idx < 28; byte_idx++) begin
            b = data_in[32 + byte_idx * 8 +: 8];
            c ^= {24'h0, b};
            for (int bit_idx = 0; bit_idx < 8; bit_idx++) begin
                if (c[0]) begin
                    c = (c >> 1) ^ POLY_REV;
                end else begin
                    c = (c >> 1);
                end
            end
        end
        crc_out = ~c;
    end

endmodule : crc32c_256b
