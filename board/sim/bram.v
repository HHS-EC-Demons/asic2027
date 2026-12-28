/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// block memories of artix 7 for widths of 9 bits and more, which is all our netlist has

module bram #(
    parameter AB = 11,  // address bits of a byte of 9 bits
    parameter FULL = 4,  // bytes of a widest word, which needs both halves
    parameter READ_A = 0,
    parameter READ_B = 0,
    parameter WRITE_A = 0,
    parameter WRITE_B = 0,
    parameter MODE_A = "WRITE_FIRST",
    parameter MODE_B = "WRITE_FIRST"
) (
    input  wire              clk_a,
    input  wire              clk_b,
    input  wire              en_a,
    input  wire              en_b,
    input  wire              rst_a,
    input  wire              rst_b,
    input  wire [    AB-1:0] a,
    input  wire [    AB-1:0] b,
    input  wire [  FULL-1:0] we_a,
    input  wire [  FULL-1:0] we_b,
    input  wire [9*FULL-1:0] d_a,
    input  wire [9*FULL-1:0] d_b,
    output reg  [9*FULL-1:0] q_a,
    output reg  [9*FULL-1:0] q_b
);
  localparam RA = READ_A / 9, RB = READ_B / 9, WA = WRITE_A / 9, WB = WRITE_B / 9;
  localparam [AB-1:0] KRA = ~(RA - 1), KRB = ~(RB - 1), KWA = ~(WA - 1), KWB = ~(WB - 1);
  reg [8:0] mem[0:(1<<AB)-1];
  integer i;
  initial begin
    for (i = 0; i < (1 << AB); i = i + 1) mem[i] = 9'd0;
    q_a = 0;
    q_b = 0;
  end

  always @(posedge clk_a)
    if (en_a) begin
      for (i = 0; i < WA; i = i + 1) if (we_a[i]) mem[(a&KWA)|i[AB-1:0]] <= d_a[9*i+:9];
      if (rst_a) q_a <= 0;
      else if (WA == 0 || we_a == 0 || MODE_A != "NO_CHANGE")
        for (i = 0; i < RA; i = i + 1)
          q_a[9*i+:9] <= WA != 0 && we_a[i] && MODE_A == "WRITE_FIRST" ? d_a[9*i+:9] : mem[(a&KRA)|i[AB-1:0]];
    end

  always @(posedge clk_b)
    if (en_b) begin
      for (i = 0; i < WB; i = i + 1) if (we_b[i]) mem[(b&KWB)|i[AB-1:0]] <= d_b[9*i+:9];
      if (rst_b) q_b <= 0;
      else if (WB == 0 || we_b == 0 || MODE_B != "NO_CHANGE")
        for (i = 0; i < RB; i = i + 1)
          q_b[9*i+:9] <= WB != 0 && we_b[i] && MODE_B == "WRITE_FIRST" ? d_b[9*i+:9] : mem[(b&KRB)|i[AB-1:0]];
    end
endmodule

module RAMB18E1 #(
    parameter RAM_MODE = "TDP",
    parameter READ_WIDTH_A = 0,
    parameter READ_WIDTH_B = 0,
    parameter WRITE_WIDTH_A = 0,
    parameter WRITE_WIDTH_B = 0,
    parameter WRITE_MODE_A = "WRITE_FIRST",
    parameter WRITE_MODE_B = "WRITE_FIRST",
    parameter DOA_REG = 0,
    parameter DOB_REG = 0
) (
    output wire [15:0] DOADO,
    output wire [15:0] DOBDO,
    output wire [ 1:0] DOPADOP,
    output wire [ 1:0] DOPBDOP,
    input  wire [15:0] DIADI,
    input  wire [15:0] DIBDI,
    input  wire [ 1:0] DIPADIP,
    input  wire [ 1:0] DIPBDIP,
    input  wire [13:0] ADDRARDADDR,
    input  wire [13:0] ADDRBWRADDR,
    input  wire        CLKARDCLK,
    input  wire        CLKBWRCLK,
    input  wire        ENARDEN,
    input  wire        ENBWREN,
    input  wire        REGCEAREGCE,
    input  wire        REGCEB,
    input  wire        RSTRAMARSTRAM,
    input  wire        RSTRAMB,
    input  wire        RSTREGARSTREG,
    input  wire        RSTREGB,
    input  wire [ 1:0] WEA,
    input  wire [ 3:0] WEBWE
);
  localparam SDP = RAM_MODE == "SDP";
  wire [17:0] la = {DIPADIP[1], DIADI[15:8], DIPADIP[0], DIADI[7:0]};
  wire [17:0] lb = {DIPBDIP[1], DIBDI[15:8], DIPBDIP[0], DIBDI[7:0]};
  wire [35:0] qa, qb;
  bram #(
      .AB     (11),
      .FULL   (4),
      .READ_A (READ_WIDTH_A),
      .READ_B (READ_WIDTH_B),
      .WRITE_A(WRITE_WIDTH_A),
      .WRITE_B(WRITE_WIDTH_B),
      .MODE_A (WRITE_MODE_A),
      .MODE_B (WRITE_MODE_B)
  ) ram (
      .clk_a(CLKARDCLK),
      .clk_b(CLKBWRCLK),
      .en_a (ENARDEN),
      .en_b (ENBWREN),
      .rst_a(RSTRAMARSTRAM),
      .rst_b(RSTRAMB),
      .a    (ADDRARDADDR[13:3]),
      .b    (ADDRBWRADDR[13:3]),
      .we_a ({2'b00, WEA}),
      .we_b (WEBWE),
      .d_a  ({18'd0, la}),
      .d_b  (WRITE_WIDTH_B == 36 ? {lb, la} : {18'd0, lb}),
      .q_a  (qa),
      .q_b  (qb)
  );
  assign {DOPADOP[1], DOADO[15:8], DOPADOP[0], DOADO[7:0]} = qa[17:0];
  assign {DOPBDOP[1], DOBDO[15:8], DOPBDOP[0], DOBDO[7:0]} = SDP ? qa[35:18] : qb[17:0];
endmodule

module RAMB36E1 #(
    parameter RAM_MODE = "TDP",
    parameter RAM_EXTENSION_A = "NONE",
    parameter RAM_EXTENSION_B = "NONE",
    parameter READ_WIDTH_A = 0,
    parameter READ_WIDTH_B = 0,
    parameter WRITE_WIDTH_A = 0,
    parameter WRITE_WIDTH_B = 0,
    parameter WRITE_MODE_A = "WRITE_FIRST",
    parameter WRITE_MODE_B = "WRITE_FIRST",
    parameter DOA_REG = 0,
    parameter DOB_REG = 0
) (
    output wire [31:0] DOADO,
    output wire [31:0] DOBDO,
    output wire [ 3:0] DOPADOP,
    output wire [ 3:0] DOPBDOP,
    input  wire [31:0] DIADI,
    input  wire [31:0] DIBDI,
    input  wire [ 3:0] DIPADIP,
    input  wire [ 3:0] DIPBDIP,
    input  wire [15:0] ADDRARDADDR,
    input  wire [15:0] ADDRBWRADDR,
    input  wire        CLKARDCLK,
    input  wire        CLKBWRCLK,
    input  wire        ENARDEN,
    input  wire        ENBWREN,
    input  wire        REGCEAREGCE,
    input  wire        REGCEB,
    input  wire        RSTRAMARSTRAM,
    input  wire        RSTRAMB,
    input  wire        RSTREGARSTREG,
    input  wire        RSTREGB,
    input  wire [ 3:0] WEA,
    input  wire [ 7:0] WEBWE
);
  localparam SDP = RAM_MODE == "SDP";
  wire [35:0] la = {
    DIPADIP[3], DIADI[31:24], DIPADIP[2], DIADI[23:16], DIPADIP[1], DIADI[15:8], DIPADIP[0], DIADI[7:0]
  };
  wire [35:0] lb = {
    DIPBDIP[3], DIBDI[31:24], DIPBDIP[2], DIBDI[23:16], DIPBDIP[1], DIBDI[15:8], DIPBDIP[0], DIBDI[7:0]
  };
  wire [71:0] qa, qb;
  wire [35:0] hi = SDP ? qa[71:36] : qb[35:0];
  bram #(
      .AB     (12),
      .FULL   (8),
      .READ_A (READ_WIDTH_A),
      .READ_B (READ_WIDTH_B),
      .WRITE_A(WRITE_WIDTH_A),
      .WRITE_B(WRITE_WIDTH_B),
      .MODE_A (WRITE_MODE_A),
      .MODE_B (WRITE_MODE_B)
  ) ram (
      .clk_a(CLKARDCLK),
      .clk_b(CLKBWRCLK),
      .en_a (ENARDEN),
      .en_b (ENBWREN),
      .rst_a(RSTRAMARSTRAM),
      .rst_b(RSTRAMB),
      .a    (ADDRARDADDR[14:3]),
      .b    (ADDRBWRADDR[14:3]),
      .we_a ({4'b0000, WEA}),
      .we_b (WEBWE),
      .d_a  ({36'd0, la}),
      .d_b  (WRITE_WIDTH_B == 72 ? {lb, la} : {36'd0, lb}),
      .q_a  (qa),
      .q_b  (qb)
  );
  assign {DOPADOP[3], DOADO[31:24], DOPADOP[2], DOADO[23:16], DOPADOP[1], DOADO[15:8], DOPADOP[0], DOADO[7:0]} = qa[35:0];
  assign {DOPBDOP[3], DOBDO[31:24], DOPBDOP[2], DOBDO[23:16], DOPBDOP[1], DOBDO[15:8], DOPBDOP[0], DOBDO[7:0]} = hi;
endmodule
