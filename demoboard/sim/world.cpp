// SPDX-License-Identifier: Apache-2.0
// Tiny Tapeout's demo board with our verilated chip, its RP2350 pins follow lines from a MicroPython script
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <random>
#include <string>

#include "Vchip.h"
#include "verilated.h"

double sc_time_stamp() { return 0; }

// pins of an RP2350 on this board
enum { ENABLE = 0, SELECT_RST = 1, SELECT_NEXT = 2, CLOCK_KEY = 15, RST = 14, CLK = 16, UI = 17, UIO = 25, UO = 33 };
enum { ROM = 0, OURS = 231 };                 // places of a chip's own list and of our design on a shuttle

static uint64_t out, drives, up, down;        // levels an RP2350 wants, pins it drives, its pulls
static Vchip* chip;
static int selected = -1, place, ratio;       // clocks of an RP2350 for one of our chip, 0 if it stands still
static bool next_was, rst_was = true, clk_was;
static uint64_t now, fights, starts;
static double us;                             // since this board has power
static uint8_t rom[256], rom_at;
static int cost = 40;                         // clocks which pass with each line

// faults to plant
static int stuck_pin = -1, stuck_level, loose_pin = -1;
static bool dead;
static uint32_t switches;
static double limit_mhz = 1e9, mhz;
static std::mt19937 dice(1);

// ---- one state machine of an RP2350, as its data sheet tells, with instructions a player needs
struct Pio {
  uint16_t code[32] = {};
  int first = 0, last = 0, base = 0, count = 0, pc = 0, delay = 0, used = 32, full = 32;
  bool on = false, right = true, fills = true;
  uint32_t x = 0, y = 0, osr = 0, pins = 0;
  std::deque<uint32_t> words;

  bool fill() {
    if (words.empty()) return false;
    osr = words.front();
    words.pop_front();
    used = 0;
    return true;
  }
  void write(int to, uint32_t v) {
    if (to == 0) pins = v & ((1u << count) - 1);
    else if (to == 1) x = v;
    else if (to == 2) y = v;
    else if (to != 3) fprintf(stderr, "this stand-in has no destination %d\n", to), exit(1);
  }
  void cycle() {
    if (!on) return;
    if (delay) {
      delay--;
      if (fills && used >= full) fill();
      return;
    }
    const int op = code[pc], arg = op & 31, field = op >> 5 & 7;
    int next = pc == last ? first : pc + 1;
    bool waits = false;
    if (op >> 13 == 0) {
      const bool ways[] = {true, !x, x != 0, !y, y != 0, x != y, false, used < full}, take = ways[field];
      if (field == 2) x--;
      if (field == 4) y--;
      if (take) next = arg;
      if (fills && used >= full) fill();
    } else if (op >> 13 == 3) {
      if (fills && used >= full) {
        fill();
        waits = true;
      } else {
        const int n = arg ? arg : 32;
        const uint32_t mask = n == 32 ? ~0u : (1u << n) - 1;
        write(field, right ? osr & mask : osr >> (32 - n));
        osr = n == 32 ? 0 : right ? osr >> n : osr << n;
        used = used + n > 32 ? 32 : used + n;
        if (fills && used >= full) fill();
      }
    } else if (op >> 13 == 7) {
      write(field, arg);
    } else {
      fprintf(stderr, "this stand-in has no instruction %04x\n", op), exit(1);
    }
    if (waits) return;
    pc = next;
    delay = op >> 8 & 31;
  }
} pio;

// ---- levels
static bool bit(uint64_t v, int n) { return v >> n & 1; }
static bool of_pio(int n) { return pio.count && n >= pio.base && n < pio.base + pio.count; }
static bool rp_drives(int n) { return of_pio(n) || bit(drives, n); }
static bool rp_level(int n) { return of_pio(n) ? pio.pins >> (n - pio.base) & 1 : bit(out, n); }

static bool pad(int n) {
  if (n == stuck_pin) return stuck_level;
  if (n >= UO && n < UO + 8) {
    if (selected == OURS) return chip->uo_out >> (n - UO) & 1;
    return selected == ROM && rom[bit(out, RST) || !bit(drives, RST) ? chip->ui_in : rom_at] >> (n - UO) & 1;
  }
  if (n >= UIO && n < UIO + 8 && selected == OURS && n != loose_pin && chip->uio_oe >> (n - UIO) & 1) {
    const bool level = chip->uio_out >> (n - UIO) & 1;
    if (rp_drives(n) && rp_level(n) != level) fights++;
    return level;
  }
  if (rp_drives(n)) return rp_level(n);
  if (n >= UI && n < UI + 8 && switches >> (n - UI) & 1) return true;
  if (n == RST) return true;                  // this board has a pull up there
  if (n == CLOCK_KEY) return false;           // and a key with a pull down here, since version 3.3
  return bit(up, n);
}

static void inputs() {
  int ui = 0, uio = 0;
  for (int i = 0; i < 8; i++) ui |= pad(UI + i) << i, uio |= pad(UIO + i) << i;
  chip->ui_in = ui;
  chip->uio_in = uio;
  chip->rst_n = pad(RST);
}

static void tick() {
  inputs();
  if (selected == OURS) {
    chip->clk = 1;
    chip->eval();
    chip->clk = 0;
    chip->eval();
  }
  now++;
}

static void run(uint64_t clocks) {
  us += clocks / (ratio ? mhz : 60);
  if (!ratio) return;
  while (clocks--) {
    for (int i = 0; i < ratio; i++) pio.cycle();
    tick();
  }
}

static void power_up() {                      // a chip which got its supply back holds anything
  delete chip;
  Verilated::randReset(2);
  Verilated::randSeed(++starts);
  chip = new Vchip;
  chip->ena = 1;
  chip->clk = 0;
  inputs();
  chip->eval();
}

static void changed() {                       // after pins of an RP2350 moved
  const bool next = pad(SELECT_NEXT), rst = pad(RST), clk = !ratio && rp_drives(CLK) && rp_level(CLK);
  if (!pad(SELECT_RST)) place = 0;
  else if (next && !next_was) place++;
  next_was = next;
  const int want = pad(ENABLE) && !dead ? place : -1;
  if (want != selected) {
    selected = want;
    if (selected == OURS) power_up();
  }
  if (rst_was && !rst) rom_at = 0;
  if (clk && !clk_was) {
    if (selected == ROM) rom_at++;
    tick();
  }
  rst_was = rst;
  clk_was = clk;
}

static uint32_t crc32(const uint8_t* at, int n) {
  uint32_t c = ~0u;
  while (n--) {
    c ^= *at++;
    for (int i = 0; i < 8; i++) c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0);
  }
  return ~c;
}

static void fault(const std::string& what) {
  const int n = atoi(what.c_str() + what.find(':') + 1);
  if (what.rfind("low", 0) == 0) stuck_pin = n, stuck_level = 0;
  else if (what.rfind("high", 0) == 0) stuck_pin = n, stuck_level = 1;
  else if (what.rfind("loose", 0) == 0) loose_pin = n;
  else if (what.rfind("switch", 0) == 0) switches = 1u << n;
  else if (what.rfind("slow", 0) == 0) limit_mhz = n;
  else if (what.rfind("dead", 0) == 0) dead = true;
  else fprintf(stderr, "no fault %s, use low, high, loose, switch, slow or dead\n", what.c_str()), exit(1);
}

int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) fault(argv[i]);
  rom[0] = rom[1] = 0x78;
  strcpy(reinterpret_cast<char*>(rom) + 32, "shuttle=ttstand\nrepo=none\ncommit=none\n");
  const uint32_t sum = crc32(rom, 252);
  for (int i = 0; i < 4; i++) rom[252 + i] = sum >> 8 * i;
  chip = new Vchip;
