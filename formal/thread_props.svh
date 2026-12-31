// SPDX-License-Identifier: Apache-2.0
// included at the end of thread.v

  reg f_past = 1'b0;
  reg f_ran = 1'b0, f_known = 1'b0;
  always @(posedge clk) f_past <= rst_n;

  always @(posedge clk) if (f_past & rst_n) begin
    // a family where every guess failed keeps no pin change from any of them
    if ($past(fell)) wrong_guess_dropped : assert (~dd & ~cd);
    // and its next flip starts from what `out` got last
    if ($past(dw & ~load)) level_is_known : assert (wv == $past(dw_val));
    if ($past(fell & ~load)) level_comes_back : assert (dv == $past(wv));
    // a failed claim always sends a survivor to its handler, now or at its next port use
    if ($past(live_on & ~load & ~(x_here & (x_halt | x_idle))))
      goes_to_handler : assert (rf | (pc == $past(h)));
    // a removed copy is gone on next clock
    if ($past(die & ~load)) removed_at_once : assert (~alive & ~fill & ~run);
    // a timed event fires on its exact clock, or late is set and stays set
    if ($past(run & fire0 & ~gone & is_time & ~m_tape & (|ago) & ~load)) late_is_told : assert (late);
    if ($past(late & ~load)) late_is_kept : assert (late);
    if ($past(run & is_time & (ago == 17'd0) & ~bad & ~gone & ~load & ~die & ~(x_here & (x_idle | x_halt))))
      due_event_fires : assert ($past(go));
    // a word written into an empty register stays until some burst takes it
    if ($past(wb_en & (wb_dst == 4'd5) & (hs != H_OUT) & ~load & ~fill & ~arm & ~deliver & ~(x_here & x_idle)))
      word_is_kept : assert (hs == H_OUT);
    // each word starts with one that waits in io, or with zeros
    if ($past((arm | (go & w_end & ~(x_here & x_idle))) & ~load))
      word_is_taken : assert (dr == $past((hs == H_OUT) ? hr : 16'd0));
    // a burst that moves no bits ends after its rounds, even while a stuffed bit is due
    if ($past(go & it_end & (rem_n == 5'd0) & ~str & ~has_out & ~has_in)) wait_ends : assert (~run);
    // an open drain wire is only ever pulled low, and a dropped level never gets out
    if ($past(m_od & drv_d & ~fell & ~load)) data_only_pulls : assert (~(doe & dv));
    if ($past(m_od & drv_c & ~load)) clock_only_pulls : assert (~(coe & cv));
    // nothing left over from an earlier owner of this slot
    if ($past(load)) starts_clean : assert (~run & ~rf & ~late & (w == W_NONE));
  end

  always @* if (rst_n & fill)
    unfinished_is_idle : assert (~alive & ~run & (w == W_NONE) & ~f_ran & ~f_known);

  // no edge counts once its deadline is over
  always @* if (rst_n & run & m_limit & is_edge & ~ago[16] & (|ago[15:0])) limit_is_kept : assert (p_bad & ~go);
  // play that gets to other wires makes no edge
  wire f_tape = m_tape & (pins[9:7] == 3'd5);
  always @* if (rst_n & run & is_edge & f_tape & t_other & ~seen & ~swap) other_wires_no_edge : assert (~fire0);
  // new settings make an edge as on real wires, wherever levels come from
  always @(posedge clk) if (f_past & rst_n)
    if ($past(rst_n & wb_en & ((wb_dst == 4'd8) | (wb_dst == 4'd9)) & ~load))
      settings_make_edges : assert (ck_edge == (ck ^ $past(ck)));

  // a blocked thread keeps what it waits for, and a failure leads to its handler
  always @(posedge clk) if (f_past & rst_n & alive) begin
    if ($past(x_here & x_wait)) block_is_noted : assert ((w == $past(x_kind)) & (wch == $past(x_ch)));
    if ($past(alive & ~x_here & ~wake)) block_is_kept : assert ((w == $past(w)) & (wch == $past(wch)));
    if ($past(x_here & x_toh)) handler_runs : assert (pc == $past(h));
    // and a thread goes on 1 clock after its burst has ended, as tools/pace.py counts
    if ($past(alive & (w == W_PORT) & ~run & ~x_here)) burst_lets_go : assert (w == W_NONE);
  end

  // a pull blocked beside a stream runs again once this stream has failed
  reg f_looked = 1'b0;
  always @(posedge clk) f_looked <= rst_n & rf & (f_looked | x_here);
  always @* if (rst_n & rf & ~f_looked) begin
    if (w == W_SOME) failure_ends_pull : assert (wake);
    if (w != W_NONE) not_looked_yet : assert (str);
  end

  // a pin that met real time runs at its next turn, wherever tape is by then
  reg f_real = 1'b0;
  always @(posedge clk) f_real <= rst_n & ~load & ~x_here & (f_real | ((w == W_SOLO) & wch[0] & act));
  always @* if (rst_n) begin
    woke_says_so : assert (woke == f_real);
    if (woke) woken_is_ready : assert (w == W_NONE);
    if (f_real) pin_keeps_real_time : assert (pin_ok);
    if (alive & act & (dd | cd) & ~woke) older_levels_first : assert (~pin_ok);
  end

  // a fork blocked for lack of slots looks again once there are enough
  reg [4:0] f_need;
  always @(posedge clk) if (x_here & x_wait & (x_kind == W_SLOT)) f_need <= f_n;
  always @* if (rst_n & alive & (w == W_SLOT) & (spare >= f_need)) wakes_for_slots : assert (wake);

  // a second event goes on with a stuffed bit, whatever its thread changed since a first one
  reg f_bit;
  always @(posedge clk) if (go & first_use) f_bit <= ubit;
  always @* if (rst_n & run & sk) bit_is_repeated : assert (again & (lb == f_bit) & (tx_bit == f_bit));

  always @* if (rst_n) begin
    if (rf) failed_port_rests : assert (~run);
    if (alive & run & ~str) waits_for_port : assert (w == W_PORT);
    // a blocked push or pull goes on as soon as its queue allows
    if ((w == W_SOME) & q_some[wch]) wakes_for_word : assert (wake);
    if ((w == W_ROOM) & q_room[wch]) wakes_for_room : assert (wake);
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
