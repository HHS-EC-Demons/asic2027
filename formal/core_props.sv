// SPDX-License-Identifier: Apache-2.0
// proofs over every program, since memories answer with any value at any time

`default_nettype none

// stand ins for both memories
module RM_IHPSG13_1P_512x32_c2_bm_bist (
    input wire A_CLK, A_MEN, A_WEN, A_REN, A_DLY, A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN,
    input wire A_BIST_REN,
    input wire [8:0] A_ADDR, A_BIST_ADDR,
    input wire [31:0] A_DIN, A_BM, A_BIST_DIN, A_BIST_BM,
    output reg [31:0] A_DOUT
);
  (* anyseq *) wire [31:0] any;
  always @(posedge A_CLK) if (A_MEN & A_REN) A_DOUT <= any;
endmodule

module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input wire A_CLK, A_MEN, A_WEN, A_REN, A_DLY, A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN,
    input wire A_BIST_REN,
    input wire [8:0] A_ADDR, A_BIST_ADDR,
    input wire [15:0] A_DIN, A_BM, A_BIST_DIN, A_BIST_BM,
    output reg [15:0] A_DOUT
);
  (* anyseq *) wire [15:0] any;
  always @(posedge A_CLK) if (A_MEN & A_REN) A_DOUT <= any;
endmodule

module core_props #(
    parameter N = 4
) (
    input wire clk,
    input wire [15:0] pad_in,
    input wire h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly,
    input wire h_irq_clr,
    input wire [9:0] h_addr,
    input wire [3:0] h_id,
    input wire [15:0] h_wdata
);
  reg rst_n = 1'b0;
  always @(posedge clk) rst_n <= 1'b1;
  reg past = 1'b0;
  always @(posedge clk) past <= rst_n;

  wire [23:0] out_val, out_oe;
  wire irq, h_ack, h_done, h_valid;
  wire [15:0] h_rdata;
  wire [N-1:0] s_alive, s_solo, s_late;
  wire [7:0] s_some, s_room;
  wire [10:0] s_tape;
  core #(.N(N)) dut (.*);

  always @* assume (h_id < N);

  integer a, b;
  reg [N-1:0] fam_was, fam_is;

  // ---- 1. a guess with rivals leaves no trace outside its own slot ----
  reg one_solo;
  always @* begin
    one_solo = 1'b0;
    for (a = 0; a < N; a = a + 1)
      one_solo = one_solo | (dut.alive[a] & dut.act[a] & (dut.dw[a] | dut.cw[a]));
    one_solo = one_solo | (dut.x_ok & dut.y_pin & dut.alive[dut.x_tid] & dut.act[dut.x_tid]);
  end
  reg solo_was, act_x_was, host_q_was, x_solo_was;
  reg [39:0] wp_was, rp_was;
  wire [39:0] wp_is = {dut.wp[7], dut.wp[6], dut.wp[5], dut.wp[4], dut.wp[3], dut.wp[2], dut.wp[1], dut.wp[0]};
  wire [39:0] rp_is = {dut.rp[7], dut.rp[6], dut.rp[5], dut.rp[4], dut.rp[3], dut.rp[2], dut.rp[1], dut.rp[0]};
  wire x_solo = dut.x_ok & dut.alive[dut.x_tid] & dut.solo[dut.x_tid];
  always @(posedge clk) begin
    if (past & rst_n) begin
      if (out_val != $past(out_val) || out_oe != $past(out_oe)) pins_only_by_lone : assert ($past(one_solo));
      if (wp_is != $past(wp_is) || rp_is != $past(rp_is))
        queues_only_by_lone : assert ($past(x_solo | dut.h_mem));
      if (irq & ~$past(irq)) irq_only_by_lone : assert ($past(x_solo));
    end
  end
  // shared memory and tape
  always @* if (rst_n) begin
    if (dut.x_mem & (dut.is_st | dut.y_push) & ~dut.xa[8]) store_only_by_lone : assert (x_solo);
    if (dut.x_mem & dut.is_st & dut.xa[8] & ~x_solo) own_page_only : assert (dut.xa[7:4] == dut.x_tid);
    if (dut.u_tape.mark | dut.u_tape.back) tape_only_by_lone : assert (x_solo);
  end

  // ---- 2. a family never vanishes unless its last thread halts or a host stops it ----
  reg [3:0] who;
  (* anyconst *) reg [3:0] root;
  always @* begin
    for (a = 0; a < N; a = a + 1) fam_is[a] = dut.alive[a] & (dut.roots[a*4+:4] == root);
  end
  wire halts = dut.x_ok & dut.y_halt & (dut.roots[dut.x_tid*4+:4] == root);
  always @(posedge clk)
    if (past & rst_n && $past(|fam_is) && !$past(halts) && !$past(h_stop))
      family_lives : assert (|fam_is);

  // ---- 3. a survivor is never removed by its own failed claim ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (dut.solo[b] & ~h_stop) lone_never_dies : assert (~dut.die[b]);

  // ---- 4. fork fills only free slots ----
  always @* if (rst_n) fork_takes_free : assert ((dut.load & dut.alive) == 0);

  // ---- 5. removed copies stay silent ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (~dut.alive[b]) dead_is_silent : assert (~dut.dw[b] & ~dut.cw[b]);

  // ---- things worth reaching ----
  always @(posedge clk) if (rst_n) begin
    cover (&dut.alive);
    cover (|dut.die & ~h_stop);
    cover (dut.u_tape.back);
  end
endmodule
