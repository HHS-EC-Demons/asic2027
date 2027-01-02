/*
 * Copyright (c) 2026 HHS-EC-Demons
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// our chip on an fpga, where a laptop steers all of it over one serial line
//   V           who is there, 12 bytes
//   S n n ...   one spi frame of n bytes for our chip, or for a part on board pins, gives n bytes back
//   W pin src   what drives a board pin
//   I wire src  what a chip input hears, and wire 16 is what this bridge reads in a frame
//   L           levels of all board pins, 8 bytes
//   X           reset our chip
//   T n n       lend this serial line to our chip for n ms
//   A           record chip wires from now on
//   N           how many changes are recorded, 2 bytes
//   D n n       first n changes, 4 bytes each, and stop recording
//   P n n ...   n entries for a player, 3 bytes each, 4 levels in low bits and clocks these hold above, 2 at least
//   G           play all entries once, last levels stay
//   H n n       clocks from one sck edge to a next in frames from now on, 6 at first and 2 at least
// a command with no other answer gives its own letter back once done
module bench #(
    parameter PINS = 64,
    parameter KHZ = 30000,
    parameter BIT = 30,  // clocks per serial bit
    parameter [7:0] BOARD = 1,
    parameter [31:0] COMMIT = 32'd0
) (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            rx,
    output wire            tx,
    input  wire [PINS-1:0] pin_in,
    output wire [PINS-1:0] pin_out,
    output wire [PINS-1:0] pin_oe
);

  localparam SLOTS = 14;
  localparam SERIAL = 61;  // this pin is our serial line out while it is lent
  localparam RX = 60;
  localparam FLASH = 35;  // data out of a flash, which other pins may copy

  // ---- serial line in, 8 bits, low bit first
  reg lent;
  reg [2:0] rx_s;
  reg [15:0] rx_t;
  reg [3:0] rx_n;
  reg [7:0] rx_b;
  reg rx_v;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      rx_s <= 3'b111;
      rx_t <= 16'd0;
      rx_n <= 4'd0;
      rx_b <= 8'd0;
      rx_v <= 1'b0;
    end else begin
      rx_s <= {rx_s[1:0], rx};
      rx_v <= 1'b0;
      if (lent) rx_n <= 4'd0;
      else if (rx_n == 4'd0) begin
        rx_t <= BIT / 2 - 1;
        if (!rx_s[2]) rx_n <= 4'd10;
      end else if (rx_t != 16'd0) rx_t <= rx_t - 16'd1;
      else begin
        rx_t <= BIT - 1;
        rx_n <= rx_n - 4'd1;
        if (rx_n == 4'd10) begin
          if (rx_s[2]) rx_n <= 4'd0;  // too short for a start bit
        end else if (rx_n == 4'd1) rx_v <= rx_s[2];
        else rx_b <= {rx_s[2], rx_b[7:1]};
      end
    end

  // ---- bytes wait here, so a laptop may send many commands at once
  reg [7:0] fifo[0:2047];
  reg [10:0] wp, rp;
  reg [7:0] q;
  reg q_v;
  wire fetch = !q_v && rp != wp;
  always @(posedge clk) begin
    if (rx_v) fifo[wp] <= rx_b;
    if (fetch) q <= fifo[rp];
  end

  // ---- serial line out
  reg [9:0] tx_sh;
  reg [15:0] tx_t;
  reg [3:0] tx_n;
  reg [7:0] tx_d;
  reg tx_full, tx_put;
  wire room = !tx_full && !tx_put;
  reg [7:0] tx_new;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      tx_sh <= 10'h3ff;
      tx_t <= 16'd0;
      tx_n <= 4'd0;
      tx_d <= 8'd0;
      tx_full <= 1'b0;
    end else begin
      if (tx_put) begin
        tx_d <= tx_new;
        tx_full <= 1'b1;
      end
      if (tx_n != 4'd0) begin
        tx_t <= tx_t - 16'd1;
        if (tx_t == 16'd0) begin
          tx_t <= BIT - 1;
          tx_n <= tx_n - 4'd1;
          tx_sh <= {1'b1, tx_sh[9:1]};
        end
      end else if (tx_full) begin
        tx_sh <= {1'b1, tx_d, 1'b0};
        tx_n <= 4'd10;
        tx_t <= BIT - 1;
        tx_full <= 1'b0;
      end
    end
  wire busy = tx_full || tx_put || tx_n != 4'd0;

  // ---- wires between our chip and a board
  // a pin shows 0 nothing, 1 low, 2 high, 3 serial in, 4 to 7 pin 0 to 3, 8 to 15 uio, 16 to 23 uo, 24 flash,
  // select, data and clock of a frame with 25 to 27, 28 to 31 a wire of our player
  // an input hears pin 0 to 63, 64 low, 65 high, 66 our bridge, 68 to 71 a wire of our player
  reg [5*PINS-1:0] show;
  reg [7*17-1:0] hear;
  wire [7:0] uo, uio, uio_oe;
  reg sck, mosi, cs_n;
  reg [3:0] play;
  // our chip hears this serial line only while it is lent, never a command for this bridge
  localparam [64:0] OWN = 65'd1 << RX;
  wire [64:0] pins = {{(65 - PINS) {1'b1}}, pin_in} | (lent ? 65'd0 : OWN);
  wire [31:0] src = {play, sck, mosi, cs_n, pins[FLASH], uo, uio, pins[3:0], pins[RX], 1'b1, 1'b0, 1'b0};
  wire [31:0] src_oe = {4'hf, 4'hf, 8'hff, uio_oe, 4'hf, 3'b111, 1'b0};
  wire [16:0] bridge = {uo[7], sck, mosi, cs_n, 13'h1fff};
  wire [16:0] heard;
  genvar i;
  generate
    for (i = 0; i < PINS; i = i + 1) begin : g_pin
      assign pin_out[i] = src[show[5*i+:5]];
      assign pin_oe[i]  = src_oe[show[5*i+:5]];
    end
    for (i = 0; i < 17; i = i + 1) begin : g_wire
      wire [6:0] h = hear[7*i+:7];
      assign heard[i] = !h[6] ? pins[{1'b0, h[5:0]}] : h[2] ? play[h[1:0]] : h[1] ? bridge[i] : h[0];
    end
  endgenerate

  reg [4:0] chip_rst;
  tt_um_hhs_asic2027 chip (
      .ui_in  (heard[15:8]),
      .uo_out (uo),
      .uio_in (heard[7:0]),
      .uio_out(uio),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (chip_rst[4])
  );
  assign tx = lent ? pin_out[SERIAL] | ~pin_oe[SERIAL] : tx_sh[0];

  // ---- recorder, a word holds clocks since last change and 16 levels
  reg [31:0] tape[0:4095];
  reg [31:0] tape_q;
  reg [12:0] tape_n;
  reg [11:0] tape_a;
  reg [15:0] since;
  reg [15:0] now0, now1, last;
  reg on, first;
  wire keep = on && (first || now1 != last || &since) && !tape_n[12];
  always @(posedge clk) begin
    if (keep) tape[tape_n[11:0]] <= {since, now1};
    tape_q <= tape[tape_a];
  end

  // ---- player
  reg [23:0] reel[0:4095];
  reg [23:0] reel_q, entry;
  reg [12:0] reel_n, reel_a;
  reg [19:0] hold;
  reg put, rolling;
  always @(posedge clk) begin
    if (put) reel[reel_n[11:0]] <= entry;
    reel_q <= reel[reel_a[11:0]];
  end

  // ---- commands
  localparam IDLE = 4'd0, ARGS = 4'd1, REPLY = 4'd2, FRAME = 4'd3, LOW = 4'd4, HIGH = 4'd5, GAP = 4'd6,
             LEND = 4'd7, DRAIN = 4'd8, READ = 4'd9, WORD = 4'd10, LOAD = 4'd11;
  reg [3:0] st;
  reg [7:0] op, arg;
  reg second;
  reg [15:0] left;
  reg [95:0] rep;
  reg [3:0] rep_n;
  reg [7:0] sh;
  reg [2:0] nth;
  reg [15:0] t;
  reg [15:0] half;  // clocks from one sck edge to a next
  reg [21:0] quiet;
  reg got;
  reg [PINS-1:0] lv0, lv1;
  wire [64:0] level = {{(65 - PINS) {1'b1}}, lv1};
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      st <= IDLE;
      {op, arg, second, left, rep, rep_n, sh, nth, t, quiet, got} <= 0;
      {wp, rp, q_v} <= 0;
      {tx_put, tx_new} <= 0;
      {sck, mosi, cs_n} <= 3'b001;
      chip_rst <= 5'd0;
      lent <= 1'b0;
      {on, first, tape_n, tape_a, since} <= 0;
      {now0, now1, last} <= 0;
      {lv0, lv1} <= 0;
      {put, rolling, entry, reel_n, reel_a, hold} <= 0;
      play <= 4'hf;
      show <= {5 * PINS{1'b0}};
      hear <= {{4{7'd66}}, {13{7'd65}}};
      half <= 16'd6;
    end else begin
      if (rx_v) wp <= wp + 11'd1;
      if (fetch) begin
        rp  <= rp + 11'd1;
        q_v <= 1'b1;
      end
      tx_put <= 1'b0;
      if (!chip_rst[4]) chip_rst <= chip_rst + 5'd1;
      {lv1, lv0} <= {lv0, pin_in};

      {now1, now0} <= {now0, uo[2:0], heard[12:0]};
      if (on) begin
        since <= since + 16'd1;
        if (keep) begin
          since <= 16'd1;
          last <= now1;
          first <= 1'b0;
          tape_n <= tape_n + 13'd1;
        end
      end

      put <= 1'b0;
      if (put) reel_n <= reel_n + 13'd1;
      if (rolling) begin
        hold <= hold - 20'd1;
        if (hold == 20'd1) begin
          if (reel_a == reel_n) rolling <= 1'b0;
          else begin
            {hold, play} <= reel_q;
            reel_a <= reel_a + 13'd1;
          end
        end
      end

      // a command cut short is over after 0.14 s
      quiet <= q_v || st == IDLE ? 22'd0 : quiet + 22'd1;

      case (st)
        IDLE:
        if (q_v) begin
          q_v <= 1'b0;
          op <= q;
          second <= 1'b0;
          rep <= {q, 88'd0};
          rep_n <= 4'd1;
          case (q)
            "V": begin
              rep   <= {8'h20, 8'h27, 8'd2, BOARD, KHZ[15:0], SLOTS[7:0], PINS[7:0], COMMIT};
              rep_n <= 4'd12;
              st    <= REPLY;
            end
            "L": begin
              rep   <= {level[63:0], 32'd0};
              rep_n <= 4'd8;
              st    <= REPLY;
            end
            "N": begin
              rep   <= {3'd0, tape_n, 80'd0};
              rep_n <= 4'd2;
              st    <= REPLY;
            end
            "X": begin
              chip_rst <= 5'd0;
              st <= REPLY;
            end
            "A": begin
              {on, first} <= 2'b11;
              tape_n <= 13'd0;
              since <= 16'd0;
              st <= REPLY;
            end
            "G": begin
              reel_a <= 13'd0;
              hold <= 20'd3;
              rolling <= 1'b1;
              st <= REPLY;
            end
            "S", "W", "I", "T", "D", "P", "H": st <= ARGS;
            default: ;
          endcase
        end
        ARGS:
        if (q_v) begin
          q_v <= 1'b0;
          arg <= q;
          second <= 1'b1;
          if (second) begin
            left <= {arg, q};
            st   <= REPLY;
            case (op)
              "W": if (arg < PINS) show[5*arg+:5] <= q[4:0];
              "I": if (arg < 8'd17) hear[7*arg[4:0]+:7] <= q[6:0];
              "S": begin
                cs_n <= 1'b0;
                st   <= FRAME;
              end
              "T": st <= DRAIN;
              "H": half <= {arg, q};
              "P": begin
                {rolling, reel_n, nth} <= 0;
                st <= LOAD;
              end
              default: begin
                on <= 1'b0;
                tape_a <= 12'd0;
                st <= READ;
              end
            endcase
          end
        end else if (&quiet) st <= IDLE;
        REPLY:
        if (rep_n == 4'd0) st <= IDLE;
        else if (room) begin
          tx_put <= 1'b1;
          tx_new <= rep[95:88];
          rep <= rep << 8;
          rep_n <= rep_n - 4'd1;
        end

        // one spi frame, each byte in gives a byte out
        FRAME: begin
          t   <= half - 16'd1;
          nth <= 3'd7;
          if (left == 16'd0 || &quiet) begin
            t  <= 16'd31;
            st <= GAP;
          end else if (q_v && room) begin
            q_v  <= 1'b0;
            sh   <= {q[6:0], 1'b0};
            mosi <= q[7];
            left <= left - 16'd1;
            st   <= LOW;
          end
        end
        LOW:
        if (t != 16'd0) t <= t - 16'd1;
        else begin
          sck <= 1'b1;
          got <= heard[16];
          t   <= half - 16'd1;
          st  <= HIGH;
        end
        HIGH:
        if (t != 16'd0) t <= t - 16'd1;
        else begin
          sck  <= 1'b0;
          mosi <= sh[7];
          sh   <= {sh[6:0], got};
          t    <= half - 16'd1;
          nth  <= nth - 3'd1;
          st   <= LOW;
          if (nth == 3'd0) begin
            tx_put <= 1'b1;
            tx_new <= {sh[6:0], got};
            st <= FRAME;
          end
        end
        GAP: begin
          if (t == 16'd16) cs_n <= 1'b1;
          if (t == 16'd8) mosi <= 1'b0;
          t <= t - 16'd1;
          if (t == 16'd0) st <= IDLE;
        end

        // our chip talks on this serial line for a while
        DRAIN:
        if (!busy) begin
          lent <= 1'b1;
          t <= KHZ - 1;
          st <= LEND;
        end
        LEND: begin
          quiet <= 22'd0;
          t <= t - 16'd1;
          if (t == 16'd0) begin
            t <= KHZ - 1;
            left <= left - 16'd1;
            if (left <= 16'd1) begin
              lent <= 1'b0;
              st   <= REPLY;
            end
          end
        end

        // entries of our player, high byte first
        LOAD:
        if (left == 16'd0) st <= REPLY;
        else if (q_v) begin
          q_v <= 1'b0;
          entry <= {entry[15:0], q};
          nth <= nth == 3'd2 ? 3'd0 : nth + 3'd1;
          if (nth == 3'd2) begin
            put  <= 1'b1;
            left <= left - 16'd1;
          end
        end else if (&quiet) st <= IDLE;

        // recorded words, high byte first
        READ:
        if (left == 16'd0) begin
          rep_n <= 4'd1;
          rep[95:88] <= op;
          st <= REPLY;
        end else begin
          nth <= 3'd4;  // two clocks for a word to arrive
          if (nth == 3'd4) st <= WORD;
        end
        WORD:
        if (nth == 3'd0) begin
          left <= left - 16'd1;
          tape_a <= tape_a + 12'd1;
          st <= READ;
        end else if (room) begin
          tx_put <= 1'b1;
          tx_new <= nth == 3'd4 ? tape_q[31:24] : nth == 3'd3 ? tape_q[23:16] : nth == 3'd2 ? tape_q[15:8] : tape_q[7:0];
          nth <= nth - 3'd1;
        end
        default: st <= IDLE;
      endcase
    end

endmodule
