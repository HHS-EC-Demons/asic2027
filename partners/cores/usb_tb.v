// SPDX-License-Identifier: Apache-2.0
// our chip beside Steve Fielding's usb host and usb device, which our workflow gets from freecores/usbhostslave
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk, rst_n, ena;
  reg [7:0] ui_in, uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  // d+ is uio0, d- is uio1, and a resistor of 1.5k tells a host which speed a device has
  reg ours, full;                       // our keyboard switches this resistor with uo0
  wire [1:0] host, part;                // d+, d-
  wire host_on, part_on, up_plus, up_minus;
  wire plus = uio_oe[0] ? uio_out[0] : host_on ? host[1] : part_on ? part[1] : up_plus | ours & full & uo_out[0];
  wire minus = uio_oe[1] ? uio_out[1] : host_on ? host[0] : part_on ? part[0] : up_minus | ours & ~full & uo_out[0];
  reg clash = 0;
  always @(posedge clk) if ((|uio_oe[1:0]) + host_on + part_on > 1) clash <= 1;

  tt_um_hhs_asic2027 user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in ({uio_in[7:2], minus, plus}),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  reg other_clk, other_rst, we, host_stb, part_stb, power;
  reg [7:0] at, give;
  wire [7:0] host_data, part_data;
  wire host_ack, part_ack;

  usbHost other_host (
      .clk_i          (other_clk),
      .rst_i          (other_rst),
      .address_i      (at),
      .data_i         (give),
      .data_o         (host_data),
      .we_i           (we),
      .strobe_i       (host_stb),
      .ack_o          (host_ack),
      .usbClk         (other_clk),
      .USBWireDataIn  ({plus, minus}),
      .USBWireDataOut (host),
      .USBWireCtrlOut (host_on)
  );

  usbSlave other_part (
      .clk_i          (other_clk),
      .rst_i          (other_rst),
      .address_i      (at),
      .data_i         (give),
      .data_o         (part_data),
      .we_i           (we),
      .strobe_i       (part_stb),
      .ack_o          (part_ack),
      .usbClk         (other_clk),
      .USBWireDataIn  ({plus, minus}),
      .USBWireDataOut (part),
      .USBWireCtrlOut (part_on),
      .USBDPlusPullup (up_plus),
      .USBDMinusPullup(up_minus),
      .vBusDetect     (power)
  );
endmodule

`default_nettype wire
