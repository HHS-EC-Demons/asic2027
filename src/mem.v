/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// 512 instructions of 32 bits, written one half at a time
module imem (
    input  wire        clk,
    input  wire        en,
    input  wire        we,
    input  wire        hi,
    input  wire [ 8:0] addr,
    input  wire [15:0] din,
    output wire [31:0] dout
);
  RM_IHPSG13_1P_512x32_c2_bm_bist ram (
      .A_CLK      (clk),
      .A_MEN      (en),
      .A_WEN      (we),
      .A_REN      (~we),
      .A_ADDR     (addr),
      .A_DIN      ({din, din}),
      .A_DLY      (1'b1),
      .A_DOUT     (dout),
      .A_BM       (hi ? 32'hffff0000 : 32'h0000ffff),
      .A_BIST_CLK (1'b0),
      .A_BIST_EN  (1'b0),
      .A_BIST_MEN (1'b0),
      .A_BIST_WEN (1'b0),
      .A_BIST_REN (1'b0),
      .A_BIST_ADDR(9'd0),
      .A_BIST_DIN (32'd0),
      .A_BIST_BM  (32'd0)
  );
endmodule

// 512 data words of 16 bits
module dmem (
    input  wire        clk,
    input  wire        en,
    input  wire        we,
    input  wire [ 8:0] addr,
    input  wire [15:0] din,
    output wire [15:0] dout
);
  RM_IHPSG13_1P_512x16_c2_bm_bist ram (
      .A_CLK      (clk),
      .A_MEN      (en),
      .A_WEN      (we),
      .A_REN      (~we),
      .A_ADDR     (addr),
      .A_DIN      (din),
      .A_DLY      (1'b0),
      .A_DOUT     (dout),
      .A_BM       (16'hffff),
      .A_BIST_CLK (1'b0),
      .A_BIST_EN  (1'b0),
      .A_BIST_MEN (1'b0),
      .A_BIST_WEN (1'b0),
      .A_BIST_REN (1'b0),
      .A_BIST_ADDR(9'd0),
      .A_BIST_DIN (16'd0),
      .A_BIST_BM  (16'd0)
  );
endmodule
