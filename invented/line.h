// SPDX-License-Identifier: Apache-2.0
// a world of four wires, our chip on one side, a model with a clock of its own on another
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <deque>
#include <functional>
#include "Vchip.h"
#include "Vchip___024root.h"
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
  double stray() {      // each change stands as far off as it may if WORST is set
    static const bool worst = getenv("WORST");
    double x = 2 * part() - 1;
    return !worst ? x : x < 0 ? -1 : 1;
  }
};

// names inside our chip, see inside.vlt
#define INSIDE(part, name) top->rootp->tt_um_hhs_asic2027__DOT__u_##part##__DOT__##name

// fewest clocks between two requests of a rival host, 36 on our spi port at a quarter of our clock, or 0 for a plain host
inline int apart() {
  static const int clocks = getenv("TURNS") ? atoi(getenv("TURNS")) : 0;
  return clocks;
}

// whether each edge comes to our chip up to one clock early or late, as through real pins of our boards
inline bool pins() {
  static const bool on = getenv("PINS");
  return on;
}

// a host on our spi port, a word goes in once queue 0 is empty, and queue 1 is read all the time
struct Host {
  enum { SCK = 0x80, MOSI = 0x40, CS = 0x20 };
  const int HALF = getenv("PORT") ? atoi(getenv("PORT")) / 2 : 4;      // a bit takes 8 clocks, or as many as PORT says
  int some = -1;        // queues with a word, if a host looks at these before it sends a frame
  std::deque<uint16_t> give;
  std::deque<vector<uint16_t>> first;   // whole frames which go before all else
  vector<uint16_t> got;
  vector<int> tx;       // bits of one frame
  vector<int> rx;
  size_t at = 0;
  long dry = 0;         // how often queue 1 was empty
  int phase = 0, rest = 0, task = 0;
  bool empty = false, on = false;

  static void bits(vector<int> &v, uint32_t x, int n) {
    while (n--) v.push_back(n < 32 ? x >> n & 1 : 0);
  }
  void start(int t) {
    task = t, at = 0, phase = 0, on = true;
    tx.clear(), rx.clear();
    if (t == 0) bits(tx, 0x80, 8), bits(tx, 0, 96);           // status, fourth word tells about queues
    if (t == 1) bits(tx, 0x51, 8), bits(tx, 0, 24);
    if (t == 3) {
      auto &f = first.front();
      bits(tx, f[0], 8);
      for (size_t i = 1; i < f.size(); i++) bits(tx, f[i], 16);
      first.pop_front();
    }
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
      if (some < 0) start(!first.empty() ? 3 : empty && !give.empty() ? 2 : !give.empty() && task == 1 ? 0 : 1);
      else if (!first.empty()) start(3);
      else if (some & 2) start(1);
      else if (!give.empty() && !(some & 1)) start(2);
      else return rest = 0, CS;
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
            if (some < 0 ? give.empty() && first.empty() : some & 2) {
              bits(tx, 0, 24);      // another word may be there
              return ui;
            }
          } else {
            dry++;
          }
        }
        finish();
      }
    }
    return ui;
  }
};

struct Change {
  double at;
  int level;
};

struct World {
  Vchip *top;
  Host host;
  long now = 0, end = 0;
  int wires;
  int idle[4] = {1, 1, 1, 1};   // level of a wire nobody drives
  int pad[4], ours[4] = {};     // levels now, and whether our chip drives
  int on[4] = {}, out[4] = {};  // what a model drives
  vector<Change> log[4];
  struct Plan {
    double at;
    int wire, level, on;
  };
  std::deque<Plan> plan;        // in order of time
  std::function<void()> each;   // after each clock

  World(Vchip *t, int n) : top(t), wires(n) {}

  void clock(uint8_t ui, uint8_t uio) {
    top->ui_in = ui, top->uio_in = uio;
    top->clk = 1, top->eval();
    if (apart()) rival();
    top->clk = 0, top->eval();
  }

  // a rival host asks for memory on a clock where our chip uses it, as often as its port allows or from one instruction on
  Random dice{1};
  bool always = false;
  long ticks = 0, asked = 0, met = 0;   // clocks so far, when a last request began, and how many met our chip
  bool asks = false, waits = false;
  vector<int> places;                   // instructions which use memory, one of these is its aim
  int aim = -1, missed = 0;
  long eager = 0;                       // it asks up to this clock
  void rival() {
    ticks++;
    if (waits && !INSIDE(core, h_waits)) fail("a rival host has no turn");
    waits = false;
    bool real = INSIDE(host, h_dmem_rd) | INSIDE(host, h_dmem_wr) | INSIDE(host, h_push) | INSIDE(host, h_pull);
    if (real && !asks) asked = ticks;
    asks = real;
    host.some = INSIDE(core, s_some);
    if (!INSIDE(core, x_mem)) return;
    int at = INSIDE(core, x_pc);
    if (std::find(places.begin(), places.end(), at) == places.end()) places.push_back(at);
    if (aim < 0 || eager && ticks > eager || ++missed > 64) eager = 0, missed = 0, aim = places[dice.below(places.size())];
    if (!eager && at == aim) eager = ticks + 3 * apart();
    if (real || host.on || ticks - asked < apart() || !always && !eager) return;
    INSIDE(host, h_dmem_rd) = 1;
    top->eval();
    asks = waits = true;
    asked = ticks, met++;
  }

  void resolve() {
    for (int i = 0; i < wires; i++) {
      ours[i] = top->uio_oe >> i & 1;
      if (ours[i] && on[i]) fail("two drivers on wire %d", i);
      int v = ours[i] ? top->uio_out >> i & 1 : on[i] ? out[i] : idle[i];
      if (v != pad[i]) log[i].push_back({double(now), v});
      pad[i] = v;
    }
  }

  void reset() {
    top->ena = 1, top->rst_n = 0;
    for (int i = 0; i < 4; i++) pad[i] = idle[i];
    for (int i = 0; i < 10; i++) clock(0x1f | Host::CS, 0xff);
    top->rst_n = 1;
    for (int i = 0; i < 10; i++) clock(0x1f | Host::CS, 0xff);
  }

  uint8_t levels() const {
    int v = 0xf0;
    for (int i = 0; i < 4; i++) v |= pad[i] << i;
    return v;
  }

  // frames of a host while a program is loaded
  void load(const vector<vector<uint16_t>> &frames) {
    for (auto &f : frames) {
      vector<int> bits;
      Host::bits(bits, f[0], 8);
      for (size_t i = 1; i < f.size(); i++) Host::bits(bits, f[i], 16);
      for (int b : bits) {
        for (int i = 0; i < 4; i++) clock(0x1f | (b ? Host::MOSI : 0), levels());
        for (int i = 0; i < 4; i++) clock(0x1f | (b ? Host::MOSI : 0) | Host::SCK, levels());
      }
      for (int i = 0; i < 8; i++) clock(0x1f | Host::CS, levels());
    }
  }

  void step() {
    if (now > end) fail("no end after %ld clocks", now);
    while (!plan.empty() && plan.front().at <= now) {
      auto p = plan.front();
      plan.pop_front();
      on[p.wire] = p.on, out[p.wire] = p.level;
    }
    resolve();
    clock(0x1f | host.step(top->uo_out >> 7 & 1), levels());
    now++;
    if (each) each();
  }
  void until(double t) {
    while (now < t) step();
  }
  // next change of a wire after `from`, or nothing up to a time
  bool change(int wire, size_t &from, double limit, Change &c) {
    while (log[wire].size() <= from) {
      if (now >= limit) return false;
      step();
    }
    c = log[wire][from++];
    return true;
  }
  void drive(double at, int wire, int level, int on = 1) {
    if (pins()) {
      at += int(dice.below(3)) - 1;
      for (auto &p : plan)
        if (p.wire == wire) at = std::max(at, p.at);
    }
    auto p = plan.end();
    while (p != plan.begin() && (p - 1)->at > at) p--;
    plan.insert(p, {at, wire, level, on});
  }
};

// ---- frames as levels of a line ----
struct Shape {          // a level and how many units it lasts
  int level;
  double units;
};

struct Lines {
  const Sheet &s;
  double bit, unit;     // clocks

  explicit Lines(const Sheet &sheet) : s(sheet) {
    bit = 60e6 / s.rate;
    unit = s.code == "manchester" || s.code == "biphase" || s.code == "clock" ? bit / 2 : bit;
  }
  int active() const { return !s.rest; }

  // bits of a frame in order of time, stuffed bits come later
  vector<int> bits(const vector<Word> &words) const {
    vector<int> out;
    for (auto &w : words) {
      int ones = 0;
      for (int i = 0; i < w.bits; i++) {
        int at = s.low_first ? i : w.bits - 1 - i, b = w.value >> at & 1;
        out.push_back(b ^ (at == w.broken)), ones += b;
      }
      if (s.parity >= 0) out.push_back((ones + s.parity) & 1);
    }
    return out;
  }
  bool full(int run, int last) const {
    return s.stuff && run == s.stuff && (s.stuffed == "equal" || last == (s.stuffed == "ones"));
  }
  vector<int> stuffed(const vector<int> &in) const {
    if (!s.stuff) return in;
    vector<int> out;
    int run = 0, last = -1;
    for (int b : in) {
      run = b == last ? run + 1 : 1, last = b;
      out.push_back(b);
      if (full(run, last)) out.push_back(!b), run = 1, last = !b;
    }
    return out;
  }

  // levels of a frame, a code may depend on a level before
  vector<Shape> levels(const vector<Word> &words) const {
    vector<Shape> out;
    int level = s.rest;
    auto put = [&](int v, double n) { out.push_back({level = v, n}); };
    if (s.code == "uart") {
      for (auto &w : words)
        for (int at = 0; at < w.bits; at += s.chr) {
          int low = s.low_first ? at : w.bits - s.chr - at;
          uint32_t c = w.value >> low & ((1u << s.chr) - 1);
          put(!s.rest, 1);
          int one = s.rest;     // a one looks like rest
          for (int b : bits({{c, s.chr, false, w.broken - low}})) put(b ? one : !one, 1);
          put(s.rest, s.stops);
        }
      return out;
    }
    vector<int> all = stuffed(bits(words));
    if (s.code == "pulse") {
      if (!s.lead.empty()) put(!s.rest, s.lead[0]), put(s.rest, s.lead[1]);
      for (int b : all) put(!s.rest, s.pulse[2 * b]), put(s.rest, s.pulse[2 * b + 1]);
      if (s.stops) put(!s.rest, s.stops);
      return out;
    }
    all.insert(all.begin(), s.lead.begin(), s.lead.end());
    for (int b : all) {
      if (s.code == "plain") put(b, 1);
      if (s.code == "flip") put(b == s.kind[0] - '0' ? !level : level, 1);
      if (s.code == "manchester") {
        int first = b ^ (s.kind == "rise");
        put(first, 1), put(!first, 1);
      }
      if (s.code == "biphase") {
        put(!level, 1);
        put(b == s.kind[0] - '0' ? !level : level, 1);
      }
    }
    return out;
  }
};

// a line as a receiver with a clock of its own sees it, each level has to last whole units
struct Ear {
  World &w;
  const Lines &l;
  int wire;
  size_t from;          // changes looked at
  double pos = 0;       // where a next unit starts
  double since = 0;     // last change
  int level, kept = -1;

  Ear(World &w, const Lines &l, int wire) : w(w), l(l), wire(wire), from(w.log[wire].size()), level(l.s.rest) {}

  // first change of a frame up to a time, returns when its first bit started
  bool start(double limit, double &at) {
    Change c;
    if (!w.change(wire, from, limit, c)) return false;
    pos = since = c.at;
    kept = -1;
    level = c.level;
    // a first half at level rest hides a start
    bool hidden = l.s.code == "manchester" && (l.s.lead[0] ^ (l.s.kind == "rise")) == l.s.rest;
    at = hidden ? c.at - l.unit : c.at;
    if (hidden) kept = l.s.rest;
    from--;             // unit looks at this change again
    return true;
  }
  int unit() {
    if (kept >= 0) {
      int v = kept;
      kept = -1;
      return v;
    }
    w.until(pos + l.unit / 2);
    auto &log = w.log[wire];
    int seen = 0;
    for (; from < log.size(); from++) {
      double off = log[from].at - pos;
      double most = 0.1 * l.unit + l.s.error * (pos - since) + 0.01;
      if (seen++) fail("two level changes within one unit");
      if (fabs(off) > most) fail("a level change came %.1f clocks off, where %.1f is allowed", off, most);
      pos = since = log[from].at;
      level = log[from].level;
    }
    pos += l.unit;
    return level;
  }
  void expect(int v, const char *what) {
    if (unit() != v) fail("%s has a wrong level", what);
  }
};

// takes bits out of levels, one at a time
struct Reading {
  Ear &e;
  const Sheet &s;
  int before;           // level of a line before this bit
  int run = 0, last = -1, room = 0, ones = 0;

  explicit Reading(Ear &e) : e(e), s(e.l.s), before(e.l.s.rest) {}

  int raw() {
    int mark = !s.rest;
    if (s.code == "plain") return e.unit();
    if (s.code == "flip") {
      int v = e.unit(), was = before;
      before = v;
      return (v != was) == (s.kind == "1");
    }
    if (s.code == "manchester") {
      int a = e.unit(), b = e.unit();
      if (a == b) fail("no level change in middle of a bit");
      return a ^ (s.kind == "rise");
    }
    if (s.code == "biphase") {
      int a = e.unit(), b = e.unit(), was = before;
      if (a == was) fail("no level change at start of a bit");
      before = b;
      return (a != b) == (s.kind == "1");
    }
    // pulses
    int m0 = s.pulse[0], s0 = s.pulse[1], m1 = s.pulse[2], s1 = s.pulse[3];
    int m = std::min(m0, m1), n = std::min(s0, s1), b = -1;
    for (int i = 0; i < m; i++) e.expect(mark, "a mark");
    if (m0 != m1) {
      b = (e.unit() == mark) == (m1 > m0);
      int left = (b ? m1 : m0) - m - 1;
      if ((b ? m1 : m0) > m) {
        for (int i = 0; i < left; i++) e.expect(mark, "a mark");
        n = b ? s1 : s0;
      } else {
        n = (b ? s1 : s0) - 1;
      }
      for (int i = 0; i < n; i++) e.expect(s.rest, "a space");
      return b;
    }
    for (int i = 0; i < n; i++) e.expect(s.rest, "a space");
    int next = e.unit();
    if (next == mark) {
      e.kept = mark;
      return s1 < s0;
    }
    for (int i = n + 1; i < std::max(s0, s1); i++) e.expect(s.rest, "a space");
    return s1 > s0;
  }
  void lead() {
    if (s.code == "pulse") {
      if (s.lead.empty()) return;
      for (int i = 0; i < s.lead[0]; i++) e.expect(!s.rest, "a lead");
      for (int i = 0; i < s.lead[1]; i++) e.expect(s.rest, "a lead");
      return;
    }
    for (int b : s.lead)
      if (raw() != b) fail("a lead has a wrong bit");
  }
  void extra() {        // after a run, also behind a last bit
    if (!e.l.full(run, last)) return;
    int b = raw();
    if (b == last) fail("a stuffed bit is missing");
    run = 1, last = b;
  }
  int bit() {
    int b = raw();
    run = b == last ? run + 1 : 1, last = b;
    if (s.stuff) extra();
    return b;
  }
  uint32_t word(int bits) {
    uint32_t v = 0;
    if (s.code == "uart") {
      for (int at = 0; at < bits; at += s.chr) {
        e.expect(!s.rest, "a start bit");
        uint32_t c = 0;
        int sum = 0;
        for (int i = 0; i < s.chr; i++) {
          uint32_t b = e.unit() == s.rest;
          sum += b, c |= b << (s.low_first ? i : s.chr - 1 - i);
        }
        if (s.parity >= 0 && (sum + (e.unit() == s.rest) & 1) != s.parity) fail("a parity bit is wrong");
        for (int i = 0; i < s.stops; i++) e.expect(s.rest, "a stop bit");
        v |= c << (s.low_first ? at : bits - s.chr - at);
      }
      return v;
    }
    int sum = 0;
    for (int i = 0; i < bits; i++) {
      uint32_t b = bit();
      sum += b, v |= b << (s.low_first ? i : bits - 1 - i);
    }
    if (s.parity >= 0 && (sum + bit() & 1) != s.parity) fail("a parity bit is wrong");
    return v;
  }
  void close() {
    if (s.code == "pulse" && s.stops)
      for (int i = 0; i < s.stops; i++) e.expect(!s.rest, "a stop mark");
    // a run which a last bit fills was looked at in bit
  }
};
