/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// records four wires and shows them to listeners, live or from an earlier moment
//   time stands still while a listener is busy, then runs faster until live again
//   one word per change, 4 new levels and how long old levels lasted
module tape (
    input wire clk,
    input wire rst_n,
    input wire [19:0] pin,

    input wire       mark,   // remember this moment
    input wire       heard,  // as listeners see it, not in real time
    input wire [1:0] src,    // which four wires to record from now on
    input wire       back,   // play again from there
    input wire [2:0] step,   // log2 of clocks passed per clock while behind
    input wire       hold,   // a listener is still busy, so time stands still
    input wire       looked, // a burst of whoever marks has seen this moment

    output wire [15:0] tn,    // time seen by listeners
    output wire [ 7:0] tn_step,  // clocks passing for listeners on this clock
    output wire        moves,    // a step on this clock, maybe of no time
    output reg  [ 3:0] tl,    // levels seen by listeners, after a last step
    output reg  [ 3:0] tw,    // and just before that step ended
    output reg         wide,  // it took more than one clock
    output reg         other, // it got to other wires, which is no edge
    output reg         live,
    output wire        ok,    // marked moment is still on tape
    output reg         lost,  // a listener fell 511 changes behind
    output wire [ 8:0] head,

    input  wire        h_req,
    input  wire        h_we,
    input  wire [ 8:0] h_addr,
    input  wire [15:0] h_wdata,
    output wire        h_ack,
    output wire [15:0] q
);

  reg [8:0] rd;   // where listeners are
  reg [16:0] off;

  // ---- recorder ----
  reg on;
  reg [1:0] sel;
  reg [3:0] lv;
  wire [16:0] dt;
  reg [8:0] wr, mptr;
  reg [16:0] moff;
  reg [3:0] mlv, mlw;
  reg marked;
  reg [8:0] first;  // word where other wires begin
  reg turns;        // nothing has overwritten it
  assign head = wr;

  reg [3:0] lv_n;
  always @* begin
    case (mark ? src : sel)
      2'd0: lv_n = pin[3:0];
      2'd1: lv_n = pin[7:4];
      2'd2: lv_n = pin[11:8];
      default: lv_n = pin[19:16];
    endcase
  end
  wire fresh = mark & ~(on & (src == sel));
  wire past = heard & ~live;
  wire rec = fresh | (on & (lv_n != lv));
  // long waits lose detail, very long waits stop counting
  wire [16:0] dt1 = (&dt) ? dt : dt + 17'd1;
  wire [11:0] dt_c = |dt1[16:11] ? {1'b1, dt1[16:6]} : {1'b0, dt1[10:0]};
  wire [8:0] wr1 = wr + 9'd1;
  assign ok = marked & (wr1 != mptr);  // gone after 511 changes, so one more on this clock does no harm
  wire loses = rec & ~live & (wr1 == rd);

  gated #(
      .W(17)
  ) u_dt (
      .clk  (clk),
      .rst_n(rst_n),
      .en   (rec | ~&dt),
      .d    (rec ? 17'd0 : dt1),
      .q    (dt)
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      on <= 1'b0;
      sel <= 2'd0;
      lv <= 4'd0;
      wr <= 9'd0;
      mptr <= 9'd0;
      moff <= 17'd0;
      {mlv, mlw} <= 8'd0;
      marked <= 1'b0;
      {turns, first} <= 10'd0;
      lost <= 1'b0;
    end else begin
      lv <= lv_n;
      if (rec) wr <= wr1;
      if (fresh) {turns, first} <= {1'b1, wr};
      else if (rec & (wr == first)) turns <= 1'b0;
      if (mark) begin
        on   <= 1'b1;
        sel  <= src;
        mptr <= fresh ? wr1 : past ? rd : wr;
        moff <= fresh ? 17'd0 : past ? off : dt;
        mlv  <= fresh ? lv_n : past ? tl : lv;
        mlw  <= fresh ? lv_n : ~heard ? lv : (looked | other) ? tl : tw;
        marked <= ~(heard & loses & ~fresh);
      end else if (~ok) marked <= 1'b0;
      if (loses) lost <= 1'b1;
    end
  end

  // ---- player ----
  reg [15:0] e;
  reg ev, get;
  reg [2:0] k;
  wire more = (rd != wr);
  wire fetch = ~live & more & ~ev & ~get & ~rec;
  wire drop = live & hold & on;

  wire [16:0] len = ~more ? dt : e[11] ? {e[10:0], 6'd0} : {6'd0, e[10:0]};
  wire signed [17:0] left = $signed({1'b0, len}) - $signed({1'b0, off});
  wire [7:0] by = 8'd1 << k;
  wire fin = (left <= $signed({10'd0, by}));
  wire go = ~live & ~hold & (~more | ev);
  wire [7:0] add = left[17] ? 8'd0 : fin ? left[7:0] : by;
  wire catch_up = go & fin & ~more;
  wire turn = (fresh & (live | catch_up)) | (go & fin & more & turns & (rd == first));
  assign moves = ~back & ~drop & (live | go);
  assign tn_step = (back | drop) ? 8'd0 : live ? 8'd1 : go ? add + {7'd0, catch_up} : 8'd0;

  // upper bits of a count move once in 16 clocks
  wire [15:0] tn1 = tn + {8'd0, tn_step};
  reg [3:0] tn_low;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) tn_low <= 4'd0;
    else tn_low <= tn1[3:0];
  assign tn[3:0] = tn_low;
  gated #(
      .W(12)
  ) u_tn (
      .clk  (clk),
      .rst_n(rst_n),
      .en   ((|tn_step[7:1]) | (&tn_low)),
      .d    (tn1[15:4]),
      .q    (tn[15:4])
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rd <= 9'd0;
      off <= 17'd0;
      e <= 16'd0;
      {ev, get} <= 2'b00;
      k <= 3'd3;
      {tl, tw, wide, other} <= 10'd0;
      live <= 1'b1;
    end else if (back) begin
      rd <= mptr;
      off <= moff;
      {ev, get} <= 2'b00;
      k <= step;
      {tl, tw, wide, other} <= {mlv, mlw, 2'b00};
      live <= 1'b0;
    end else if (drop) begin
      rd <= wr;
      off <= dt;
      {ev, get} <= 2'b00;
      live <= 1'b0;
    end else begin
      if (moves) {tw, wide, other} <= {tl, |tn_step[7:1], turn};
      get <= fetch;
      if (get) begin
        e  <= q;
        ev <= 1'b1;
      end
      if (go) begin
        off <= off + {9'd0, by};
        if (fin) begin
          off <= 17'd0;
          if (more) begin
            rd <= rd + 9'd1;
            tl <= e[15:12];
            ev <= 1'b0;
          end else live <= 1'b1;
        end
      end
      if (live | catch_up) tl <= lv_n;
    end
  end

  assign h_ack = h_req & ~rec & ~fetch;
  dmem u_mem (
      .clk (clk),
      .en  (rec | fetch | h_ack),
      .we  (rec | (h_ack & h_we)),
      .addr(rec ? wr : fetch ? rd : h_addr),
      .din (rec ? {lv_n, dt_c} : h_wdata),
      .dout(q)
  );

endmodule
