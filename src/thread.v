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
    input  wire         load,
    input  wire         load_fresh,
    input  wire [  3:0] load_x,
    input  wire [  3:0] load_root,
    input  wire [  8:0] load_pc,
    input  wire         load_tape,
    input  wire         load_seen,
    output reg          fill,       // registers of a copy still arrive, two at a time
    input  wire         fill_lag,   // add a clock that passed on their way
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
    output reg        alive,
    output reg  [3:0] root,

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
    output reg  [ 8:0] pc,
    output wire        run_o,
    output wire        rf_o,
    output wire        hold,     // busy between ports, so tape must stop
    output wire        tape_o,
    output wire        pin_ok,   // a `pin` may run
    output wire [ 1:0] hs_o,
    output reg         late,
    output reg         seen,     // a burst has looked at tape since its last step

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
  reg [ 6:0] guard;
  reg [16:0] ago;  // clocks since last event, below 0 until next one is due
  reg [ 1:0] hs;
  reg ls, lb, dv, doe, cv, coe, dd, cd;
  reg wv;  // level `out` got last, while `dv` may still be pending
  reg [2:0] rc;

  assign ctx = {y, z, p, q, hr, h, pins, mode, guard, ago, wv, hs, ls, lb, dv, doe, cv, coe, dd, cd, rc, x};

  // ---- port state ----
  reg run, str, ph, first, sk, rf;
  reg ckd, ind;  // levels one clock ago
  reg swap;      // `pins` or `mode` is new on this clock
  reg [ 3:0] n;
  reg [ 4:0] rem;
  reg [11:0] ea, eb;
  reg [15:0] dr;
  reg [2:0] w, wch;
  reg woke;  // real time came for a blocked `pin`, which has not run yet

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
  wire event_now = arm | (run & (fire0 | gone | over | moved | resync | hold_high));  // good or bad
  wire due = over | (fire0 & (is_time | is_high));  // a failed claim leaves time where it was due
  wire clear = event_now & (far | (p_bad ? ~due : from_now));
  wire waits = next & ~(arm & far);  // after so long any event is overdue
  // three sums count at once, and a late choice takes one of them
  wire [7:0] step = m_tape ? t_step : 8'd1;
  wire inc = fill & fill_lag & ~far;
  wire [8:0] fresh = {1'b0, step} + {8'd0, inc};
  wire [8:0] more_l = {1'b0, ago[7:0]} + {1'b0, step} + {8'd0, inc}, more_h = ago[16:8] + 9'd1;
  wire [16:0] more = {more_l[8] ? more_h : ago[16:8], more_l[7:0]};
  // ago or 0, less p or q, plus a step, in three parts that get their carry last
  // a step of play ends at a change, so its last clock is where `high` begins to count
  wire [16:0] base = ago & {17{~(far | from_now)}};
  wire [16:0] less = {1'b1, ~((p & {16{use_p}}) | (q & {16{use_q}}))};
  wire [16:0] tick = {9'd0, re_p ? 8'd1 : step};
  wire [16:0] bits = base ^ less ^ tick;
  wire [16:0] twos = {(base[15:0] & less[15:0]) | (base[15:0] & tick[15:0]) | (less[15:0] & tick[15:0]), 1'b1};
  wire [6:0] sum_l = {1'b0, bits[5:0]} + {1'b0, twos[5:0]} + {6'd0, inc};
  wire [6:0] sum_m = {1'b0, bits[11:6]} + {1'b0, twos[11:6]};
  wire [4:0] sum_h = bits[16:12] + twos[16:12];
  wire carry_h = sum_m[6] | (&sum_m[5:0] & sum_l[6]);
  wire [16:0] ago_w = {sum_h + {4'd0, carry_h}, sum_m[5:0] + {5'd0, sum_l[6]}, sum_l[5:0]};
  wire [16:0] ago_n = waits ? ago_w : clear ? {8'd0, fresh} : (far & ~event_now) ? ago : more;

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

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      alive <= 1'b0;
      fill <= 1'b0;
      root <= ID;
      pc <= 9'd0;
      late <= 1'b0;
      {run, str, ph, first, sk, rf} <= 6'd0;
      n <= 4'd0;
      rem <= 5'd0;
      ea <= 12'd0;
      eb <= 12'd0;
      dr <= 16'd0;
      w <= W_NONE;
      wch <= 3'd0;
      woke <= 1'b0;
      {x, y, z, p, q, hr} <= 96'd0;
      pins <= 15'h7fff;
      h <= 9'd0;
      mode <= 14'd0;
      guard <= 7'd0;
      ago <= 17'd0;
      hs <= H_EMPTY;
      {ls, lb, dv, doe, cv, coe, dd, cd, wv, ckd, ind, seen, swap} <= 13'd0;
      rc <= 3'd0;
    end else if (load) begin
      alive <= load_fresh;
      fill <= ~load_fresh;
      root <= load_root;
      pc <= load_pc;
      late <= 1'b0;
      {run, str, ph, first, sk, rf} <= 6'd0;
      w <= W_NONE;
      woke <= 1'b0;
      x <= {12'd0, load_x};
      ago <= 17'd0;
      pins <= 15'h7fff;
      mode <= {load_tape, 13'd0};
      guard <= 7'd0;
      hs <= H_EMPTY;
      {ls, lb, dv, doe, cv, coe, dd, cd, wv} <= 9'd0;
      seen <= load_seen & ~load_fresh & ~t_moves & ~t_back;
      rc <= 3'd0;
    end else begin
      ckd <= ck;
      ind <= in;
      swap <= wb_en & ((wb_dst == 4'd8) | (wb_dst == 4'd9));
      seen <= t_back ? run : ~t_moves & (seen | run);
      ago <= ago_n;

      // registers
      if (wb_en) begin
        case (wb_dst)
          4'd0: x <= wb_data;
          4'd1: y <= wb_data;
          4'd2: z <= wb_data;
          4'd3: p <= wb_data;
          4'd4: q <= wb_data;
          4'd7: h <= wb_data[8:0];
          4'd8: pins <= wb_data[14:0];
          4'd9: mode <= wb_data[13:0];
          4'd10: guard <= wb_data[6:0];
          default: ;
        endcase
      end
      if (wb_yen) y <= wb_y;

      // word register, shared by both directions
      if (x_take) hs <= H_EMPTY;
      if (wb_en && wb_dst == 4'd5) begin
        hr <= wb_data;
        hs <= H_OUT;
      end
      if (arm) begin
        dr <= word;
        if (hs == H_OUT) hs <= H_EMPTY;
      end

      // port
      if (arm) begin
        run <= 1'b1;
        first <= x_insn[29];
        str <= x_insn[28];
        n <= x_insn[27:24];
        rem <= {1'b0, x_insn[27:24]} + 5'd1;
        ea <= x_insn[23:12];
        eb <= x_insn[11:0];
        ph <= 1'b0;
        sk <= 1'b0;
      end else if (p_bad) begin
        run <= 1'b0;
      end else if (go) begin
        first <= 1'b0;
        ph <= ~it_end;
        sk <= it_end ? 1'b0 : sk_now;
        rc <= rc_n;
        if (first_use & st_on) lb <= ubit;
        if (samp) ls <= raw;
        dr <= dr_n;
        if (it_end) rem <= rem_n;
        if (w_end) begin
          if (last) run <= 1'b0;
          rem <= {1'b0, n} + 5'd1;
          dr <= word;
          if (has_in) hr <= dr_n;
          if (has_in) hs <= H_IN;
          else if (hs == H_OUT) hs <= H_EMPTY;
        end
      end
      // an event on this clock still counts its bit
      if (x_here & x_idle) begin
        run <= 1'b0;
        hs  <= H_EMPTY;
      end
      if (run & resync & ~p_bad) ph <= has_b;

      {dv, doe, cv, coe} <= {fell ? wv : dv_n, doe_n, cv_n, coe_n};
      if (dw) wv <= dv_n;
      dd <= (dd | drv_d) & ~act & ~fell;
      cd <= (cd | drv_c) & ~act & ~fell;
      if (wb_en && wb_dst == 4'd9) rc <= 3'd0;

      if (run & fire0 & ~gone & is_time & ~m_tape & (|ago)) late <= 1'b1;  // even if its claim fails
      if (deliver & (hs == H_IN) & ~x_take) late <= 1'b1;
      if (wb_en & (wb_dst == 4'd5) & (deliver | ((hs == H_IN) & ~wb_over))) late <= 1'b1;

      // flow
      if (x_here) begin
        if (~x_wait) pc <= x_pc;
        w <= x_wait ? x_kind : ((x_ev & ~x_insn[28]) ? W_PORT : W_NONE);
        wch <= x_ch;
        woke <= 1'b0;
        if (x_toh) begin
          pc <= h;
          rf <= 1'b0;
        end
      end else if (wake) begin
        w <= W_NONE;
        woke <= (w == W_SOLO) & wch[0];
        if (rf) str <= 1'b0;
      end
      if (x_here & x_idle) rf <= 1'b0;
      if (live_on) begin
        if (p_bad & str & ~(x_here & x_bad)) rf <= ~(x_here & x_idle);
        else pc <= h;
      end

      // what else a copy gets beside some registers, and it starts with its last pair
      if (fill & wb_en) begin
        case (wb_dst)
          4'd8: ago <= {wb_data[15], wb_y};
          4'd7: guard <= wb_data[15:9];
          4'd9: begin
            {wv, hs, ls, lb, dv, doe, cv, coe, dd, cd, rc} <= wb_y[13:0];
            alive <= 1'b1;
            fill  <= 1'b0;
          end
          default: ;
        endcase
      end

      if (die | (x_here & x_halt)) begin
        alive <= 1'b0;
        fill  <= 1'b0;
        run   <= 1'b0;
      end
    end
  end

`ifdef FORMAL
`include "thread_props.svh"
`endif

endmodule
