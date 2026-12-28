// SPDX-License-Identifier: Apache-2.0
// plays both ends of described protocols against our chip
//   bench tasks.txt part parts, prints one line of json for each protocol
#include <algorithm>
#include <cstring>
#include <fstream>
#include <memory>
#include "line.h"

enum Kind { GOOD, BROKEN, OTHER, SILENT };

struct Play {
  const Sheet &s;
  Lines l;
  World w;
  Random rnd;
  vector<uint16_t> memory = vector<uint16_t>(64), expect;
  double end = 0;       // of last exchange
  double scale = 1;     // bit of our model, in bits
  double longest;       // bits of a longest exchange
  int data, back;
  bool shared;

  Play(const Sheet &sheet, Vchip *top, uint64_t seed)
      : s(sheet), l(sheet), w(top, sheet.wires.size()), rnd{seed} {
    data = s.wire("data");
    back = s.wire("back") < 0 ? data : s.wire("back");
    shared = back == data && !s.reply.empty();
    bool clocked = s.code == "clock";
    for (int i = 0; i < w.wires; i++) w.idle[i] = clocked && s.wires[i] != "clock" ? 1 : s.rest;
    if (s.select >= 0) w.idle[s.wire("select")] = !s.select;
    for (auto &m : memory) m = rnd.next();
    longest = 64 + s.gap + s.late;
    for (auto *side : {&s.send, &s.reply})
      for (auto &f : *side) longest += (s.width(f) + 1) * most(f) * 1.5 * widest() + 2;
  }
  double widest() const {       // units of a longest bit
    if (s.code == "pulse") return std::max(s.pulse[0] + s.pulse[1], s.pulse[2] + s.pulse[3]);
    return s.code == "uart" ? 1.0 + s.stops / 5.0 : 1;
  }
  int most(const Item &f) const {
    if (!f.many) return 1;
    if (f.count.empty()) return f.add;
    const Item *c = s.find(f.count);
    return (c->fixed ? c->value : c->high) + f.add;
  }

  Values draw(int turn) {
    Values v;
    for (auto &f : s.send) {
      if (f.check) continue;
      if (f.many) {
        auto &x = v[f.name];
        for (int i = times(f, v); i > 0; i--) x.push_back(rnd.next() & f.mask());
      } else if (f.fixed) {
        v[f.name] = {f.value};
      } else if (is_count(s, f.name)) {
        v[f.name] = {turn == 0 ? f.low : turn == 1 ? f.high : f.low + rnd.below(f.high - f.low + 1)};
      } else {
        v[f.name] = {f.high - f.low == ~0u ? rnd.next() : f.low + rnd.below(f.high - f.low + 1)};
      }
    }
    return v;
  }
  // one bit goes wrong, but never in a count, since a frame then has another length
  void hurt(vector<Word> &words) {
    vector<int> which;
    for (size_t i = 0; i < words.size(); i++)
      if (!words[i].counts) which.push_back(i);
    Word &x = words[which[rnd.below(which.size())]];
    x.broken = rnd.below(x.bits);
  }

  // ---- what a model sends ----
  double talk(double at, int wire, const vector<Word> &words, bool leave) {
    int now = s.rest;
    double pos = at, unit = l.unit * scale;
    w.drive(at - 0.2 * unit, wire, now);
    for (auto &x : l.levels(words)) {
      if (x.level != now) w.drive(pos + 0.1 * unit * rnd.stray(), wire, now = x.level);
      pos += x.units * unit;
    }
    if (now != s.rest) w.drive(pos + 0.1 * unit * rnd.stray(), wire, s.rest);
    if (leave) w.drive(pos + 0.5 * l.bit, wire, s.rest, 0);
    return pos;
  }

  void compare(Reading &r, const vector<Word> &words, const char *who) {
    r.lead();
    for (size_t i = 0; i < words.size(); i++) {
      uint32_t v = r.word(words[i].bits);
      if (v != words[i].value) fail("word %zu of %s is %#x and should be %#x", i, who, v, words[i].value);
    }
    r.close();
    r.e.expect(s.rest, "a line behind its frame");
  }

  // a host has read all we expect, and nothing else
  void host(double limit) {
    while (w.host.got.size() < expect.size()) {
      if (w.now > limit) fail("a host got %zu of %zu words", w.host.got.size(), expect.size());
      w.step();
    }
    for (size_t i = 0; i < w.host.got.size(); i++)
      if (i >= expect.size() || w.host.got[i] != expect[i])
        fail("word %zu for a host is %#x and should be %s", i, w.host.got[i],
             i < expect.size() ? std::to_string(expect[i]).c_str() : "absent");
  }

  // ---- our chip is a device ----
  void ask(Kind kind, int turn) {
    Values v = draw(turn);
    if (kind == OTHER) {
      vector<const Item *> fixed;
      for (auto &f : s.send)
        if (f.fixed) fixed.push_back(&f);
      auto *f = fixed[rnd.below(fixed.size())];
      v[f->name][0] ^= 1u << rnd.below(f->bits);
    }
    vector<Word> words = words_of(s, s.send, v), answer;
    if (!s.reply.empty()) answer = words_of(s, s.reply, joined(v, answer_to(s, v, memory)));
    if (kind == BROKEN) hurt(words);
    double bit = l.bit * scale;
    double at = std::max(w.now + 2.0, end + s.gap * bit);
    if (s.select >= 0) {
      w.drive(at, s.wire("select"), s.select);
      at += s.before * bit;
    }
    if (s.code == "clock") {
      ask_clocked(kind, at, words, answer);
    } else {
      end = talk(at, data, words, shared);
      if (!s.reply.empty()) hear_answer(kind, answer);
    }
    if (s.select >= 0) {
      w.drive(end += s.behind * bit, s.wire("select"), !s.select);
      w.until(end);
    }
    if (kind == GOOD) {
      size_t before = expect.size();
      host_words(s, s.send, v, false, expect);
      if (expect.size() == before) expect.push_back(0);
    } else {
      end += (longest + s.gap) * l.bit;         // time enough to see a frame has ended
    }
    host(std::max(double(w.now), end) + 40000);
  }
  static Values joined(Values a, const Values &b) {
    for (auto &x : b) a[x.first] = x.second;
    return a;
  }

  void hear_answer(Kind kind, const vector<Word> &answer) {
    w.until(end + (shared ? 0.5 * l.bit + 1 : 0));
    Ear e(w, l, back);
    double at, last = end + (s.late + 0.25) * l.bit;
    bool any = e.start(last + (s.code == "manchester" ? l.unit : 0), at);
    if (kind != GOOD) {
      if (any) fail("an answer comes to a frame which should get none");
      return;
    }
    if (!any) fail("no answer comes");
    if (at < end + (s.soon - 0.25) * l.bit || at > last) fail("an answer comes after %.2f bits", (at - end) / l.bit);
    Reading r(e);
    compare(r, answer, "an answer");
    end = e.pos - l.unit;
    if (shared) {
      w.until(end + l.bit);
      if (w.ours[back]) fail("our chip still drives a shared wire one bit after its frame");
    }
  }

  // level of a wire around an edge which takes it
  int taken(int wire, double at) {
    w.until(at + 0.1 * l.bit + 1);
    int v = w.pad[wire];
    for (int i = w.log[wire].size(); i-- > 0;) {
      auto &c = w.log[wire][i];
      if (c.at > at - 0.1 * l.bit && c.at < at + 0.1 * l.bit) fail("a bit changes %.1f clocks from an edge which takes it", c.at - at);
      if (c.at < at) break;
      v = !c.level;
    }
    return v;
  }

  void ask_clocked(Kind kind, double at, const vector<Word> &words, const vector<Word> &answer) {
    vector<int> out = l.bits(words), want = l.bits(answer);
    int n = out.size(), m = want.size(), all = n + (m ? s.soon + m : 0), ck = s.wire("clock");
    double T = l.bit * scale, H = T / 2;
    if (s.select < 0) at += T;
    bool early = s.kind == "first";
    vector<double> edge(2 * all);
    for (int i = 0; i < 2 * all; i++) edge[i] = at + i * H + 0.1 * H * rnd.stray();
    auto shift = [&](int i) { return early ? (i ? edge[2 * i - 1] : at - H / 2) : edge[2 * i]; };
    for (int i = 0; i < all; i++) {
      if (i < n) w.drive(shift(i) + 0.1 * T * rnd.part(), data, out[i]);
      if (i == n && shared) w.drive(shift(i) + 0.1 * T * rnd.part(), data, 1, 0);
      w.drive(edge[2 * i], ck, !s.rest);
      w.drive(edge[2 * i + 1], ck, s.rest);
    }
    for (int i = n; i < all; i++) {
      int v = taken(back, edge[2 * i + !early]);
      if (kind != GOOD) {
        if (w.ours[back]) fail("an answer comes to a frame which should get none");
      } else if (i >= n + s.soon && v != want[i - n - s.soon]) {
        fail("bit %d of an answer is wrong", i - n - s.soon);
      }
    }
    end = edge[2 * all - 1];
    if (m && kind == GOOD) {
      w.until(end + 0.7 * T);
      if (shared && w.ours[back]) fail("our chip still drives a shared wire after its frame");
    }
  }

  // ---- our chip is a controller ----
  void serve(Kind kind, int turn, const Values &v) {
    Values a;
    vector<Word> words = words_of(s, s.send, v), answer;
    if (!s.reply.empty()) a = joined(v, answer_to(s, v, memory)), answer = words_of(s, s.reply, a);
    if (kind == BROKEN) hurt(answer);
    double on = -1, tol = 0.25 * l.bit;
    int sel = s.wire("select");
    Change c;
    if (sel >= 0) {
      if (!w.change(sel, seen_select, w.now + budget(), c)) fail("no frame comes");
      on = c.at;
      if (turn && on < end + s.gap * l.bit - tol) fail("select rests %.1f bits", (on - end) / l.bit);
    }
    if (s.code == "clock") {
      serve_clocked(kind, turn, on, words, answer);
    } else {
      double at;
      ear->from = std::max(ear->from, mark);
      if (!ear->start(w.now + budget(), at)) fail("no frame comes");
      if (on >= 0 && at < on + s.before * l.bit - tol) fail("a frame starts %.1f bits after select", (at - on) / l.bit);
      if (on < 0 && turn && at < end + s.gap * l.bit - tol) fail("wires rest %.1f bits between frames", (at - end) / l.bit);
      ear->level = s.rest;
      Reading r(*ear);
      compare(r, words, "a frame");
      end = ear->pos - l.unit;
      if (!s.reply.empty()) {
        if (shared) {
          w.until(end + std::min(1.0, s.soon - 0.25) * l.bit);
          if (w.ours[back]) fail("our chip still drives a shared wire after its frame");
        }
        if (kind != SILENT) {
          double wait = (s.soon + (s.late - s.soon) * rnd.part()) * l.bit;
          end = talk(end + wait, back, answer, shared);
          w.until(end + l.bit);
        }
      }
      mark = w.log[data].size();
    }
    if (sel >= 0) {
      if (!w.change(sel, seen_select, w.now + budget(), c)) fail("select stays on");
      if (kind == GOOD && c.at < end + s.behind * l.bit - tol) fail("select ends %.1f bits after a frame", (c.at - end) / l.bit);
      end = c.at;
    }
    if (s.reply.empty()) {
      expect.push_back(0);
    } else if (kind == GOOD) {
      expect.push_back(0);
      host_words(s, s.reply, a, true, expect);
    } else if (kind == BROKEN) {
      expect.push_back(1);
    } else {
      silent(v);
    }
  }
  Ear *ear = nullptr;
  size_t mark = 0, seen_select = 0, seen_clock = 0;
  double budget() const { return 4 * longest * l.bit + 200000; }
