/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// pair.v as our source has it, but with ports of a circuit from readback.py in place of pads and clock parts
module pair (
    input  wire        clk,
    input  wire        clk50,
    input  wire        clkb,
    input  wire        locked,
    input  wire [95:0] pad_in,  // as plain.h numbers these
    output wire [95:0] pad_out,
    output wire [95:0] pad_t
);
  wire [63:0] in, out, oe;
  wire tx;
  reg [5:0] up;
  always @(posedge clk or negedge locked)
    if (!locked) up <= 6'd0;
    else if (!up[5]) up <= up + 6'd1;

  bench #(
      .PINS (64),
      .KHZ  (60000),
      .BIT  (60),
      .BOARD(4)
  ) u_bench (
      .clk    (clk),
      .rst_n  (up[5]),
      .rx     (pad_in[0]),
      .tx     (tx),
      .pin_in (in),
      .pin_out(out),
      .pin_oe (oe)
  );
  mate u_mate (
      .clk   (clk),
      .clkb  (clkb),
      .steady(locked),
      .out   (out[55:38]),
      .oe    (oe[55:38]),
      .in    (in[55:38])
  );
  reg [31:2] inner;
  always @(posedge clk) inner <= out[31:2] | ~oe[31:2];
  assign in[37:0] = {6'h3f, inner, pad_in[3:2]};
  assign in[63:56] = {2'b11, tx, pad_in[0], 4'hf};
  assign pad_out = {88'd0, out[59:56] & oe[59:56], out[1:0], tx, 1'b0};
  assign pad_t = {88'hffffffffffffffffffffff, 4'h0, ~oe[1:0], 1'b0, 1'b1};
endmodule

// a table of this fpga
module LUT6 #(
    parameter [63:0] INIT = 64'd0
) (
    output wire O,
    input  wire I0,
    input  wire I1,
    input  wire I2,
    input  wire I3,
    input  wire I4,
    input  wire I5
);
  assign O = INIT[{I5, I4, I3, I2, I1, I0}];
endmodule
