/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// one thread slot, holding registers and a port that touches wires on exact clocks
module thread #(
    parameter [3:0] ID = 4'd0
) (
    input wire clk,
    input wire rst_n,
    input wire [23:0] pin,  // settled levels
    input wire [ 7:0] t_step,  // clocks of tape time passing on this clock
    input wire        t_moves, // tape takes a step on this clock
    input wire        t_other, // a last step got to other wires
    input wire        t_back,  // or goes back to a marked moment
    input wire        t_wide,  // its last step took more than one clock
    input wire [ 3:0] t_was,   // levels on tape just before that step ended
    input wire        act,     // may touch real wires

    // take over this slot, either clean or to be filled with a copy of another thread
    input  wire         near,       // this clock may take free slots, known sooner than `load`
    input  wire         load,
    input  wire         load_fresh,
    input  wire [  3:0] load_x,
    input  wire [  3:0] load_root,
    input  wire [  8:0] load_pc,
    input  wire         load_tape,
    input  wire         load_seen,
    output wire         fill,       // registers of a copy still arrive, two at a time
    input  wire         fill_lag,   // add a clock that passed on their way
    input  wire         sent,       // a copy of this thread is on its way, even if it has ended since
    output wire [171:0] ctx,

    // pipeline side
    input  wire        x_here,    // instruction for this slot is in execute
    input  wire        x_wait,    // block, keep pc
    input  wire [ 2:0] x_kind,
    input  wire [ 2:0] x_ch,
    input  wire [ 8:0] x_pc,
    input  wire        x_toh,     // refuted port seen, go to handler
    input  wire        x_ev,      // start port
    input  wire [29:0] x_insn,
    input  wire        x_take,    // io register consumed
    input  wire        x_idle,    // stop port
    input  wire        x_halt,
    input  wire        x_bad,     // software claim failed
    input  wire        wb_en,
    input  wire [ 3:0] wb_dst,
    input  wire [15:0] wb_data,
    input  wire        wb_over,   // over a word nobody read, which a program may do on purpose
    input  wire        wb_yen,
    input  wire [15:0] wb_y,

    // family side
    input  wire       die,
    input  wire       solo,
    output wire       refute,
    output wire       alive,
    output wire [3:0] root,

    // last change of a queue, for blocked push and pull
    input wire       q_in,
    input wire       q_out,
    input wire [2:0] q_at,
    input wire       freed,  // more slots are free now, for a blocked fork
`ifdef FORMAL
    input wire [7:0] q_some,
    input wire [7:0] q_room,
    input wire [4:0] spare,
    input wire [4:0] f_n,
`endif

    // state for pipeline and host
    output wire        elig,
    output wire [ 8:0] pc,
    output wire        run_o,
    output wire        rf_o,
    output wire        hold,     // busy between ports, so tape must stop
    output wire        tape_o,
    output wire        pin_ok,   // a `pin` may run
    output wire [ 1:0] hs_o,
    output wire        late,
    output wire        seen,     // a burst has looked at tape since its last step

    // pin writes
    output wire       dw,
    output wire       dw_val,
    output wire       dw_oe,
    output wire [4:0] dw_idx,
    output wire       cw,
    output wire       cw_val,
    output wire       cw_oe,
    output wire [4:0] cw_idx
);

  localparam T_NOW = 3'd1, T_P = 3'd2, T_Q = 3'd3, T_RISE = 3'd4,
             T_FALL = 3'd5, T_EDGE = 3'd6, T_HIGH = 3'd7;
  localparam H_EMPTY = 2'd0, H_OUT = 2'd1, H_IN = 2'd2;
  localparam W_NONE = 3'd0, W_PORT = 3'd1, W_IN = 3'd2, W_EMPTY = 3'd3, W_SOLO = 3'd4,
             W_SOME = 3'd5, W_ROOM = 3'd6, W_SLOT = 3'd7;

  // ---- registers a copy inherits ----
  reg [15:0] x, y, z, p, q, hr;
  reg [14:0] pins;
  reg [ 8:0] h;
  reg [13:0] mode;
  wire [ 6:0] guard;
  wire [16:0] ago;  // clocks since last event, below 0 until next one is due
  wire [ 1:0] hs;
  wire ls, lb, dv, doe, cv, coe, dd, cd;
  wire wv;  // level `out` got last, while `dv` may still be pending
  wire [2:0] rc;

  assign ctx = {y, z, p, q, hr, h, pins, mode, guard, ago, wv, hs, ls, lb, dv, doe, cv, coe, dd, cd, rc, x};

  // ---- port state ----
  wire run, str, ph, first, sk, rf;
  wire ckd, ind;  // levels one clock ago
  wire swap;      // `pins` or `mode` is new on this clock
  wire [ 3:0] n;
  wire [ 4:0] rem;
  reg [11:0] ea, eb;
  reg [15:0] dr;
  wire [2:0] w, wch;
  wire woke;  // real time came for a blocked `pin`, which has not run yet

  wire m_inv_in = mode[0], m_inv_ck = mode[1], m_inv_out = mode[2], m_lsb = mode[3];
  wire m_nrzi = mode[4], m_diff = mode[5], m_od = mode[6], m_sync = mode[7], m_limit = mode[8];
  wire [2:0] m_stuff = mode[11:9];
  wire m_same = mode[12], m_tape = mode[13];

  // ---- wires seen by this thread ----
  wire [31:0] pinx = {8'hff, pin};
  wire in = pinx[pins[4:0]] ^ m_inv_in;
  wire ck = pinx[pins[9:5]] ^ m_inv_ck;
  // and just before, where a change on tape lasts until a burst has looked at it, or through old settings
  wire [3:0] tape_was = seen ? pin[23:20] : t_was;
  wire in_was = (m_tape & ~swap & (pins[4:2] == 3'd5)) ? tape_was[pins[1:0]] ^ m_inv_in : ind;
  wire ck_tape = m_tape & ~swap & (pins[9:7] == 3'd5);
  wire ck_was = ck_tape ? tape_was[pins[6:5]] ^ m_inv_ck : ckd;
  wire ck_new = ck_tape & t_other & ~seen;  // play has reached other wires, which is no edge

  // ---- trigger ----
  wire has_b = |eb[11:9];
  wire [11:0] cur = ph ? eb : ea;
  wire [2:0] trig = first ? T_NOW : cur[11:9];
  wire is_time = (trig == T_P) | (trig == T_Q);
  wire is_edge = (trig == T_RISE) | (trig == T_FALL) | (trig == T_EDGE);
  wire is_high = (trig == T_HIGH);
  wire hit = ~ago[16];
  // counting stops at 65534, or up to 254 sooner in tape time, which moves in steps
  wire far = hit & (&ago[15:8]) & (m_tape | (&ago[7:1]));
  wire ck_edge = (ck ^ ck_was) & ~ck_new;
  // a step of play went past this event, which gets levels from before that step ended
  wire passed = m_tape & t_wide & hit & (|ago[15:0]) & (is_time | (is_high & ck_was));
  reg fire0;
  always @* begin
    case (trig)
      T_NOW:   fire0 = 1'b1;
      T_P:     fire0 = hit;
      T_Q:     fire0 = hit;
      T_RISE:  fire0 = ck & ~ck_was & ~ck_new;
      T_FALL:  fire0 = ~ck & ck_was & ~ck_new;
      T_EDGE:  fire0 = ck_edge;
      T_HIGH:  fire0 = (ck & hit) | passed;
      default: fire0 = 1'b1;
    endcase
  end
  wire resync = m_sync & is_time & ck_edge & ~fire0;
  wire hold_high = is_high & ~ck & ~passed;

  // ---- sample and claims ----
  // edges read data from one clock earlier, before its sender can change
  wire raw = (is_edge | passed) ? in_was : in;
  wire bit_in = m_nrzi ? ~(raw ^ ls) : raw;
  wire [3:0] idx = m_lsb ? (n + 4'd1 - rem[3:0]) : (rem[3:0] - 4'd1);
  wire dr_bit = dr[idx];
  wire line = dv ^ m_inv_out;

  // ---- bit stuffing ----
  wire [2:0] da = ea[7:5], db = eb[7:5];
  wire a_bit = (da == 3'd1) | (da == 3'd2);
  wire b_bit = has_b & ((db == 3'd1) | (db == 3'd2));
  wire has_out = a_bit | b_bit;
  wire has_in = ea[8] | (has_b & eb[8]);
  wire samp = cur[8];
  wire [2:0] dcode = cur[7:5];
  wire is_bit = (dcode == 3'd1) | (dcode == 3'd2);
  wire first_use = has_out ? (ph ? (is_bit & ~a_bit) : is_bit) : (ph ? (samp & ~ea[8]) : samp);
  wire st_on = |m_stuff;
  wire owe = st_on & (rc == m_stuff);
  wire st_bit = m_same & ~lb;
  // a second event of a round goes on with the bit of its first one, stuffed or not
  wire again = ph & (has_out ? a_bit : ea[8]);
  wire stuffed = again ? sk : (owe & (has_out | has_in));
  wire tx_bit = stuffed ? (again ? lb : st_bit) : dr_bit;
  wire ubit = has_out ? tx_bit : bit_in;
  wire [2:0] rc_run = m_same ? ((rc != 3'd0 && ubit == lb) ? rc + 3'd1 : 3'd1)
                             : (ubit ? rc + 3'd1 : 3'd0);
  wire [2:0] rc_use = owe ? {2'b00, m_same} : rc_run;
  wire [2:0] rc_n = first_use ? (st_on ? rc_use : 3'd0) : rc;
  wire owe_n = st_on & (has_out | has_in) & (rc_n == m_stuff);
  wire sk_now = first_use ? owe : sk;
  wire bad_st = ~has_out & first_use & owe & (bit_in ^ st_bit);
  reg bad0;
  always @* begin
    case (cur[2:0])
      3'd0: bad0 = 1'b0;
      3'd1: bad0 = raw;
      3'd2: bad0 = ~raw;
      3'd3: bad0 = raw ^ line;
      3'd4: bad0 = bit_in ^ tx_bit;
      3'd5: bad0 = raw ^ ls;
      3'd6: bad0 = ~(raw ^ ls);
      default: bad0 = ~(raw ^ (passed ? ck_was : ck));
    endcase
  end

  wire bad = bad0 | bad_st;
  wire gone = guard[6] & (pinx[guard[4:0]] == guard[5]);
  wire stale = m_limit & is_edge & hit & (|ago[15:0]);  // its deadline is over, so no edge counts
  wire over = (m_limit & is_edge & hit & ~fire0) | stale;
  // same on an edge must hold all the way there
  wire moved = is_edge & (cur[2:0] == 3'd5) & (raw ^ ls);
  wire p_bad = run & (gone | over | moved | (fire0 & bad));
  wire go = run & fire0 & ~bad & ~gone & ~stale;
  assign refute = alive & (p_bad | (x_here & x_bad));
  wire live_on = refute & ~die;
  wire fell = live_on & ~solo;  // last of a family where every guess was wrong

  // ---- next position ----
  wire it_end = ph | ~has_b;
  wire [4:0] rem_n = rem - {4'd0, ~sk_now & (rem != 5'd0)};
  wire w_end = it_end & (rem_n == 5'd0) & ~owe_n;
  wire refill = ~has_out | (hs == H_OUT);
  wire last = w_end & ~(str & refill);

  // ---- count from last event, or up to next one while running ----
  wire [2:0] nt = it_end ? ea[11:9] : eb[11:9];
  wire [2:0] at = x_insn[29] ? T_NOW : x_insn[23:21];
  wire arm = x_here & x_ev;
  wire [2:0] st = arm ? at : nt;
  wire st_p = (st == T_P) | (st == T_HIGH);
  wire st_q = (st == T_Q) | (m_limit & ((st == T_RISE) | (st == T_FALL) | (st == T_EDGE)));
  wire re_q = run & resync, re_p = run & hold_high;
  wire from_now = run & (re_q | re_p | ~(is_time | is_high));
  wire use_p = re_p | (~re_q & st_p);
  wire use_q = re_q | (~re_p & st_q);
  wire next = arm | (~p_bad & ((go & ~last) | re_q | re_p));  // another event follows
  wire event_now = next | p_bad | go;
  wire due = over | (fire0 & (is_time | is_high));  // a failed claim leaves time where it was due
  wire clear = event_now & (far | (p_bad ? ~due : from_now));
  wire waits = next & ~(arm & far);  // after so long any event is overdue
  wire [15:0] wait_n = (p & {16{waits & use_p}}) | (q & {16{waits & use_q}});
  // a step of play ends at a change, so its last clock is where `high` begins to count
  wire [7:0] tick = (far & ~event_now) ? 8'd0 : (m_tape & ~(re_p & ~p_bad)) ? t_step : 8'd1;
  wire [16:0] ago_n = (ago & {17{~clear}}) - {1'b0, wait_n} + {9'd0, tick} + {16'd0, fill & fill_lag & ~far};

  // ---- drive ----
  wire [2:0] ccode = {1'b0, cur[4:3]};
  wire drv_d = go & (dcode != 3'd0);
  wire drv_c = go & ((ccode != 3'd0) | (m_diff & drv_d));
  reg lvl, rel;
  always @* begin
    rel = 1'b0;
    case (dcode)
      3'd1: lvl = m_nrzi ? (line ^ ~tx_bit) : tx_bit;
      3'd2: lvl = m_nrzi ? (line ^ tx_bit) : ~tx_bit;
      3'd3: lvl = 1'b0;
      3'd4: lvl = 1'b1;
      3'd5: begin
        lvl = 1'b1;
        rel = 1'b1;
      end
      3'd6: lvl = raw;
      default: lvl = ~line;
    endcase
  end
  wire c_auto = m_diff & (ccode == 3'd0);
  wire c_lvl = c_auto ? ~lvl : (ccode != 3'd1);
  wire c_rel = c_auto ? rel : (ccode == 3'd3);
  wire dv_n = drv_d ? (lvl ^ m_inv_out) : dv;
  wire doe_n = drv_d ? ~(rel | (m_od & (lvl ^ m_inv_out))) : doe;
  wire cv_n = drv_c ? (c_lvl ^ m_inv_ck) : cv;
  wire coe_n = drv_c ? ~(c_rel | (m_od & (c_lvl ^ m_inv_ck))) : coe;

  // only a lone survivor in real time reaches a wire, others stay pending
  assign dw = alive & act & (drv_d | dd);
  assign dw_val = dv_n;
  assign dw_oe = doe_n;
  assign dw_idx = pins[14:10];
  assign cw = alive & act & (drv_c | cd);
  assign cw_val = cv_n;
  assign cw_oe = coe_n;
  assign cw_idx = pins[9:5];

  // ---- blocked or ready ----
  reg wake;
  always @* begin
    case (w)
      W_PORT:  wake = ~run | rf;
      W_IN:    wake = (hs == H_IN) | rf;
      W_EMPTY: wake = (hs == H_EMPTY) | ((hs == H_IN) & ~run) | rf;
      W_SOLO:  wake = wch[0] ? act : solo;
      W_SOME:  wake = (q_in & (q_at == wch)) | (rf & str);  // look once more after a failed stream
      W_ROOM:  wake = q_out & (q_at == wch);
      W_SLOT:  wake = freed;
      default: wake = 1'b0;
    endcase
  end
  assign elig = alive & (w == W_NONE);
  assign run_o = run;
  assign rf_o = rf;
  assign tape_o = m_tape;
  // older pin changes go out before a `pin`, which runs even if another listener has stopped tape since
  assign pin_ok = woke | (act & ~dd & ~cd);
  // tape time runs only while a listener listens, or waits for others
  wire behind = str & (hs == H_IN) & (w == W_NONE);  // a stream has a word it cannot hand over
  assign hold = (alive | fill) & m_tape & ((~run & ~w[2]) | (w == W_ROOM) | behind);
  assign hs_o = hs;

  wire deliver = go & w_end & has_in;
  wire [15:0] dr_mask = 16'd1 << idx;
  wire [15:0] dr_n = (samp & ~sk_now & (rem != 5'd0)) ?
                     ((dr & ~dr_mask) | (dr_mask & {16{bit_in}})) : dr;
  wire [15:0] word = (hs == H_OUT) ? hr : 16'd0;  // next one to match, send or fill

  // next level of each register
  reg alive_d;
  reg fill_d;
  reg [ 3:0] root_d;
  reg late_d;
  reg run_d;
  reg str_d;
  reg ph_d;
  reg first_d;
  reg sk_d;
  reg rf_d;
  reg [ 3:0] n_d;
  reg [ 4:0] rem_d;
  reg [ 2:0] w_d;
  reg [ 2:0] wch_d;
  reg woke_d;
  reg [ 6:0] guard_d;
  reg [ 1:0] hs_d;
  reg ls_d;
  reg lb_d;
  reg dv_d;
  reg doe_d;
  reg cv_d;
  reg coe_d;
  reg dd_d;
  reg cd_d;
  reg wv_d;
  reg [ 2:0] rc_d;
  reg ckd_d;
  reg ind_d;
  reg seen_d;
  reg swap_d;
  reg [ 8:0] pc_d;
  reg [11:0] ea_d;
  reg [11:0] eb_d;
  reg [15:0] dr_d;
  reg [15:0] x_d;
  reg [15:0] y_d;
  reg [15:0] z_d;
  reg [15:0] p_d;
  reg [15:0] q_d;
  reg [15:0] hr_d;
  reg [14:0] pins_d;
  reg [ 8:0] h_d;
  reg [13:0] mode_d;
  reg [16:0] ago_d;
  always @* begin
    alive_d = alive;
    fill_d = fill;
    root_d = root;
    late_d = late;
    run_d = run;
    str_d = str;
    ph_d = ph;
    first_d = first;
    sk_d = sk;
    rf_d = rf;
    n_d = n;
    rem_d = rem;
    w_d = w;
    wch_d = wch;
    woke_d = woke;
    guard_d = guard;
    hs_d = hs;
    ls_d = ls;
    lb_d = lb;
    dv_d = dv;
    doe_d = doe;
    cv_d = cv;
    coe_d = coe;
    dd_d = dd;
    cd_d = cd;
    wv_d = wv;
    rc_d = rc;
    ckd_d = ckd;
    ind_d = ind;
    seen_d = seen;
    swap_d = swap;
    pc_d = pc;
    ea_d = ea;
    eb_d = eb;
    dr_d = dr;
    x_d = x;
    y_d = y;
    z_d = z;
    p_d = p;
    q_d = q;
    hr_d = hr;
    pins_d = pins;
    h_d = h;
    mode_d = mode;
    ago_d = ago;

    if (load) begin
      alive_d = load_fresh;
      fill_d = ~load_fresh;
      root_d = load_root;
      pc_d = load_pc;
      late_d = 1'b0;
      {run_d, str_d, ph_d, first_d, sk_d, rf_d} = 6'd0;
      w_d = W_NONE;
      woke_d = 1'b0;
      x_d = {12'd0, load_x};
      ago_d = 17'd0;
      pins_d = 15'h7fff;
      mode_d = {load_tape, 13'd0};
      guard_d = 7'd0;
      hs_d = H_EMPTY;
      {ls_d, lb_d, dv_d, doe_d, cv_d, coe_d, dd_d, cd_d, wv_d} = 9'd0;
      seen_d = load_seen & ~load_fresh & ~t_moves & ~t_back;
      rc_d = 3'd0;
    end else begin
      ckd_d = ck;
      ind_d = in;
      swap_d = wb_en & ((wb_dst == 4'd8) | (wb_dst == 4'd9));
      seen_d = t_back ? run : ~t_moves & (seen | run);
      ago_d = ago_n;

      // registers
      if (wb_en) begin
        case (wb_dst)
          4'd0: x_d = wb_data;
          4'd1: y_d = wb_data;
          4'd2: z_d = wb_data;
          4'd3: p_d = wb_data;
          4'd4: q_d = wb_data;
          4'd7: h_d = wb_data[8:0];
          4'd8: pins_d = wb_data[14:0];
          4'd9: mode_d = wb_data[13:0];
          4'd10: guard_d = wb_data[6:0];
          default: ;
        endcase
      end
      if (wb_yen) y_d = wb_y;

      // word register, shared by both directions
      if (x_take) hs_d = H_EMPTY;
      if (wb_en && wb_dst == 4'd5) begin
        hr_d = wb_data;
        hs_d = H_OUT;
      end
      if (arm) begin
        dr_d = word;
        if (hs == H_OUT) hs_d = H_EMPTY;
      end

      // port
      if (arm) begin
        run_d = 1'b1;
        first_d = x_insn[29];
        str_d = x_insn[28];
        n_d = x_insn[27:24];
        rem_d = {1'b0, x_insn[27:24]} + 5'd1;
        ea_d = x_insn[23:12];
        eb_d = x_insn[11:0];
        ph_d = 1'b0;
        sk_d = 1'b0;
      end else if (p_bad) begin
        run_d = 1'b0;
      end else if (go) begin
        first_d = 1'b0;
        ph_d = ~it_end;
        sk_d = it_end ? 1'b0 : sk_now;
        rc_d = rc_n;
        if (first_use & st_on) lb_d = ubit;
        if (samp) ls_d = raw;
        dr_d = dr_n;
        if (it_end) rem_d = rem_n;
        if (w_end) begin
          if (last) run_d = 1'b0;
          rem_d = {1'b0, n} + 5'd1;
          dr_d = word;
          if (has_in) hr_d = dr_n;
          if (has_in) hs_d = H_IN;
          else if (hs == H_OUT) hs_d = H_EMPTY;
        end
      end
      // an event on this clock still counts its bit
      if (x_here & x_idle) begin
        run_d = 1'b0;
        hs_d  = H_EMPTY;
      end
      if (run & resync & ~p_bad) ph_d = has_b;

      {dv_d, doe_d, cv_d, coe_d} = {fell ? wv : dv_n, doe_n, cv_n, coe_n};
      if (dw) wv_d = dv_n;
      dd_d = (dd | drv_d) & ~act & ~fell;
      cd_d = (cd | drv_c) & ~act & ~fell;
      if (wb_en && wb_dst == 4'd9) rc_d = 3'd0;

      if (run & fire0 & ~gone & is_time & ~m_tape & (|ago)) late_d = 1'b1;  // even if its claim fails
      if (deliver & (hs == H_IN) & ~x_take) late_d = 1'b1;
      if (wb_en & (wb_dst == 4'd5) & (deliver | ((hs == H_IN) & ~wb_over))) late_d = 1'b1;

      // flow
      if (x_here) begin
        if (~x_wait) pc_d = x_pc;
        w_d = x_wait ? x_kind : ((x_ev & ~x_insn[28]) ? W_PORT : W_NONE);
        wch_d = x_ch;
        woke_d = 1'b0;
        if (x_toh) begin
          pc_d = h;
          rf_d = 1'b0;
        end
      end else if (wake) begin
        w_d = W_NONE;
        woke_d = (w == W_SOLO) & wch[0];
        if (rf) str_d = 1'b0;
      end
      if (x_here & x_idle) rf_d = 1'b0;
      if (live_on) begin
        if (p_bad & str & ~(x_here & x_bad)) rf_d = ~(x_here & x_idle);
        else pc_d = h;
      end

      // what else a copy gets beside some registers, and it starts with its last pair
      if (fill & wb_en) begin
        case (wb_dst)
          4'd8: ago_d = {wb_data[15], wb_y};
          4'd7: guard_d = wb_data[15:9];
          4'd9: begin
            {wv_d, hs_d, ls_d, lb_d, dv_d, doe_d, cv_d, coe_d, dd_d, cd_d, rc_d} = wb_y[13:0];
            alive_d = 1'b1;
            fill_d  = 1'b0;
          end
          default: ;
        endcase
      end

      if (die | (x_here & x_halt)) begin
        alive_d = 1'b0;
        fill_d  = 1'b0;
        run_d   = 1'b0;
      end
    end
  end

  // a slot without a thread rests, and its clock with it, only a count from its last event goes on to its end
  wire awake = alive | run | fill | sent | near | wb_en | wb_yen;
  gated #(
      .W(63),
      .FIRST({1'b0, 1'b0, ID, 9'd0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 4'd0, 5'd0, W_NONE, 3'd0, 1'b0, 7'd0, H_EMPTY, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 3'd0, 1'b0, 1'b0, 1'b0, 1'b0})
  ) u_small (
      .clk  (clk),
      .rst_n(rst_n),
      .en   (awake),
      .d    ({alive_d, fill_d, root_d, pc_d, late_d, run_d, str_d, ph_d, first_d, sk_d, rf_d, n_d, rem_d, w_d, wch_d, woke_d, guard_d, hs_d, ls_d, lb_d, dv_d, doe_d, cv_d, coe_d, dd_d, cd_d, wv_d, rc_d, ckd_d, ind_d, seen_d, swap_d}),
      .q    ({alive, fill, root, pc, late, run, str, ph, first, sk, rf, n, rem, w, wch, woke, guard, hs, ls, lb, dv, doe, cv, coe, dd, cd, wv, rc, ckd, ind, seen, swap})
  );
  gated #(
      .W(17),
      .FIRST(17'd0)
  ) u_ago (
      .clk  (clk),
      .rst_n(rst_n),
      .en   (awake | ~far),
      .d    (ago_d),
      .q    (ago)
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ea <= 12'd0;
      eb <= 12'd0;
      dr <= 16'd0;
      x <= 16'd0;
      y <= 16'd0;
      z <= 16'd0;
      p <= 16'd0;
      q <= 16'd0;
      hr <= 16'd0;
      pins <= 15'h7fff;
      h <= 9'd0;
      mode <= 14'd0;
    end else begin
      ea <= ea_d;
      eb <= eb_d;
      dr <= dr_d;
      x <= x_d;
      y <= y_d;
      z <= z_d;
      p <= p_d;
      q <= q_d;
      hr <= hr_d;
      pins <= pins_d;
      h <= h_d;
      mode <= mode_d;
    end
  end

`ifdef FORMAL
`include "thread_props.svh"
`endif

endmodule

// registers behind one clock gate, kept as they are since a tool would split them by enables of their own
(* keep_hierarchy *)
module gated #(
    parameter W = 8,
    parameter [W-1:0] FIRST = 0
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         en,
    input  wire [W-1:0] d,
    output reg  [W-1:0] q
);

  always @(posedge clk or negedge rst_n)
    if (!rst_n) q <= FIRST;
    else if (en) q <= d;

endmodule
