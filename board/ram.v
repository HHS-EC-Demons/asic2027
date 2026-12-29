/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// block memory of an fpga in place of chip memories
module board_ram #(
    parameter HALVES = 1
) (
    input  wire                 clk,
    input  wire                 en,
    input  wire                 we,
    input  wire [   HALVES-1:0] mask,
    input  wire [          8:0] addr,
    input  wire [16*HALVES-1:0] din,
    output reg  [16*HALVES-1:0] dout
);
  reg [16*HALVES-1:0] mem[0:511];
  integer i;
  always @(posedge clk)
    if (en) begin
      if (!we) dout <= mem[addr];
      for (i = 0; i < HALVES; i = i + 1) if (we && mask[i]) mem[addr][16*i+:16] <= din[16*i+:16];
    end
endmodule

module RM_IHPSG13_1P_512x32_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [ 8:0] A_ADDR,
    input  wire [31:0] A_DIN,
    input  wire        A_DLY,
    output wire [31:0] A_DOUT,
    input  wire [31:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [ 8:0] A_BIST_ADDR,
    input  wire [31:0] A_BIST_DIN,
    input  wire [31:0] A_BIST_BM
);
  board_ram #(.HALVES(2)) ram (
      .clk (A_CLK),
      .en  (A_MEN),
      .we  (A_WEN),
      .mask({A_BM[31], A_BM[0]}),
      .addr(A_ADDR),
      .din (A_DIN),
      .dout(A_DOUT)
  );
endmodule

module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [ 8:0] A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [ 8:0] A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
  board_ram ram (
      .clk (A_CLK),
      .en  (A_MEN),
      .we  (A_WEN),
      .mask(1'b1),
      .addr(A_ADDR),
      .din (A_DIN),
      .dout(A_DOUT)
  );
endmodule
