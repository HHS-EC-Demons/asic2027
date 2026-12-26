/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

module alu (
    input  wire [ 3:0] fn,
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [15:0] cy,     // high half of a running crc, b is its low half
    input  wire        by8,    // step eight bits
    input  wire [31:0] poly,
    output reg  [15:0] r,
    output wire [15:0] ry
);

  integer i;
  reg [15:0] ra;
  always @* for (i = 0; i < 16; i = i + 1) ra[i] = a[15-i];

  wire [15:0] shr = ((fn == 4'd8) ? ra : a) >> b[3:0];

  // one bit or eight, low bit first
  reg [31:0] c, c1;
  always @* begin
    c  = {cy, b};
    c1 = c;
    for (i = 0; i < 8; i = i + 1) begin
      c = {1'b0, c[31:1]} ^ (poly & {32{c[0] ^ a[i]}});
      if (i == 0) c1 = c;
    end
    if (~by8) c = c1;
  end
  assign ry = c[31:16];

  always @* begin
    case (fn)
      4'd0: r = b;
      4'd1: r = a + b;
      4'd2: r = a - b;
      4'd3: r = a & b;
      4'd4: r = a | b;
      4'd5: r = a ^ b;
      4'd6: r = a << b[3:0];
      4'd7: r = shr;
      4'd8: r = shr;
      4'd9: r = {15'd0, ^(a & b)};
      4'd10: r = c[15:0];
      default: r = b;
    endcase
  end

endmodule
