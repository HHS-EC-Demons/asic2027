// every gate of our chip clock by clock, gates.js fills these lists from a layout
#include <cstdint>

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;

namespace {

constexpr u32 NETS = 65536, NONE = NETS - 1, DEEP = 256, WORDS = 512;
constexpr u32 FLOP = 5, BLOCK = 108; // numbers for each flip-flop and memory

// ---- from a layout, NONE stands for a pin without a net and always reads 0 ----
u8 kind[NETS], depth[NETS], delay[NETS]; // of each cell
u8 table[256][64];                       // output of each kind for every mix of inputs
u16 out[NETS];                           // net behind each cell
u32 reads[NETS + 1], reader[NETS * 4];   // cells each net feeds, input number in 3 low bits
u32 room[DEEP + 1];                      // first place of each depth in queue
u16 flop[NETS / 4 * FLOP];               // d, reset, q, inverted q and delay
u32 from[NETS / 32 + 1];                 // first flip-flop of each clock gate
u16 gate[NETS / 32 * 2];                 // enable and clock gate above, number 0 is always open
u16 block[4 * BLOCK];                    // enable, write, read, 9 address, 32 in, 32 mask, 32 out
u16 pin[42];                             // 8 ui_in, 8 uio_in, rst_n, ena, 8 uo_out, 8 uio_out, 8 uio_oe
u16 reset[64];
u32 size[5]; // depths, clock gates, memories, resets, delay of a memory

// ---- all our chip remembers ----
struct {
  u8 value[NETS]; // level of each net
  u8 mix[NETS];   // inputs of each cell as one number
  u32 word[4][WORDS], next[4];
  u32 clock, pins;
} now;

// ---- last clock ----
u32 moved[NETS * 2]; // nets that toggled, with a time in 10 ps above bit 16
u32 wrote[8192];     // memory and address, then word, for every write since about[1] was set to 0
u32 log[8192];       // clock and pin levels in turn
u32 about[6];        // nets in moved, numbers in wrote, then rows our memories read

u32 queue[NETS], waiting[DEEP], change[NETS / 4];
u16 late[NETS]; // when newest input of a cell came
u8 dirty[NETS], open[NETS / 32] = {1};

void put(u32 cell) {
  if (dirty[cell]) return;
  dirty[cell] = 1;
  queue[room[depth[cell]] + waiting[depth[cell]]++] = cell;
}

void flip(u32 net, u32 time) {
  if (net == NONE) return;
  now.value[net] ^= 1;
  moved[about[0]++] = net | time << 16;
  for (u32 i = reads[net]; i < reads[net + 1]; i++) {
    const u32 cell = reader[i] >> 3;
    now.mix[cell] ^= 1 << (reader[i] & 7);
    if (late[cell] < time) late[cell] = time;
    put(cell);
  }
}

void settle() {
  for (u32 d = 0; d < size[0]; d++) {
    for (u32 i = 0; i < waiting[d]; i++) {
      const u32 cell = queue[room[d] + i], time = late[cell] + delay[cell];
      dirty[cell] = 0;
      late[cell] = 0;
      if (table[kind[cell]][now.mix[cell]] != now.value[out[cell]]) flip(out[cell], time);
    }
    waiting[d] = 0;
  }
}

u32 read(const u16* nets, u32 n) {
  u32 v = 0;
  for (u32 i = 0; i < n; i++) v |= u32(now.value[nets[i]]) << i;
  return v;
}

void write(const u16* nets, u32 n, u32 v, u32 time) {
  for (u32 i = 0; i < n; i++) {
    if ((v >> i & 1) != now.value[nets[i]]) flip(nets[i], time);
  }
}

void edge() {
  for (u32 g = 1; g < size[1]; g++) open[g] = now.value[gate[g * 2]] & open[gate[g * 2 + 1]];
  bool clear = false;
  for (u32 i = 0; i < size[3]; i++) clear |= !now.value[reset[i]];
  u32 n = 0;
  for (u32 g = 0; g < size[1]; g++) {
    if (!open[g] && !clear) continue;
    for (u32 i = from[g]; i < from[g + 1]; i++) {
      const u16* f = flop + i * FLOP;
      u8 next = now.value[f[open[g] ? 0 : 2]];
      if (clear) next &= now.value[f[1]];
      if (next != now.value[f[2]]) change[n++] = i;
    }
  }
  for (u32 m = 0; m < size[2]; m++) {
    const u16* b = block + m * BLOCK;
    about[2 + m] = ~0u;
    if (!now.value[b[0]]) continue;
    const u32 at = read(b + 3, 9);
    u32& word = now.word[m][at];
    if (now.value[b[1]]) {
      const u32 mask = read(b + 44, 32);
      word = (word & ~mask) | (read(b + 12, 32) & mask);
      if (about[1] < 8192) {
        wrote[about[1]++] = m << 9 | at;
        wrote[about[1]++] = word;
      }
    }
    if (now.value[b[2]]) {
      now.next[m] = word;
      about[2 + m] = at;
    }
  }
  for (u32 i = 0; i < n; i++) {
    const u16* f = flop + change[i] * FLOP;
    flip(f[2], f[4]);
    flip(f[3], f[4]);
  }
  for (u32 m = 0; m < size[2]; m++) write(block + m * BLOCK + 76, 32, now.next[m], size[4]);
}

void* const rooms[] = {kind, depth, delay, table, out, reads, reader, room, flop, from, gate, block, pin, reset, size, &now, moved, wrote, log, about, open};

} // namespace

extern "C" {

void* const* where() { return rooms; }
u32 state() { return sizeof now; }

// every cell once, before a first clock
void init(u32 flops, u32 cells) {
  now.pins = 0xff3f; // what a model of our source starts with
  for (u32 i = 0; i < cells; i++) {
    if (out[i] != NONE) put(i);
  }
  for (u32 i = 0; i < flops; i++) flip(flop[i * FLOP + 3], 0);
  settle();
}

// one clock, a wire is low if our chip or anyone outside pulls low
void tick(u32 ui, u32 pads, u32 up) {
  about[0] = 0;
  const u32 own = read(pin + 26, 8) | ~read(pin + 34, 8);
  write(pin + 16, 1, up, 0);
  write(pin + 17, 1, 1, 0);
  write(pin, 8, ui, 0);
  write(pin + 8, 8, pads & own, 0);
  settle();
  edge();
  settle();
  now.clock++;
}

u32 outputs() { return read(pin + 18, 24); }

// n numbers of log, then on up to one clock
void run(u32 n, u32 to) {
  const auto step = [] { tick(now.pins & 255, now.pins >> 8, now.clock >= 10); };
  for (u32 i = 0; i < n; i += 2) {
    while (now.clock < log[i]) step();
    now.pins = log[i + 1];
  }
  while (now.clock < to) step();
}

}
