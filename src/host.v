/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// spi target for a host computer, mode 0, high bit first, up to clk/8
module host (
    input  wire clk,
    input  wire rst_n,
    input  wire sck,
    input  wire cs_n,
    input  wire mosi,
    output wire miso,

    output wire        h_imem,
    output wire        h_dmem_rd,
    output wire        h_dmem_wr,
    output wire        h_push,
    output wire        h_pull,
    output wire        h_start,
    output wire        h_stop,
    output wire        h_reg,
    output wire        h_poly,
    output wire        h_irq_clr,
    output wire [ 9:0] h_addr,
    output wire [ 3:0] h_id,
    output reg  [15:0] h_wdata,
    input  wire        h_ack,
    input  wire        h_took,
    input  wire        h_done,
    input  wire        h_valid,
    input  wire [15:0] h_rdata,

    input wire [15:0] s_alive,
    input wire [15:0] s_solo,
    input wire [15:0] s_late,
    input wire [ 7:0] s_some,
    input wire [ 7:0] s_room,
    input wire [11:0] s_tape,
    input wire        irq
);

  localparam C_IMEM = 4'd1, C_WR = 4'd2, C_RD = 4'd3, C_PUSH = 4'd4, C_PULL = 4'd5,
             C_START = 4'd6, C_STOP = 4'd7, C_STAT = 4'd8, C_REG = 4'd9, C_POLY = 4'd10;

  reg [2:0] sck_s;
  reg [1:0] cs_s, mosi_s;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sck_s  <= 3'd0;
      cs_s   <= 2'b11;
      mosi_s <= 2'd0;
    end else begin
      sck_s  <= {sck_s[1:0], sck};
      cs_s   <= {cs_s[0], cs_n};
      mosi_s <= {mosi_s[0], mosi};
    end
  end
  wire up = sck_s[1] & ~sck_s[2];
  wire down = ~sck_s[1] & sck_s[2];

  // phase 0 command, 1 address, 2 data
  wire [1:0] ph;
  wire [4:0] cnt;
  wire [3:0] cmd;
  reg [15:0] sh;
  wire [15:0] so;
  wire [15:0] sh_n = {sh[14:0], mosi_s[1]};
  wire rd = (cmd == C_RD) | (cmd == C_PULL) | (cmd == C_STAT) | (cmd == C_REG);
  wire has_addr = (sh_n[7:4] == C_IMEM) | (sh_n[7:4] == C_WR) | (sh_n[7:4] == C_RD) |
                  (sh_n[7:4] == C_REG) | (sh_n[7:4] == C_POLY);

  reg [15:0] stat;
  always @* begin
    case (h_addr[2:0])
      3'd0: stat = s_alive;
      3'd1: stat = s_solo;
      3'd2: stat = s_late;
      3'd3: stat = {s_room, s_some};
      3'd4: stat = {15'd0, irq};
      3'd6: stat = {4'd0, s_tape};
      default: stat = 16'h2027;
    endcase
  end

  wire good;
  // next level of each register
  reg [ 1:0] ph_d;
  reg [ 4:0] cnt_d;
  reg [ 3:0] cmd_d;
  reg [15:0] so_d;
  reg miso_d;
  reg good_d;
  reg h_imem_d;
  reg h_dmem_rd_d;
  reg h_dmem_wr_d;
  reg h_push_d;
  reg h_pull_d;
  reg h_start_d;
  reg h_stop_d;
  reg h_reg_d;
  reg h_poly_d;
  reg h_irq_clr_d;
  reg [ 9:0] h_addr_d;
  reg [ 3:0] h_id_d;
  reg [15:0] sh_d;
  reg [15:0] h_wdata_d;
  always @* begin
    ph_d = ph;
    cnt_d = cnt;
    cmd_d = cmd;
    so_d = so;
    miso_d = miso;
    good_d = good;
    h_imem_d = h_imem;
    h_dmem_rd_d = h_dmem_rd;
    h_dmem_wr_d = h_dmem_wr;
    h_push_d = h_push;
    h_pull_d = h_pull;
    h_start_d = h_start;
    h_stop_d = h_stop;
    h_reg_d = h_reg;
    h_poly_d = h_poly;
    h_irq_clr_d = h_irq_clr;
    h_addr_d = h_addr;
    h_id_d = h_id;
    sh_d = sh;
    h_wdata_d = h_wdata;

    h_irq_clr_d = 1'b0;
    if (h_took) h_start_d = 1'b0;
    if (h_ack) begin
      {h_imem_d, h_dmem_rd_d, h_dmem_wr_d, h_push_d, h_pull_d, h_start_d, h_stop_d, h_reg_d, h_poly_d} = 9'd0;
      if (h_imem | h_dmem_wr | h_poly) h_addr_d = h_addr + 10'd1;
    end
    if (h_done) begin
      so_d   = h_valid ? h_rdata : 16'd0;
      good_d = h_valid;
    end

    if (cs_s[1]) begin
      ph_d   = 2'd0;
      cnt_d  = 5'd0;
      miso_d = 1'b0;
    end else if (up) begin
      sh_d  = sh_n;
      cnt_d = cnt + 5'd1;
      case (ph)
        2'd0:
        if (cnt == 5'd7) begin
          cnt_d = 5'd0;
          cmd_d = sh_n[7:4];
          h_id_d = sh_n[3:0];
          h_addr_d = 10'd0;
          h_dmem_wr_d = 1'b0;  // a last word for tape found no free clock
          ph_d = has_addr ? 2'd1 : 2'd2;
        end
        2'd1:
        if (cnt == 5'd15) begin
          cnt_d = 5'd0;
          h_addr_d = sh_n[9:0];
          ph_d = 2'd2;
        end
        default:
        if (rd) begin
          // 8 clocks to fetch, last of which carries a valid flag, then 16 data bits
          if (cnt == 5'd0) begin
            good_d = 1'b0;
            h_dmem_rd_d = (cmd == C_RD);
            h_pull_d = (cmd == C_PULL);
            h_reg_d = (cmd == C_REG);
            if (cmd == C_STAT) begin
              so_d = stat;
              good_d = 1'b1;
              h_irq_clr_d = (h_addr[2:0] == 3'd4) & irq;  // one raised right now stays for a next read
            end
          end
          if (cnt == 5'd23) begin
            cnt_d = 5'd0;
            h_addr_d = h_addr + 10'd1;
          end
        end else if (cnt == 5'd15) begin
          cnt_d = 5'd0;
          h_wdata_d = sh_n;
          h_imem_d = (cmd == C_IMEM);
          h_dmem_wr_d = (cmd == C_WR);
          h_push_d = (cmd == C_PUSH);
          h_start_d = (cmd == C_START);
          h_stop_d = (cmd == C_STOP);
          h_poly_d = (cmd == C_POLY);
        end
      endcase
    end else if (down & (ph == 2'd2) & rd) begin
      if (cnt == 5'd6) h_dmem_rd_d = 1'b0;  // tape had no free clock
      if (cnt == 5'd7) miso_d = good;
      else if (cnt >= 5'd8) begin
        miso_d = so[15];
        so_d   = {so[14:0], 1'b0};
      end else miso_d = 1'b0;
    end
  end

  // nothing changes while a host is quiet
  wire asks = h_imem | h_dmem_rd | h_dmem_wr | h_push | h_pull | h_start | h_stop | h_reg | h_poly;
  wire busy = ~cs_s[1] | asks | h_done | h_irq_clr | (|ph) | (|cnt) | miso;
  gated #(
      .W(53)
  ) u_small (
      .clk  (clk),
      .rst_n(rst_n),
      .en   (busy),
      .d    ({ph_d, cnt_d, cmd_d, so_d, miso_d, good_d, h_imem_d, h_dmem_rd_d, h_dmem_wr_d, h_push_d, h_pull_d, h_start_d, h_stop_d, h_reg_d, h_poly_d, h_irq_clr_d, h_addr_d, h_id_d}),
      .q    ({ph, cnt, cmd, so, miso, good, h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly, h_irq_clr, h_addr, h_id})
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sh <= 16'd0;
      h_wdata <= 16'd0;
    end else begin
      sh <= sh_d;
      h_wdata <= h_wdata_d;
    end
  end

endmodule
