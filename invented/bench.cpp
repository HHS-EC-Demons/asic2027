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
