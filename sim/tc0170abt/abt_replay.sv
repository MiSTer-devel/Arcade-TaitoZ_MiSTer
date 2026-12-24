// Just the TC0170ABT, with the timing that it has at its pins

module abt_replay(
    input         clk,
    input         ce_cpu,
    input         ce_cpu_180,
    input         m_cs_n, m_rw, m_uds_n, m_lds_n,
    input         s_cs_n, s_rw, s_uds_n, s_lds_n,
    output        m_dtack_n,
    output        s_dtack_n,
    output        we_l_n,
    output        we_h_n,
    output [12:0] ra
);

TC0170ABT abt(
    .clk, .ce_cpu, .ce_cpu_180, .sub_dtack_late(1'b0),
    .MCSn(m_cs_n), .MA(13'h0000), .MDin(0), .MDout(), .MRWn(m_rw), .MUDSn(m_uds_n), .MLDSn(m_lds_n),
    .MDTACKn(m_dtack_n),
    .SCSn(s_cs_n), .SA(13'h1fff), .SDin(0), .SDout(), .SRWn(s_rw), .SUDSn(s_uds_n), .SLDSn(s_lds_n),
    .SDTACKn(s_dtack_n),
    .RA(ra), .RDin(0), .RDout(), .RWELn(we_l_n), .RWEHn(we_h_n)
);

endmodule
