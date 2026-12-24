// Two 68000s with the TC0170ABT and the shared RAM, at the addresses that S.C.I. has them. Only the
// TC0170ABT makes the CPUs wait.

module abt_cpus(
    input             clk,
    input             ce_cpu,
    input             ce_cpu_180,
    input             reset,

    // For checking, both CPUs' and then the TC0170ABT's
    output     [23:0] m_addr, s_addr,
    output     [15:0] m_dout, s_dout,
    output     [15:0] m_din, s_din,
    output            m_as_n, s_as_n,
    output            m_rw, s_rw,
    output      [1:0] m_ds_n, s_ds_n,
    output            m_cs_n, s_cs_n,
    output            m_dtack_n, s_dtack_n
);

reg [15:0] m_rom[8192], s_rom[8192];
initial begin
    $readmemh("obj/main.hex", m_rom);
    $readmemh("obj/sub.hex", s_rom);
end

wire [15:0] shared_m_dout, shared_s_dout, ram_q, ram_d;
wire [12:0] ram_addr;
wire        ram_wel_n, ram_weh_n;

fx68k m_cpu(
    .clk, .HALTn(1'b1), .extReset(reset), .pwrUp(reset), .enPhi1(ce_cpu), .enPhi2(ce_cpu_180),
    .eRWn(m_rw), .ASn(m_as_n), .LDSn(m_ds_n[0]), .UDSn(m_ds_n[1]), .E(), .VMAn(),
    .FC0(), .FC1(), .FC2(), .BGn(), .oRESETn(), .oHALTEDn(),
    .DTACKn(m_as_n | m_dtack_n), .VPAn(1'b1), .BERRn(1'b1), .BRn(1'b1), .BGACKn(1'b1),
    .IPL0n(1'b1), .IPL1n(1'b1), .IPL2n(1'b1),
    .iEdb(m_din), .oEdb(m_dout), .eab(m_addr[23:1])
);

fx68k s_cpu(
    .clk, .HALTn(1'b1), .extReset(reset), .pwrUp(reset), .enPhi1(ce_cpu), .enPhi2(ce_cpu_180),
    .eRWn(s_rw), .ASn(s_as_n), .LDSn(s_ds_n[0]), .UDSn(s_ds_n[1]), .E(), .VMAn(),
    .FC0(), .FC1(), .FC2(), .BGn(), .oRESETn(), .oHALTEDn(),
    .DTACKn(s_as_n | s_dtack_n), .VPAn(1'b1), .BERRn(1'b1), .BRn(1'b1), .BGACKn(1'b1),
    .IPL0n(1'b1), .IPL1n(1'b1), .IPL2n(1'b1),
    .iEdb(s_din), .oEdb(s_dout), .eab(s_addr[23:1])
);

assign m_addr[0] = 0;
assign s_addr[0] = 0;
assign m_cs_n = m_as_n | (m_addr[23:15] != 9'h021); // 108000-10ffff
assign s_cs_n = s_as_n | (s_addr[23:15] != 9'h041); // 208000-20ffff
assign m_din = m_cs_n ? m_rom[m_addr[13:1]] : shared_m_dout;
assign s_din = s_cs_n ? s_rom[s_addr[13:1]] : shared_s_dout;

TC0170ABT abt(
    .clk, .ce_cpu, .ce_cpu_180, .sub_dtack_late(1'b1),
    .MCSn(m_cs_n), .MA(m_addr[13:1]), .MDin(m_dout), .MDout(shared_m_dout), .MRWn(m_rw),
    .MUDSn(m_ds_n[1]), .MLDSn(m_ds_n[0]), .MDTACKn(m_dtack_n),
    .SCSn(s_cs_n), .SA(s_addr[13:1]), .SDin(s_dout), .SDout(shared_s_dout), .SRWn(s_rw),
    .SUDSn(s_ds_n[1]), .SLDSn(s_ds_n[0]), .SDTACKn(s_dtack_n),
    .RA(ram_addr), .RDin(ram_q), .RDout(ram_d), .RWELn(ram_wel_n), .RWEHn(ram_weh_n)
);

m68k_ram #(.WIDTHAD(13)) shared_ram(
    .clock(clk), .we_lds_n(ram_wel_n), .we_uds_n(ram_weh_n), .address(ram_addr), .data(ram_d), .q(ram_q)
);

endmodule
