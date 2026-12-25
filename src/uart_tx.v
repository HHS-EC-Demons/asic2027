/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// 8 data bits, no parity, 1 stop bit
module uart_tx #(
    parameter CLKS_PER_BIT = 521
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       start,
    input  wire [7:0] data,
    output wire       tx,
    output wire       busy
);

  localparam [9:0] LAST = CLKS_PER_BIT - 1;

  reg [9:0] shift;
  reg [9:0] clks;
  reg [3:0] bits;

  assign busy = (bits != 4'd0);
  assign tx   = shift[0];

  always @(posedge clk) begin
    if (!rst_n) begin
      shift <= 10'h3ff;
      clks  <= 10'd0;
      bits  <= 4'd0;
    end else if (!busy) begin
      if (start) begin
        shift <= {1'b1, data, 1'b0};
        clks  <= 10'd0;
        bits  <= 4'd10;
      end
    end else if (clks == LAST) begin
      shift <= {1'b1, shift[9:1]};
      clks  <= 10'd0;
      bits  <= bits - 4'd1;
    end else begin
      clks <= clks + 10'd1;
    end
  end

endmodule
