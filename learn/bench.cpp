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
  enum { SCK = 0x80, MOSI = 0x40, CS = 0x20, FULL = 512, CHUNK = 64, OFTEN = 64, BEAT = 100000 };
  enum { READ = 192, STATUS = 1408, TOKEN = 200 };        // clocks one word, a look and a token take
  struct Edge {
    long at;
    int levels;
  };
  Vchip *top;
  vector<Edge> edges;
  size_t next = 0;
  int levels = 15;      // of uio0 to uio3
  long now = 0;
  double fast = 0;      // most changes in a clock so far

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

  // do we get all words we have not read yet, if our tape goes on from here
  static bool kept(long unread, double fast) {
    double wait = TOKEN + 2 * STATUS, each = READ + double(STATUS) / CHUNK;
    return !unread || (unread + (std::min<long>(unread, CHUNK) * each + wait) * fast < FULL - 1 &&
                       (unread * each + wait) * fast < FULL - 1 - CHUNK);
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
    Row out, fresh;             // fresh words may turn out to be written over
    long zero = s.head, head = 0, got = 0, mark = 0, seen = now, quiet = now;       // words from here on
    tape(zero + FULL - 1, 1, out);
    while (now < until) {
      s = look();
      long next = s.full ? mark + FULL : head;
      next += (s.head - zero - next) & (FULL - 1);
      fast = std::max(fast, double(next - head) / (now - seen));
      head = next, seen = now;
      if (got - long(fresh.size()) < head - FULL) return out;
      out.insert(out.end(), fresh.begin(), fresh.end());
      fresh.clear();
      long unread = head - got;
      if (s.full) {             // nothing gets lost any more
        for (int n; unread <= FULL && got < head - 1; got += n) tape(zero + got, n = std::min<long>(CHUNK, head - 1 - got), out);
        return out;
      }
      if (head - mark > OFTEN) {
        if (head - mark + 3 * TOKEN * fast < FULL - 9) {
          if (kept(unread, 1.1 * fast)) token(0), mark = head;
        } else if (!unread) {   // our tape may stop before a mark gets there, so a new line starts in this pause
          return out;
        }
      }
      if (unread) {
        unread = std::min<long>(unread, CHUNK);
        tape(zero + got, unread, fresh);
        got += unread, quiet = now;
      } else if (now - quiet > BEAT) {
        token(1);
        mark = got, quiet = now;
      }
    }
    out.insert(out.end(), fresh.begin(), fresh.end());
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

// ---- an exam ----
struct Turn {
  Kind kind;
  Values values;
  Row gives, expects;   // words from and to a host, as a learned description cuts these
};

struct Exam : Play {
  using Play::Play;

  // our chip is a device, this is Play::ask with values and words of a job
  void request(const Turn &t) {
    vector<Word> words = words_of(s, s.send, t.values), answer;
    if (!s.reply.empty()) answer = words_of(s, s.reply, joined(t.values, answer_to(s, t.values, memory)));
    if (t.kind == BROKEN) hurt(words);
    double bit = l.bit * scale, at = std::max(w.now + 2.0, end + s.gap * bit);
    if (s.select >= 0) {
      w.drive(at, s.wire("select"), s.select);
      at += s.before * bit;
    }
    if (s.code == "clock") {
      ask_clocked(t.kind, at, words, answer);
    } else {
      end = talk(at, data, words, shared);
      if (!s.reply.empty()) hear_answer(t.kind, answer);
    }
    if (s.select >= 0) {
      w.drive(end += s.behind * bit, s.wire("select"), !s.select);
      w.until(end);
    }
    if (t.kind != GOOD) end += (longest + s.gap) * l.bit;
    expect.insert(expect.end(), t.expects.begin(), t.expects.end());
    host(std::max(double(w.now), end) + 40000);
  }

  void run(int role, const vector<Turn> &turns, double quick) {
    w.end = w.now + 400 + long(turns.size() * 3 * budget());
    if (role) {
      for (int i = 0; i < w.wires; i++)
        if (i != back || s.reply.empty()) w.drive(w.now, i, w.idle[i]);
      w.until(w.now + 2000 + 2 * s.gap * l.bit);
      end = w.now - s.gap * l.bit;
      for (auto &t : turns) request(t);
      return;
    }
    Ear e(w, l, data);
    ear = &e;
    for (auto &t : turns) w.host.give.insert(w.host.give.end(), t.gives.begin(), t.gives.end());
    for (size_t i = 0; i < turns.size(); i++) {
      auto known = expect;
      end -= quick * s.gap * l.bit;     // whoever was heard may count this pause with a fast clock
      serve(turns[i].kind, i, turns[i].values);
      expect = known;
      expect.insert(expect.end(), turns[i].expects.begin(), turns[i].expects.end());
    }
    host(w.now + budget());
  }
};

void exam(std::istream &in) {
  string row, what, text;
  int role = 0;
  uint64_t seed = 0;
  double scale = 1, quick = 0;
  Row memory, image;
  vector<Row> load;
  vector<Turn> turns;
  while (getline(in, row)) {
    std::istringstream words(row);
    words >> what;
    if (what == "sheet") text += row.substr(6) + "\n";
    if (what == "role") words >> role;
    if (what == "seed") words >> seed;
    if (what == "scale") words >> scale;
    if (what == "quick") words >> quick;
    if (what == "memory") memory = hex(words);
    if (what == "image") image = hex(words);
    if (what == "load") load.push_back(hex(words));
    if (what == "turn") {
      int kind;
      words >> kind;
      turns.push_back({Kind(kind), {}, {}, {}});
    }
    if (what == "value") {
      string name;
      words >> name;
      auto &v = turns.back().values[name];
      for (uint32_t x; words >> std::hex >> x;) v.push_back(x);
    }
    if (what == "give") turns.back().gives = hex(words);
    if (what == "expect") turns.back().expects = hex(words);
  }
  auto top = std::make_unique<Vchip>();
  Sheet s(text);
  Exam x(s, top.get(), seed);
  x.w.dice.s = ~seed;
  x.memory = memory;
  x.scale = scale;
  x.w.end = 1l << 60;
  x.w.reset();
  image.insert(image.begin(), {0x20, 0});
  load.insert(load.begin(), image);
  x.w.load(load);
  string why;
  try {
    x.run(role, turns, quick);
  } catch (Fail &f) {
    why = f.why;
  }
  if (getenv("TRACE")) {
    for (int i = 0; i < x.w.wires; i++) {
      double last = 0;
      for (auto &c : x.w.log[i]) printf("%s %.0f %d after %.2f bits\n", s.wires[i].c_str(), c.at, c.level, (c.at - last) / x.l.bit), last = c.at;
    }
    for (auto g : x.w.host.got) printf("got %04x\n", g);
    for (auto g : x.expect) printf("expect %04x\n", g);
  }
  printf("{\"why\": \"%s\", \"clocks\": %ld}\n", why.c_str(), x.w.now);
  top->final();
}

int main(int n, char **a) {
  std::ifstream in(n == 3 ? a[2] : "");
  bool learns = n == 3 && !strcmp(a[1], "hear");
  if (!in || (!learns && strcmp(a[1], "exam"))) return fprintf(stderr, "write bench hear job.txt or bench exam job.txt\n"), 1;
  try {
    learns ? hear(in) : exam(in);
  } catch (Fail &f) {
    return fprintf(stderr, "%s\n", f.why.c_str()), 1;
  }
}
