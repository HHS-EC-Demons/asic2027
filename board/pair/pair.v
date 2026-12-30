/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// acorn.v with a second copy of our chip, whose clock has 170 edges while our first one has 171
module pair #(
    parameter MUL = 6,
    parameter DIV = 20,
    parameter [31:0] COMMIT = 32'd0
) (
    input  wire       clk200_p,
    input  wire       clk200_n,
    input  wire       rx,
    output wire       tx,
    inout  wire [1:0] spare,
    inout  wire       flash_cs,
    inout  wire       flash_mosi,
    inout  wire       flash_miso,
    inout  wire       flash_wp,
    inout  wire       flash_hold,
    output wire [3:0] led
);
  wire [63:0] in, out, oe;
  wire beat, clk, clk200;
  IBUFDS clock_pins (
      .I (clk200_p),
      .IB(clk200_n),
      .O (clk200)
  );

  xc7 #(
      .IN    (200),
      .PERIOD(5.0),
      .MUL   (MUL),
      .DIV   (DIV),
      .BAUD  (1000000),
      .BOARD (4),
      .COMMIT(COMMIT)
  ) u_xc7 (
      .clk_in (clk200),
      .clk    (clk),
      .rx     (rx),
      .tx     (tx),
      .clk25  (),
      .beat   (beat),
      .pin_in (in),
      .pin_out(out),
      .pin_oe (oe)
  );

  // 200 mhz / 3 x 17 / 19 is 59.649 mhz
  wire clk200b, fb, c, clkb, steady;
  BUFG buf0 (
      .I(clk200),
      .O(clk200b)
  );
  PLLE2_BASE #(
      .CLKIN1_PERIOD (5.0),
      .DIVCLK_DIVIDE (3),
      .CLKFBOUT_MULT (17),
      .CLKOUT0_DIVIDE(19)
  ) pllb (
      .CLKIN1  (clk200b),
      .RST     (1'b0),
      .PWRDWN  (1'b0),
      .CLKFBIN (fb),
      .CLKFBOUT(fb),
      .CLKOUT0 (c),
      .LOCKED  (steady)
  );
  BUFG buf1 (
      .I(c),
      .O(clkb)
  );
  mate u_mate (
      .clk   (clk),
      .clkb  (clkb),
      .steady(steady),
      .out   (out[55:38]),
      .oe    (oe[55:38]),
      .in    (in[55:38])
  );

  // pins 2 to 31 end inside, where a wire of our chip may still meet another one
  reg [31:2] inner;
  always @(posedge clk) inner <= out[31:2] | ~oe[31:2];
  assign spare[0] = oe[0] ? out[0] : 1'bz;
  assign spare[1] = oe[1] ? out[1] : 1'bz;
  assign in[31:0] = {inner, spare};

  // flash, its clock is pin 34 and leaves through xc7.v
  assign flash_cs = oe[32] ? out[32] : 1'bz;
  assign flash_mosi = oe[33] ? out[33] : 1'bz;
  assign flash_miso = oe[35] ? out[35] : 1'bz;
  assign flash_wp = oe[36] ? out[36] : 1'bz;
  assign flash_hold = oe[37] ? out[37] : 1'bz;
  assign in[37:32] = {flash_hold, flash_wp, flash_miso, oe[34] ? out[34] : 1'b1, flash_mosi, flash_cs};

  assign led[0] = oe[56] ? out[56] : beat;
  assign led[3:1] = oe[59:57] & out[59:57];
  assign in[63:56] = {2'b11, tx, rx, 4'hf};
endmodule
