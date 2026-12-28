/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// basys 3, pins 0 to 31 are sockets JA, JB, JC and JXADC, each in order 1 2 3 4 7 8 9 10
module basys3 #(
    parameter MUL = 9,
    parameter DIV = 30,
    parameter [31:0] COMMIT = 32'd0
) (
    input  wire        clk100,
    input  wire        rx,
    output wire        tx,
    inout  wire [31:0] pmod,
    inout  wire        flash_cs,
    inout  wire        flash_mosi,
    inout  wire        flash_miso,
    inout  wire        flash_wp,
    inout  wire        flash_hold,
    inout  wire        ps2_clk,
    inout  wire        ps2_data,
    output wire [ 3:0] led,
    output wire [ 3:0] an,
    input  wire [ 3:0] btn
);
  wire [63:0] in, out, oe;
  wire beat;

  xc7 #(
      .MUL   (MUL),
      .DIV   (DIV),
      .BOARD (2),
      .COMMIT(COMMIT)
  ) u_xc7 (
      .clk_in (clk100),
      .clk    (),
      .rx     (rx),
      .tx     (tx),
      .clk25  (),
      .beat   (beat),
      .pin_in (in),
      .pin_out(out),
      .pin_oe (oe)
  );

  genvar i;
  generate
    for (i = 0; i < 32; i = i + 1) begin : g_pmod
      assign pmod[i] = oe[i] ? out[i] : 1'bz;
    end
  endgenerate
  assign in[31:0] = pmod;

  // flash, its clock is pin 34 and leaves through xc7.v
  assign flash_cs = oe[32] ? out[32] : 1'bz;
  assign flash_mosi = oe[33] ? out[33] : 1'bz;
  assign flash_miso = oe[35] ? out[35] : 1'bz;
  assign flash_wp = oe[36] ? out[36] : 1'bz;
  assign flash_hold = oe[37] ? out[37] : 1'bz;
  assign in[37:32] = {flash_hold, flash_wp, flash_miso, oe[34] ? out[34] : 1'b1, flash_mosi, flash_cs};

  // a usb keyboard arrives here as ps/2
  assign ps2_clk = oe[38] ? out[38] : 1'bz;
  assign ps2_data = oe[39] ? out[39] : 1'bz;
  assign in[39:38] = {ps2_data, ps2_clk};
  assign in[55:40] = 16'hffff;

  assign an = 4'hf;
  assign led[0] = oe[56] ? out[56] : beat;
  assign led[3:1] = oe[59:57] & out[59:57];
  assign in[59:56] = btn;
  assign in[63:60] = {2'b11, tx, rx};
endmodule
