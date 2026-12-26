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

  // ---- a copy is exact, though its registers travel one per clock ----
  function [15:0] pick(input [CW-1:0] c, input integer r);
    case (r)
      1: pick = c[170:155];
      2: pick = c[154:139];
      3: pick = c[138:123];
      4: pick = c[122:107];
      5: pick = c[106:91];
      7: pick = {7'd0, c[90:82]};
      8: pick = {1'b0, c[81:67]};
      9: pick = {2'd0, c[66:53]};
      10: pick = {9'd0, c[52:46]};
      11: pick = {3'd0, c[28:21], 2'd0, c[18:16]};  // without pending pin flags
      default: pick = 16'd0;                        // time is held against its parent below
    endcase
  endfunction
  wire [CW-1:0] from_is = ctxs[from_tid*CW+:CW];
  reg [CW-1:0] from_was;  // same one clock ago
  always @(posedge clk) from_was <= from_is;
  reg [1:0] flags1, flags2;  // pending pin flags one and two clocks ago
  always @(posedge clk) {flags1, flags2} <= {from_is[20:19], flags1};

  // nothing else changes a parent while its registers leave
  always @* if (rst_n) begin
    one_each : assert (~(d_v & x_v & ~d_host & ~x_host & (d_tid == x_tid)));
    if (~copying) all_copies_done : assert (fill == 0);
    if (copying) begin
      count_in_range : assert (cp != 4'd15 && from_tid < N);
      parent_runs_nothing : assert (~(d_v & ~d_host & d_tid == from_tid) & ~(x_v & ~x_host & x_tid == from_tid));
      parent_has_no_burst : assert (~run[from_tid]);
      parent_is_whole : assert (~fill[from_tid]);
      if (cp > 1) parent_is_written : assert (~((m_v | m_yv) & m_tid == from_tid));
    end
    for (b = 0; b < N; b = b + 1)
      if (fill[b]) begin
        copy_is_not_written : assert (~((m_v | m_yv) & m_tid == b));
        copy_shares_time : assert (taped[b] == taped[from_tid]);
      end
  end

  // where each register is on its way
  always @* if (rst_n) begin
    at_read : assert (d_copy == (cp >= 2 && cp <= 12));
    at_execute : assert (x_copy == (cp >= 3 && cp <= 13));
    at_write : assert (m_copy == (cp >= 4 && cp <= 14));
    if (d_copy) read_right : assert (d_v & d_host & d_hreg == cp - 4'd1 & d_tid == from_tid);
    if (x_copy) begin
      execute_right : assert (x_v & x_host & x_tid == from_tid & x_b == 0 & x_insn == {7'b0101001, cp - 4'd2, cp - 4'd2, 17'd0});
      if (cp != 8 && cp != 13) value_read : assert (x_a == pick(from_is, cp - 2));
      if (cp == 13) flags_read : assert (x_a == (pick(from_is, 11) | {11'd0, flags1, 3'd0}));
    end
    if (m_copy) begin
      write_right : assert (~m_v & ~m_yv & ~m_mem & ~m_host & m_dst == cp - 4'd3);
      if (cp != 9 && cp != 14) value_moved : assert (m_res == pick(from_is, cp - 3));
      if (cp == 14) flags_moved : assert (m_res == (pick(from_is, 11) | {11'd0, flags2, 3'd0}));
    end
    for (b = 0; b < N; b = b + 1)
      for (a = 1; a < 11; a = a + 1)
        if (fill[b] && a != 6 && cp >= a + 4)
          value_landed : assert (pick(ctxs[b*CW+:CW], a) == pick(from_is, a));
  end

  // a count of clocks moves on while it travels, and clocks it missed are added after it lands
  wire signed [18:0] from_ago = $signed(from_is[45:29]);
  wire signed [18:0] far_is = taped[from_tid] ? 19'sd65280 : 19'sd65534;
  wire far_from = (from_ago >= far_is);
  reg signed [18:0] due[0:N-1];
  always @*
    for (a = 0; a < N; a = a + 1) begin
      due[a] = $signed(ctxs[a*CW+29+:17]);
      if (cp <= 4'd12) due[a] = due[a] + $signed({18'd0, steps[2]});
      if (cp <= 4'd11) due[a] = due[a] + $signed({18'd0, steps[1]});
      if (cp <= 4'd10) due[a] = due[a] + $signed({18'd0, steps[0]});
    end
  wire signed [18:0] due_x = $signed({x_neg, x_a}) + $signed({18'd0, steps[0]});
  wire signed [18:0] due_m = $signed({m_y[0], m_res}) + $signed({18'd0, steps[0]}) + $signed({18'd0, steps[1]});
  always @* if (rst_n) begin
    if (|hold) tape_stands_still : assert (t_step <= 8'd1);
    if (cp == 4'd8 && |fill) time_read : assert (due_x == from_ago | (far_from & due_x >= far_is));
    if (cp == 4'd9 && |fill) time_moved : assert (due_m == from_ago | (far_from & due_m >= far_is));
    for (a = 0; a < N; a = a + 1)
      if (fill[a] && cp >= 4'd10) time_landed : assert (due[a] == from_ago | (far_from & due[a] >= far_is));
  end

  // so a copy starts as its parent was, apart from x
  always @(posedge clk) if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if ($past(fill_end & fill[b] & ~die[b])) begin
        copy_starts : assert (alive[b] & ~fill[b]);
        for (a = 1; a < 12; a = a + 1)
          copy_is_exact : assert (pick(ctxs[b*CW+:CW], a) == pick(from_was, a));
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
