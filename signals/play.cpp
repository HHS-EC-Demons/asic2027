// SPDX-License-Identifier: Apache-2.0
// plays changes of wires into pads of our chip and prints what a host pulls from one queue
//
// play frames changes end queue
//   frames   text, one host frame a line, hex words with command byte first, all sent before play starts
//   changes  binary, a clock and levels for each change, 8 bytes each, uio0 to uio7 in bits 0 to 7,
//            then ui0 to ui4 upside down, as an unused one rests high
//   end      clock when levels stop, a host keeps pulling until 400 empty answers after it
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "Vchip.h"
#include "verilated.h"

namespace {

constexpr int HALF = 4;             // sck is an eighth of clk
constexpr int SCK = 0x80, MOSI = 0x40, CS = 0x20;

struct Change {
  uint32_t at, levels;
};

Vchip* top;
std::vector<Change> changes;
size_t next_change;
uint64_t now, started;              // clocks since reset, clock when play started
int ui = 0x1f | CS;
int pads = 0xff;
bool playing;

void apply(uint32_t levels) {
  pads = levels & 0xff;
  ui = (ui & ~0x1f) | (~levels >> 8 & 0x1f);
}

void tick() {
  if (playing)
    while (next_change < changes.size() && changes[next_change].at <= now - started) apply(changes[next_change++].levels);
  top->ui_in = ui;
  top->uio_in = pads & (top->uio_out | ~top->uio_oe);
  top->clk = 1;
  top->eval();
  top->clk = 0;
  top->eval();
  now++;
}

void ticks(int n) {
  for (int i = 0; i < n; i++) tick();
}

uint32_t bits(uint32_t value, int n) {
  uint32_t got = 0;
  while (n--) {
    ui = (ui & ~MOSI) | (value >> n & 1 ? MOSI : 0);
    ticks(HALF);
    got = got << 1 | top->uo_out >> 7;
    ui |= SCK;
    ticks(HALF);
    ui &= ~SCK;
  }
  return got;
}

void select(bool on) {
  if (!on) ticks(HALF);
  ui = on ? ui & ~CS : ui | CS;
  ticks(on ? HALF : HALF * 2);
}

void die(const char* what) {
  fprintf(stderr, "play cannot read %s, check its path\n", what);
  exit(1);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 5 && argc != 6) die("four arguments");
  int most = argc == 6 ? atoi(argv[5]) : -1;    // words until it stops
  std::ifstream frames(argv[1]), file(argv[2], std::ios::binary);
  if (!frames) die(argv[1]);
  if (!file) die(argv[2]);
  for (Change c; file.read(reinterpret_cast<char*>(&c), sizeof c);) changes.push_back(c);
  const uint64_t end = strtoull(argv[3], nullptr, 10);
  const int queue = atoi(argv[4]);

  Verilated::randReset(0);
  top = new Vchip;
  top->ena = 1;
  top->rst_n = 0;
  if (changes.size() && changes[0].at == 0) apply(changes[0].levels);
  ticks(10);
  top->rst_n = 1;
  ticks(10);

  for (std::string line; std::getline(frames, line);) {
    std::istringstream words(line);
    words >> std::hex;
    uint32_t w;
    if (!(words >> w)) continue;
    select(true);
    bits(w, 8);
    while (words >> w) bits(w, 16);
    select(false);
  }
  ticks(200);

  playing = true;
  started = now;
  select(true);
  bits(5 << 4 | queue, 8);
  for (int empty = 0; empty < 400;) {
    const uint32_t got = bits(0, 24);
    if (got >> 16) {
      if (got >> 16 != 1) return fprintf(stderr, "play read a bad flag %x\n", got), 1;
      printf("%llu %x\n", static_cast<unsigned long long>(now - started), got & 0xffff);
      if (!--most) break;
      empty = 0;
    } else if (now - started > end) {
      empty++;
    }
  }
  select(false);
  playing = false;

  select(true);
  bits(8 << 4, 8);
  printf("status");
  for (int i = 0; i < 7; i++) printf(" %x", bits(0, 24) & 0xffff);
  printf("\nclocks %llu\n", static_cast<unsigned long long>(now));
}
