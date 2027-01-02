// SPDX-License-Identifier: Apache-2.0
// plays both ends of described protocols against our chip
//   bench tasks.txt part parts, prints one line of json for each protocol
//   bench search library.txt id, hides one protocol among all of a library
//   bench raw levels.txt, plays levels as these stand in a file, see margin.py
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
  int pattern = -1;     // all words repeat one of PATTERNS, or hold random bits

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

  static constexpr uint32_t PATTERNS[] = {0, ~0u, 0x55555555, 0xaaaaaaaa};
  uint32_t fill() { return pattern < 0 ? rnd.next() : PATTERNS[pattern]; }

  // words with most level changes in a given time on a wire which our chip hears, since its tape needs time for each
  void busiest(const vector<Item> &heard) {
    double best = -1;
    int found = 0;
    for (pattern = 0; pattern < 4; pattern++) {
      memory.assign(64, fill());
      Values v = draw(1);
      vector<Word> words = words_of(s, heard, joined(v, answer_to(s, v, memory)));
      double changes = 0, units = 1;
      int now = s.rest;
      auto put = [&](int level, double n) { changes += level != now, units += n, now = level; };
      for (auto &x : l.levels(words)) put(x.level, x.units);
      if (s.code == "clock")
        for (int b : l.bits(words)) put(b, 1);
      if (changes / units > best) best = changes / units, found = pattern;
    }
    pattern = found, memory.assign(64, fill());
  }

  Values draw(int turn) {
    Values v;
    for (auto &f : s.send) {
      if (f.check) continue;
      if (f.many) {
        auto &x = v[f.name];
        for (int i = times(f, v); i > 0; i--) x.push_back(fill() & f.mask());
      } else if (f.fixed) {
        v[f.name] = {f.value};
      } else if (is_count(s, f.name)) {
        // fewest, most, then fewest again, since a program may still be busy with a longest frame
        v[f.name] = {turn == 1 ? f.high : turn < 3 ? f.low : f.low + rnd.below(f.high - f.low + 1)};
      } else {
        v[f.name] = {pattern >= 0 ? std::clamp(fill() & f.mask(), f.low, f.high) :
                     f.high - f.low == ~0u ? rnd.next() : f.low + rnd.below(f.high - f.low + 1)};
      }
    }
    return v;
  }
  // words where one bit may go wrong, a count is none, since a frame then has another length
  static vector<Word *> soft(vector<Word> &words) {
    vector<Word *> out;
    for (auto &w : words)
      if (!w.counts) out.push_back(&w);
    return out;
  }
  void hurt(vector<Word> &words) {
    auto which = soft(words);
    Word &x = *which[rnd.below(which.size())];
    x.broken = rnd.below(x.bits);
  }
  // values of a frame, one which can go wrong needs a word for that
  Values values(Kind kind, int turn, const vector<Item> &judged) {
    for (int tries = 0;; tries++) {
      Values v = draw(turn);
      if (kind != BROKEN) return v;
      auto words = words_of(s, judged, joined(v, answer_to(s, v, memory)));
      if (!soft(words).empty()) return v;
      if (tries == 1000) fail("no frame of this protocol can break");
    }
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
    Values v = values(kind, turn, s.send);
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
    if (getenv("TRACE")) printf("answer after %.2f clocks, %.3f bits\n", at - end, (at - end) / l.bit);
    if (at < end + (s.soon - 0.25) * l.bit || at > last) fail("an answer comes after %.2f bits", (at - end) / l.bit);
    Reading r(e);
    compare(r, answer, "an answer");
    end = e.pos - l.unit;
    if (shared) {
      w.until(end + 0.75 * l.bit);
      if (w.ours[back]) fail("our chip still drives a shared wire after its frame");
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
      w.until(end + 0.75 * T);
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
          w.until(end + 0.75 * l.bit);
          if (w.ours[back]) fail("our chip still drives a shared wire after its frame");
        }
        if (kind != SILENT) {
          // a pause counts by a device's clock, first a longest one by a slow clock, then a shortest by a fast one
          double part = turn < 2 ? 1 - turn : rnd.part();
          double wait = (s.soon + (s.late - s.soon) * part) * l.bit * scale;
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

  // nobody answers, and with a clock a controller then reads ones
  void silent(const Values &v) {
    if (s.code != "clock") {
      expect.push_back(2);
      return;
    }
    Values a = v;
    vector<Word> seen;
    bool good = true;
    for (auto &f : s.reply) {
      uint32_t ones = s.width(f) == 32 ? ~0u : (1u << s.width(f)) - 1, value;
      if (f.check) good &= check_of(s, seen) == ones;
      else if (constant(s, f, value)) good &= value == ones;
      else a[f.name].assign(times(f, v), ones);
      for (int i = 0; i < times(f, v); i++) seen.push_back({ones, s.width(f), false});
      if (s.parity >= 0 && times(f, v)) good &= (s.width(f) + 1) % 2 == s.parity;
    }
    expect.push_back(good ? 0 : 1);
    if (good) host_words(s, s.reply, a, true, expect);
  }

  void serve_clocked(Kind kind, int turn, double on, const vector<Word> &words, const vector<Word> &answer) {
    vector<int> want = l.bits(words), out = l.bits(answer);
    int n = want.size(), m = out.size(), all = n + (m ? s.soon + m : 0), ck = s.wire("clock");
    double T = l.bit, H = T / 2, last = 0;
    bool early = s.kind == "first";
    for (int i = 0; i < 2 * all; i++) {
      Change c;
      if (!w.change(ck, seen_clock, w.now + budget(), c)) fail("clock %d of %d is missing", i / 2, all);
      if (i == 0) {
        if (on >= 0 && c.at < on + s.before * T - 0.25 * T) fail("a clock starts %.1f bits after select", (c.at - on) / T);
        if (on < 0 && turn && c.at < end + s.gap * T - 0.25 * T) fail("a clock rests %.1f bits between frames", (c.at - end) / T);
      } else if (fabs(c.at - last - H) > (0.1 + s.error) * H + 0.01) {
        fail("half a clock lasts %.1f clocks and should last %.1f", c.at - last, H);
      }
      last = c.at;
      int bit = i / 2;
      if (i % 2 == !early && bit < n && taken(data, c.at) != want[bit]) fail("bit %d of a frame is wrong", bit);
      if (kind == SILENT || !m) continue;
      int next = (i + early) / 2 - n - s.soon;        // a bit which starts with this edge
      if ((i + early) % 2 == 0 && next >= 0 && next < m) w.drive(c.at + 0.02 * T + 0.08 * T * rnd.part(), back, out[next]);
      if (i % 2 == !early && bit == all - 1) w.drive(c.at + 0.25 * T, back, 1, 0);
    }
    end = last;
    Change c;
    size_t more = seen_clock;
    if (s.gap > 2 && w.change(ck, more, last + (s.gap - 1) * T, c)) fail("a clock runs on after %d", all);
  }

  void run(bool device) {
    vector<Kind> kinds = {GOOD, GOOD, GOOD, GOOD};
    bool fixed = false;
    for (auto &f : s.send) fixed |= f.fixed;
    auto &judged = device ? s.send : s.reply;
    bool checked = s.parity >= 0 && !judged.empty();
    for (auto &f : judged) checked |= f.check;
    if (checked) kinds.insert(kinds.end(), {BROKEN, GOOD});
    if (device ? fixed : !s.reply.empty()) kinds.insert(kinds.end(), {device ? OTHER : SILENT, GOOD});
    w.end = w.now + 400 + long(kinds.size() * 3 * budget());
    if (device) {
      end = w.now;
      for (int i = 0; i < w.wires; i++)
        if (i != back || s.reply.empty()) w.drive(w.now, i, w.idle[i]);
      w.until(w.now + 2000 + 2 * s.gap * l.bit);
      end = w.now - s.gap * l.bit;
      for (size_t i = 0; i < kinds.size(); i++) scale = 1 + (i % 2 ? -1 : 1) * s.error, ask(kinds[i], i);
      return;
    }
    Ear e(w, l, data);
    ear = &e;
    vector<Values> all;
    for (size_t i = 0; i < kinds.size(); i++) {
      all.push_back(values(kinds[i], i, s.reply));
      vector<uint16_t> words;
      host_words(s, s.send, all.back(), false, words);
      w.host.give.insert(w.host.give.end(), words.begin(), words.end());
    }
    for (size_t i = 0; i < kinds.size(); i++) scale = 1 + (i % 2 ? -1 : 1) * s.error, serve(kinds[i], i, all[i]);
    host(w.now + budget());
  }
};

struct Task {
  int id = 0;
  uint64_t seed = 0;
  string sheet, control[2];
  vector<vector<uint16_t>> program[2];
};

// name of a section, its lines, then a line with a dot
vector<Task> read(const char *path) {
  std::ifstream in(path);
  vector<Task> all;
  string line;
  while (getline(in, line)) {
    std::istringstream head(line);
    string what;
    int k = 0;
    head >> what;
    if (what == "task") {
      all.emplace_back();
      head >> all.back().id >> all.back().seed;
      continue;
    }
    head >> k;
    Task &t = all.back();
    while (getline(in, line) && line != ".") {
      if (what == "sheet") t.sheet += line + "\n";
      if (what == "control") t.control[k] += line + "\n";
      if (what == "program") {
        std::istringstream words(line);
        t.program[k].emplace_back();
        for (unsigned x; words >> std::hex >> x;) t.program[k].back().push_back(x);
      }
    }
  }
  return all;
}

long met;      // turns of a rival host which cost our chip a clock

string play(const Task &t, const string &text, int role, long &clocks) {
  auto top = std::make_unique<Vchip>();
  Sheet s(text);
  Play p(s, top.get(), t.seed * 2 + role);
  p.w.dice.s = ~(t.seed * 2 + role);
  p.w.always = !p.w.dice.below(4);
  if (getenv("BUSY") && p.w.dice.below(2)) p.busiest(role ? s.send : s.reply);
  p.w.end = 1l << 60;
  p.w.reset();
  p.w.load({[&] {
    vector<uint16_t> f = {0x20, 0};
    f.insert(f.end(), p.memory.begin(), p.memory.end());
    return f;
  }()});
  p.w.load(t.program[role]);
  string why;
  try {
    p.run(role);
  } catch (Fail &f) {
    why = f.why;
  }
  if (getenv("TRACE")) {
    for (int i = 0; i < p.w.wires; i++) {
      double last = 0;
      for (auto &c : p.w.log[i]) printf("%s %.0f %d after %.2f bits\n", s.wires[i].c_str(), c.at, c.level, (c.at - last) / p.l.bit), last = c.at;
    }
    for (auto x : p.w.host.got) printf("got %04x\n", x);
    for (auto x : p.expect) printf("expect %04x\n", x);
  }
  clocks = p.w.now, met += p.w.met;
  top->final();
  return why;
}

// a program, a dot, changes of wires as clock, wire and level, and a dot, prints what a host got
int raw(const char *path) {
  std::ifstream in(path);
  string line;
  while (getline(in, line)) {
    vector<vector<uint16_t>> program;
    do {
      std::istringstream words(line);
      program.emplace_back();
      for (unsigned x; words >> std::hex >> x;) program.back().push_back(x);
    } while (getline(in, line) && line != ".");
    auto top = std::make_unique<Vchip>();
    World w(top.get(), 4);
    w.end = 1l << 60;
    w.reset();
    w.load(program);
    long start = w.now, at = 0;
    while (getline(in, line) && line != ".") {
      std::istringstream change(line);
      int wire, level;
      change >> at >> wire >> level;
      w.drive(start + at, wire, level);
    }
    w.until(start + at + 2000);
    for (auto x : w.host.got) printf("%x ", x);
    printf("\n");
    top->final();
  }
  return 0;
}

#include "search.h"

// a protocol which our chip has to name out of a library
int search(const char *path, int id) {
  Library lib(path);
  auto top = std::make_unique<Vchip>();
  Sheet s(lib.sheets.at(id));
  Search x(lib, id, s, top.get());
  string why = x.run();
  printf("{\"id\": %d, \"result\": \"%s\", \"name\": %d, \"programs\": %zu, \"clocks\": %ld, \"named\": %ld, \"frames\": %zu, \"words\": %zu}\n",
         id, why.c_str(), x.name, x.tried, x.p.w.now, x.named, x.sent.size(), x.words.size());
  if (getenv("TRACE")) {
    for (auto &f : x.sent) {
      printf("frame %.0f to %.0f", f.from, f.to);
      for (auto v : f.words) printf(" %x", v);
      printf("\n");
    }
    printf("words");
    for (auto v : x.words) printf(" %x", v);
    printf("\n");
  }
  top->final();
  return 0;
}

int main(int n, char **a) {
  if (n == 4 && !strcmp(a[1], "search")) return search(a[2], atoi(a[3]));
  if (n == 3 && !strcmp(a[1], "raw")) return raw(a[2]);
  if (n < 4) return fprintf(stderr, "write bench tasks.txt part parts\n"), 1;
  int part = atoi(a[2]), parts = atoi(a[3]);
  auto all = read(a[1]);
  for (size_t i = part; i < all.size(); i += parts) {
    auto &t = all[i];
    printf("{\"id\": %d", t.id);
    long total = 0, clocks;
    for (int role = 0; role < 2; role++) {
      if (t.program[role].empty()) continue;
      string why = play(t, t.sheet, role, clocks);
      total += clocks;
      string control = t.control[role].empty() ? "none" : play(t, t.control[role], role, clocks);
      total += clocks;
      const char *name = role ? "device" : "controller";
      printf(", \"%s\": \"%s\", \"%s control\": \"%s\"", name, why.c_str(), name, control.c_str());
    }
    if (apart()) printf(", \"turns\": %ld", std::exchange(met, 0));
    printf(", \"clocks\": %ld}\n", total);
    fflush(stdout);
  }
}
