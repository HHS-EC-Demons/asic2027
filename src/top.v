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

  // reset ends on a clock edge
  reg [1:0] rst_s;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) rst_s <= 2'b00;
    else rst_s <= {rst_s[0], 1'b1};
  wire rst = rst_s[1];

  // outside levels come from other clocks, so two flops settle each one
  reg [15:0] s0, s1;
  always @(posedge clk or negedge rst)
    if (!rst) {s1, s0} <= 32'hffffffff;
    else {s1, s0} <= {s0, ui_in, uio_in};

  localparam SLOTS = 14;  // threads, also in tools/asm.py and web/asm.js

  wire h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly, h_irq_clr;
  wire h_ack, h_took, h_done, h_valid, irq, miso;
  wire [9:0] h_addr;
  wire [3:0] h_id;
  wire [15:0] h_wdata, h_rdata, s_alive, s_solo, s_late;
  wire [7:0] s_some, s_room;
  wire [11:0] s_tape;
  wire [23:0] val, oe;

  core #(
      .N(SLOTS)
  ) u_core (
      .clk      (clk),
      .rst_n    (rst),
      .pad_in   (s1),
      .out_val  (val),
      .out_oe   (oe),
      .irq      (irq),
      .h_imem   (h_imem),
      .h_dmem_rd(h_dmem_rd),
      .h_dmem_wr(h_dmem_wr),
      .h_push   (h_push),
      .h_pull   (h_pull),
      .h_start  (h_start),
      .h_stop   (h_stop),
      .h_reg    (h_reg),
      .h_poly   (h_poly),
      .h_irq_clr(h_irq_clr),
      .h_addr   (h_addr),
      .h_id     (h_id),
      .h_wdata  (h_wdata),
      .h_ack    (h_ack),
      .h_took   (h_took),
      .h_done   (h_done),
      .h_valid  (h_valid),
      .h_rdata  (h_rdata),
      .s_alive  (s_alive),
      .s_solo   (s_solo),
      .s_late   (s_late),
      .s_some   (s_some),
      .s_room   (s_room),
      .s_tape   (s_tape)
  );

  host u_host (
      .clk      (clk),
      .rst_n    (rst),
      .sck      (ui_in[7]),
      .cs_n     (ui_in[5]),
      .mosi     (ui_in[6]),
      .miso     (miso),
      .h_imem   (h_imem),
      .h_dmem_rd(h_dmem_rd),
      .h_dmem_wr(h_dmem_wr),
      .h_push   (h_push),
      .h_pull   (h_pull),
      .h_start  (h_start),
      .h_stop   (h_stop),
      .h_reg    (h_reg),
      .h_poly   (h_poly),
      .h_irq_clr(h_irq_clr),
      .h_addr   (h_addr),
      .h_id     (h_id),
      .h_wdata  (h_wdata),
      .h_ack    (h_ack),
      .h_took   (h_took),
      .h_done   (h_done),
      .h_valid  (h_valid),
      .h_rdata  (h_rdata),
      .s_alive  (s_alive),
      .s_solo   (s_solo),
      .s_late   (s_late),
      .s_some   (s_some),
      .s_room   (s_room),
      .s_tape   (s_tape),
      .irq      (irq)
  );

  // a released output reads high, like a pulled up wire
  wire [7:0] uo = val[15:8] | ~oe[15:8];
  assign uo_out  = {miso, irq, uo[5:0]};
  assign uio_out = val[7:0];
  assign uio_oe  = oe[7:0];

  wire _unused = &{ena, uo[7:6], oe[23:16], 1'b0};

endmodule
