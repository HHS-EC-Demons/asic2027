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
