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

  integer i, t;
  reg [23:0] we, v, e;
  always @* begin
    for (i = 0; i < 24; i = i + 1) begin
      we[i] = xw & (xw_idx == i[4:0]);
      v[i]  = we[i] & xw_val;
      e[i]  = we[i] & xw_oe;
      for (t = 0; t < N; t = t + 1) begin
        we[i] = we[i] | (dw[t] & (dw_idx[t*5+:5] == i[4:0]));
        v[i]  = v[i] | (dw[t] & dw_val[t] & (dw_idx[t*5+:5] == i[4:0]));
        e[i]  = e[i] | (dw[t] & dw_oe[t] & (dw_idx[t*5+:5] == i[4:0]));
        we[i] = we[i] | (cw[t] & (cw_idx[t*5+:5] == i[4:0]));
        v[i]  = v[i] | (cw[t] & cw_val[t] & (cw_idx[t*5+:5] == i[4:0]));
        e[i]  = e[i] | (cw[t] & cw_oe[t] & (cw_idx[t*5+:5] == i[4:0]));
      end
    end
  end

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
