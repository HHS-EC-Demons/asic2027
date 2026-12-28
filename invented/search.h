// SPDX-License-Identifier: Apache-2.0
// one protocol of a library talks on four wires, and our chip has to name it
#pragma once

struct Library {
  struct Program {
    long limit = 0;             // clocks a host gives it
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
        head >> p.limit;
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
  long begun = -1, named = 0;
  bool over = false;
  vector<uint16_t> words;       // all that comes after a name
  struct Sent {
    double from, to;
    vector<uint16_t> words;
  };
  vector<Sent> sent;

  Search(const Library &lib, int id, const Sheet &s, Vchip *top)
      : lib(lib), id(id), needs(lib.needs.at(id)), p(s, top, id * 2 + 77) {}

  // a host loads one program after another, all of them up to 3 times
  void open(bool stop) {
    if (at == lib.programs.size()) {
      at = 0;
      if (++sweep == (needs ? 3 : 1)) {
        over = true;
        return;
      }
    }
    auto &q = p.w.host.first;
    if (stop) q.push_back({0x70, 0x3fff});
    for (auto &f : lib.programs[at].frames) q.push_back(f);
    begun = -1;
    tried++;
  }
  void look() {
    auto &h = p.w.host;
    if (over) return;
    if (name >= 0) {
      for (; seen < h.got.size(); seen++) words.push_back(h.got[seen]);
      return;
    }
    if (!h.first.empty()) {
      seen = h.got.size();
      return;
    }
    if (begun < 0) begun = p.w.now;
    auto &now = lib.programs[at];
    if (seen < h.got.size()) {
      int k = h.got[seen++];
      if (k > 0 && k <= int(now.names.size())) {
        name = now.names[k - 1];
        named = p.w.now;
      } else {
        at++, open(false);
      }
    } else if (p.w.now - begun > now.limit) {
      at++, open(true);
    }
  }
