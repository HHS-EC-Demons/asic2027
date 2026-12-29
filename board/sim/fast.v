/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// our bridge and our chip as on an acorn at 60 mhz, but commands arrive with a byte on each clock and not on a serial line,
// while answers keep all times of a serial line at 1 mbaud
module fast (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] in,
    input  wire       in_v,
    output wire       ready,
    output wire [7:0] out,
    output wire       out_v,
    output wire       plays,
    input  wire [1:0] late_rise,  // clocks a rise and a fall need through each of both real pads
    input  wire [1:0] late_fall,
    input  wire [3:0] own         // levels of pins 40 to 43, which no player reaches
);
  wire [63:0] show, oe;
  wire [ 1:0] now = show[1:0] | ~oe[1:0];
  reg  [ 1:0] was;
  reg  [31:2] inner;
  always @(posedge clk) begin
    was   <= now;
    inner <= show[31:2] | ~oe[31:2];
  end
  wire [1:0] pads = now & was | now & ~was & ~late_rise | ~now & was & late_fall;

  bench #(
      .PINS (64),
      .KHZ  (60000),
      .BIT  (60),
      .BOARD(3)
  ) b (
      .clk    (clk),
      .rst_n  (rst_n),
      .rx     (1'b1),
      .tx     (),
      .pin_in ({20'hfffff, own, 8'hff, inner, pads}),
      .pin_out(show),
      .pin_oe (oe)
  );

  wire [10:0] used = b.wp - b.rp;
  assign ready = used < 11'd2000;
  assign out   = b.tx_new;
  assign out_v = b.tx_put;
  assign plays = b.rolling;
  always @(posedge clk)
    if (in_v) begin
      b.fifo[b.wp] <= in;
      b.wp <= b.wp + 11'd1;
    end
endmodule
