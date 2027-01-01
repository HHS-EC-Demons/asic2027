// runs a verilated chip for a web page and records what changes on its wires and in its slots
#include <cstdint>
#include <vector>

#include <emscripten/emscripten.h>

#include "Vchip.h"
#include "Vchip___024root.h"
#include "verilated.h"

#define API extern "C" EMSCRIPTEN_KEEPALIVE
#define CORE(v) top->rootp->tt_um_hhs_asic2027__DOT__u_core__DOT__##v
#define SLOT(n, v) CORE(slot__BRA__##n##__KET____DOT__t__DOT__##v)
#define EIGHT(M) M(0) M(1) M(2) M(3) M(4) M(5) M(6) M(7)
#define TWELVE(M) EIGHT(M) M(8) M(9) M(10) M(11)
#if SLOTS == 16
#define EACH(M) TWELVE(M) M(12) M(13) M(14) M(15)
#elif SLOTS == 14
#define EACH(M) TWELVE(M) M(12) M(13)
#elif SLOTS == 12
#define EACH(M) TWELVE(M)
#elif SLOTS == 8
#define EACH(M) EIGHT(M)
#else
#error "chip.cpp knows 8, 12, 14 or 16 slots, add yours here"
#endif

struct Slot {
  const SData *x, *y, *z, *p, *q, *pc, *pins, *cur;
  const CData *guard, *late, *p_bad, *gone, *over, *moved, *bad0;
};

static Vchip* top;
static Slot slots[SLOTS];
static uint32_t now;           // clocks since reset
static uint32_t tape, tape16;  // tape time, and its 16 bits in chip
static uint8_t pads = 0xff;    // outside levels on uio
static uint32_t last_wires;
static uint16_t began[SLOTS];    // where each slot started its burst

// two words per change, clock and levels
static std::vector<uint32_t> wires;
// six words per event, clock, tape time, kind slot reason, address, pins and guard, detail
static std::vector<uint32_t> events;

enum Kind { FORKED = 1, STARTED, REFUTED, FELL, CUT, STOPPED, ALONE, MARKED, REWOUND };
enum Reason { GUARD = 1, SILENCE, MOVED, LEVEL, STUFFING, CLAIM };

static void note(Kind kind, int slot, int reason, uint32_t pc, uint32_t a, uint32_t b) {
  const uint32_t what = kind | slot << 8 | reason << 16;
  events.insert(events.end(), {now, tape, what, pc, a, b});
}

// first a failed claim of a port, then one made by an instruction
static void note_refuted(int n, bool ends) {
  const Slot& s = slots[n];
  int why = CLAIM;
  uint32_t pc = CORE(x_pc);
  if (*s.p_bad) {
    pc = began[n];
    why = *s.gone ? GUARD : *s.over ? SILENCE : *s.moved ? MOVED : *s.bad0 ? LEVEL : STUFFING;
  }
  note(ends ? REFUTED : FELL, n, why, pc, *s.pins | *s.guard << 16, *s.cur | *s.q << 16);
}

static void look() {
  const uint32_t levels = top->uio_in | (top->uo_out & 63) << 8 | CORE(tl) << 14 | CORE(t_live) << 18 |
                          top->uio_oe << 19 | (top->uo_out >> 6 & 1) << 27;
  if (levels != last_wires) {
    wires.push_back(now);
    wires.push_back(levels);
    last_wires = levels;
  }
  tape += (CORE(tn) - tape16) & 0xffff;
  tape16 = CORE(tn);

  const int me = CORE(x_tid);
  if (CORE(x_ev)) began[me] = CORE(x_pc);
  const uint32_t refute = CORE(refute), die = CORE(die), load = CORE(load);
  const uint32_t insn = CORE(x_ok) ? CORE(x_insn) : 0;
  const int system = insn >> 30 == 3 ? int(insn >> 26 & 15) : -1;
  if (!(refute | die | load) && system < 0) return;

  const bool fork = system == 1;
  const uint32_t both = *slots[me].y | *slots[me].z << 16;  // a program keeps its round in y or z
  const uint32_t q = *slots[me].q << 16;                     // or in z and q
  for (int n = 0; n < SLOTS; n++) {
    const uint32_t bit = 1u << n;
    if (refute & bit) note_refuted(n, die & bit);
    else if (die & bit) note(system == 2 ? CUT : STOPPED, n, 0, CORE(x_pc), me, 0);
    if (load & bit) note(fork ? FORKED : STARTED, n, 0, CORE(x_pc), both, fork ? q | CORE(f_idx) >> n * 4 & 15 : 0);
  }
  if (system == 0) note(STOPPED, me, 0, CORE(x_pc), me, 0);
  if (fork) note(FORKED, me, 0, CORE(x_pc), both, q);
  if (system == 2) note(ALONE, me, 0, CORE(x_pc), 0, 0);
  if (system == 13) note(insn & 1 ? REWOUND : MARKED, me, 0, CORE(x_pc), 1u << (insn >> 1 & 7), 0);
}

static void tick() {
  top->uio_in = pads & (top->uio_out | ~top->uio_oe);
  top->clk = 1;
  top->eval();
  now++;
  look();
  top->clk = 0;
  top->eval();
}

static uint32_t outputs() { return top->uo_out | top->uio_out << 8 | top->uio_oe << 16; }

API void reset() {
  delete top;
  top = new Vchip;
#define FILL(n)                                                                                      \
  slots[n] = {&SLOT(n, x),    &SLOT(n, y),     &SLOT(n, z),    &SLOT(n, p),     &SLOT(n, q),         \
              &SLOT(n, pc),   &SLOT(n, pins),  &SLOT(n, cur),  &SLOT(n, guard), &SLOT(n, late),      \
              &SLOT(n, p_bad), &SLOT(n, gone), &SLOT(n, over), &SLOT(n, moved), &SLOT(n, bad0)};
  EACH(FILL)
  now = tape = tape16 = 0;
  last_wires = ~0u;
  wires.clear();
  events.clear();
  pads = 0xff;
  top->ena = 1;
  top->ui_in = 0x3f;
  top->rst_n = 0;
  for (int i = 0; i < 10; i++) tick();
  top->rst_n = 1;
  for (int i = 0; i < 10; i++) tick();
}

API void set_pins(int ui, int uio) {
  top->ui_in = ui;
  pads = uio;
}

// runs up to n clocks, or until chip outputs change if watch is set
API int step(int n, int watch) {
  const uint32_t before = outputs();
  for (int i = 1; i <= n; i++) {
    tick();
    if (watch && outputs() != before) return i;
  }
  return n;
}

API uint32_t pins() { return outputs(); }
API uint32_t clocks() { return now; }

// ---- change lists, read then dropped ----
API uint32_t* wires_at() { return wires.data(); }
API int wires_len() { return wires.size(); }
API uint32_t* events_at() { return events.data(); }
API int events_len() { return events.size(); }
API void drop() {
  wires.clear();
  events.clear();
}

// ---- state of one slot, one data word, one queue ----
API int slot(int n, int what) {
  const Slot& s = slots[n];
  switch (what) {
    case 0: return CORE(alive) >> n & 1;
    case 1: return CORE(solo) >> n & 1;
    case 2: return *s.x;
    case 3: return *s.y;
    case 4: return *s.z;
    case 5: return *s.p;
    case 6: return *s.q;
    case 7: return *s.pc;
    default: return *s.late;
  }
}

API int data(int at) {
  return CORE(u_dmem__DOT__ram__DOT__i_SRAM_1P_behavioral_bm_bist__DOT__memory)[at & 511];
}

// words ever written in bits 9 to 5, words ever read in bits 4 to 0
API int queue(int n) { return CORE(wp)[n & 7] << 5 | CORE(rp)[n & 7]; }
