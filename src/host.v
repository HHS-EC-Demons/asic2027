/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// spi target for a host computer, mode 0, high bit first, up to clk/4
module host (
    input  wire clk,
    input  wire rst_n,
    input  wire sck,
    input  wire cs_n,
    input  wire mosi,
    output reg  miso,

    output reg         h_imem,
    output reg         h_dmem_rd,
    output reg         h_dmem_wr,
    output reg         h_push,
    output reg         h_pull,
    output reg         h_start,
    output reg         h_stop,
    output reg         h_reg,
    output reg         h_poly,
    output reg         h_irq_clr,
    output reg  [ 9:0] h_addr,
    output reg  [ 3:0] h_id,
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

  // phase 0 command, 1 address, 2 data, and finished gates keep these two bits as they are here
  (* fsm_encoding = "none" *) reg [1:0] ph;
  reg [4:0] cnt;
  reg [3:0] cmd;
  reg [15:0] sh, so;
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

  reg good;
  // nothing below moves while a host is quiet
  wire asks = h_imem | h_dmem_rd | h_dmem_wr | h_push | h_pull | h_start | h_stop | h_reg | h_poly;
  (* keep *)wire busy = ~cs_s[1] | asks | h_done | h_irq_clr | (|ph) | (|cnt) | miso;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ph <= 2'd0;
      cnt <= 5'd0;
      cmd <= 4'd0;
      sh <= 16'd0;
      so <= 16'd0;
      miso <= 1'b0;
      good <= 1'b0;
      {h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly, h_irq_clr} <=
          10'd0;
      h_addr <= 10'd0;
      h_id <= 4'd0;
      h_wdata <= 16'd0;
    end else begin
      h_irq_clr <= 1'b0;
      if (h_took) h_start <= 1'b0;
      if (h_ack) begin
        {h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly} <= 9'd0;
        if (h_imem | h_dmem_wr | h_poly) h_addr <= h_addr + 10'd1;
      end
      if (h_done) begin
        so   <= h_valid ? h_rdata : 16'd0;
        good <= h_valid;
      end

      if (cs_s[1]) begin
        ph   <= 2'd0;
        cnt  <= 5'd0;
        miso <= 1'b0;
      end else if (up) begin
        sh  <= sh_n;
        cnt <= cnt + 5'd1;
        case (ph)
          2'd0:
          if (cnt == 5'd7) begin
            cnt <= 5'd0;
            cmd <= sh_n[7:4];
            h_id <= sh_n[3:0];
            h_addr <= 10'd0;
            {h_dmem_rd, h_dmem_wr} <= 2'b00;  // a last word of tape found no free clock
            ph <= has_addr ? 2'd1 : 2'd2;
          end
          2'd1:
          if (cnt == 5'd15) begin
            cnt <= 5'd0;
            h_addr <= sh_n[9:0];
            ph <= 2'd2;
          end
          default:
          if (rd) begin
            // 8 clocks to fetch, last of which carries a valid flag, then 16 data bits
            // a host reads on this edge, so a next bit leaves now and has a whole period to arrive
            miso <= 1'b0;
            if (cnt == 5'd5) h_dmem_rd <= 1'b0;  // tape had no free clock
            if (cnt == 5'd6) miso <= good;
            if ((cnt >= 5'd7) & (cnt != 5'd23)) begin
              miso <= so[15];
              so   <= {so[14:0], 1'b0};
            end
            if (cnt == 5'd0) begin
              good <= 1'b0;
              h_dmem_rd <= (cmd == C_RD);
              h_pull <= (cmd == C_PULL);
              h_reg <= (cmd == C_REG);
              if (cmd == C_STAT) begin
                so <= stat;
                good <= 1'b1;
                h_irq_clr <= (h_addr[2:0] == 3'd4) & irq;  // one raised right now stays for a next read
              end
            end
            if (cnt == 5'd23) begin
              cnt <= 5'd0;
              h_addr <= h_addr + 10'd1;
            end
          end else if (cnt == 5'd15) begin
            cnt <= 5'd0;
            h_wdata <= sh_n;
            h_imem <= (cmd == C_IMEM);
            h_dmem_wr <= (cmd == C_WR);
            h_push <= (cmd == C_PUSH);
            h_start <= (cmd == C_START);
            h_stop <= (cmd == C_STOP);
            h_poly <= (cmd == C_POLY);
          end
        endcase
      end
    end
  end

`ifdef FORMAL
`include "host_props.svh"
`endif

endmodule
