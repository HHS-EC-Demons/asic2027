/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// output registers, 0 to 7 are uio, 8 to 15 are uo, 16 to 19 stay on chip
module wires #(
    parameter N = 16
) (
    input wire clk,
    input wire rst_n,

    input wire [  N-1:0] dw,
    input wire [  N-1:0] dw_val,
    input wire [  N-1:0] dw_oe,
    input wire [N*5-1:0] dw_idx,
    input wire [  N-1:0] cw,
    input wire [  N-1:0] cw_val,
    input wire [  N-1:0] cw_oe,
    input wire [N*5-1:0] cw_idx,
    input wire           xw,
    input wire           xw_val,
    input wire           xw_oe,
    input wire [    4:0] xw_idx,

    output reg [23:0] val,
    output reg [23:0] oe
);

  // last writer wins, writers on one clock combine
  localparam W = 2 * N + 1;
  wire [W-1:0] w = {xw, cw, dw};
  wire [W-1:0] w_val = {xw_val, cw_val, dw_val};
  wire [W-1:0] w_oe = {xw_oe, cw_oe, dw_oe};
  wire [W*5-1:0] w_idx = {xw_idx, cw_idx, dw_idx};

  // split each index once, then one gate per crossing
  wire [W-1:0] lo[0:7];
  wire [W-1:0] gw[0:2];
  wire [W-1:0] gv[0:2];
  wire [W-1:0] ge[0:2];
  wire [23:0] we, v, e;
  genvar i, t;
  generate
    for (t = 0; t < W; t = t + 1) begin : split
      for (i = 0; i < 8; i = i + 1) begin : low
        assign lo[i][t] = (w_idx[t*5+:3] == i[2:0]);
      end
      for (i = 0; i < 3; i = i + 1) begin : high
        assign gw[i][t] = w[t] & (w_idx[t*5+3+:2] == i[1:0]);
        assign gv[i][t] = gw[i][t] & w_val[t];
        assign ge[i][t] = gw[i][t] & w_oe[t];
      end
    end
    for (i = 0; i < 24; i = i + 1) begin : wire_i
      if (i == 14 || i == 15 || i > 19) begin : none
        assign {we[i], v[i], e[i]} = 3'b000;
      end else begin : some
        assign we[i] = |(lo[i%8] & gw[i/8]);
        assign v[i]  = |(lo[i%8] & gv[i/8]);
        assign e[i]  = |(lo[i%8] & ge[i/8]);
      end
    end
  endgenerate

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      val <= 24'hffffff;
      oe  <= 24'd0;
    end else begin
      val <= (val & ~we) | v;
      oe  <= (oe & ~we) | e;
    end
  end

endmodule
