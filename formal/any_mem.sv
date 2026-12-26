// SPDX-License-Identifier: Apache-2.0

`default_nettype none

// stand ins for both memories
module RM_IHPSG13_1P_512x32_c2_bm_bist (
    input wire A_CLK, A_MEN, A_WEN, A_REN, A_DLY, A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN,
    input wire A_BIST_REN,
    input wire [8:0] A_ADDR, A_BIST_ADDR,
    input wire [31:0] A_DIN, A_BM, A_BIST_DIN, A_BIST_BM,
    output reg [31:0] A_DOUT
);
  (* anyseq *) wire [31:0] any;
  always @(posedge A_CLK) if (A_MEN & A_REN) A_DOUT <= any;
endmodule

module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input wire A_CLK, A_MEN, A_WEN, A_REN, A_DLY, A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN,
    input wire A_BIST_REN,
    input wire [8:0] A_ADDR, A_BIST_ADDR,
    input wire [15:0] A_DIN, A_BM, A_BIST_DIN, A_BIST_BM,
    output reg [15:0] A_DOUT
);
  (* anyseq *) wire [15:0] any;
  always @(posedge A_CLK) if (A_MEN & A_REN) A_DOUT <= any;
endmodule
