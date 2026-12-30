// SPDX-License-Identifier: Apache-2.0
// our chip beside Igor Mohor's jtag port, which our workflow gets from freecores/jtag
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk, rst_n, ena;
  reg [7:0] ui_in, uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  // tms uio0, tdi uio1, tdo uio2, tck uio3, a resistor pulls up what nobody drives
  wire tms = ~uio_oe[0] | uio_out[0];
  wire tdi = ~uio_oe[1] | uio_out[1];
  wire tck = ~uio_oe[3] | uio_out[3];
  wire tdo_out, tdo_on;
  wire tdo = ~tdo_on | tdo_out;
  reg clash = 0;
  always @(posedge clk) if (uio_oe[2]) clash <= 1;

  tt_um_hhs_asic2027 user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in ({uio_in[7:4], tck, tdo, tdi, tms}),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  // a register behind its instruction for debugging, 32 bits
  wire shift, update, capture, chosen, through;
  reg [31:0] held = 0, moving;
  reg last;
  always @(posedge tck)
    if (chosen) begin
      if (capture) moving <= held;
      if (shift) moving <= {through, moving[31:1]};
      if (update) held <= moving;
    end
  always @(negedge tck) last <= moving[0];

  tap_top other (
      .tms_pad_i              (tms),
      .tck_pad_i              (tck),
      .trst_pad_i             (1'b0),   // nobody resets this port but tms
      .tdi_pad_i              (tdi),
      .tdo_pad_o              (tdo_out),
      .tdo_padoe_o            (tdo_on),
      .shift_dr_o             (shift),
      .pause_dr_o             (),
      .update_dr_o            (update),
      .capture_dr_o           (capture),
      .extest_select_o        (),
      .sample_preload_select_o(),
      .mbist_select_o         (),
      .debug_select_o         (chosen),
      .tdo_o                  (through),
      .debug_tdi_i            (last),
      .bs_chain_tdi_i         (1'b0),
      .mbist_tdi_i            (1'b0)
  );
endmodule

`default_nettype wire
