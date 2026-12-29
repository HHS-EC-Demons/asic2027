// SPDX-License-Identifier: Apache-2.0
// finished gates of our chip 256 times side by side, copy 0 is healthy and in each other copy one net is stuck
// grade lists.bin faults.txt tape, prints each fault which a script would notice on this tape, and at which clock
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
