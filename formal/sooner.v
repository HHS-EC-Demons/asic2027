/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// registers our core keeps only to know something one clock sooner, each from registers beside it
module sooner (
    input wire x_v,
    input wire x_host,
    input wire [3:0] x_tid,
    input wire [31:0] x_insn,
    output wire x_port,
    output wire x_lone,
    output wire x_out,
    output wire x_more,
    output wire [4:0] x_n,
    output wire [13:0] x_at
);
  wire [1:0] op = x_insn[31:30];
  wire [3:0] fn = x_insn[29:26];
  wire is_sys = (op == 2'b11), is_st = (op == 2'b01) & (fn == 4'd12), is_dec = (x_insn[31:29] == 3'b100) & (x_insn[28:26] == 3'd6);
  wire y_fork = is_sys & (fn == 4'd1), y_spawn = is_sys & (fn == 4'd7);
  assign x_port = (op == 2'b00) | y_fork | y_spawn | (is_sys & (fn == 4'd12));
  assign x_lone = (is_st & ~x_insn[9]) |
                  (is_sys & ((fn == 4'd3) | (fn == 4'd4) | (fn == 4'd5) | (fn == 4'd6) | (fn == 4'd7) | (fn == 4'd10) | (fn == 4'd13)));
  assign x_out = ((((op == 2'b01) & ~is_st) | (is_sys & ((fn == 4'd5) | (fn == 4'd9)))) & (x_insn[24:21] == 4'd5)) |
                 (is_dec & (x_insn[20:17] == 4'd5));
  assign x_more = y_fork | y_spawn;
  assign x_n = y_fork ? x_insn[4:0] : 5'd2;
  assign x_at = (x_v & ~x_host) ? (14'd1 << x_tid) : 14'd0;
endmodule
