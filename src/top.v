/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

module tt_um_hhs_asic2027 (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  // go comes from another clock, so two flops settle it before use
  reg [2:0] go;
  always @(posedge clk) begin
    if (!rst_n) go <= 3'b000;
    else go <= {go[1:0], uio_in[0]};
  end

  wire tx, busy;
  uart_tx #(
      .CLKS_PER_BIT(521)
  ) u_tx (
      .clk  (clk),
      .rst_n(rst_n),
      .start(go[1] & ~go[2]),
      .data (ui_in),
      .tx   (tx),
      .busy (busy)
  );

  assign uo_out  = {6'b0, busy, tx};
  assign uio_out = 8'b0;
  assign uio_oe  = 8'b0;

  wire _unused = &{ena, uio_in[7:1], 1'b0};

endmodule
