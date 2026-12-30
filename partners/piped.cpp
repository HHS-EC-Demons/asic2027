// SPDX-License-Identifier: Apache-2.0
// our verilated chip behind a pipe, it takes levels of its input pins and gives back each change of its outputs
#include <cstdint>
#include <cstdio>
#include <vector>

#include "Vchip.h"
#include "verilated.h"

double sc_time_stamp() { return 0; }

struct Span {
  uint32_t clocks;
  uint8_t ui, uio, held, spare;         // levels of uio while our chip lets go, and which of these somebody drives
};
struct Change {
  uint32_t at;
  uint8_t uo, out, oe, clash;           // clash tells wires driven apart
  bool operator!=(const Change& b) const { return uo != b.uo || out != b.out || oe != b.oe || clash != b.clash; }
};

static Vchip chip;

static Change clock(const Span& s, uint32_t at) {
  const uint8_t ours = chip.uio_oe;
  chip.ui_in = s.ui;
  chip.uio_in = (chip.uio_out & ours) | (s.uio & ~ours);
  chip.clk = 1;
  chip.eval();
  chip.clk = 0;
  chip.eval();
  return {at, uint8_t(chip.uo_out), uint8_t(chip.uio_out), uint8_t(chip.uio_oe),
          uint8_t(chip.uio_oe & s.held & (chip.uio_out ^ s.uio))};
}

int main() {
  const Span rest = {1, 0x20, 0xff, 0, 0};
  chip.ena = 1;
  for (int i = 0; i < 20; i++) {
    chip.rst_n = i > 9;
    clock(rest, 0);
  }
  std::vector<Span> spans;
  std::vector<Change> out;
  Change last = {0, 0, 0, 0, 0};
  uint32_t n;
  while (fread(&n, 4, 1, stdin) == 1) {
    spans.resize(n);
    if (fread(spans.data(), sizeof(Span), n, stdin) != n) return 1;
    out.clear();
    uint32_t at = 0;
    for (const Span& s : spans)
      for (uint32_t i = 0; i < s.clocks; i++) {
        const Change now = clock(s, ++at);
        if (now != last) out.push_back(last = now);
      }
    n = out.size();
    fwrite(&n, 4, 1, stdout);
    fwrite(out.data(), sizeof(Change), n, stdout);
    fflush(stdout);
  }
}
