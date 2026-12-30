// SPDX-License-Identifier: Apache-2.0
// our chip beside a 10BASE-T port by Nicolas Pouillon, with both pairs of wires crossed as in a network
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk, rst_n, ena;
  reg [7:0] ui_in, uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  // a comparator behind a transformer gives 1 while td+ is above td-
  wire tx_p, tx_n, tx_on;
  wire rd = tx_on & tx_p & ~tx_n;

  tt_um_hhs_asic2027 user_project (
      .ui_in  ({ui_in[7:1], rd}),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  reg other_clk, other_rst_n, flip, give_on;
  reg [7:0] give;
  wire [7:0] got;
  wire taken, got_on, got_now, link, turned, crash;
  integer crashes = 0;
  always @(posedge other_clk) if (crash) crashes = crashes + 1;

  eth_port other (
      .clk    (other_clk),
      .rst_n  (other_rst_n),
      .rx     (flip ? uo_out[1] & ~uo_out[0] : uo_out[0] & ~uo_out[1]),
      .give   (give),
      .give_on(give_on),
      .taken  (taken),
      .tx_p   (tx_p),
      .tx_n   (tx_n),
      .tx_on  (tx_on),
      .got    (got),
      .got_on (got_on),
      .got_now(got_now),
      .link   (link),
      .turned (turned),
      .crash  (crash)
  );
endmodule

`default_nettype wire
