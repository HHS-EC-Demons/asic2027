/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// a second copy of our chip on a clock of its own, and four wires inside this fpga which join uio0 to uio3 of both copies
//   pin 38 to 41  uio0 to uio3 of our first copy, and back comes a level which both copies hear
//   pin 42 to 45  level of each joined wire while no copy drives it
//   pin 46 to 49  high turns a joined wire around
//   pin 50 to 53  select, data in, clock and data out of host port of our second copy
//   pin 54        low resets our second copy
//   pin 55        high forgets, then back comes high once both copies drove one wire apart
module mate (
    input  wire         clk,     // of our first copy and our bridge
    input  wire         clkb,    // of our second copy
    input  wire         steady,  // clkb runs
    input  wire [55:38] out,
    input  wire [55:38] oe,
    output wire [55:38] in
);
  reg [55:42] show;  // a pin which shows nothing is high here
  reg [3:0] turn;    // but turns no wire
  always @(posedge clk) begin
    show <= out[55:42] | ~oe[55:42];
    turn <= out[49:46] & oe[49:46];
  end

  reg awake;
  always @(posedge clk or negedge steady)
    if (!steady) awake <= 1'b0;
    else awake <= show[54];

  wire [7:0] uo, uio, uio_oe;
  wire [3:0] level;
  tt_um_hhs_asic2027 chip (
      .ui_in  ({show[52], show[51], show[50], 5'h1f}),
      .uo_out (uo),
      .uio_in ({4'hf, level}),
      .uio_out(uio),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clkb),
      .rst_n  (awake)
  );

  // each copy drives through flip-flops of its own clock, and one table makes a level of these, so no logic adds a pulse
  reg [3:0] low, high, lowb, highb;
  always @(posedge clk) begin
    low  <= oe[41:38] & ~out[41:38];
    high <= oe[41:38] & out[41:38];
  end
  always @(posedge clkb) begin
    lowb  <= uio_oe[3:0] & ~uio[3:0];
    highb <= uio_oe[3:0] & uio[3:0];
  end
  genvar i;
  generate
    for (i = 0; i < 4; i = i + 1) begin : g_wire
      // low if a copy drives low, else high if one drives high, else as it rests
      LUT6 #(
          .INIT(64'hEEEEEEEF11111110)
      ) meet (
          .O (level[i]),
          .I0(low[i]),
          .I1(lowb[i]),
          .I2(high[i]),
          .I3(highb[i]),
          .I4(show[42+i]),
          .I5(turn[i])
      );
    end
  endgenerate

  // both drives on our first clock, two flip-flops settle those of our second one
  reg [3:0] low0, low1, high0, high1, lowb0, lowb1, highb0, highb1;
  reg fought;
  always @(posedge clk) begin
    {low1, low0, high1, high0} <= {low0, low, high0, high};
    {lowb1, lowb0, highb1, highb0} <= {lowb0, lowb, highb0, highb};
    fought <= !show[55] && (fought || |(low1 & highb1 | high1 & lowb1));
  end

  assign in = {fought, show[54], uo[7], show[52:42], level};
endmodule
