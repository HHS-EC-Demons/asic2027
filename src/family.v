/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// threads sharing one root are rival copies of one program
module family #(
    parameter N = 16
) (
    input  wire [  N-1:0] alive,
    input  wire [N*4-1:0] roots,
    input  wire [  N-1:0] refute,
    input  wire           cut,     // keep only cut_id in its family
    input  wire [    3:0] cut_id,
    input  wire [  N-1:0] stop,    // host stop mask
    output reg  [  N-1:0] die,
    output reg  [  N-1:0] solo,
    output reg  [    3:0] new_root,

    // free slots taken by a fork of f_n copies, f_n counts its parent
    input  wire [    4:0] f_n,
    output reg            f_ok,
    output reg  [  N-1:0] f_sel,
    output reg  [N*4-1:0] f_idx
);

  integer t, u;
  reg [N-1:0] same[0:N-1];
  reg [N-1:0] used;
  reg [4:0] cnt;
  reg others, lower;

  always @* begin
    for (t = 0; t < N; t = t + 1)
      for (u = 0; u < N; u = u + 1)
        same[t][u] = (u != t) & alive[u] & (roots[t*4+:4] == roots[u*4+:4]);

    for (t = 0; t < N; t = t + 1) begin
      solo[t] = ~|same[t];
      others  = |(same[t] & ~refute);
      lower   = 1'b0;
      for (u = 0; u < t; u = u + 1) lower = lower | (same[t][u] & refute[u]);
      // if every copy fails on one clock, lowest slot stays to run its handler
      die[t] = alive[t] & ((refute[t] & (others | lower)) | stop[t] |
               (cut & ~refute[cut_id] & (cut_id != t[3:0]) & same[t][cut_id]));
    end

    used = {N{1'b0}};
    for (t = 0; t < N; t = t + 1) if (alive[t]) used[roots[t*4+:4]] = 1'b1;
    new_root = 4'd0;
    for (t = N - 1; t >= 0; t = t - 1) if (~used[t]) new_root = t[3:0];

    cnt = 5'd1;
    f_sel = {N{1'b0}};
    f_idx = {N * 4{1'b0}};
    for (t = 0; t < N; t = t + 1)
      if (~alive[t]) begin
        f_idx[t*4+:4] = cnt[3:0];
        if (cnt < f_n) f_sel[t] = 1'b1;
        cnt = cnt + 5'd1;
      end
    f_ok = (cnt >= f_n);
  end

endmodule
