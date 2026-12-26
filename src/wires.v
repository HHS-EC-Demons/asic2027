/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// output registers, 0 to 7 are uio, 8 to 15 are uo, 16 to 23 stay on chip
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
  wire [23:0] we, v, e;
  genvar i, t;
  generate
    for (i = 0; i < 24; i = i + 1) begin : wire_i
      wire [N-1:0] dh, ch;
      for (t = 0; t < N; t = t + 1) begin : from_t
        assign dh[t] = dw[t] & (dw_idx[t*5+:5] == i[4:0]);
        assign ch[t] = cw[t] & (cw_idx[t*5+:5] == i[4:0]);
      end
      wire xh = xw & (xw_idx == i[4:0]);
      assign we[i] = (|dh) | (|ch) | xh;
      assign v[i]  = (|(dh & dw_val)) | (|(ch & cw_val)) | (xh & xw_val);
      assign e[i]  = (|(dh & dw_oe)) | (|(ch & cw_oe)) | (xh & xw_oe);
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
