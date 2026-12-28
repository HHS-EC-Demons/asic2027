// SPDX-License-Identifier: Apache-2.0
// a world of four wires, our chip on one side, a model with a clock of its own on another
#pragma once
#include <cmath>
#include <deque>
#include <functional>
#include "Vchip.h"
#include "model.h"
#include "verilated.h"

struct Random {
  uint64_t s;
  uint32_t next() {     // splitmix64
    uint64_t z = (s += 0x9e3779b97f4a7c15ull);
    z = (z ^ z >> 30) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ z >> 27) * 0x94d049bb133111ebull;
    return (z ^ z >> 31) >> 32;
  }
  uint32_t below(uint32_t n) { return uint64_t(next()) * n >> 32; }
  double part() { return next() / 4294967296.0; }
  double stray() { return 2 * part() - 1; }
};

// a host on our spi port, a word goes in once queue 0 is empty, and queue 1 is read all the time
struct Host {
  enum { HALF = 4, SCK = 0x80, MOSI = 0x40, CS = 0x20 };
  std::deque<uint16_t> give;
  vector<uint16_t> got;
  vector<int> tx;       // bits of one frame
  vector<int> rx;
  size_t at = 0;
  int phase = 0, rest = 0, task = 0;
  bool empty = false, on = false;

  static void bits(vector<int> &v, uint32_t x, int n) {
    while (n--) v.push_back(x >> n & 1);
  }
  void start(int t) {
    task = t, at = 0, phase = 0, on = true;
    tx.clear(), rx.clear();
    if (t == 0) bits(tx, 0x80, 8), bits(tx, 0, 96);           // status, fourth word tells about queues
    if (t == 1) bits(tx, 0x51, 8), bits(tx, 0, 24);
    if (t == 2) {
      bits(tx, 0x40, 8);
      for (int i = 0; i < 16 && !give.empty(); i++) bits(tx, give.front(), 16), give.pop_front();
    }
  }
  uint32_t word(int from) {
    uint32_t v = 0;
    for (int i = 0; i < 24; i++) v = v << 1 | rx[from + i];
    return v;
  }
  void finish() {
    on = false, rest = 4;
    if (task == 0) empty = !(word(8 + 72) & 1);
    if (task == 2) empty = false;
  }
  // returns pins for this clock, miso is what our chip shows now
  uint8_t step(int miso) {
    if (!on) {
      if (rest-- > 0) return CS;
      start(empty && !give.empty() ? 2 : !give.empty() && task == 1 ? 0 : 1);
    }
    uint8_t ui = tx[at] ? MOSI : 0;
    if (phase >= HALF) ui |= SCK;
    if (phase == HALF) rx.push_back(miso);
    if (++phase == 2 * HALF) {
      phase = 0;
      if (++at == tx.size()) {
        if (task == 1) {
          uint32_t v = word(rx.size() - 24);
          if (v >> 16 & 1) {
            got.push_back(v);
            if (give.empty()) {
              bits(tx, 0, 24);      // another word may be there
              return ui;
            }
          }
        }
        finish();
      }
    }
    return ui;
  }
};
