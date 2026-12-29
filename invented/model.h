// SPDX-License-Identifier: Apache-2.0
// a description as its other side reads it, written from docs/describe.md and from nothing else
#pragma once
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <sstream>
#include <string>
#include <vector>
using std::string;
using std::vector;

struct Fail {
  string why;
};
[[noreturn]] inline void fail(const char *text, ...) {
  char line[300];
  va_list args;
  va_start(args, text);
  vsnprintf(line, sizeof line, text, args);
  va_end(args);
  throw Fail{line};
}

struct Item {
  string name, count, answer;   // count is a field, answer is what a device sends back
  int bits = 0, add = 0;
  bool check = false, many = false, fixed = false;
  uint32_t value = 0, low = 0, high = 0;
  uint32_t mask() const { return bits == 32 ? ~0u : (1u << bits) - 1; }
};

struct Sheet {
  vector<string> wires;
  string code, kind;
  double rate = 0, error = 0.01;
  int rest = 1, chr = 0, stops = 1, parity = -1, stuff = 0, gap = 8;
  bool low_first = false;
  string stuffed;
  vector<int> lead, pulse;
  int select = -1, before = 1, behind = 1;      // active level of select, bits around a frame
  vector<Item> send, reply;
  int soon = 0, late = 0;                       // bits until an answer
  struct { string kind; int bits = 0; uint32_t poly = 0, init = 0, exor = 0; bool refin = false, refout = false, negate = false; } sum;

  int wire(const string &role) const {
    for (size_t i = 0; i < wires.size(); i++)
      if (wires[i] == role) return i;
    return -1;
  }
  const Item *find(const string &name) const {
    for (auto &f : send)
      if (f.name == name) return &f;
    return nullptr;
  }

  explicit Sheet(const string &text) {
    std::istringstream all(text);
    string line;
    while (getline(all, line)) {
      line = line.substr(0, line.find('#'));
      std::istringstream in(line);
      string key, word;
      if (!(in >> key)) continue;
      vector<string> w;
      while (in >> word) w.push_back(word);
      read(key, w);
    }
  }

  static uint32_t num(const string &t) { return std::stoul(t, nullptr, t.rfind("0b", 0) == 0 ? 2 : 0); }

  void read(const string &key, const vector<string> &w) {
    if (key == "wires") wires = w;
    if (key == "rate") {
      rate = std::stod(w[0]);
      if (w.size() > 1) error = std::stod(w[1]) / 100;
    }
    if (key == "rest") rest = w[0] == "high";
    if (key == "order") low_first = w[0] == "low";
    if (key == "parity") parity = w[0] == "odd";
    if (key == "gap") gap = num(w[0]);
    if (key == "stuff") stuff = num(w[0]), stuffed = w[1];
    if (key == "code") {
      code = w[0];
      if (code == "pulse") {
        for (int i = 1; i < 5; i++) pulse.push_back(num(w[i]));
        stops = w.size() > 6 ? num(w[6]) : 0;
      } else if (code == "uart") {
        chr = num(w[1]);
        if (w.size() > 3) stops = num(w[3]);
      } else if (w.size() > 1) {
        kind = w[1];
      }
    }
    if (key == "lead") {
      if (code == "pulse")
        for (auto &t : w) lead.push_back(num(t));
      else
        for (auto &t : w)
          for (char c : t) lead.push_back(c - '0');
    }
    if (key == "select") {
      select = w[0] == "high";
      if (w.size() > 2) before = num(w[1]), behind = num(w[2]);
    }
    if (key == "check") {
      sum.kind = w[0], sum.bits = num(w[1]);
      for (size_t i = 2; i < w.size(); i++) {
        if (w[i] == "poly") sum.poly = num(w[++i]);
        else if (w[i] == "init") sum.init = num(w[++i]);
        else if (w[i] == "xor") sum.exor = num(w[++i]);
        else if (w[i] == "refin") sum.refin = true;
        else if (w[i] == "refout") sum.refout = true;
        else if (w[i] == "negate") sum.negate = true;
      }
    }
    if (key == "send")
      for (auto &t : w) send.push_back(item(t));
    if (key == "reply") {
      size_t dots = w[1].find("..");
      soon = num(w[1].substr(0, dots));
      late = dots == string::npos ? soon : num(w[1].substr(dots + 2));
      for (size_t i = 2; i < w.size(); i++) {
        reply.push_back(item(w[i]));
        Item &f = reply.back();
        if (f.check) continue;
        f.answer = w[i].substr(w[i].find('=') + 1);
        f.fixed = false;
      }
    }
  }

  // name:bits, name:bits=value, name:bits=low..high, name:bits*count+1 or check
  Item item(const string &t) {
    Item f;
    if (t == "check") {
      f.check = true;
      f.bits = sum.bits;        // may still be 0 here, see width
      return f;
    }
    size_t colon = t.find(':'), eq = t.find('=');
    f.name = t.substr(0, colon);
    string shape = t.substr(colon + 1, eq == string::npos ? eq : eq - colon - 1);
    size_t star = shape.find('*');
    f.bits = num(shape.substr(0, star));
    f.high = f.mask();
    if (star != string::npos) {
      f.many = true;
      string c = shape.substr(star + 1);
      size_t sign = c.find_first_of("+-");
      if (sign != string::npos) f.add = std::stoi(c.substr(sign)), c = c.substr(0, sign);
      if (isdigit(c[0])) f.add = num(c);
      else f.count = c;
    }
    if (eq != string::npos && isdigit(t[eq + 1])) {
      string v = t.substr(eq + 1);
      size_t dots = v.find("..");
      if (dots != string::npos) f.low = num(v.substr(0, dots)), f.high = num(v.substr(dots + 2));
      else if (v.find_first_not_of("0123456789abcdefxABCDEFX") == string::npos) f.fixed = true, f.value = num(v);
    }
    return f;
  }
  int width(const Item &f) const { return f.check ? sum.bits : f.bits; }
};

typedef std::map<string, vector<uint32_t>> Values;

// ---- what a frame holds ----
struct Word {
  uint32_t value;
  int bits;
  bool counts;          // tells how long a frame is
  int broken = -1;      // a bit which goes wrong on its way
};

inline uint32_t mirror(uint32_t v, int bits) {
  uint32_t r = 0;
  for (int i = 0; i < bits; i++) r |= (v >> i & 1) << (bits - 1 - i);
  return r;
}

// a check over words, one bit at a time and with its highest power on top
inline uint32_t check_of(const Sheet &s, const vector<Word> &words) {
  auto &c = s.sum;
  uint32_t mask = (1u << c.bits) - 1, r = c.init;
  for (auto &w : words) {
    if (c.kind == "crc") {
      for (int i = 0; i < w.bits; i++) {
        uint32_t bit = w.value >> (c.refin ? i : w.bits - 1 - i) & 1;
        bool top = (r >> (c.bits - 1) & 1) ^ bit;
        r = r << 1 & mask;
        if (top) r ^= c.poly;
      }
    } else {
      for (int at = 0; at < w.bits; at += c.bits) {
        uint32_t part = w.value >> at & mask;
        r = c.kind == "sum" ? r + part & mask : r ^ part;
      }
    }
  }
  if (c.refout) r = mirror(r, c.bits);
  if (c.negate) r = 0 - r;
  return (r ^ c.exor) & mask;
}

inline int times(const Item &f, const Values &v) { return f.many ? (f.count.empty() ? 0 : v.at(f.count)[0]) + f.add : 1; }

inline bool is_count(const Sheet &s, const string &name) {
  for (auto *side : {&s.send, &s.reply})
    for (auto &f : *side)
      if (f.many && f.count == name) return true;
  return false;
}

inline vector<Word> words_of(const Sheet &s, const vector<Item> &fields, const Values &v) {
  vector<Word> out;
  for (auto &f : fields) {
    if (f.check) out.push_back({check_of(s, out), s.sum.bits, false});
    else
      for (uint32_t x : v.at(f.name)) out.push_back({x, f.bits, is_count(s, f.name) && !f.many});
  }
  return out;
}

// value of an answer, terms are taken from left to right
struct Reader {
  const Sheet &s;
  const Values &sent;
  const vector<uint16_t> &memory;
  int turn, half;       // which word of a repeated field, which 16 bits of a wide one
  bool wide, many;
  string t;
  size_t at = 0;

  uint32_t sum() {
    uint32_t v = 0;
    char act = '+';
    while (at < t.size() && t[at] != ']') {
      if (strchr("+-^", t[at])) {
        act = t[at++];
        continue;
      }
      uint32_t x = term();
      v = act == '+' ? v + x : act == '-' ? v - x : v ^ x;
    }
    return v;
  }
  uint32_t term() {
    size_t from = at;
    while (at < t.size() && (isalnum(t[at]) || t[at] == '_')) at++;
    string w = t.substr(from, at - from);
    if (w.empty()) fail("cannot read %s", t.c_str());
    if (isdigit(w[0])) return Sheet::num(w);
    if (w == "memory" && at < t.size() && t[at] == '[') {
      at++;
      uint32_t place = sum();
      at++;
      int each = wide ? 2 : 1;
      if (many) place += turn * each;
      uint32_t v = memory[place & 63];
      return wide ? v | memory[(place + 1) & 63] << 16 : v;
    }
    auto &x = sent.at(w);
    return x[x.size() > 1 || s.find(w)->many ? turn : 0];
  }
};

inline Values answer_to(const Sheet &s, const Values &sent, const vector<uint16_t> &memory) {
  Values out;
  for (auto &f : s.reply) {
    if (f.check) continue;
    for (int i = 0; i < times(f, sent); i++) {
      Reader r{s, sent, memory, i, 0, f.bits > 16, f.many, f.answer};
      out[f.name].push_back(r.sum() & f.mask());
    }
    if (!times(f, sent)) out[f.name] = {};
  }
  return out;
}

// is an answer field one value for every request
inline bool constant(const Sheet &s, const Item &f, uint32_t &value) {
  if (f.check || f.many) return false;
  string t = f.answer, w;
  Values v;
  for (size_t i = 0; i <= t.size(); i++) {
    if (i < t.size() && (isalnum(t[i]) || t[i] == '_')) {
      w += t[i];
      continue;
    }
    if (!w.empty() && !isdigit(w[0])) {
      const Item *g = s.find(w);
      if (!g || !g->fixed) return false;
      v[w] = {g->value};
    }
    w.clear();
  }
  vector<uint16_t> none(64);
  Reader r{s, v, none, 0, 0, false, false, t};
  value = r.sum() & f.mask();
  return true;
}

// 16 bit words a host sees, constants are left out
inline void host_words(const Sheet &s, const vector<Item> &fields, const Values &v, bool reply, vector<uint16_t> &out) {
  for (auto &f : fields) {
    uint32_t c;
    if (f.check || (reply ? constant(s, f, c) : f.fixed)) continue;
    for (uint32_t x : v.at(f.name)) {
      out.push_back(x);
      if (f.bits > 16) out.push_back(x >> 16);
    }
  }
}
