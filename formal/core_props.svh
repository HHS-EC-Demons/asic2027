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
    ids_in_range : assert (d_tid < N && x_tid < N && m_tid < N && last_tid < N && from_tid < N && lead < N);
    for (b = 0; b < N; b = b + 1) roots_in_range : assert (roots[b*4+:4] < N);
  end

  // ---- registers known one clock sooner say what their instruction does, and whose it is ----
  always @* if (rst_n) begin
    sooner_port : assert (x_port == (is_ev | y_fork | y_spawn | y_sync));
    sooner_lone : assert (x_lone == ((is_st & ~own) | y_push | y_pull | y_pin | y_spawn | y_irq | y_solo | y_tape));
    sooner_out : assert (x_out == ((((is_alu & ~is_st) | y_pull | y_jal) & (x_insn[24:21] == 4'd5)) |
                                   (is_dec & (x_insn[20:17] == 4'd5))));
    sooner_more : assert (x_more == (y_fork | y_spawn));
    sooner_count : assert (x_n == (y_fork ? x_insn[4:0] : 5'd2));
    for (b = 0; b < N; b = b + 1) sooner_at : assert (x_at[b] == (x_v & ~x_host & (x_tid == b[3:0])));
  end

  // ---- a thread stands still while its instruction is on its way, so its pc can be read late ----
  always @* if (rst_n) begin
    if (d_v & ~d_host & alive[d_tid]) reads_own_pc : assert (elig[d_tid] & (pcs[d_tid*9+:9] == d_pc));
    if (x_v & ~x_host & alive[x_tid]) runs_own_pc : assert (elig[x_tid] & (pcs[x_tid*9+:9] == x_pc));
  end

  // ---- 1. a guess with rivals leaves no trace outside its own slot ----
  reg [N-1:0] lone;  // our own count of rivals, as a property on `solo` or `act` alone holds for a chip with a wrong one
  always @*
    for (a = 0; a < N; a = a + 1) begin
      lone[a] = alive[a];
      for (b = 0; b < N; b = b + 1)
        if (a != b && (alive[b] | fill[b]) && roots[b*4+:4] == roots[a*4+:4]) lone[a] = 1'b0;
    end
  always @* if (rst_n)
    for (a = 0; a < N; a = a + 1) begin
      if (dw[a] | cw[a]) driver_is_alone : assert (lone[a] & (~taped[a] | t_live));
      if (lone[a]) lone_is_told : assert (solo[a]);
    end
  wire one_solo = |(lone & (dw | cw)) | (x_ok & y_pin & lone[x_tid]);
  wire [39:0] wp_is = {wp[7], wp[6], wp[5], wp[4], wp[3], wp[2], wp[1], wp[0]};
  wire [39:0] rp_is = {rp[7], rp[6], rp[5], rp[4], rp[3], rp[2], rp[1], rp[0]};
  wire x_solo = x_ok & lone[x_tid];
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
    if (x_mem & (is_ld | is_st) & own) no_sum_leaves_a_page : assert (xa[8:4] == {1'b1, x_tid});
    if (x_ok & y_tape) tape_only_by_lone : assert (x_solo);
    if (x_ok & (y_pin | y_push | y_pull | y_irq | y_spawn)) shown_only_by_lone : assert (x_solo);
    if (x_ok & y_pin) pin_had_real_time : assert (pin_ok[x_tid]);
  end

  // ---- a new thread meets nothing which an older one in its slot left on its way ----
  always @(posedge clk) if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if ($past(load[b])) newcomer_meets_nothing : assert (~(d_v & ~d_host & (d_tid == b[3:0])) &
        ~(x_v & ~x_host & (x_tid == b[3:0])) & ~((m_v | m_yv) & ~m_copy & (m_tid == b[3:0])));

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
      if (lone[b] & ~h_stop) lone_never_dies : assert (~die[b]);

  // ---- a last guess which fails too keeps no pin change, and flips next from a level its wire really had ----
  always @(posedge clk) if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if (alive[b] && $past(refute[b] & ~lone[b])) begin
        last_guess_dropped : assert (ctxs[b*CW+19+:2] == 2'b00);
        real_level_back : assert (ctxs[b*CW+24] == $past(ctxs[b*CW+29]));
      end

  // ---- a thread stays in its family, copies join that of their parent, and any other new thread has one of its own ----
  always @(posedge clk) if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if (alive[b] | fill[b]) begin
        if (!$past(load[b])) family_is_kept : assert (roots[b*4+:4] == $past(roots[b*4+:4]));
        if ($past(load[b] & do_fork)) copy_joins : assert (roots[b*4+:4] == $past(roots[x_tid*4+:4]));
        if ($past(load[b] & ~do_fork))
          for (a = 0; a < N; a = a + 1)
            if (a != b && (alive[a] | fill[a])) newcomer_is_alone : assert (roots[a*4+:4] != roots[b*4+:4]);
      end

  // ---- no copy is removed without a failed claim, a cut by a rival or a host who names it ----
  always @* if (rst_n)
    for (b = 0; b < N; b = b + 1)
      if (die[b]) no_false_kill : assert (refute[b] | (h_stop & h_wdata[b]) |
                                          (x_ok & y_cut & (x_tid != b[3:0]) & (roots[b*4+:4] == roots[x_tid*4+:4])));

  // ---- and a cut leaves no rival ----
  reg [3:0] cutter;
  always @(posedge clk) cutter <= x_tid;
  always @(posedge clk)
    if (past & rst_n)
      if ($past(x_ok & y_cut & ~refute[x_tid] & ~h_stop)) cut_leaves_one : assert (lone[cutter]);

  // ---- of rivals that fail, all but one are removed at once ----
  always @* if (rst_n)
    for (a = 0; a < N; a = a + 1)
      for (b = 0; b < N; b = b + 1)
        if (a != b && alive[a] && alive[b] && roots[a*4+:4] == roots[b*4+:4] && refute[b] && !die[b])
          wrong_copy_removed : assert (die[a]);

  // ---- a host stop ends all it names, also copies made on its clock ----
  always @(posedge clk)
    if (past & rst_n)
      for (b = 0; b < N; b = b + 1)
        if ($past(h_stop & ~h_start & h_wdata[b])) stop_misses_none : assert (~alive[b] & ~fill[b]);

  // ---- a failed claim meets its handler at a next port use ----
  always @* if (rst_n & x_live & rf[x_tid] & (is_ev | y_fork | y_spawn | y_sync)) failure_is_told : assert (x_toh);

  // ---- a rewind which fails leaves play where it was ----
  always @(posedge clk)
    if (past & rst_n)
      if ($past(x_live & x_tape & x_insn[0] & ~t_ok & t_live & ~(|hold))) failed_rewind_stays : assert (t_live);

  // ---- a listener whose fork is held up by others keeps tape where it is ----
  reg held_up;
  reg [3:0] held_tid;
  always @(posedge clk) begin
    held_up <= x_live & taped[x_tid] & ~hurt & ~b_port & ~b_solo & (y_fork | y_spawn) & (busy | f_after | (h_start & f_ok));
    held_tid <= x_tid;
  end
  always @* if (past & rst_n)
    if (held_up & alive[held_tid]) copies_stop_tape : assert (hold[held_tid]);

  // ---- a host gets data memory within 3 clocks ----
  reg host_waits;  // our own, as a property on `h_waits` alone holds for a chip which forgets a host
  reg [1:0] waited;
  always @(posedge clk) begin
    host_waits <= rst_n & h_data & x_mem;
    waited <= {waited[0] & past, host_waits & rst_n};
  end
  always @* if (past & rst_n & waited[1]) host_gets_memory : assert (~x_mem);

  // ---- and registers within 7 more, since a copy sends 7 pairs and no next one begins meanwhile ----
  reg [2:0] asks;  // clocks since a host began to ask
  always @(posedge clk) asks <= (rst_n & h_reg & ~h_rgo) ? asks + 3'd1 : 3'd0;
  always @* if (past & rst_n & h_reg & ~h_rgo) host_gets_registers : assert (asks < cp);

  // ---- a word of memory or tape comes back 2 clocks after our core took a request, and a register 4 clocks after ----
  reg [1:0] words, full;
  reg [3:0] regs;
  reg newer;
  always @(posedge clk) begin
    words <= {words[0] & rst_n, rst_n & ((h_mem & (h_dmem_rd | h_pull)) | (t_ack & h_dmem_rd))};
    regs <= {regs[2:0] & {3{rst_n}}, rst_n & h_rgo};
    full <= {full[0], ~h_pull | s_some[h_id[2:0]] | (t_ack & h_dmem_rd)};
    newer <= h_mem | t_ack | regs[3];  // a host sends one request at a time, which host_props.svh proves
  end
  always @* if (past & rst_n) begin
    on_its_way : assert (regs[2:0] == {m_host, x_v & x_host & ~x_copy, d_v & d_host & ~d_copy} & words[0] == (h_mrd | h_trd));
    answers_in_time : assert (h_done == (words[1] | regs[3]));
    if (words[0] & ~regs[3]) empty_or_not_yet : assert (h_valid == full[0]);
    if (words[1] & ~regs[3] & ~newer) empty_or_not : assert (h_valid == full[1]);
    if (regs[3]) registers_are_valid : assert (h_valid);
  end

  // ---- a ready thread gets its turn after at most N - 1 others, as no turn goes past one ----
  function [4:0] ahead(input [3:0] one, input [3:0] other);  // slots on from one, going round
    ahead = {1'b0, other} - {1'b0, one} + ((other > one) ? 5'd0 : N[4:0]);
  endfunction
  reg [N-1:0] ready;  // a list of our own, as properties on `want` alone hold for a chip which leaves a slot out
  always @* begin
    for (b = 0; b < N; b = b + 1)
      ready[b] = elig[b] & ~(d_v & ~d_copy & (d_tid == b[3:0])) & ~(x_v & ~x_copy & (x_tid == b[3:0])) &
                 ~(sending & (from_tid == b[3:0]));
    all_ready_are_listed : assert (want[N-1:0] == ready);
  end
  always @* if (rst_n & s_go) begin
    turn_for_ready : assert (ready[s_tid]);
    for (b = 0; b < N; b = b + 1)
      if (ready[b] & (s_tid != b[3:0])) none_passed_over : assert (ahead(last_tid, s_tid) < ahead(last_tid, b[3:0]));
  end
  always @(posedge clk)
    if (past & rst_n) begin
      if ($past(s_go)) turn_is_noted : assert (last_tid == $past(s_tid));
      for (b = 0; b < N; b = b + 1)
        if ($past(ready[b] & ~(s_go & (s_tid == b[3:0])) & ~die[b] & ~(h_rgo & (h_slot == b[3:0]))))
          ready_until_turn : assert (ready[b]);
    end

  // ---- and turns come on every other clock at least, unless a host needs one ----
  reg gave;
  wire lets = s_any & ~h_imem & ~h_reg & ~host_waits;
  always @(posedge clk) gave <= rst_n & lets & ~s_go;
  always @* if (past & rst_n & gave & lets) turns_go_on : assert (s_go);

  // ---- so no program beside N - 1 others waits longer than tools/pace.py counts, unless a host or a fork takes clocks ----
  // a ready thread waits for at most N - 1 clocks
  wire for_us = ~h_imem & ~h_reg & ~host_waits & ~sending;
  always @* if (past & rst_n & for_us & |ready) each_clock_has_a_turn : assert (s_go);
  reg [4:0] stands[0:N-1];
  always @(posedge clk)
    for (b = 0; b < N; b = b + 1)
      stands[b] <= (rst_n & ready[b] & ~(s_go & (s_tid == b[3:0]))) ? stands[b] + {4'd0, for_us} : 5'd0;
  always @* if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if (ready[b]) begin
        turn_comes_nearer : assert (stands[b] + ahead(last_tid, b[3:0]) <= N);
        turn_within_n : assert (stands[b] < N);
      end

  // an instruction runs 2 clocks after its turn, and its thread is ready again 1 clock later, if this instruction waits for nothing
  // and no host reads its registers meanwhile, by our own reading of its word, as `x_wait` itself may wait too often
  function goes_on(input [31:0] i, input has_word, input has_room, input port_rests);
    reg alu, from_io, to_io;
    begin
      alu = (i[31:30] == 2'b01);
      from_io = (i[20:17] == 4'd5) | (alu & (i[29:26] != 4'd11) & (i[29:26] != 4'd12) & ~i[25] & (i[2:0] == 3'd5));
      to_io = (i[24:21] == 4'd5) & (alu ? (i[29:26] != 4'd12) : (i[31:26] == 6'b111001));
      case (i[31:30])
        2'b00: goes_on = i[28] & port_rests;                                                // a stream, which runs beside its thread
        2'b01: goes_on = ((i[29:26] != 4'd12) | i[9]) & (~from_io | has_word) & (~to_io | from_io | has_room);  // no shared store
        2'b10: goes_on = ~from_io | has_word;
        default: goes_on = ((i[29:26] == 4'd2) | (i[29:26] == 4'd8) | (i[29:26] == 4'd9) | (i[29:26] == 4'd11)) &  // cut jr jal idle
                           (~from_io | has_word) & (~to_io | from_io | has_room);
      endcase
    end
  endfunction
  reg took1, took2, goes, begins;
  reg [3:0] tid1, tid2, tid3;
  reg had_word, asked;
  wire has_room = (hs[tid2*2+:2] == 2'd0) | ((hs[tid2*2+:2] == 2'd2) & ~run[tid2]);
  always @(posedge clk) begin
    {tid1, tid2, tid3} <= {s_tid, tid1, tid2};
    took1 <= rst_n & s_go & ~die[s_tid];
    took2 <= rst_n & took1 & ~die[tid1];
    had_word <= (hs[tid1*2+:2] == 2'd2);
    asked <= h_rgo & (h_slot == tid1);
    goes <= rst_n & took2 & ~die[tid2] & ~asked & ~(h_rgo & (h_slot == tid2)) &
            goes_on(x_insn, had_word, has_room, ~run[tid2]);
    begins <= rst_n & took2 & ~die[tid2] & (x_insn[31:30] == 2'b00) & ~run[tid2] & ~rf[tid2];
  end
  always @* if (past & rst_n) begin
    if (took1) turn_is_read : assert (d_v & ~d_host & (d_tid == tid1) & alive[tid1]);
    if (took2) turn_is_run : assert (x_live & (x_tid == tid2));
    if (goes) ready_after_3 : assert (ready[tid3]);
    if (begins) burst_begins : assert (run[tid3]);
  end

  // ---- a fork held up by others stays on our chip's list until this thread runs again ----
  reg [N-1:0] waits;  // a list of our own, as a property on `held` alone holds for a chip which forgets
  always @(posedge clk)
    for (b = 0; b < N; b = b + 1)
      waits[b] <= rst_n & alive[b] & ((x_live & (x_tid == b[3:0])) ? (y_fork | y_spawn) & ~hurt & ~b_port & ~b_in & ~b_solo &
                                      (busy | took | h_stop | (h_start & f_ok) | f_after) : waits[b]);
  always @* if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if (waits[b] & alive[b]) no_fork_forgotten : assert (held[b]);

  // ---- a start goes before any fork, and a held up fork after at most N - 1 others ----
  always @* if (rst_n & h_start) start_goes_first : assert (~do_fork & ~do_spawn & (h_took | busy | ~f_ok));
  reg [4:0] passed[0:N-1];
  always @(posedge clk)
    for (b = 0; b < N; b = b + 1)
      passed[b] <= (rst_n & held[b]) ? passed[b] + {4'd0, do_fork | do_spawn} : 5'd0;
  always @* if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if (held[b]) begin
        held_fork_is_next : assert (passed[b] + ahead(from_tid, b[3:0]) <= N);
        if (alive[b]) held_fork_is_ready : assert (elig[b]);
      end

  // ---- and copies leave on every other clock at least, so a fork ends soon ----
  reg stood;
  always @(posedge clk) stood <= rst_n & sending & ~c_go;
  always @* if (past & rst_n & stood) copies_go_on : assert (c_go);
  reg [4:0] copying;  // clocks since a fork ran, 7 pairs leave within 14 and land 3 later
  always @(posedge clk) copying <= ~rst_n ? 5'd0 : (do_fork | do_spawn) ? 5'd1 : busy ? copying + 5'd1 : 5'd0;
  always @* if (past & rst_n) begin
    if (sending) pairs_leave_in_time : assert ((copying != 5'd0) & (copying + {4'd0, ~turn} < {1'b0, cp, 1'b0}));
    if (busy) fork_ends_within_17 : assert ((copying != 5'd0) & (copying <= 5'd16));
    if (busy & ~sending) last_pairs_land : assert (copying <= 5'd14 + (d_copy ? 5'd0 : x_copy ? 5'd1 : 5'd2));
  end

  // ---- 4. fork fills only free slots, makes each of its copies and numbers these from 1 up ----
  always @* if (rst_n) fork_takes_free : assert ((load & (alive | fill)) == 0);
  reg [4:0] made;
  always @* begin
    made = 5'd1;
    for (b = 0; b < N; b = b + 1) made = made + {4'd0, load[b]};
  end
  always @* if (rst_n & (do_fork | do_spawn | h_took) & (f_n > 5'd1)) begin
    all_copies_made : assert (made == f_n);
    for (b = 0; b < N; b = b + 1)
      if (load[b]) begin
        number_in_range : assert (f_idx[b*4+:4] != 4'd0 & {1'b0, f_idx[b*4+:4]} < f_n);
        for (a = 0; a < b; a = a + 1)
          if (load[a]) numbers_differ : assert (f_idx[a*4+:4] != f_idx[b*4+:4]);
      end
  end

  // ---- a copy is exact, though its registers travel two at a time ----
  function [31:0] pair(input [CW-1:0] c, input integer r);
    case (r)
      1: pair = {c[46:30], c[82:68]};                          // time and pins, sign between
      2: pair = {c[171:140]};                                  // y and z
      3: pair = {16'd0, c[139:124]};                           // p
      4: pair = {16'd0, c[123:108]};                           // q
      5: pair = {16'd0, c[107:92]};                            // hr
      6: pair = {16'd0, c[53:47], c[91:83]};                   // guard and h
      7: pair = {2'd0, c[29:21], 2'd0, c[18:16], 2'd0, c[67:54]};  // state without pending flags, mode
      default: pair = 32'd0;
    endcase
  endfunction
  function [31:0] put(input [31:0] v, input [1:0] flags);
    put = v | {11'd0, flags, 19'd0};
  endfunction
  wire [CW-1:0] from_is0 = ctxs[from_tid*CW+:CW];
  // a spawned thread takes a level still pending as one its wire got
  wire [CW-1:0] from_is = {from_is0[CW-1:30], from_spawn ? from_is0[24] : from_is0[29], from_is0[28:0]};
  reg [CW-1:0] from_was;     // same one clock ago
  reg [1:0] flags1, flags2;  // pending pin flags one and two clocks ago, a spawned thread gets none
  always @(posedge clk) begin
    from_was <= from_is;
    {flags1, flags2} <= {from_is[20:19] & {2{~from_spawn}}, flags1};
  end

  // which pair is where
  wire [2:0] x_w = x_insn[2:0];
  reg [2:0] m_w;
  always @(posedge clk) m_w <= x_w;
  wire [3:0] sent = {~sending, cp} - 4'd1;
  wire [3:0] past_d = sent - {3'd0, d_copy};
  wire [3:0] past_x = past_d - {3'd0, x_copy};
  wire [3:0] landed = past_x - {3'd0, m_copy};
  always @* if (rst_n) begin
    if (d_v & x_v & ~d_host & ~x_host) one_each : assert (d_tid != x_tid);
    busy_until_all_land : assert (busy == (sending | d_copy | x_copy | m_copy));
    if (~busy) all_copies_done : assert (fill == 0 && lag == 0);
    if (d_copy) read_right : assert (d_v & d_host & {1'b0, d_hreg} == {1'b0, sent} & d_hreg != 0 & ~d_hreg[3] & d_tid == from_tid);
    if (x_copy) begin
      execute_right : assert (x_v & x_host & x_tid == from_tid & {1'b0, x_w} == past_d & x_w != 0);
      form_right : assert (x_insn[31:25] == 7'b0100000 & x_insn[24:21] == ((x_w == 1) ? 4'd8 : (x_w == 6) ? 4'd7 :
                           (x_w == 7) ? 4'd9 : {1'b0, x_w}));
    end
    if (m_copy) begin
      write_right : assert (m_v & ~m_mem & ~m_host & {1'b0, m_w} == past_x & m_w != 0 & m_yv == (m_w == 2));
      place_right : assert (m_dst == ((m_w == 1) ? 4'd8 : (m_w == 6) ? 4'd7 : (m_w == 7) ? 4'd9 : {1'b0, m_w}));
    end
  end

  // nothing changes a parent until its last pair lands
  always @* if (rst_n & busy) begin
    from_in_range : assert (from_tid < N);
    parent_is_whole : assert (~fill[from_tid]);
    parent_has_no_burst : assert (~run[from_tid]);
    if (from_spawn & alive[from_tid]) parent_is_alone : assert (solo[from_tid]);
    if (d_v & ~d_host & d_tid == from_tid) parent_reads_late : assert ((x_copy & x_w == 7) | (m_copy & m_w == 7));
    if (x_v & ~x_host & x_tid == from_tid) parent_runs_late : assert (m_copy & m_w == 7);
    if ((m_v | m_yv) & ~m_copy & m_tid == from_tid) parent_writes_x : assert (~m_yv & m_dst == 0);
    for (b = 0; b < N; b = b + 1)
      if (fill[b]) begin
        copy_is_not_written : assert (~((m_v | m_yv) & ~m_copy & m_tid == b));
        copy_shares_time : assert (taped[b] == taped[from_tid]);
        copy_saw_as_much : assert (seen[b] == seen[from_tid]);
        if (~from_spawn) copy_shares_root : assert (roots[b*4+:4] == roots[from_tid*4+:4]);
      end
  end

  // each pair is right wherever it is, while some copy still needs it
  always @* if (rst_n) begin
    if (|fill && x_copy && x_w != 1) pair_read : assert ({(x_w == 2 || x_w == 7) ? x_a : 16'd0, x_b} ==
                                                put(pair(from_is, x_w), (x_w == 7) ? flags1 : 2'd0));
    if (|fill && m_copy && m_w != 1) pair_moved : assert ({(m_w == 2 || m_w == 7) ? m_y : 16'd0, m_res} ==
                                                 put(pair(from_is, m_w), (m_w == 7) ? flags2 : 2'd0));
    if (x_copy && x_w == 1) pins_read : assert (x_b[14:0] == from_is[82:68]);
    if (m_copy && m_w == 1) pins_moved : assert (m_res[14:0] == from_is[82:68]);
    for (b = 0; b < N; b = b + 1)
      if (fill[b]) begin
        if (landed >= 1) pins_landed : assert (ctxs[b*CW+68+:15] == from_is[82:68]);
        for (a = 2; a < 7; a = a + 1)
          if (landed >= a) pair_landed : assert (pair(ctxs[b*CW+:CW], a) == pair(from_is, a));
      end
  end

  // a count of clocks moves on while it travels, and clocks it missed are added after it lands
  wire signed [18:0] from_ago = $signed(from_is[46:30]);
  wire signed [18:0] far_is = taped[from_tid] ? 19'sd65280 : 19'sd65534;
  wire far_from = (from_ago >= far_is);
  wire signed [18:0] step0 = $signed({18'd0, steps[0]});
  wire signed [18:0] step1 = $signed({18'd0, steps[1]});
  wire signed [18:0] step2 = $signed({18'd0, steps[2]});
  wire signed [18:0] due_x = $signed({x_b[15], x_a}) + step0;
  wire signed [18:0] due_m = $signed({m_res[15], m_y}) + step0 + step1;
  reg signed [18:0] due[0:N-1];
  always @*
    for (a = 0; a < N; a = a + 1) begin
      due[a] = $signed(ctxs[a*CW+30+:17]);
      if (|lag) due[a] = due[a] + step2;
      if (|lag[1:0]) due[a] = due[a] + step1;
      if (lag[0]) due[a] = due[a] + step0;
    end
  always @* if (rst_n) begin
    if (|hold) tape_stands_still : assert (t_step <= 8'd1);
    lag_after_landing : assert ((lag == 0) | (lag == 1 & landed == 1) | (lag == 2 & (landed == 1 | landed == 2)) |
                                (lag == 4 & landed >= 1 & landed <= 3));
    if (busy && landed == 0) no_lag_yet : assert (lag == 0);
    if (|fill && x_copy && x_w == 1) time_read : assert (due_x == from_ago | (far_from & due_x >= far_is));
    if (|fill && m_copy && m_w == 1) time_moved : assert (due_m == from_ago | (far_from & due_m >= far_is));
    for (a = 0; a < N; a = a + 1)
      if (fill[a] && landed >= 1) time_landed : assert (due[a] == from_ago | (far_from & due[a] >= far_is));
  end

  // so a copy starts as its parent was, apart from x
  always @(posedge clk) if (past & rst_n)
    for (b = 0; b < N; b = b + 1)
      if ($past(m_copy & (m_w == 7) & fill[b] & ~die[b])) begin
        copy_starts : assert (alive[b] & ~fill[b]);
        copy_has_pins : assert (ctxs[b*CW+68+:15] == from_was[82:68]);
        for (a = 2; a < 8; a = a + 1)
          copy_is_exact : assert (pair(ctxs[b*CW+:CW], a) == pair(from_was, a));
      end

  // ---- short forms equal long ones, and a count one clock old is safe ----
  always @* if (rst_n) begin
    if (x_live) short_forms : assert (x_ev == (x_ok & is_ev) & x_idle == (x_ok & y_idle) & x_halt == (x_ok & y_halt));
    if (x_live) short_claim : assert (x_bad == (x_ok & ((is_claim & ~cond) | (y_tape & x_insn[0] & ~t_ok))));
    short_cut : assert ((x_live & ~b_in & y_cut) == (x_ok & y_cut));
    short_tape : assert ((x_live & x_tape) == (x_ok & y_tape));
    if (~took & ~busy) spare_is_safe : assert (spare <= f_free + 5'd1);
    if (do_fork | do_spawn | h_took) enough_slots : assert (f_free + 5'd1 >= f_n);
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
