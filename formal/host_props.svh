// SPDX-License-Identifier: Apache-2.0
// included at the end of host.v, holds beside any host and any core which answers in time
//   a host may cut a frame at any bit, begin a next one at once, and move sck for others while our select is high
//   a wire which changes on every clock may keep tape from ever answering

`ifndef GAP
`define GAP 4  // least clocks from one rise of sck to a next
`endif

  reg begun = 1'b0;
  always @(posedge clk) begun <= 1'b1;
  always @* assume (rst_n == begun);
  reg past = 1'b0;
  always @(posedge clk) past <= rst_n;

  // ---- rules for a host: select is steady for 2 clocks before a rise ----
  reg sck_was;
  reg [1:0] cs_was;
  reg [3:0] since;
  wire rise = sck & ~sck_was;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {sck_was, cs_was, since} <= {1'b0, 2'b11, 4'd15};
    else begin
      sck_was <= sck;
      cs_was <= {cs_was[0], cs_n};
      since <= rise ? 4'd1 : since + {3'd0, ~&since};
    end
  always @* begin
    if (rise) assume (since >= `GAP);
    if (rise & ~cs_n) assume (cs_was == 2'b00);
  end

  // ---- rules for our core: memory waits 3 clocks at most and registers 7, which core_props.svh proves ----
  (* anyseq *) wire lazy;   // no free clock for this request
  (* anyseq *) wire there;  // a queue has a word
  (* anyseq *) wire [15:0] value;
  wire on_tape = (h_dmem_rd | h_dmem_wr) & h_addr[9];
  wire soon = ((h_dmem_rd | h_dmem_wr) & ~h_addr[9]) | h_push | h_pull | h_reg;
  reg [2:0] held;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) held <= 3'd0;
    else held <= (soon & lazy) ? held + 3'd1 : 3'd0;
  always @* begin
    if (soon & (held == (h_reg ? 3'd7 : 3'd3))) assume (~lazy);
    assume (h_ack == (h_imem | h_stop | h_poly | ((soon | on_tape) & ~lazy)));
    if (~h_start) assume (~h_took);
  end

  // a word of memory comes back 2 clocks later, and one of registers 4
  wire taken = h_ack & (h_dmem_rd | h_pull | h_reg);
  reg m1, m1_ok, r1, r2, r3, m2, m2_ok;
  reg [15:0] m1_d, r1_d, r2_d, r3_d, m2_d;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {m1, r1, r2, r3, m2} <= 5'd0;
    else {m1, r1, r2, r3, m2} <= {h_ack & (h_dmem_rd | h_pull), h_ack & h_reg, r1, r2, m1 | r3};
  always @(posedge clk) begin
    {m1_ok, m1_d} <= {~h_pull | there, value};
    {r1_d, r2_d, r3_d} <= {value, r1_d, r2_d};
    {m2_ok, m2_d} <= m1 ? {m1_ok, m1_d} : {1'b1, r3_d};
  end
  always @* begin
    assume (h_done == m2);
    if (m2) assume (h_valid == m2_ok & h_rdata == m2_d);
  end
  wire under_way = m1 | r1 | r2 | r3 | m2;

  // ---- a host's own count of what it has sent, two clocks later ----
  reg [2:0] d_sck;
  reg [1:0] d_cs, d_mosi;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {d_sck, d_cs, d_mosi} <= {3'd0, 2'b11, 2'd0};
    else {d_sck, d_cs, d_mosi} <= {d_sck[1:0], sck, d_cs[0], cs_n, d_mosi[0], mosi};
  wire bit_in = d_sck[1] & ~d_sck[2] & ~d_cs[1];

  reg body;             // header is over
  reg [4:0] head, got;  // bits of header, and of this word
  reg [7:0] order;
  reg [9:0] at;         // where this word belongs
  reg [14:0] last;
  wire [15:0] word = {last, d_mosi[1]};
  wire [3:0] kind = order[7:4];
  wire reading = (kind == 3) | (kind == 5) | (kind == 8) | (kind == 9);
  wire placing = (kind == 1) | (kind == 2) | (kind == 10);
  wire told = bit_in & ~body & (head == 7);  // a command is there
  wire placed = (word[7:4] == 1) | (word[7:4] == 2) | (word[7:4] == 3) | (word[7:4] == 9) | (word[7:4] == 10);
  wire sent = bit_in & body & ~reading & (got == 15);
  wire asked = bit_in & body & reading & (got == 0);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {body, head, got, order, at, last} <= 44'd0;
    else if (d_cs[1]) {body, head, got} <= 11'd0;
    else if (bit_in) begin
      last <= word[14:0];
      if (body) begin
        got <= (got == (reading ? 23 : 15)) ? 5'd0 : got + 5'd1;
        if (got == (reading ? 23 : 15)) at <= at + 10'd1;
      end else begin
        head <= head + 5'd1;
        if (told) {order, at, body} <= {word[7:0], 10'd0, ~placed};
        if (head == 23) {at, body} <= {word[9:0], 1'b1};
      end
    end

  // ---- what our core should be told, until it takes this ----
  reg due, start_due, slipped;
  reg [3:0] due_kind, due_id;
  reg [9:0] due_at;
  reg [15:0] due_word, start_at;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {due, start_due, slipped} <= 3'd0;
    else begin
      if (h_ack) {due, start_due} <= 2'b00;
      if (h_took) start_due <= 1'b0;
      if (told) {due, slipped} <= 2'b00;
      if (bit_in & body & reading & (got == 5)) due <= 1'b0;  // too late for this word
      if ((sent | asked) & (kind != 0) & (kind != 6) & (kind != 8) & (kind < 11)) begin
        due <= 1'b1;
        if (due & ~h_ack) slipped <= 1'b1;  // tape lost a word, and later ones of this frame move up
      end
      if (sent) start_due <= (kind == 6);  // a next word, or one of another command, ends a start which waits
    end
  always @(posedge clk) begin
    if (sent | asked) {due_kind, due_id, due_at, due_word} <= {order, at, word};
    if (sent & (kind == 6)) start_at <= word;
  end

  // ---- 1. each request is right, goes out once, and stays until our core takes it ----
  wire [7:0] lines = {h_poly, h_reg, h_stop, h_pull, h_push, h_dmem_rd, h_dmem_wr, h_imem};
  wire [7:0] line = {due_kind == 10, due_kind == 9, due_kind == 7, due_kind == 5,
                     due_kind == 4, due_kind == 3, due_kind == 2, due_kind == 1};
  always @* if (rst_n) begin
    right_request : assert (lines == (due ? line : 8'd0));
    if (due) right_slot : assert (h_id == due_id);
    if (due & (h_dmem_rd | h_dmem_wr | h_imem | h_poly | h_reg) & ~slipped) right_address : assert (h_addr == due_at);
    if (due & ~h_dmem_rd & ~h_pull & ~h_reg) right_word : assert (h_wdata == due_word);
    right_start : assert (h_start == start_due);
    if (h_start) start_in_right_place : assert (h_wdata == start_at);
    if ((sent | asked) & due & ~h_ack) only_tape_loses : assert (on_tape);
  end

  // ---- 2. each bit a host reads is right, and there before sck rises again ----
  reg answered, ok;
  reg [15:0] ans, state;
  always @*
    case (at[2:0])
      3'd0: state = s_alive;
      3'd1: state = s_solo;
      3'd2: state = s_late;
      3'd3: state = {s_room, s_some};
      3'd4: state = {15'd0, irq};
      3'd6: state = {4'd0, s_tape};
      default: state = 16'h2027;
    endcase
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {answered, ok} <= 2'b00;
    else begin
      if (due & taken) {answered, ok} <= {1'b1, ~h_pull | there};
      if (asked) {answered, ok} <= {2{kind == 8}};
    end
  always @(posedge clk) begin
    if (due & taken) ans <= value;
    if (asked) ans <= state;
  end
  wire [15:0] data = ok ? ans : 16'd0;
  wire flag = body & reading & (got == 7);
  wire in_word = body & reading & (got > 7);
  wire [3:0] nth = 4'd7 - got[3:0];  // 15 down to 0 as got goes from 8 to 23
  always @* if (rst_n) begin
    if (flag) right_flag : assert (miso == (answered & ok));
    if (in_word & answered) right_bit : assert (miso == data[nth]);
    if (~flag & ~in_word) low_between : assert (~miso);
    if (body & reading & (got > 5) & ~((kind == 3) & at[9])) memory_answers : assert (answered);
    // a host looks just as sck rises, and by then our count holds all bits before
    if (rise & ~cs_n) in_time : assert (~bit_in & (since > 2));
  end
  always @(posedge clk) if (past & rst_n)
    irq_goes_once_read : assert (h_irq_clr == $past(asked & (kind == 8) & (at[2:0] == 4) & irq));

  // ---- what ties both counts together, so these hold for frames of any length ----
  reg [3:0] since_in, since_bit, since_ack;  // clocks since a last bit, since a request began, and since our core took a read
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {since_in, since_bit, since_ack} <= 12'hfff;
    else begin
      since_in <= bit_in ? 4'd1 : since_in + {3'd0, ~&since_in};
      since_bit <= (sent | asked) ? 4'd1 : since_bit + {3'd0, ~&since_bit};
      since_ack <= taken ? 4'd1 : since_ack + {3'd0, ~&since_ack};
    end
  wire [4:0] more = ~body ? head : ~reading ? got : (got == 0) ? 5'd5 : got - 5'd1;  // bits since then, at least
  wire waits_for_word = body & reading & (got != 0);
  always @* if (rst_n) begin
    same_levels : assert (sck_s == d_sck & cs_s == d_cs & mosi_s == d_mosi);
    same_part : assert (ph == (body ? 2'd2 : (head > 7) ? 2'd1 : 2'd0));
    same_count : assert (cnt == (body ? got : (head > 7) ? head - 5'd8 : head));
    counts_end : assert (body ? (head == 8 | head == 24) & got <= (reading ? 23 : 15) : head < 24 & got == 0);
    if (head > 7) same_command : assert (cmd == kind & h_id == order[3:0]);
    if (~body & (head > 7)) address_follows : assert (placing | (kind == 3) | (kind == 9));
    same_bits : assert (sh[14:0] == last);
    if (body & (placing ? ~due & ~slipped : reading)) same_place : assert (h_addr == at);
    if (body & due & placing & ~slipped) one_behind : assert (due_at + 10'd1 == at);
    if (due) known_request : assert ((due_kind != 0) & (due_kind != 6) & (due_kind != 8) & (due_kind < 11));
    if (due & head > 7) of_this_frame : assert ({due_kind, due_id} == order);
    if (slipped) slips_on_tape : assert (kind == 2);
    if (due & ~on_tape) short_wait : assert (since_bit == {1'd0, held} + 4'd1);
    if (under_way) short_way : assert (since_ack <= 4'd4);
    enough_clocks : assert (&since_bit | (since_bit > more * `GAP));
    if (body & reading & (got == 0)) none_from_before : assert (~due & (since_ack >= since_in));
    if (r1 | r2 | r3) registers_soon : assert (since_bit <= since_ack + 4'd8);
    if (waits_for_word & due) still_open : assert (~answered & (got < 6));
    if (waits_for_word & ~answered & (got < 6)) still_due : assert (due);
    if (~body & (head > 7)) nothing_due : assert (~due);
    if (waits_for_word & ~answered) no_flag_yet : assert (~good & ~under_way);
    if (waits_for_word & answered & under_way) on_its_way : assert ((~m1 | (m1_ok == ok & (~ok | m1_d == ans))) &
      (~r1 | (ok & r1_d == ans)) & (~r2 | (ok & r2_d == ans)) & (~r3 | (ok & r3_d == ans)) &
      (~m2 | (m2_ok == ok & (~ok | m2_d == ans))));
    if (waits_for_word & answered & ~under_way & (got < 8)) word_has_come : assert (good == ok & so == data);
    if (in_word & answered) rest_to_go : assert (~under_way & so == (data << (got - 5'd7)));
  end

  // ---- things worth reaching ----
  always @(posedge clk) if (rst_n) begin
    read_to_its_end : cover (body & (kind == 3) & (got == 23) & answered & (ans == 16'h1234) & bit_in);
    empty_queue : cover (flag & (kind == 5) & answered & ~ok);
    tape_too_busy : cover (flag & (kind == 3) & ~answered);
    tape_loses_a_word : cover (slipped);
    start_dropped : cover (sent & h_start & (kind != 6));
    start_later : cover (h_took & body & (kind == 8));
  end
