// SPDX-License-Identifier: Apache-2.0
// included at the end of core.v, holds for every program since memories answer with any value

  reg up = 1'b0;
  always @(posedge clk) up <= 1'b1;
  always @* assume (rst_n == up);
  reg past = 1'b0;
  always @(posedge clk) past <= rst_n;

  always @* assume (h_id < N);

  integer a, b;
  reg [N-1:0] fam_is;

  // ---- slot numbers stay in range, needed when N is below 16 ----
  always @* if (rst_n) begin
    ids_in_range : assert (d_tid < N && x_tid < N && m_tid < N && last_tid < N);
    for (b = 0; b < N; b = b + 1) roots_in_range : assert (roots[b*4+:4] < N);
  end

  // ---- 1. a guess with rivals leaves no trace outside its own slot ----
  reg one_solo;
  always @* begin
    one_solo = 1'b0;
    for (a = 0; a < N; a = a + 1)
      one_solo = one_solo | (alive[a] & act[a] & (dw[a] | cw[a]));
    one_solo = one_solo | (x_ok & y_pin & alive[x_tid] & act[x_tid]);
  end
  wire [39:0] wp_is = {wp[7], wp[6], wp[5], wp[4], wp[3], wp[2], wp[1], wp[0]};
  wire [39:0] rp_is = {rp[7], rp[6], rp[5], rp[4], rp[3], rp[2], rp[1], rp[0]};
  wire x_solo = x_ok & alive[x_tid] & solo[x_tid];
  always @(posedge clk) begin
    if (past & rst_n) begin
      if (out_val != $past(out_val) || out_oe != $past(out_oe)) pins_only_by_lone : assert ($past(one_solo));
      if (wp_is != $past(wp_is) || rp_is != $past(rp_is))
        queues_only_by_lone : assert ($past(x_solo | h_mem));
      if (irq & ~$past(irq)) irq_only_by_lone : assert ($past(x_solo));
    end
  end
  // shared memory and tape
  always @* if (rst_n) begin
    if (x_mem & (is_st | y_push) & ~xa[8]) store_only_by_lone : assert (x_solo);
    if (x_mem & is_st & xa[8] & ~x_solo) own_page_only : assert (xa[7:4] == x_tid);
    if (x_ok & y_tape) tape_only_by_lone : assert (x_solo);
  end

  // ---- 2. a family never vanishes unless its last thread halts or a host stops it ----
  (* anyconst *) reg [3:0] root;
  always @* begin
    for (a = 0; a < N; a = a + 1) fam_is[a] = (alive[a] | fill[a]) & (roots[a*4+:4] == root);
  end
  wire halts = x_ok & y_halt & (roots[x_tid*4+:4] == root);
  always @(posedge clk)
    if (past & rst_n && $past(|fam_is) && !$past(halts) && !$past(h_stop))
      family_lives : assert (|fam_is);

  // ---- 3. a survivor is never removed by its own failed claim ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (solo[b] & ~h_stop) lone_never_dies : assert (~die[b]);

  // ---- no copy is removed without a failed claim, a cut or a host ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (die[b] & ~h_stop & ~(x_ok & y_cut)) no_false_kill : assert (refute[b]);

  // ---- of rivals that fail, all but one are removed at once ----
  always @* if (rst_n)
    for (a = 0; a < N; a = a + 1)
      for (b = 0; b < N; b = b + 1)
        if (a != b && alive[a] && alive[b] && roots[a*4+:4] == roots[b*4+:4] && refute[b] && !die[b])
          wrong_copy_removed : assert (die[a]);

  // ---- 4. fork fills only free slots ----
  always @* if (rst_n) fork_takes_free : assert ((load & (alive | fill)) == 0);

  // ---- a copy reads its parent for 3 clocks, and nothing changes that parent meanwhile ----
  always @* if (rst_n) begin
    one_each : assert (~(d_v & x_v & ~d_host & ~x_host & (d_tid == x_tid)));
    one_part : assert ((part == 0) | (part == 1) | (part == 2) | (part == 4));
    if (steal) begin
      port_is_free : assert (~(d_v & d_host));
      parent_runs_nothing : assert (~(x_live & (x_tid == from_tid)));
      parent_has_no_burst : assert (~(alive[from_tid] & run[from_tid]));
      from_in_range : assert (from_tid < N);
    end
    if (part[1] | part[2]) parent_is_written : assert (~(m_v & (m_tid == from_tid)));
    if (~steal) no_slot_left_open : assert (fill == 0);
  end

  // ---- 5. removed copies stay silent ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (~alive[b]) dead_is_silent : assert (~dw[b] & ~cw[b]);

  // ---- things worth reaching ----
  always @(posedge clk) if (rst_n) begin
    cover (&alive);
    cover (|die & ~h_stop);
    cover (x_ok & y_tape & x_insn[0]);
  end
