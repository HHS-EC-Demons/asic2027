// SPDX-License-Identifier: Apache-2.0
// finished gates of our chip 256 times side by side, copy 0 is healthy and in each other copy one net is stuck
// grade lists.bin faults.txt tape, prints each fault which a script would notice on this tape and at which clock
// with words of a list behind it, if one of these gave it away
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <string>
#include <vector>

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
using u64 = uint64_t;
typedef u64 V __attribute__((vector_size(32)));       // one level of all 256 copies

constexpr u32 COPIES = 256, NONE = 0xffff, DEEP = 256;
static const V zero = {}, ones = ~zero;

static bool any(V v) { return (v[0] | v[1] | v[2] | v[3]) != 0; }
static bool in(V v, u32 copy) { return v[copy >> 6] >> (copy & 63) & 1; }
static V all(bool level) { return level ? ones : zero; }
static V healthy(V v) { return all(v[0] & 1); }
static V only(u32 copy) {
  V v = zero;
  v[copy >> 6] = 1ull << (copy & 63);
  return v;
}
template <class F> static void each(V v, F f) {
  for (u32 i = 0; i < 4; i++) {
    for (u64 w = v[i]; w; w &= w - 1) f(i * 64 + __builtin_ctzll(w));
  }
}

// ---- lists from lists.mjs, a pin without a net reads net number `nets`, which stays low
struct Cell { u32 kind, out, depth, in[6]; };
struct Flop { u32 d, reset, q, n; };
struct Gate { u32 enable, above; };
struct Block { u32 en, we, re, at[9], din[32], mask[32], dout[32], leaf; };
struct Up { u32 leaf, net; };
static u32 nets;
static std::vector<Cell> cells;
static std::vector<Flop> flops;
static std::vector<Gate> gates;
static std::vector<Block> blocks;
static std::vector<Up> ups;                           // clock nets above each leaf of our clock tree
static std::vector<u32> first, gate_of, pins, reads, reader;

template <class T> static void take(FILE* f, std::vector<T>& to, bool are_nets) {
  u32 n = 0;
  if (fread(&n, 4, 1, f) != 1) fprintf(stderr, "lists end early\n"), exit(2);
  std::vector<u32> raw(n);
  if (fread(raw.data(), 4, n, f) != n) fprintf(stderr, "lists end early\n"), exit(2);
  if (are_nets) for (u32& v : raw) v = v == NONE ? nets : v;
  const T* at = reinterpret_cast<const T*>(raw.data());
  to.assign(at, at + n * 4 / sizeof(T));
}

// ---- all copies
static std::vector<V> value, state, low, high, open_, dead;
static std::vector<u8> faulty;                        // nets which are stuck in some copy
static std::vector<V> memory[3];
static V next_[3][32], live;                          // copies whose fault nobody has noticed
static u64 ticks, turned;

// ---- gates whose inputs changed, by depth
static std::vector<u32> queue[DEEP];
static std::vector<u8> queued;

// ---- flip-flops whose input is not what these hold in some copy, by leaf of our clock tree
static std::vector<u32> flop_reads, flop_reader, leaf_of;
static std::vector<std::vector<u32>> due;
static std::vector<u8> is_due;
static void wake(u32 flop) {
  if (!is_due[flop]) is_due[flop] = 1, due[leaf_of[flop]].push_back(flop);
}

static V compute(const Cell& cell) {
  const V a = value[cell.in[0]], b = value[cell.in[1]], c = value[cell.in[2]];
  const V d = value[cell.in[3]], e = value[cell.in[4]], f = value[cell.in[5]];
  switch (cell.kind) {
#include "kinds.h"
  }
  fprintf(stderr, "no cell of kind %u\n", cell.kind), exit(2);
}

static void set(u32 net, V v) {
  if (net == nets) return;
  if (faulty[net]) v = (v & ~low[net]) | high[net];
  if (!any(v ^ value[net])) return;
  value[net] = v;
  for (u32 i = reads[net]; i < reads[net + 1]; i++) {
    const u32 cell = reader[i];
    if (queued[cell]) continue;
    queued[cell] = 1;
    queue[cells[cell].depth].push_back(cell);
  }
  for (u32 i = flop_reads[net]; i < flop_reads[net + 1]; i++) wake(flop_reader[i]);
}

static void settle() {
  for (auto& some : queue) {
    for (u32 cell : some) {
      queued[cell] = 0;
      set(cells[cell].out, compute(cells[cell]));
    }
    turned += some.size();
    some.clear();
  }
}

// ---- one memory on a clock edge, copies which do as copy 0 does go together
static void access(u32 m) {
  const Block& b = blocks[m];
  const V en = value[b.en] & ~dead[b.leaf];
  if (!any(en)) return;
  const V we = value[b.we], re = value[b.re];
  V other = (en ^ healthy(en)) | (we ^ healthy(we)) | (re ^ healthy(re));
  u32 at = 0;
  for (u32 i = 0; i < 9; i++) {
    const V v = value[b.at[i]];
    other |= v ^ healthy(v);
    at |= u32(v[0] & 1) << i;
  }
  const V same = healthy(en) & ~other;
  V* word = &memory[m][at * 32];
  if (any(same)) {
    if (we[0] & 1) for (u32 i = 0; i < 32; i++) {
      const V mask = same & value[b.mask[i]];
      word[i] = (word[i] & ~mask) | (value[b.din[i]] & mask);
    }
    if (re[0] & 1) for (u32 i = 0; i < 32; i++) next_[m][i] = (next_[m][i] & ~same) | (word[i] & same);
  }
  each(en & ~same, [&](u32 copy) {
    const V one = only(copy);
    u32 own = 0;
    for (u32 i = 0; i < 9; i++) own |= u32(in(value[b.at[i]], copy)) << i;
    V* w = &memory[m][own * 32];
    if (in(we, copy)) for (u32 i = 0; i < 32; i++) {
      const V mask = one & value[b.mask[i]];
      w[i] = (w[i] & ~mask) | (value[b.din[i]] & mask);
    }
    if (in(re, copy)) for (u32 i = 0; i < 32; i++) next_[m][i] = (next_[m][i] & ~one) | (w[i] & one);
  });
}

struct Change { u32 flop; V to; };
static std::vector<Change> changes;
static std::vector<u32> resets;

static void edge() {
  open_[0] = ones;
  for (u32 g = 1; g < gates.size(); g++) open_[g] = value[gates[g].enable] & open_[gates[g].above];
  V quiet = ones;
  for (u32 net : resets) quiet &= value[net];
  const bool clear = any(~quiet);
  changes.clear();
  for (u32 l = 0; l + 1 < first.size(); l++) {
    const V open = open_[gate_of[l]] & ~dead[l];
    if (clear) {
      for (u32 i = first[l]; i < first[l + 1]; i++) {
        const Flop& f = flops[i];
        const V to = ((value[f.d] & open) | (state[i] & ~open)) & value[f.reset];
        if (any(to ^ state[i])) changes.push_back({i, to});
        if (any(to ^ value[f.d])) wake(i);
      }
      continue;
    }
    if (!any(open)) continue;
    size_t kept = 0;
    for (u32 i : due[l]) {
      const V d = value[flops[i].d], to = (d & open) | (state[i] & ~open);
      if (any(to ^ state[i])) changes.push_back({i, to});
      if (any(to ^ d)) due[l][kept++] = i;            // some copy has its clock shut
      else is_due[i] = 0;
    }
    due[l].resize(kept);
  }
  for (u32 m = 0; m < blocks.size(); m++) access(m);
  for (const Change& c : changes) {
    state[c.flop] = c.to;
    set(flops[c.flop].q, c.to);
    set(flops[c.flop].n, ~c.to);
  }
  for (u32 m = 0; m < blocks.size(); m++) for (u32 i = 0; i < 32; i++) set(blocks[m].dout[i], next_[m][i]);
}

// ---- pins, uio is pulled or driven from outside where a copy does not drive
static u32 inputs = 0xff << 8;                        // ui_in, levels outside on uio, then rst_n
static V uio(u32 i) {
  const V level = value[pins[26 + i]], drives = value[pins[34 + i]];
  return (level & drives) | (all(inputs >> (8 + i) & 1) & ~drives);
}

static void apply() {
  for (u32 i = 0; i < 8; i++) set(pins[i], all(inputs >> i & 1)), set(pins[8 + i], uio(i));
  set(pins[16], all(inputs >> 16 & 1));
  set(pins[17], ones);
}

static void tick() {
  apply();
  settle();
  edge();
  settle();
  ticks++;
}

// ---- faults, copy n + 1 has fault n
struct Fault { u32 net, level; };
static std::vector<Fault> faults;

static void plant() {
  low.assign(nets + 1, zero), high.assign(nets + 1, zero), faulty.assign(nets + 1, 0);
  for (u32 i = 0; i < faults.size(); i++) {
    if (!in(live, i + 1)) continue;
    (faults[i].level ? high : low)[faults[i].net] |= only(i + 1);
    faulty[faults[i].net] = 1;
  }
  dead.assign(first.size() - 1, zero);
  for (const Up& up : ups) dead[up.leaf] |= low[up.net] | high[up.net];
}

static void power_up() {                              // registers and memories hold anything, same in all copies
  std::mt19937 dice(2027);
  const auto coin = [&] { return all(dice() >> 13 & 1); };
  value.assign(nets + 1, zero), state.assign(flops.size(), zero);
  open_.assign(gates.size(), zero), queued.assign(cells.size(), 0);
  due.assign(first.size() - 1, {}), is_due.assign(flops.size(), 0);
  for (u32 i = 0; i < flops.size(); i++) wake(i);
  for (auto& m : memory) {
    m.assign(512 * 32, zero);
    for (V& v : m) v = coin();
  }
  for (auto& m : next_) for (V& v : m) v = coin();
  apply();
  for (u32 i = 0; i < flops.size(); i++) {
    state[i] = coin();
    set(flops[i].q, state[i]);
    set(flops[i].n, ~state[i]);
  }
  for (u32 m = 0; m < blocks.size(); m++) for (u32 i = 0; i < 32; i++) set(blocks[m].dout[i], next_[m][i]);
  for (u32 i = 0; i < cells.size(); i++) {
    if (!queued[i]) queued[i] = 1, queue[cells[i].depth].push_back(i);
  }
  settle();
}

static std::vector<u16> list(u32 copy);
static void notice(V gone, u32 clock, bool of_list = false) {        // and such a copy goes on as a healthy one
  gone &= live;
  if (!any(gone)) return;
  each(gone, [&](u32 copy) {
    printf("%u %u %u", faults[copy - 1].net, faults[copy - 1].level, clock);
    if (of_list) for (u16 v : list(copy)) printf(" %u", v);
    printf("\n");
  });
  live &= ~gone;
  const auto heal = [&](V& v) { v = (v & ~gone) | (healthy(v) & gone); };
  for (V& v : value) heal(v);
  for (V& v : state) heal(v);
  for (auto& m : memory) for (V& v : m) heal(v);
  for (auto& m : next_) for (V& v : m) heal(v);
  plant();
}

// ---- answers a script reads, as chip.py takes these apart
struct Word { V there, bit[16]; };
static std::vector<Word> words;                       // of a list, a chip may add to a list at any time
static V odd;                                         // copies whose words came at other times or differ
static u32 need, wrong;                               // words of a list, and answers unlike those of our source
static std::vector<u16> source;                       // words our source gave on this list
static u32 low_from, low_n;                           // words of a list whose low byte alone counts

static std::vector<u16> list(u32 copy) {
  std::vector<u16> out;
  for (const Word& w : words) {
    if (out.size() == need) break;
    if (!in(w.there, copy)) continue;
    u16 v = 0;
    for (const V& b : w.bit) v = v << 1 | in(b, copy);
    out.push_back(v);
  }
  return out;
}

static bool listed(bool over, u32 clock) {            // true once no copy can change its list any more
  const std::vector<u16> want = list(0);
  if (want.size() < need && !over) return false;
  if (want != source) {
    fprintf(stderr, "clock %u, source gave %zu words of a list and gates gave %zu\n", clock, source.size(), want.size());
    exit(2);
  }
  V gone = zero;
  bool full = true;
  each(odd & live, [&](u32 copy) {
    const std::vector<u16> got = list(copy);
    bool wrong = over && got.size() != want.size();
    for (u32 i = 0; i < std::min(got.size(), want.size()); i++) wrong |= (got[i] ^ want[i]) & (i - low_from < low_n ? 0xff : 0xffff);
    if (wrong) gone |= only(copy);
    else full &= got.size() == need;
  });
  notice(gone, clock, true);
  return full;
}

enum { INPUTS = 0, READ = 1, EXACT = 16, LISTED = 17, BEGIN = 18, END = 19, LOOKS = 20, LOW = 21 };
constexpr u32 PAUSE = 2000;                           // clocks after a list, in which each thread settles

static std::vector<u16> told(const std::vector<u32>& tape, size_t i) {            // words of a list which begins there
  std::vector<u16> out;
  u32 left = 0, bits = 0, v = 0;
  for (; tape[i + 1] >> 24 != END; i += 2) {
    const u32 kind = tape[i + 1] >> 24;
    if (kind == LISTED) left = tape[i + 1] & 4095, bits = 0;
    if (kind != READ || !left) continue;
    v = v << 1 | (tape[i + 1] >> 8 & 1);
    if (++bits < 24) continue;
    if ((v >> 16 & 255) == 1 && out.size() < need) out.push_back(v);
    bits = 0, left--;
  }
  return out;
}

static void compare(bool same, u32 clock, u32 pin) {
  if (!same && wrong++ < 5) fprintf(stderr, "clock %u, source and gates differ on pin %u\n", clock, pin);
}

static void play(const std::vector<u32>& tape) {
  u32 now = 0, left = 0, bits = 0, said = 0, looks = ~0u, at = 0;     // looks are words of a frame which a script compares
  bool on_list = false;
  Word word;
  V zeros = zero;
  inputs = tape[1] & 0x1ffff;
  power_up();
  for (size_t i = 0; i < tape.size() && any(live); i += 2) {
    const u32 clock = tape[i], kind = tape[i + 1] >> 24, v = tape[i + 1] & 0xffffff;
    for (; now < clock; now++) tick();
    if (kind == INPUTS) inputs = v;
    if (kind == EXACT || kind == LISTED) left = v & 4095, bits = at = 0, on_list = kind == LISTED;
    if (kind == LOOKS) looks = v & 4095;
    if (kind == LOW) low_from = v >> 12, low_n = v & 4095;
    if (kind == BEGIN) need = v & 4095, words.clear(), odd = zero, source = told(tape, i);
    if (kind == END) listed(true, clock);
    if (kind != READ) continue;
    const u32 pin = v & 255;
    const V seen = pin < 8 ? uio(pin) : value[pins[18 + pin - 8]];
    if (!left) {                                      // a look at one pin
      compare((seen[0] & 1) == (v >> 8 & 1), clock, pin);
      notice(seen ^ healthy(seen), clock);
      continue;
    }
    said = said << 1 | (v >> 8 & 1);
    if (bits < 7) zeros = bits ? zeros | seen : seen;
    else if (bits == 7) word.there = seen & ~zeros;
    else word.bit[bits - 8] = seen;
    if (++bits < 24) continue;
    bits = 0, left--;
    V other = zero;
    for (const V& b : word.bit) other |= b ^ healthy(b);
    other = (word.there ^ healthy(word.there)) | (other & healthy(word.there));
    if (!on_list) {
      if (looks >> (at < 31 ? at : 31) & 1) {
        const bool there = word.there[0] & 1;
        u32 got = 0;
        for (const V& b : word.bit) got = got << 1 | (b[0] & 1);
        compare(there == ((said >> 16 & 255) == 1) && (!there || got == (said & 0xffff)), clock, pin);
        notice(other, clock);
      }
      if (at++, !left) looks = ~0u;
      continue;
    }
    odd |= other;
    if (any(word.there)) words.push_back(word);
    if (left || !listed(false, clock)) continue;      // all copies are done, so skip what is left of this list
    for (; i < tape.size() && tape[i + 1] >> 24 != END; i += 2) {
      if (tape[i + 1] >> 24 == INPUTS) inputs = tape[i + 1] & 0xffffff;
    }
    if (i < tape.size()) now = tape[i];
    for (u32 k = 0; k < PAUSE; k++) tick();           // or our chip never sees its select wire go high
  }
  if (wrong) fprintf(stderr, "%u answers of our healthy copy differ from this tape\n", wrong), exit(2);
}

int main(int argc, char** argv) {
  if (argc != 4) fprintf(stderr, "use grade lists.bin faults.txt tape\n"), exit(2);
  FILE* f = fopen(argv[1], "rb");
  std::vector<u32> count, raw;
  if (!f) fprintf(stderr, "no file %s\n", argv[1]), exit(2);
  take(f, count, false);
  nets = count[0];
  take(f, cells, true), take(f, flops, true), take(f, first, false), take(f, gate_of, false);
  take(f, ups, false), take(f, gates, true), take(f, blocks, true), take(f, pins, true);
  fclose(f);
  reads.assign(nets + 2, 0);
  for (const Cell& c : cells) for (u32 net : c.in) reads[net + 1]++;
  reads[nets + 1] = 0;
  for (u32 i = 0; i < nets + 1; i++) reads[i + 1] += reads[i];
  std::vector<u32> at = reads;
  reader.resize(reads[nets + 1]);
  for (u32 i = 0; i < cells.size(); i++) for (u32 net : cells[i].in) if (net != nets) reader[at[net]++] = i;
  flop_reads.assign(nets + 2, 0), flop_reader.resize(flops.size()), leaf_of.resize(flops.size());
  for (const Flop& p : flops) flop_reads[p.d + 1]++;
  for (u32 i = 0; i < nets + 1; i++) flop_reads[i + 1] += flop_reads[i];
  at = flop_reads;
  for (u32 i = 0; i < flops.size(); i++) flop_reader[at[flops[i].d]++] = i;
  for (u32 l = 0; l + 1 < first.size(); l++) std::fill(&leaf_of[first[l]], &leaf_of[first[l + 1]], l);
  std::vector<u8> is(nets + 1);
  for (const Flop& p : flops) if (!is[p.reset]) is[p.reset] = 1, resets.push_back(p.reset);

  f = fopen(argv[2], "r");
  Fault one;
  while (f && fscanf(f, "%u %u", &one.net, &one.level) == 2) faults.push_back(one);
  if (!f || faults.size() >= COPIES) fprintf(stderr, "give a file with at most %u faults\n", COPIES - 1), exit(2);
  fclose(f);
  live = faults.empty() ? only(0) : zero;             // our healthy copy alone plays a tape to its end
  for (u32 i = 0; i < faults.size(); i++) live |= only(i + 1);
  plant();

  f = fopen(argv[3], "rb");
  if (!f) fprintf(stderr, "no file %s\n", argv[3]), exit(2);
  u32 two[2];
  std::vector<u32> tape;
  while (fread(two, 4, 2, f) == 2) tape.insert(tape.end(), two, two + 2);
  fclose(f);
  play(tape);
  fprintf(stderr, "%llu clocks, %.0f gates a clock\n", static_cast<unsigned long long>(ticks), double(turned) / ticks);
}
