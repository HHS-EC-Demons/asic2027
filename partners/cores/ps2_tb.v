// SPDX-License-Identifier: Apache-2.0
// our chip beside John Clayton's ps/2 host, which our workflow gets from freecores/ps2
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk, rst_n, ena;
  reg [7:0] ui_in, uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  // a resistor pulls each wire up, and both sides only pull down
  tri1 ps2_clk, ps2_data;
  assign ps2_clk = uio_oe[2] ? uio_out[2] : 1'bz;
  assign ps2_data = uio_oe[3] ? uio_out[3] : 1'bz;
  reg clash = 0;
  always @(posedge clk) if (|(uio_oe[3:2] & uio_out[3:2])) clash <= 1;

  tt_um_hhs_asic2027 user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in ({uio_in[7:4], ps2_data, ps2_clk, uio_in[1:0]}),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  reg other_clk, other_rst, read, write;
  reg [7:0] give;
  wire extended, released, ready, alone;
  wire [7:0] code, ascii;
  reg untaken = 0;                      // one of its bytes found nobody
  always @(posedge other_clk) if (alone) untaken <= 1;

  ps2_keyboard_interface other (
      .clk                     (other_clk),
      .reset                   (other_rst),
      .ps2_clk                 (ps2_clk),
      .ps2_data                (ps2_data),
      .rx_extended             (extended),
      .rx_released             (released),
      .rx_shift_key_on         (),
      .rx_scan_code            (code),
      .rx_ascii                (ascii),
      .rx_data_ready           (ready),
      .rx_read                 (read),
      .tx_data                 (give),
      .tx_write                (write),
      .tx_write_ack_o          (),
      .tx_error_no_keyboard_ack(alone)
  );
endmodule

`default_nettype wire
