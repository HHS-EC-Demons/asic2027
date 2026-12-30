// SPDX-License-Identifier: Apache-2.0
// our chip beside Igor Mohor's can controller, which our workflow gets from freecores/can
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk, rst_n, ena;
  reg [7:0] ui_in, uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  tt_um_hhs_asic2027 user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  reg other_clk, other_rst, ale, rd, wr, rx, held;
  reg [7:0] put;
  wire tx;
  wire [7:0] port = held ? put : 8'hzz;

  can_top other (
      .clk_i     (other_clk),
      .rst_i     (other_rst),
      .cs_can_i  (1'b1),
      .ale_i     (ale),
      .rd_i      (rd),
      .wr_i      (wr),
      .port_0_io (port),
      .rx_i      (rx),
      .tx_o      (tx),
      .bus_off_on(),
      .irq_on    (),
      .clkout_o  ()
  );
endmodule

`default_nettype wire
