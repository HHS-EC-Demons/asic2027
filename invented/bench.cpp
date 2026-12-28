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
