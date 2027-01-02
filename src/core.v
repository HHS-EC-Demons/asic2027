/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// one shared pipeline for all threads, one instruction in flight per thread
//   s pick a ready thread    d read its registers    x execute    m write back
module core #(
    parameter N = 16
) (
    input wire clk,
    input wire rst_n,
    input wire [15:0] pad_in,  // settled levels, uio low and ui high

    output wire [23:0] out_val,
    output wire [23:0] out_oe,
    output reg         irq,

    // host requests, held until ack
    input  wire        h_imem,
    input  wire        h_dmem_rd,
    input  wire        h_dmem_wr,
    input  wire        h_push,
    input  wire        h_pull,
    input  wire        h_start,
    input  wire        h_stop,
    input  wire        h_reg,
    input  wire        h_poly,
    input  wire        h_irq_clr,
    input  wire [ 9:0] h_addr,
    input  wire [ 3:0] h_id,
    input  wire [15:0] h_wdata,
    output wire        h_ack,
    output wire        h_took,
    output reg         h_done,
    output reg         h_valid,
    output reg  [15:0] h_rdata,

    output reg  [15:0] s_alive,
    output reg  [15:0] s_solo,
    output reg  [15:0] s_late,
    output wire [ 7:0] s_some,
    output wire [ 7:0] s_room,
    output wire [11:0] s_tape
);

  localparam CW = 172;
  genvar g;
  integer i, j;

  reg [15:0] now;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) now <= 16'd0;
    else now <= now + 16'd1;

  wire [15:0] tn;
  wire [7:0] t_step;
  wire [3:0] tl, t_was;
  wire t_live, t_ok, t_moves, t_wide, t_other;
  wire [23:0] pin = {tl, out_val[19:16] | ~out_oe[19:16], pad_in};

  // ---- thread slots ----
  wire [N-1:0] alive, solo, refute, die, elig, run, rf, late, seen, hold, taped, pin_ok;
  wire [N-1:0] act = solo & (~taped | {N{t_live}});
  wire [N*4-1:0] roots;
  wire [N*2-1:0] hs;
  wire [N*9-1:0] pcs;
  wire [N*CW-1:0] ctxs;
  wire [N-1:0] dw, dw_val, dw_oe, cw, cw_val, cw_oe;
  wire [N*5-1:0] dw_idx, cw_idx;
  always @* begin
    {s_alive, s_solo, s_late} = 48'd0;
    s_alive[N-1:0] = alive;
    s_solo[N-1:0] = solo & alive;
    s_late[N-1:0] = late;
  end

  wire [N-1:0] load;
  wire [N-1:0] fill;     // slots taken by a copy still on its way
  wire load_fresh, load_tape, fill_lag;
  wire [N*4-1:0] f_idx;
  wire [3:0] load_root;
  wire [8:0] load_pc;

  // ---- execute stage registers ----
  reg x_v, x_host, x_copy, x_io, x_iok;
  reg [3:0] x_tid;
  reg [8:0] x_pc;
  reg [31:0] x_insn;
  reg [15:0] x_a, x_b, x_cx, x_cy;
  // what x_insn asks for, known one clock sooner
  reg x_port;      // a free port or no failed one
  reg x_lone;      // no rival
  reg x_out;       // room in `io`
  reg x_more;      // free slots
  reg [4:0] x_n;   // this many, with its own
  reg [N-1:0] x_at;  // one bit for each slot, its thread has an instruction here

  wire x_live = |(x_at & alive);
  wire x_wait, x_toh, x_ok, x_bad;
  wire [2:0] x_kind, x_ch;
  reg [8:0] x_pcn;

  // ---- write back registers ----
  reg m_v, m_yv, m_mem, m_host, m_copy;
  reg [3:0] m_tid, m_dst;
  reg [15:0] m_res, m_y;
  wire [15:0] dm_q;
  wire [15:0] wb = m_mem ? dm_q : m_res;

  reg m_over;  // `io` held a word already as this one was on its way
  wire x_ev, x_idle, x_halt;
  wire x_back;  // play goes back

  reg q_in, q_out;  // a word went in or out on last clock
  reg [2:0] q_at;
  reg [4:0] spare;  // most copies a fork could make one clock ago, too high only after a slot was taken
  reg freed;  // `spare` has just grown
  wire [4:0] f_n;

  generate
    for (g = 0; g < N; g = g + 1) begin : slot
      wire mine = m_copy ? fill[g] : (m_tid == g[3:0]);  // all copies fill at once
      wire here = x_at[g] & alive[g];  // same as x_live, but sooner
      thread #(
          .ID(g[3:0])
      ) t (
          .clk       (clk),
          .rst_n     (rst_n),
          .pin       (pin),
          .t_step    (t_step),
          .t_moves   (t_moves),
          .t_other   (t_other),
          .t_back    (x_back),
          .t_wide    (t_wide),
          .t_was     (t_was),
          .act       (act[g]),
          .load      (load[g]),
          .load_fresh(load_fresh),
          .load_x    (load_fresh ? 4'd0 : f_idx[g*4+:4]),
          .load_root (load_root),
          .load_pc   (load_pc),
          .load_tape (load_tape),
          .load_seen (seen[x_tid]),
          .fill      (fill[g]),
          .fill_lag  (fill_lag),
          .ctx       (ctxs[g*CW+:CW]),
          .x_here    (here),
          .x_wait    (x_wait),
          .x_kind    (x_kind),
          .x_ch      (x_ch),
          .x_pc      (x_pcn),
          .x_toh     (x_toh),
          .x_ev      (x_ev),
          .x_insn    (x_insn[29:0]),
          .x_take    (here & x_ok & x_io),
          .x_idle    (x_idle),
          .x_halt    (x_halt),
          .x_bad     (x_bad),
          .wb_en     (m_v & mine),
          .wb_dst    (m_dst),
          .wb_data   (wb),
          .wb_over   (m_over),
          .wb_yen    (m_yv & mine),
          .wb_y      (m_y),
          .die       (die[g]),
          .solo      (solo[g]),
          .refute    (refute[g]),
          .alive     (alive[g]),
          .root      (roots[g*4+:4]),
          .q_in      (q_in),
          .q_out     (q_out),
          .q_at      (q_at),
          .freed     (freed),
`ifdef FORMAL
          .q_some    (s_some),
          .q_room    (s_room),
          .spare     (spare),
          .f_n       (f_n),
`endif
          .elig      (elig[g]),
          .pc        (pcs[g*9+:9]),
          .run_o     (run[g]),
          .rf_o      (rf[g]),
          .hold      (hold[g]),
          .tape_o    (taped[g]),
          .pin_ok    (pin_ok[g]),
          .hs_o      (hs[g*2+:2]),
          .late      (late[g]),
          .seen      (seen[g]),
          .dw        (dw[g]),
          .dw_val    (dw_val[g]),
          .dw_oe     (dw_oe[g]),
          .dw_idx    (dw_idx[g*5+:5]),
          .cw        (cw[g]),
          .cw_val    (cw_val[g]),
          .cw_oe     (cw_oe[g]),
          .cw_idx    (cw_idx[g*5+:5])
      );
    end
  endgenerate

  // ---- pick a thread, round robin ----
  reg [3:0] last_tid;
  reg d_v, d_host, d_copy;
  reg [3:0] d_tid, d_hreg;
  // a copy sends registers of its parent down this pipeline, two at a time
  reg [2:0] cp;        // pair to send next, 0 once all 7 have left
  reg busy;            // until last pair has arrived
  reg turn;            // last clock was not for a copy
  reg [3:0] from_tid;  // parent
  reg from_spawn;      // which keeps its pending pin changes, as if a new thread saw these go out, while rivals share these
  wire sending = |cp;
  reg [8:0] d_pc;
  reg [15:0] want, after, from;
  reg [7:0] s8;
  reg [3:0] s4;
  reg [1:0] s2;
  reg [3:0] s_tid;
  wire s_any = |want;
  always @* begin
    want = 16'd0;
    for (i = 0; i < N; i = i + 1)
      want[i] = elig[i] & ~(d_v & ~d_copy & (d_tid == i[3:0])) & ~(x_v & ~x_copy & (x_tid == i[3:0])) &
                ~(sending & (from_tid == i[3:0]));
    after = want & (16'hfffe << last_tid);
    from = (|after) ? after : want;
    // lowest one, by halves
    s_tid[3] = ~|from[7:0];
    s8 = s_tid[3] ? from[15:8] : from[7:0];
    s_tid[2] = ~|s8[3:0];
    s4 = s_tid[2] ? s8[7:4] : s8[3:0];
    s_tid[1] = ~|s4[1:0];
    s2 = s_tid[1] ? s4[3:2] : s4[1:0];
    s_tid[0] = ~s2[0];
  end
  // a copy takes clocks no thread can use, or every other one
  wire c_go = sending & (turn | ~s_any);
  // threads go first at data memory, but a host that had to stand back gets it within 3 clocks
  reg h_waits;
  wire s_go = s_any & ~h_imem & ~h_reg & ~c_go & ~h_waits;
  wire h_rgo = h_reg & ~c_go;
  wire [3:0] h_slot = ({1'b0, h_id} < N[4:0]) ? h_id : 4'd0;
  wire [8:0] s_pc = pcs[s_tid*9+:9];

  wire [31:0] im_q;
  imem u_imem (
      .clk (clk),
      .en  (h_imem | s_go),
      .we  (h_imem),
      .hi  (h_addr[0]),
      .addr(h_imem ? h_addr[9:1] : s_pc),
      .din (h_wdata),
      .dout(im_q)
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      last_tid <= 4'd0;
      d_v <= 1'b0;
      d_host <= 1'b0;
      d_copy <= 1'b0;
      d_tid <= 4'd0;
      d_hreg <= 4'd0;
      d_pc <= 9'd0;
    end else begin
      d_v <= (s_go & ~die[s_tid]) | h_rgo | c_go;
      d_host <= h_rgo | c_go;
      d_copy <= c_go;
      d_hreg <= c_go ? {1'b0, cp} : h_addr[3:0];
      if (c_go) begin
        d_tid <= from_tid;
      end else if (h_rgo) begin
        d_tid <= h_slot;
        d_pc  <= pcs[h_slot*9+:9];
      end else if (s_go) begin
        d_tid <= s_tid;
        d_pc <= s_pc;
        last_tid <= s_tid;
      end
    end
  end

  // ---- read registers ----
  // pairs are pins and time, z and y, p, q, hr, h and guard, mode and state
  wire [2:0] pr = d_hreg[2:0];
  wire [3:0] pr_dst = (pr == 3'd1) ? 4'd8 : (pr == 3'd6) ? 4'd7 : (pr == 3'd7) ? 4'd9 : {1'b0, pr};
  wire [3:0] pr_src = (pr == 3'd1) ? 4'd6 : (pr == 3'd2) ? 4'd1 : (pr == 3'd7) ? 4'd11 : 4'd15;
  wire [31:0] d_insn = d_copy ? {2'b01, 4'd0, 1'b0, pr_dst, pr_src, 14'd0, pr} :
                       d_host ? {2'b01, 4'd4, 1'b1, 4'd0, d_hreg, 17'd0} : im_q;
  wire [15:0] c_x, c_y, c_z, c_p, c_q, c_hr;
  wire [8:0] c_h;
  wire [14:0] c_pins;
  wire [13:0] c_mode;
  wire [6:0] c_guard;
  wire [16:0] c_ago;
  wire [13:0] c_state;
  assign {c_y, c_z, c_p, c_q, c_hr, c_h, c_pins, c_mode, c_guard, c_ago, c_state, c_x} = ctxs[d_tid*CW+:CW];
  wire [15:0] c_t = (taped[d_tid] ? tn : now) - c_ago[15:0];  // time of last event
  wire [1:0] d_hs = hs[d_tid*2+:2];
  wire d_alu = (d_insn[31:30] == 2'b01);
  wire d_br = (d_insn[31:30] == 2'b10);
  wire d_ls = d_alu & ((d_insn[29:26] == 4'd11) | (d_insn[29:26] == 4'd12));
  wire d_breg = d_alu & ~d_insn[25] & ~d_ls;
  wire [3:0] d_as = d_insn[20:17];
  wire [3:0] d_fn = d_insn[29:26];
  wire d_sys = (d_insn[31:30] == 2'b11);
  wire d_st = d_alu & (d_fn == 4'd12);
  wire d_fork = d_sys & (d_fn == 4'd1), d_spawn = d_sys & (d_fn == 4'd7), d_sync = d_sys & (d_fn == 4'd12);
  wire d_pull = d_sys & (d_fn == 4'd5), d_jal = d_sys & (d_fn == 4'd9);
  wire d_shown = (d_fn == 4'd3) | (d_fn == 4'd4) | (d_fn == 4'd5) | (d_fn == 4'd6) | (d_fn == 4'd7) | (d_fn == 4'd10) | (d_fn == 4'd13);
  wire d_dec = d_br & ~d_insn[29] & (d_insn[28:26] == 3'd6);
  reg [15:0] d_a, d_b;
  always @* begin
    case (d_as)
      4'd0: d_a = c_x;
      4'd1: d_a = c_y;
      4'd2: d_a = c_z;
      4'd3: d_a = c_p;
      4'd4: d_a = c_q;
      4'd5: d_a = c_hr;
      4'd6: d_a = d_copy ? c_ago[15:0] : c_t;
      4'd8: d_a = pad_in;
      4'd11: d_a = d_copy ? {2'd0, from_spawn ? c_state[8] : c_state[13], c_state[12:5],
                            c_state[4:3] & {2{~from_spawn}}, c_state[2:0]} : {12'd0, d_tid};
      4'd12: d_a = {11'd0, solo[d_tid], late[d_tid], run[d_tid], d_hs};
      4'd13: d_a = {7'd0, d_pc};
      4'd14: d_a = now;
      default: d_a = 16'd0;
    endcase
    if (d_br) d_b = (d_insn[28:26] == 3'd6) ? 16'd1 : {3'd0, d_insn[25:21], d_insn[16:9]};
    else if (d_ls) d_b = d_insn[16] ? c_z : 16'd0;
    else if (d_breg)
      case (d_insn[2:0])
        3'd0: d_b = c_x;
        3'd1: d_b = d_copy ? {c_ago[16], c_pins} : c_y;
        3'd2: d_b = c_z;
        3'd3: d_b = c_p;
        3'd4: d_b = c_q;
        3'd5: d_b = c_hr;
        3'd6: d_b = {c_guard, c_h};
        default: d_b = {2'd0, c_mode};
      endcase
    else d_b = d_insn[15:0];
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      {x_v, x_host, x_copy, x_io, x_iok} <= 5'd0;
      x_tid <= 4'd0;
      x_pc <= 9'd0;
      x_insn <= 32'd0;
      {x_a, x_b, x_cx, x_cy} <= 64'd0;
      {x_port, x_lone, x_out, x_more, x_n} <= {4'b1000, 5'd2};
      x_at <= {N{1'b0}};
    end else begin
      x_v <= d_v & (d_host | ~die[d_tid]);
      x_host <= d_host;
      x_at <= {N{d_v & ~d_host}} & ~die & ({{(N - 1) {1'b0}}, 1'b1} << d_tid);
      x_copy <= d_copy;
      if (d_v) begin
        x_tid <= d_tid;
        x_pc <= d_pc;
        x_insn <= d_insn;
        x_a <= d_a;
        x_b <= d_b;
        x_cx <= c_x;
        x_cy <= c_y;
        x_io <= (d_insn[31:30] != 2'b00) & ((d_as == 4'd5) | (d_breg & (d_insn[2:0] == 3'd5)));
        x_iok <= (d_hs == 2'd2);
        x_port <= (d_insn[31:30] == 2'b00) | d_fork | d_spawn | d_sync;
        x_lone <= (d_st & ~d_insn[9]) | (d_sys & d_shown);
        x_out <= (((d_alu & ~d_st) | d_pull | d_jal) & (d_insn[24:21] == 4'd5)) | (d_dec & (d_as == 4'd5));
        x_more <= d_fork | d_spawn;
        x_n <= d_fork ? d_insn[4:0] : 5'd2;
      end
    end
  end

  // ---- execute ----
  wire [1:0] op = x_insn[31:30];
  wire [3:0] fn = x_insn[29:26];
  wire is_ev = (op == 2'b00), is_alu = (op == 2'b01), is_br = (op == 2'b10), is_sys = (op == 2'b11);
  wire is_ld = is_alu & (fn == 4'd11), is_st = is_alu & (fn == 4'd12);
  wire is_crc = is_alu & (fn == 4'd10);
  wire y_halt = is_sys & (fn == 4'd0), y_fork = is_sys & (fn == 4'd1), y_cut = is_sys & (fn == 4'd2);
  wire y_solo = is_sys & (fn == 4'd3), y_push = is_sys & (fn == 4'd4), y_pull = is_sys & (fn == 4'd5);
  wire y_pin = is_sys & (fn == 4'd6), y_spawn = is_sys & (fn == 4'd7), y_jr = is_sys & (fn == 4'd8);
  wire y_jal = is_sys & (fn == 4'd9), y_irq = is_sys & (fn == 4'd10), y_idle = is_sys & (fn == 4'd11);
  wire y_sync = is_sys & (fn == 4'd12), y_tape = is_sys & (fn == 4'd13);
  wire is_claim = is_br & x_insn[29];
  wire is_dec = is_br & ~x_insn[29] & (x_insn[28:26] == 3'd6);

  // all of these matter only for a thread that is here
  wire t_run = |(x_at & run), t_rf = |(x_at & rf);
  // whether a rival lives or is on its way, asked for one thread only, since alive comes late
  reg [3:0] t_root;
  reg [1:0] t_hs;
  always @* begin
    t_root = 4'd0;
    t_hs = 2'd0;
    for (i = 0; i < N; i = i + 1) begin
      t_root = t_root | (roots[i*4+:4] & {4{x_at[i]}});
      t_hs = t_hs | (hs[i*2+:2] & {2{x_at[i]}});
    end
  end
  reg [N-1:0] rivals;
  always @* for (i = 0; i < N; i = i + 1) rivals[i] = (alive[i] | fill[i]) & (roots[i*4+:4] == t_root) & ~x_at[i];
  wire t_solo = ~|rivals;
  wire own = x_insn[9];  // private page, and no sum leaves it
  wire [8:0] ea = x_b[8:0] + x_insn[8:0];
  wire [2:0] qn = x_insn[2:0];

  wire f_ok;
  reg took;  // a host start took a slot one clock ago
  reg lead_v;
  reg [3:0] lead;  // of all held up forks this one goes first
  wire f_after = lead_v & (lead != x_tid);
  wire b_in = x_io & ~x_iok;
  wire hurt = t_rf & (x_port | b_in | x_out);
  wire b_port = t_run & x_port;
  wire b_out = x_out & ~x_io & ((t_hs == 2'd1) | ((t_hs == 2'd2) & t_run));
  // anything a rival could see waits for a lone survivor
  wire b_solo = ~t_solo & x_lone;
  wire b_past = y_pin & ~|(x_at & pin_ok);
  wire b_some = y_pull & ~s_some[qn];
  wire b_room = y_push & ~s_room[qn];
  // a stop would miss new copies, and a start goes before any fork
  wire b_free = x_more & (~f_ok | busy | h_stop | h_start | f_after);

  // a slot adds on its own whether it is meant and alive, so most of these leave that out
  assign x_toh  = hurt;
  assign x_wait = ~hurt & (b_port | b_in | b_out | b_solo | b_some | b_room | b_free | b_past);
  // a fork held up by others tries again at once, so a listener stays busy and misses nothing
  assign x_kind = b_port ? 3'd1 : b_in ? 3'd2 : b_out ? 3'd3 : (b_solo | b_past) ? 3'd4 :
                  b_some ? 3'd5 : b_room ? 3'd6 : {3{~(busy | took | h_stop | (h_start & f_ok) | f_after)}};
  assign x_ch   = (b_solo | b_past) ? {2'd0, b_past} : qn;
  assign x_ok   = x_live & ~hurt & ~x_wait;
  // one word for each of these, which waits only for what it needs
  wire x_near = x_live & ~hurt & ~b_in;
  // some need no look at rivals, so these arrive sooner than x_ok
  wire x_tape = ~b_in & y_tape & t_solo;

  // less, by halves
  wire under = (x_a[15:8] < x_b[15:8]) | ((x_a[15:8] == x_b[15:8]) & (x_a[7:0] < x_b[7:0]));
  reg cond;
  always @* begin
    case (x_insn[28:26])
      3'd0: cond = (x_a == x_b);
      3'd1: cond = (x_a != x_b);
      3'd2: cond = under;
      3'd3: cond = ~under;
      3'd4: cond = x_a[x_b[3:0]];
      3'd5: cond = ~x_a[x_b[3:0]];
      3'd6: cond = (x_a != 16'd1);
      default: cond = 1'b1;
    endcase
  end
  assign x_bad  = (~b_in & is_claim & ~cond) | (x_tape & x_insn[0] & ~t_ok);
  assign x_back = x_live & x_tape & x_insn[0] & t_ok;
  assign x_ev   = is_ev & ~t_rf & ~t_run;
  assign x_idle = ~b_in & y_idle;
  assign x_halt = ~b_in & y_halt;

  wire [8:0] pc1 = x_pc + 9'd1;
  always @* begin
    x_pcn = pc1;
    if ((is_br & ~x_insn[29] & cond) | y_jal) x_pcn = x_insn[8:0];
    if (y_jr) x_pcn = x_a[8:0] + x_insn[8:0];
  end

  reg [63:0] polys;
  wire [15:0] alu_r, alu_y;
  alu u_alu (
      .fn  (is_dec ? 4'd2 : fn),
      .a   (x_a),
      .b   (x_b),
      .cx  (x_cx),
      .cy  (x_insn[5] ? x_cy : 16'd0),  // high half only for a wide crc
      .poly(x_insn[4] ? polys[63:32] : polys[31:0]),
      .r   (alu_r),
      .ry  (alu_y)
  );

  // ---- fork, spawn and host start ----
  wire do_fork = x_near & y_fork & ~b_port & ~b_free, do_spawn = x_near & y_spawn & ~b_port & ~b_free & t_solo;
  reg [2:0] steps;  // whether time passed on each of last 3 clocks
  reg [2:0] lag;    // clocks since a count arrived, which missed 3 on its way
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cp <= 3'd0;
      busy <= 1'b0;
      turn <= 1'b0;
      from_tid <= 4'd0;
      from_spawn <= 1'b0;
      steps <= 3'd0;
      lag <= 3'd0;
    end else begin
      if (do_fork | do_spawn) begin
        cp <= 3'd1;
        busy <= 1'b1;
        from_tid <= x_tid;
        from_spawn <= do_spawn;
      end else begin
        cp <= cp + {2'd0, c_go};
        if (m_copy & (m_dst == 4'd9)) busy <= 1'b0;
      end
      turn <= ~c_go;
      steps <= {steps[1:0], ~taped[from_tid] | t_step[0]};  // tape time may stand still
      lag <= {lag[1:0], m_copy & (m_dst == 4'd8)};
    end
  end
  assign fill_lag = steps[2] & (|lag);

  // held up forks take turns, going round from last parent
  reg [N-1:0] held, held_x;
  reg [15:0] f_wait, f_next;
  reg [3:0] f_lead;
  always @* begin
    held_x = {N{1'b0}};
    held_x[x_tid] = x_live;
    f_wait = 16'd0;
    f_wait[N-1:0] = held;
    f_next = f_wait & (16'hfffe << from_tid);
    if (~|f_next) f_next = f_wait;
    f_lead = 4'd0;
    for (i = N - 1; i >= 0; i = i - 1) if (f_next[i]) f_lead = i[3:0];
  end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      held <= {N{1'b0}};
      lead_v <= 1'b0;
      lead <= 4'd0;
    end else begin
      held <= alive & ((held & ~held_x) | (held_x & {N{x_wait & (x_kind == 3'd0)}}));
      lead_v <= |held;
      lead <= f_lead;
    end

  wire [3:0] new_root;
  wire [N-1:0] f_sel;
  assign f_n = h_start ? 5'd2 : x_n;
  wire [4:0] f_free;
  family #(
      .N(N)
  ) u_family (
      .alive   (alive | fill),
      .roots   (roots),
      .refute  (refute),
      .cut     (x_live & ~b_in & y_cut),
      .cut_id  (x_tid),
      .stop    (h_stop ? h_wdata[N-1:0] : {N{1'b0}}),
      .die     (die),
      .solo    (solo),
      .new_root(new_root),
      .f_n     (f_n),
      .f_free  (f_free),
      .f_sel   (f_sel),
      .f_idx   (f_idx)
  );
  assign h_took = h_start & f_ok & ~busy;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {spare, took, freed} <= 7'd0;
    else {spare, took, freed} <= {f_free + 5'd1, h_took, f_free >= spare};
  assign f_ok = ~took & (spare >= f_n);
  assign load = (do_fork | do_spawn | h_took) ? f_sel : {N{1'b0}};
  assign load_fresh = ~(do_fork | do_spawn);
  assign load_tape = ~load_fresh & taped[x_tid];
  assign load_root = do_fork ? t_root : new_root;
  assign load_pc = load_fresh ? h_wdata[8:0] : do_fork ? pc1 : x_insn[8:0];

  // ---- queues, 8 of 16 words, any thread or host at either end ----
  reg [4:0] wp[0:7];
  reg [4:0] rp[0:7];
  generate
    for (g = 0; g < 8; g = g + 1) begin : ql
      wire [4:0] lv = wp[g] - rp[g];
      assign s_some[g] = |lv;
      assign s_room[g] = ~lv[4];
    end
  endgenerate

  wire x_push = x_near & y_push & t_solo & ~b_room, x_pull = x_near & y_pull & t_solo & ~b_some & ~b_out;
  wire x_mem = (x_near & ((is_ld & ~b_out) | (is_st & ~b_solo))) | x_push | x_pull;
  wire h_tape = (h_dmem_rd | h_dmem_wr) & h_addr[9];
  wire h_data = (h_dmem_rd | h_dmem_wr | h_push | h_pull) & ~h_tape;
  wire h_mem = h_data & ~x_mem;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) h_waits <= 1'b0;
    else h_waits <= h_data & x_mem;
  wire [2:0] hq = h_id[2:0];
  wire hp_ok = h_push & s_room[hq] & h_mem, hl_ok = h_pull & s_some[hq] & h_mem;
  wire q_w = x_push | hp_ok, q_r = x_pull | hl_ok;
  wire [2:0] q_n = x_mem ? qn : hq;
  wire [3:0] q_p = q_w ? wp[q_n][3:0] : rp[q_n][3:0];
  wire [8:0] qa = {2'b01, q_n, q_p};
  wire [8:0] xa = (y_push | y_pull) ? qa : (own ? {1'b1, x_tid, ea[3:0]} : ea);
  wire [8:0] ha = (h_push | h_pull) ? qa : h_addr[8:0];

  dmem u_dmem (
      .clk (clk),
      .en  (x_mem | h_mem),
      .we  (x_mem ? (is_st | y_push) : (h_dmem_wr | hp_ok)),
      .addr(x_mem ? xa : ha),
      .din (x_mem ? x_a : h_wdata),
      .dout(dm_q)
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      for (j = 0; j < 8; j = j + 1) begin
        wp[j] <= 5'd0;
        rp[j] <= 5'd0;
      end
      polys <= {32'h0000a001, 32'hedb88320};
      irq <= 1'b0;
      {q_in, q_out, q_at} <= 5'd0;
    end else begin
      {q_in, q_out, q_at} <= {q_w, q_r, q_n};
      if (q_w) wp[q_n] <= wp[q_n] + 5'd1;
      if (q_r) rp[q_n] <= rp[q_n] + 5'd1;
      if (h_poly) polys[h_addr[1:0]*16+:16] <= h_wdata;
      if (x_ok & y_irq) irq <= 1'b1;
      else if (h_irq_clr) irq <= 1'b0;
    end
  end

  // ---- tape ----
  wire t_ack;
  wire [15:0] t_q;
  tape u_tape (
      .clk    (clk),
      .rst_n  (rst_n),
      .pin    (pin[19:0]),
      .mark   (x_live & x_tape & ~x_insn[0]),
      .heard  (taped[x_tid]),
      .src    (x_insn[2:1]),
      .back   (x_back),
      .step   (x_insn[3:1]),
      .hold   (|hold),
      .looked (seen[x_tid] | run[x_tid]),
      .tn     (tn),
      .tn_step(t_step),
      .moves  (t_moves),
      .other  (t_other),
      .tl     (tl),
      .tw     (t_was),
      .wide   (t_wide),
      .live   (t_live),
      .ok     (t_ok),
      .lost   (s_tape[11]),
      .head   (s_tape[8:0]),
      .h_req  (h_tape),
      .h_we   (h_dmem_wr),
      .h_addr (h_addr[8:0]),
      .h_wdata(h_wdata),
      .h_ack  (t_ack),
      .q      (t_q)
  );
  assign s_tape[10:9] = {t_live, t_ok};

  // ---- write back ----
  wire x_wr = (is_alu & ~is_st) | is_dec | y_pull | y_jal | y_fork;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      {m_v, m_yv, m_mem, m_host, m_copy, m_over} <= 6'd0;
      m_tid <= 4'd0;
      m_dst <= 4'd0;
      m_res <= 16'd0;
      m_y   <= 16'd0;
    end else begin
      m_v <= (x_ok & x_wr) | x_copy;
      m_yv <= (x_ok & is_crc & x_insn[5]) | (x_copy & (x_insn[2:0] == 3'd2));
      m_mem <= is_ld | y_pull;
      m_host <= x_v & x_host & ~x_copy;
      m_copy <= x_copy;
      m_over <= (hs[x_tid*2+:2] == 2'd2) & ~x_io;  // for a host as well
      if (x_v) begin
        m_tid <= x_tid;
        m_dst <= y_fork ? 4'd0 : is_dec ? x_insn[20:17] : x_insn[24:21];
        m_res <= y_fork ? 16'd0 : y_jal ? {7'd0, pc1} : alu_r;
        m_y   <= x_copy ? x_a : alu_y;
      end
    end
  end

  // ---- wires ----
  wire [1:0] pc_code = x_insn[6:5];
  wires #(
      .N(N)
  ) u_wires (
      .clk   (clk),
      .rst_n (rst_n),
      .dw    (dw),
      .dw_val(dw_val),
      .dw_oe (dw_oe),
      .dw_idx(dw_idx),
      .cw    (cw),
      .cw_val(cw_val),
      .cw_oe (cw_oe),
      .cw_idx(cw_idx),
      .xw    (x_ok & y_pin),
      .xw_val(pc_code != 2'd1),
      .xw_oe (pc_code != 2'd3),
      .xw_idx(x_insn[4:0]),
      .val   (out_val),
      .oe    (out_oe)
  );

  // ---- host answers ----
  reg h_mrd, h_trd;
  assign h_ack = h_imem | h_mem | t_ack | h_stop | h_rgo | h_poly;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      h_mrd   <= 1'b0;
      h_trd   <= 1'b0;
      h_done  <= 1'b0;
      h_valid <= 1'b0;
      h_rdata <= 16'd0;
    end else begin
      h_mrd  <= h_mem & (h_dmem_rd | h_pull);
      h_trd  <= t_ack & h_dmem_rd;
      h_done <= h_mrd | h_trd | m_host;
      if (h_mem) h_valid <= ~h_pull | s_some[hq];
      if (t_ack) h_valid <= 1'b1;
      if (m_host) h_valid <= 1'b1;
      if (h_mrd) h_rdata <= dm_q;
      if (h_trd) h_rdata <= t_q;
      if (m_host) h_rdata <= m_res;
    end
  end

`ifdef FORMAL
`include "core_props.svh"
`endif

endmodule
