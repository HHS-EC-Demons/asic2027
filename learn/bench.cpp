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
