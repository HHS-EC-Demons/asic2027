// SPDX-License-Identifier: Apache-2.0
// one protocol of a library talks on four wires, and our chip has to name it
#pragma once

struct Library {
  struct Program {
    int tries = 0;              // how often no guess may fit
    long first = 0, limit = 0;  // clocks a host gives it until wires rested once, and from there
    vector<int> names;          // a protocol for each guess
    vector<vector<uint16_t>> frames;
  };
  vector<Program> programs;
  std::map<int, string> sheets;
  std::map<int, int> needs;     // frames until a name, 0 if no program knows this protocol

  explicit Library(const char *path) {
    std::ifstream in(path);
    string line, what;
    while (getline(in, line)) {
      std::istringstream head(line);
      head >> what;
      if (what == "program") {
        programs.emplace_back();
        auto &p = programs.back();
        head >> p.tries >> p.first >> p.limit;
        for (int x; head >> x;) p.names.push_back(x);
        while (getline(in, line) && line != ".") {
          std::istringstream words(line);
          p.frames.emplace_back();
          for (unsigned x; words >> std::hex >> x;) p.frames.back().push_back(x);
        }
      } else if (what == "sheet") {
        int id;
        head >> id >> needs[id];
        while (getline(in, line) && line != ".") sheets[id] += line + "\n";
      }
    }
  }
};

struct Search {
  const Library &lib;
  int id, needs;
  Play p;
  size_t at = 0, seen = 0, sweep = 0, tried = 0;
  int name = -1;                // what our chip says
  int zeros = 0;                // tries in which no guess fits
  long begun = 0, named = 0, quiet = 0, dry = 0;
  bool over = false, rested = false;
  enum { STOP, EMPTY, LOAD, LISTEN } step = STOP;
  vector<uint16_t> words;       // all that comes after a name
  struct Sent {
    double from, to;
    vector<uint16_t> words;
  };
  vector<Sent> sent;

  Search(const Library &lib, int id, const Sheet &s, Vchip *top)
      : lib(lib), id(id), needs(lib.needs.at(id)), p(s, top, id * 2 + 77) {}

  // a later program looks for longer pauses, so all of these are useless on wires without any
  bool useless() {
    long most = 0;
    for (size_t i = at; i < lib.programs.size(); i++) most = std::max(most, lib.programs[i].first);
    return at == lib.programs.size() || quiet > most;
  }
  // a host loads one program after another, all of them up to 3 times
  void open() {
    if (useless()) {
      at = quiet = 0;
      if (++sweep == (needs ? 3 : 1)) {
        over = true;
        return;
      }
    }
    p.w.host.first.push_back({0x70, 0x3fff});
    step = STOP;
    tried++;
  }
  void look() {
    auto &h = p.w.host;
    if (over) return;
    if (name >= 0) {
      for (; seen < h.got.size(); seen++) words.push_back(h.got[seen]);
      return;
    }
    if (step != LISTEN) seen = h.got.size();
    if (!h.first.empty()) return;
    auto &now = lib.programs[at];
    if (step == STOP) {
      dry = h.dry, step = EMPTY;
    } else if (step == EMPTY) {
      if (h.dry == dry) return;                 // words of a program before are still in queue 1
      for (auto &f : now.frames) h.first.push_back(f);
      step = LOAD;
    } else if (step == LOAD) {
      begun = p.w.now, rested = false, zeros = 0, step = LISTEN;
    } else if (seen < h.got.size()) {
      int k = h.got[seen++];
      if (k == 0xffff) {
        if (!rested) begun = p.w.now;
        rested = true;
        quiet = 0;
      } else if (k > 0 && k <= int(now.names.size())) {
        name = now.names[k - 1];
        named = p.w.now;
      } else if (++zeros == now.tries) {
        at++, open();
      }
    } else if (p.w.now - begun > (rested ? now.limit : now.first)) {
      if (!rested) quiet += now.first;
      at++, open();
    }
  }

  // a request and its answer, each side has a clock of its own
  void exchange(double pause) {
    auto &s = p.s;
    auto &w = p.w;
    Values v = p.draw(2), all;
    vector<Word> out = words_of(s, s.send, v), answer;
    if (!s.reply.empty()) all = Play::joined(v, answer_to(s, v, p.memory)), answer = words_of(s, s.reply, all);
    double bit = p.l.bit * p.scale, from = std::max(w.now + 2.0, p.end + pause * bit);
    sent.push_back({from, 0, {}});
    host_words(s, s.send, v, false, sent.back().words);
    if (p.shared) host_words(s, s.reply, all, true, sent.back().words);
    if (s.select >= 0) {
      w.drive(from, s.wire("select"), s.select);
      from += s.before * bit;
    }
    if (s.code == "clock") {
      clocked(from, p.l.bits(out), p.l.bits(answer));
    } else {
      p.end = p.talk(from, p.data, out, p.shared);
      if (!answer.empty()) {
        p.scale = 2 - p.scale;
        p.end = p.talk(p.end + (s.soon + (s.late - s.soon) * p.rnd.part()) * p.l.bit, p.back, answer, p.shared);
      }
    }
    if (s.select >= 0) w.drive(p.end += s.behind * bit, s.wire("select"), !s.select);
    w.until(p.end);
    sent.back().to = p.end;
  }
  void clocked(double from, const vector<int> &out, const vector<int> &answer) {
    auto &s = p.s;
    auto &w = p.w;
    int n = out.size(), m = answer.size(), first = n + s.soon, all = m ? first + m : n;
    double T = p.l.bit * p.scale, H = T / 2;
    if (s.select < 0) from += T;
    vector<double> edge(2 * all);
    for (int i = 0; i < 2 * all; i++) edge[i] = from + i * H + 0.1 * H * p.rnd.stray();
    for (int i = 0; i < all; i++) {
      double shift = s.kind == "second" ? edge[2 * i] : i ? edge[2 * i - 1] : from - H / 2;
      if (i < n) w.drive(shift + 0.1 * T * p.rnd.part(), p.data, out[i]);
      if (i == n && p.shared) w.drive(shift + 0.02 * T, p.data, 1, 0);
      if (i >= first) w.drive(shift + 0.03 * T + 0.07 * T * p.rnd.part(), p.back, answer[i - first]);
      w.drive(edge[2 * i], s.wire("clock"), !s.rest);
      w.drive(edge[2 * i + 1], s.wire("clock"), s.rest);
    }
    p.end = edge[2 * all - 1];
    if (m) w.drive(p.end + 0.1 * T, p.back, 1, 0);
  }

  // words are those of all frames from one on, which starts no later than a first after our name
  string judge() {
    size_t heard = 0, next = 0, all = 0;
    for (auto &x : sent) heard += x.to <= named, next += x.from <= named, all += x.words.size();
    if (!all) return words.empty() ? "no words" : "lost";
    for (size_t j = 0; j <= next && j < sent.size(); j++) {
      vector<uint16_t> want;
      for (size_t i = j; i < sent.size(); i++) want.insert(want.end(), sent[i].words.begin(), sent[i].words.end());
      if (want == words) return j + needs <= heard ? "all" : "next";
    }
    return "lost";
  }

  string run() {
    auto &s = p.s;
    auto &w = p.w;
    w.end = 1l << 60;
    w.reset();
    for (int i = 0; i < w.wires; i++) w.drive(w.now, i, w.idle[i]);
    w.each = [this] { look(); };
    open();
    p.end = w.now;
    int after = 0;
    for (int i = 0; !over && after < 4; i++) {
      p.scale = 1 + (i % 2 ? -1 : 1) * s.error;
      after += name >= 0;
      exchange(s.gap * (1 + 2 * p.rnd.part()));
    }
    if (over) return "none";
    if (name != id) return "wrong";
    size_t n = 0;
    for (auto &x : sent) n += x.words.size();
    w.until(w.now + 40 * p.l.bit + 40000 + 300 * std::min<size_t>(n, 1000));
    return judge();
  }
};
