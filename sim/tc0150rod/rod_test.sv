// The TC0150ROD with its RAM, a road ROM behind a port like that of the SDRAM, and the sync of the board

module rod_test(
    input             clk,
    input             ce_pixel,
    input             reset,

    input             CSn,
    input      [11:0] A,
    input             RWn,
    input             UDSn,
    input             LDSn,
    input      [15:0] Din,
    output     [15:0] Dout,
    output            DTACKn,

    output     [15:0] rom_address,
    input      [63:0] rom_data,
    output            rom_req,
    input             rom_ack,

    output reg  [8:0] h,    // of 424, HSYNC is in the first 16
    output reg  [8:0] v,    // of 262, VSYNC is in the last 4
    output     [10:0] RTB,

    output     [11:0] ram_addr
);

wire [15:0] ram_q, ram_d;
wire ram_wel_n, ram_weh_n;

always_ff @(posedge clk) begin
    if (reset) begin
        h <= 9'd0;
        v <= 9'd0;
    end else if (ce_pixel) begin
        h <= h + 9'd1;
        if (h == 9'd423) begin
            h <= 9'd0;
            v <= v == 9'd261 ? 9'd0 : v + 9'd1;
        end
    end
end

// No save states here
ssbus_if ssbus();
assign ssbus.data = 64'd0;
assign ssbus.addr = 32'd0;
assign ssbus.select = 8'd0;
assign ssbus.write = 0;
assign ssbus.read = 0;
assign ssbus.query = 0;

TC0150ROD rod(
    .clk, .ce_pixel, .reset,
    .CSn, .A, .RWn, .UDSn, .LDSn, .Din, .Dout, .DTACKn,
    .RA(ram_addr), .RDin(ram_q), .RDout(ram_d), .RWELn(ram_wel_n), .RWEHn(ram_weh_n),
    .rom_address, .rom_data, .rom_req, .rom_ack,
    .HSYNC(h < 9'd16), .VSYNC(v >= 9'd258),
    .RTB,

    .ssbus(ssbus)
);

m68k_ram #(.WIDTHAD(12)) ram(
    .clock(clk), .we_lds_n(ram_wel_n), .we_uds_n(ram_weh_n), .address(ram_addr), .data(ram_d), .q(ram_q)
);

endmodule
