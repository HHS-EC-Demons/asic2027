// SPDX-License-Identifier: Apache-2.0
// two kinds of runs on our Verilog, each gets a job of run.py and prints what came out
//   bench hear job.txt, two strangers talk on our wires, prints words our recorder heard
//   bench exam job.txt, our chip takes one side of a true protocol, a model of invented/ takes another and judges
#define main lottery
#include "../invented/bench.cpp"
#undef main

typedef vector<uint16_t> Row;

Row hex(std::istream &in) {
  Row out;
  for (unsigned x; in >> std::hex >> x;) out.push_back(x);
  return out;
}

// a host on our spi port which does one thing after another, while a talk goes on
struct Listener {
  enum { SCK = 0x80, MOSI = 0x40, CS = 0x20, FULL = 512, CHUNK = 64, OFTEN = 32, BEAT = 100000 };
  struct Edge {
    long at;
    int levels;
  };
  Vchip *top;
  vector<Edge> edges;
  size_t next = 0;
  int levels = 15;      // of uio0 to uio3
  long now = 0;

  explicit Listener(Vchip *t) : top(t) {}

  void step(uint8_t ui, int n) {
    while (n--) {
      while (next < edges.size() && edges[next].at <= now) levels = edges[next++].levels;
      top->ui_in = 0x1f | ui, top->uio_in = 0xf0 | levels;
      top->clk = 1, top->eval();
      top->clk = 0, top->eval();
      if (top->uio_oe & 15) fail("our recorder drives a wire");
      now++;
    }
  }
  // one frame, returns words of 24 bits which come back
  vector<uint32_t> spi(int what, const Row &words, int get = 0) {
    vector<uint32_t> out;
    auto bit = [&](int b) {
      step(b ? MOSI : 0, 4);
      int v = top->uo_out >> 7 & 1;
      step(b ? MOSI | SCK : SCK, 4);
      return v;
    };
    for (int i = 8; i-- > 0;) bit(what >> i & 1);
    for (auto w : words)
      for (int i = 16; i-- > 0;) bit(w >> i & 1);
    for (; get > 0; get--) {
      uint32_t v = 0;
      for (int i = 0; i < 24; i++) v = v << 1 | bit(0);
      out.push_back(v);
    }
    step(CS, 4);
    return out;
  }

  // ---- what learn/ear.s offers ----
  struct Look {
    bool full;          // our tape stopped, since a mark is 511 changes old
    int head;           // where a next word goes
  };
  Look look() {
    auto s = spi(0x80, {}, 7);
    return {bool(s[3] >> 1 & 1), int(s[6] & (FULL - 1))};
  }
  void token(int pair) { spi(0x40, {uint16_t(pair)}); }
  void begin() {
    while (spi(0x51, {}, 1)[0] >> 16 & 1) {}
    token(1);
  }
  // words of a tape, which starts again at its end
  void tape(long at, int n, Row &line) {
    while (n > 0) {
      int from = at & (FULL - 1), some = std::min(n, FULL - from);
      for (auto v : spi(0x30, {uint16_t(0x200 + from)}, some)) line.push_back(v);
      at += some, n -= some;
    }
  }

  // one line starts in a pause and ends where a tape was full
  Row line(long until) {
    begin();
    Look s = look();
    while (now < until) {       // wires have to rest between two looks
      Look t = look();
      if (t.full) {
        begin();
        t = look();
      } else if (t.head == s.head) {
        token(0);
        s = look();
        if (!s.full && s.head == t.head) break;
        continue;
      }
      s = t;
    }
    Row out;
    long zero = s.head, got = 0, mark = 0, quiet = now;       // words from here on
    tape(zero + FULL - 1, 1, out);
    while (now < until) {
      s = look();
      int more = (s.head - zero - got) & (FULL - 1);
      if (s.full) {             // nothing gets lost any more
        long head = mark + FULL + ((s.head - zero - mark) & (FULL - 1));
        if (got < head - FULL) break;
        for (int n; got < head - 1; got += n) tape(zero + got, n = std::min<long>(CHUNK, head - 1 - got), out);
        break;
      }
      if (got - mark > OFTEN && more <= OFTEN) token(0), mark = got;        // we keep up
      if (more) {
        more = std::min<int>(more, CHUNK);
        tape(zero + got, more, out);
        got += more, quiet = now;
      } else if (now - quiet > BEAT) {
        token(1);
        mark = got, quiet = now;
      }
    }
    return out;
  }
};

void reset(Vchip *top) {
  top->ena = 1, top->rst_n = 0, top->ui_in = 0x1f | Host::CS, top->uio_in = 0xff;
  for (int i = 0; i < 20; i++) {
    if (i == 10) top->rst_n = 1;
    top->clk = 1, top->eval();
    top->clk = 0, top->eval();
  }
}

void hear(std::istream &in) {
  auto top = std::make_unique<Vchip>();
  Listener l(top.get());
  reset(top.get());
  string row, what;
  long begin = 0, end = 0;
  vector<Listener::Edge> edges;
  while (getline(in, row)) {
    std::istringstream words(row);
    words >> what;
    if (what == "levels") words >> l.levels;
    if (what == "begin") words >> begin;
    if (what == "end") words >> end;
    if (what == "edge") edges.emplace_back(), words >> edges.back().at >> edges.back().levels;
    if (what == "load") {
      Row f = hex(words);
      l.spi(f[0], Row(f.begin() + 1, f.end()));
    }
  }
  l.step(Listener::CS, 3000);
  l.now = 0, l.edges = edges;           // a talk starts now, and we listen from its middle on
  l.step(Listener::CS, begin);
  while (l.now < end) {
    for (auto w : l.line(end)) printf("%04x ", w);
    printf("\n");
  }
  fprintf(stderr, "%ld\n", l.now);
  top->final();
}
