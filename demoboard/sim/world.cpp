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
enum { LOADER = 1, CARRIER = 10 };            // with an FPGA, low clears its design, and high tells there is one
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
static double limit_mhz = 1e9, mhz;
static std::mt19937 dice(1);

// a design in an FPGA in place of a chip, and what else sits on ui and uio
static bool fpga, loaded;
enum { FREE, PULLS, STRONG, HOLDS };          // a driver, 1.8 kOhm to a level, a weak pull like our own, or nothing
static struct { int how; bool level; int mate; } beside[48];
static bool kept[48];                         // a wire without a driver and with two weak pulls or none keeps its level
static bool against, both;                    // somebody drives against a holder, or two drive one wire apart
static double pushed;                         // how many us of this against a holder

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

// ---- what our chip gets and what a script reads, for demoboard/grade
enum { INPUTS = 0, READ = 1, MARK = 16 };     // kinds of notes, a mark adds its own number
static FILE* tape;
static uint32_t clocks, noted, skip, want;    // clocks since a tape began, bits of a frame before and with an answer
static void note(uint32_t kind, uint32_t v) {
  const uint32_t two[] = {clocks, kind << 24 | v};
  if (tape) fwrite(two, 4, 2, tape);
}

// ---- levels
static bool bit(uint64_t v, int n) { return v >> n & 1; }
static bool of_pio(int n) { return pio.count && n >= pio.base && n < pio.base + pio.count; }
static bool rp_drives(int n) { return of_pio(n) || bit(drives, n); }
static bool rp_level(int n) { return of_pio(n) ? pio.pins >> (n - pio.base) & 1 : bit(out, n); }

static bool outside(int n) { return rp_drives(n) ? rp_level(n) : bit(up, n); }

static bool chip_drives(int n) {
  return n >= UIO && n < UIO + 8 && selected == OURS && n != loose_pin && chip->uio_oe >> (n - UIO) & 1;
}

static bool wire(int n) {                     // one of ui and uio with all which is joined to it
  const int pins[] = {n, beside[n].mate ? beside[n].mate : n};
  int drivers = 0, highs = 0, pull = 0;
  bool level = kept[n];
  const bool held = beside[n].how == HOLDS;
  for (int i = 0; i < 1 + (pins[1] != n); i++) {
    const int k = pins[i];
    if (chip_drives(k)) drivers++, highs += chip->uio_out >> (k - UIO) & 1;
    if (rp_drives(k)) drivers++, highs += rp_level(k);
    pull += bit(up, k) - bit(down, k);
  }
  if (held) {
    if (drivers && highs != (beside[n].level ? drivers : 0)) against = true;
    level = beside[n].level;
  } else if (drivers) {
    if (highs && highs != drivers) both = true;
    level = chip_drives(n) ? chip->uio_out >> (n - UIO) & 1 : highs > 0;
  } else if (beside[n].how == STRONG) {
    level = beside[n].level;
  } else {
    if (beside[n].how == PULLS) pull += beside[n].level ? 1 : -1;
    if (pull) level = pull > 0;
  }
  for (int k : pins) kept[k] = level;
  return level;
}

static bool pad(int n) {
  if (n == stuck_pin && (n < UO || selected == OURS)) return stuck_level;     // an output of our design alone
  if (n >= UO && n < UO + 8) {
    if (selected == OURS) return chip->uo_out >> (n - UO) & 1;
    return selected == ROM && rom[bit(out, RST) || !bit(drives, RST) ? chip->ui_in : rom_at] >> (n - UO) & 1;
  }
  if (n >= UI && n < UIO + 8) return wire(n);
  if (rp_drives(n)) return rp_level(n);
  if (fpga && n == LOADER) return !bit(down, n);
  if (fpga && n == CARRIER) return true;
  if (n == RST) return true;                  // this board has a pull up there
  if (n == CLOCK_KEY) return false;           // and a key with a pull down here, since version 3.3
  return bit(up, n);
}

static void inputs() {
  int ui = 0, uio = 0;
  against = both = false;
  for (int i = 0; i < 8; i++) ui |= pad(UI + i) << i, uio |= pad(UIO + i) << i;
  chip->ui_in = ui;
  chip->uio_in = uio;
  chip->rst_n = pad(RST);
}

static void tick() {
  inputs();
  fights += both;
  if (against && ratio) pushed += 1 / mhz;
  if (selected == OURS) {
    if (tape) {
      uint32_t v = chip->ui_in | chip->rst_n << 16;
      for (int i = 0; i < 8; i++) v |= outside(UIO + i) << (8 + i);
      if (v != noted) note(INPUTS, noted = v);
      clocks++;
    }
    chip->clk = 1;
    chip->eval();
    chip->clk = 0;
    chip->eval();
  }
  now++;
}

static void run(uint64_t clocks) {
  us += clocks / (ratio ? mhz : 60);
  if (!ratio) {
    if (against) pushed += clocks / 60.0;
    return;
  }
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
  if (fpga && !pad(LOADER)) loaded = false;
  const int want = fpga ? (loaded ? OURS : -1) : pad(ENABLE) && !dead ? place : -1;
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
  inputs();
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
  else if (what.rfind("switch", 0) == 0) beside[UI + n] = {STRONG, true, 0};
  else if (what.rfind("slow", 0) == 0) limit_mhz = n;
  else if (what.rfind("dead", 0) == 0) dead = true;
  else if (what == "fpga") fpga = true;
  else if (what == "hat") {                   // a Raspberry Pi with its SPI driver on, as at fpgas.online
    for (int i = 0; i < 8; i++) {
      beside[UI + i] = {PULLS, false, 0};
      beside[UIO + i] = {i < 6 ? PULLS : STRONG, i > 5, 0};
    }
    beside[UI] = beside[UIO] = {HOLDS, true, 0};
    for (int i = 1; i < 4; i++) {
      beside[UI + i] = {i == 2 ? PULLS : HOLDS, false, UIO + i};
      beside[UIO + i] = {i == 2 ? PULLS : HOLDS, false, UI + i};
    }
  } else {
    fprintf(stderr, "no fault %s, use low, high, loose, switch, slow, dead, fpga or hat\n", what.c_str());
    exit(1);
  }
}

int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) fault(argv[i]);
  rom[0] = rom[1] = 0x78;
  strcpy(reinterpret_cast<char*>(rom) + 32, "shuttle=ttstand\nrepo=none\ncommit=none\n");
  const uint32_t sum = crc32(rom, 252);
  for (int i = 0; i < 4; i++) rom[252 + i] = sum >> 8 * i;
  chip = new Vchip;

  char line[1 << 16], word[32];
  while (fgets(line, sizeof line, stdin)) {
    unsigned long long a = 0, b = 0, c = 0, d = 0;
    int used = 0;
    sscanf(line, "%31s%n", word, &used);
    const char* rest = line + used;
    const std::string say = word;
    if (say == "pins") {                      // levels, drivers, pull ups and pull downs of 48 pins
      sscanf(rest, "%llx %llx %llx %llx", &a, &b, &c, &d);
      out = a, drives = b, up = c, down = d;
      changed();
      run(cost);
    } else if (say == "look") {
      run(cost);
      uint64_t v = 0;
      inputs();
      for (int i = 0; i < 48; i++) v |= uint64_t(pad(i)) << i;
      printf("%012llx\n", static_cast<unsigned long long>(v));
    } else if (say == "clock") {              // of our chip and of this RP2350 in Hz
      sscanf(rest, "%llu %llu", &a, &b);
      ratio = a ? int((b + a / 2) / a) : 0;
      mhz = a / 1e6;
    } else if (say == "run") {                // so many ns
      sscanf(rest, "%llu", &a);
      run(uint64_t(a * (ratio ? mhz : 60) / 1000));
    } else if (say == "time") {
      run(cost);
      printf("%.0f\n", us);
    } else if (say == "spi") {                // clocks of half a bit, pins, then bytes
      char hex[1 << 15];
      sscanf(rest, "%llu %llu %llu %llu %32767s", &a, &b, &c, &d, hex);
      const int sck = b, mosi = c, miso = d;
      std::string back;
      for (const char* p = hex; *p && p[1]; p += 2) {
        int byte = 0, got = 0;
        sscanf(p, "%2x", &byte);
        for (int i = 7; i >= 0; i--) {
          out = (out & ~(1ull << mosi)) | uint64_t(byte >> i & 1) << mosi;
          run(a);
          out |= 1ull << sck;
          const bool level = pad(miso);
          if (skip) skip--;
          else if (want) want--, note(READ, (miso - UIO) | level << 8);
          got = got << 1 | (level ^ (mhz > limit_mhz && dice() % 3000 == 0));
          run(a);
          out &= ~(1ull << sck);
        }
        char two[3];
        snprintf(two, 3, "%02x", got);
        back += two;
      }
      run(cost);
      printf("%s\n", back.c_str());
    } else if (say == "player") {             // first pin, how many, wrap, shift, fill, words of code
      int at = 0, n = 0, fields[7];
      for (int& f : fields) sscanf(rest += at, "%d%n", &f, &at);
      rest += at;
      pio = Pio();
      pio.base = fields[0], pio.count = fields[1], pio.pins = fields[2], pio.first = fields[3], pio.last = fields[4];
      pio.right = fields[5], pio.fills = fields[6];
      while (sscanf(rest, "%llx%n", &a, &at) == 1) pio.code[n++] = a, rest += at;
    } else if (say == "active") {
      sscanf(rest, "%llu", &a);
      pio.on = a;
    } else if (say == "free") {               // pins go back to other uses
      pio.count = 0;
    } else if (say == "words") {              // more for its queue, which a dma channel keeps full
      int at = 0;
      while (sscanf(rest, "%llx%n", &a, &at) == 1) pio.words.push_back(a), rest += at;
    } else if (say == "empty") {
      pio.words.clear();
    } else if (say == "left") {
      run(cost);
      printf("%zu\n", pio.words.size());
    } else if (say == "tape") {               // a file for what follows, or none
      if (tape) fclose(tape);
      tape = sscanf(rest, "%31s", word) == 1 ? fopen(word, "wb") : nullptr;
      clocks = 0, noted = ~0u;
    } else if (say == "mark") {               // a number from sim/record.py with two more
      sscanf(rest, "%llu %llu %llu", &a, &b, &c);
      if (a < 2) skip = b, want = c * 24;
      note(MARK + a, b << 12 | c);
    } else if (say == "load") {               // somebody loads our design into an FPGA
      loaded = true;
      changed();
    } else if (say == "saw") {                // a pin which a script has just read
      sscanf(rest, "%llu", &a);
      note(READ, (a - UIO) | pad(a) << 8);
    } else if (say == "end") {
      fprintf(stderr, "board: %llu clocks, %llu starts of our chip, %llu clocks with two drivers on one wire\n",
              static_cast<unsigned long long>(now), static_cast<unsigned long long>(starts),
              static_cast<unsigned long long>(fights));
      if (pushed) fprintf(stderr, "board: %.0f us against a wire which another board holds\n", pushed);
      return fights != 0;
    } else {
      fprintf(stderr, "this board knows no line %s", line);
      return 1;
    }
    fflush(stdout);
  }
  return 1;
}
