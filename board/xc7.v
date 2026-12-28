/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// clocks, reset and flash clock pin for artix 7 boards
module xc7 #(
    parameter PINS = 64,
    parameter IN = 100,  // mhz of clk_in
    parameter PERIOD = 10.0,  // and its ns
    parameter MUL = 9,
    parameter DIV = 30,
    parameter BAUD = 3000000,
    parameter [7:0] BOARD = 1,
    parameter [31:0] COMMIT = 32'd0
) (
    input  wire            clk_in,
    output wire            clk,
    input  wire            rx,
    output wire            tx,
    output reg             clk25,
    output wire            beat,
    input  wire [PINS-1:0] pin_in,
    output wire [PINS-1:0] pin_out,
    output wire [PINS-1:0] pin_oe
);
  localparam KHZ = IN * 1000 * MUL / DIV;

  wire fb, c, c50, clk50, locked;
  PLLE2_BASE #(
      .CLKIN1_PERIOD (PERIOD),
      .DIVCLK_DIVIDE (1),
      .CLKFBOUT_MULT (MUL),
      .CLKOUT0_DIVIDE(DIV),
      .CLKOUT1_DIVIDE(IN * MUL / 50)
  ) pll (
      .CLKIN1  (clk_in),
      .RST     (1'b0),
      .PWRDWN  (1'b0),
      .CLKFBIN (fb),
      .CLKFBOUT(fb),
      .CLKOUT0 (c),
      .CLKOUT1 (c50),
      .LOCKED  (locked)
  );
  BUFG buf0 (
      .I(c),
      .O(clk)
  );
  BUFG buf1 (
      .I(c50),
      .O(clk50)
  );
  initial clk25 = 1'b0;
  always @(posedge clk50) clk25 <= ~clk25;

  // reset ends 32 clocks after our clock is steady
  reg [5:0] up = 6'd0;
  always @(posedge clk or negedge locked)
    if (!locked) up <= 6'd0;
    else if (!up[5]) up <= up + 6'd1;

  reg [24:0] life = 25'd0;
  always @(posedge clk) life <= life + 25'd1;
  assign beat = life[24];

  bench #(
      .PINS  (PINS),
      .KHZ   (KHZ),
      .BIT   (KHZ * 1000 / BAUD),
      .BOARD (BOARD),
      .COMMIT(COMMIT)
  ) u_bench (
      .clk    (clk),
      .rst_n  (up[5]),
      .rx     (rx),
      .tx     (tx),
      .pin_in (pin_in),
      .pin_out(pin_out),
      .pin_oe (pin_oe)
  );

  // a flash has its clock on a pin only this block can reach
  STARTUPE2 flash_clock (
      .CLK      (1'b0),
      .GSR      (1'b0),
      .GTS      (1'b0),
      .KEYCLEARB(1'b1),
      .PACK     (1'b0),
      .USRCCLKO (pin_out[34]),
      .USRCCLKTS(~pin_oe[34]),
      .USRDONEO (1'b1),
      .USRDONETS(1'b1)
  );
endmodule
