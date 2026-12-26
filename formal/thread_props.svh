// SPDX-License-Identifier: Apache-2.0
// included at the end of thread.v

  reg f_past = 1'b0;
  reg f_ran = 1'b0, f_known = 1'b0;
  // what each part of a copy holds
  wire [62:0] f_part0 = {pins, y, z, p};
  wire [61:0] f_part1 = {mode, h, guard, q, hr};
  wire [13:0] f_part2 = {ago[16], hs, ls, lb, dv, doe, cv, coe, dd, cd, rc};
  always @(posedge clk) f_past <= rst_n;

  always @(posedge clk) if (f_past & rst_n) begin
    // a family where every guess failed keeps no pin change from any of them
    if ($past(fell)) wrong_guess_dropped : assert (~dd & ~cd);
    // a failed claim always sends a survivor to its handler, now or at its next port use
    if ($past(live_on & ~load & ~(x_here & (x_halt | x_idle))))
      goes_to_handler : assert (rf | (pc == $past(h)));
    // a removed copy is gone on next clock
    if ($past(die & ~load)) removed_at_once : assert (~alive & ~fill & ~run);
    // each part of a copy lands in same registers it was read from
    if ($past(fill & ~die & part[0])) part_0_lands : assert (f_part0 == $past(copy[62:0]));
    if ($past(fill & ~die & part[1])) part_1_lands : assert (f_part1 == $past(copy[61:0]));
    if ($past(fill & ~die & part[2])) part_2_lands : assert (alive & ~fill & (f_part2 == $past(copy[61:48])) &
                                                            (ago[15:0] == $past(copy[31:16])));
    // a timed event fires on its exact clock, or late is set and stays set
    if ($past(go & is_time & ~m_tape & (|ago) & ~load)) late_is_told : assert (late);
    if ($past(late & ~load)) late_is_kept : assert (late);
    if ($past(run & is_time & (ago == 17'd0) & ~bad & ~gone & ~load & ~die & ~(x_here & (x_idle | x_halt))))
      due_event_fires : assert ($past(go));
    // a word written into an empty register stays until some burst takes it
    if ($past(wb_en & (wb_dst == 4'd5) & (hs != H_OUT) & ~load & ~fill & ~arm & ~deliver & ~(x_here & x_idle)))
      word_is_kept : assert (hs == H_OUT);
    // a burst that moves no bits ends after its rounds, even while a stuffed bit is due
    if ($past(go & it_end & (rem_n == 5'd0) & ~str & ~has_out & ~has_in)) wait_ends : assert (~run);
    // an open drain wire is only ever pulled low
    if ($past(m_od & drv_d & ~load)) data_only_pulls : assert (~(doe & dv));
    if ($past(m_od & drv_c & ~load)) clock_only_pulls : assert (~(coe & cv));
    // nothing left over from an earlier owner of this slot
    if ($past(load)) starts_clean : assert (~run & ~rf & ~late & (w == W_NONE));
  end

  always @* if (rst_n) begin
    if (part[0]) part_0_shown : assert (port[62:0] == f_part0);
    if (part[1]) part_1_shown : assert (port[61:0] == f_part1);
    if (part[2]) part_2_shown : assert (port[61:48] == f_part2 && port[31:16] == ago[15:0]);
    if (fill) unfinished_is_idle : assert (~alive & ~run & ~wb_en & ~f_ran & ~f_known);
  end

  // two clocks after a copy starts, it counts from its parent's last event
  reg f_copied = 1'b0;
  reg [16:0] f_parent = 17'd0;
  always @(posedge clk) begin
    f_copied <= rst_n & fill & part[2] & ~die & copy_lag & ~m_tape;
    f_parent <= {copy[61], copy[31:16]};
    if (f_past & rst_n)
      if ($past(rst_n & f_copied & ~load & ~arm))
        copy_keeps_time : assert (($past(f_parent) >= 17'd65534 && ~$past(f_parent[16])) ? far :
                                  (ago == $past(f_parent) + 17'd2));
  end

  // clocks since last event while no burst runs, counted without wrapping
  wire f_wr = wb_en & (wb_dst == 4'd9);
  reg [16:0] f_gap = 17'd0;
  wire f_end = f_ran & ~run;
  wire f_ok = ~run & ~m_tape & (f_end ? ~ago[16] : f_known);
  wire [16:0] f_now = f_end ? ago : f_gap;
  always @(posedge clk) begin
    f_ran <= rst_n & run & ~load & ~die & ~f_wr & ~(x_here & (x_idle | x_halt));
    f_known <= rst_n & f_ok & ~load & ~die & ~f_wr;  // a removed copy may stop mid step
    f_gap <= (f_now >= 17'd65534) ? f_now : f_now + 17'd1;
  end
  wire f_timed = arm & ((at == T_P) | (at == T_Q));
  wire [16:0] f_wait = {1'b0, (at == T_P) ? p : q};

  always @* if (rst_n & f_known & ~run) begin
    gap_is_counted : assert (ago == f_gap);
    gap_in_range : assert (~f_gap[16]);
  end
  // however long a thread was busy, its next event fires as soon as due and never sooner
  always @(posedge clk) if (f_past & rst_n)
    if ($past(rst_n & f_timed & f_ok & ~load & ~die & ~f_wr))
      due_after_any_gap : assert (hit == ($past(f_now) + 17'd1 >= $past(f_wait)));
