// lists for every gate of our chip, made from its layout, sim/gates.cpp runs them clock by clock
import { NONE } from "./unpack.js";

const NETS = 65536, FLOP = 5, BLOCK = 108; // same as in gates.cpp
const WORDS = NETS * 2, CLOCK = WORDS + 4 * 2048 + 16; // places in what our chip remembers

// from is an address or bytes
export async function gates(die, from = "gates.wasm") {
  const got = typeof from === "string" ? await fetch(from) : new Response(from);
  if (!got.ok) throw new Error("Chip gates did not load. Check your connection, then reload this page.");
  const { instance } = await WebAssembly.instantiate(await got.arrayBuffer());
  return new Gates(die, instance.exports);
}

class Gates {
  constructor(die, core) {
    const { cells, kinds, nets } = die, n = cells.n;
    const [kind, depth, delay, table, out, reads, reader, room, flop, from, gate, block, pin, reset, size, now, moved, wrote, log, about, open] =
      new Uint32Array(core.memory.buffer, core.where(), 21);
    const u8 = (at, n) => new Uint8Array(core.memory.buffer, at, n);
    const u16 = (at, n) => new Uint16Array(core.memory.buffer, at, n);
    const u32 = (at, n) => new Uint32Array(core.memory.buffer, at, n);
    this.core = core;
    this.now = u8(now, core.state());
    this.value = u8(now, nets); // level of each net
    this.words = die.blocks.map((_, m) => u32(now + WORDS + m * 2048, 512)); // of each memory
    this.time = u32(now + CLOCK, 1);
    this.moved = u32(moved, NETS * 2); // nets that toggled on last clock, with a time in 10 ps above bit 16
    this.wrote = u32(wrote, 8192); // memory and address, then word
    this.log = u32(log, 8192);
    this.about = u32(about, 6); // numbers in moved and wrote, then rows our memories read

    const at = (cell, i) => cells.in[cells.firstIn[cell] + i];
    const role = (cell) => kinds[cells.kind[cell]].role;
    const driver = new Int32Array(NETS).fill(-1); // cell behind each net
    const logic = [];
    for (let c = 0; c < n; c++) {
      for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) driver[o] = c;
      if (role(c) === "gate" || role(c) === "tie") logic.push(c);
    }

    // ---- clock tree, each flip-flop and clock gate finds a clock gate above, or 0 for none ----
    const tree = [NONE, 0], above = this.beats = new Map(); // clock nets, each with its clock gate
    const climb = (net) => {
      if (!above.has(net)) {
        const cell = driver[net], up = cell < 0 ? 0 : climb(at(cell, 0));
        above.set(net, cell >= 0 && role(cell) === "clock gate" ? tree.push(at(cell, 1), up) / 2 - 1 : up);
      }
      return above.get(net);
    };
    const flops = [];
    for (let c = 0; c < n; c++) if (role(c) === "flop") flops.push([climb(at(c, 0)), c]);
    flops.sort((a, b) => a[0] - b[0]); // ones that share a clock gate stay together
    for (const { pins: { A_CLK: [net] } } of die.blocks) climb(net);
    this.open = u8(open, tree.length / 2); // which clock gates let last clock through
    const first = u32(from, tree.length / 2 + 1);
    for (const [g] of flops) first[g + 1]++;
    for (let g = 1; g < first.length; g++) first[g] += first[g - 1];
    const resets = [...new Set(flops.map(([, c]) => at(c, 2)))];
    u16(gate, tree.length).set(tree);
    u16(reset, resets.length).set(resets);
    u16(flop, flops.length * FLOP).set(flops.flatMap(([, c]) => {
      const q = cells.firstOut[c];
      return [at(c, 1), at(c, 2), q, cells.firstOut[c + 1] - q > 1 ? q + 1 : NONE, die.delay[c]];
    }));

    // ---- logic by depth, a net lists cells that read from this net ----
    const deep = new Int32Array(n).fill(-1), feeds = u32(reads, NETS + 1), drives = u16(out, NETS).fill(NONE);
    const dive = (cell) => {
      const path = [cell];
      while (path.length) {
        const c = path.at(-1);
        let most = 0, more = false;
        for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) {
          const up = driver[cells.in[i]];
          if (up < 0 || drives[up] === NONE) continue;
          if (deep[up] < 0) more = path.push(up) > 0;
          else most = Math.max(most, deep[up] + 1);
        }
        if (more) continue;
        deep[c] = most;
        path.pop();
      }
    };
    for (const c of logic) drives[c] = cells.firstOut[c];
    for (const c of logic) {
      if (deep[c] < 0) dive(c);
      for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) if (cells.in[i] !== NONE) feeds[cells.in[i] + 1]++;
    }
    for (let i = 0; i < NETS; i++) feeds[i + 1] += feeds[i];
    const fill = feeds.slice(), readers = u32(reader, feeds[NETS]);
    for (const c of logic) {
      for (let i = cells.firstIn[c], bit = 0; i < cells.firstIn[c + 1]; i++, bit++) if (cells.in[i] !== NONE) readers[fill[cells.in[i]]++] = c * 8 + bit;
    }
    this.levels = logic.reduce((m, c) => Math.max(m, deep[c]), 0) + 1;
    const rooms = u32(room, this.levels + 1);
    for (const c of logic) rooms[deep[c] + 1]++;
    for (let i = 0; i < this.levels; i++) rooms[i + 1] += rooms[i];
    u8(depth, n).set(deep.map((d) => Math.max(d, 0)));
    u8(kind, n).set(cells.kind);
    u8(delay, n).set(die.delay);
    kinds.forEach(({ tables: [t] }, k) => u8(table + k * 64, 64).set(Array.from({ length: 64 }, (_, i) => Number((t ?? 0n) >> BigInt(i) & 1n))));

    // ---- memories and pins ----
    const some = (list, n) => Array.from({ length: n }, (_, i) => list[i] ?? NONE);
    die.blocks.forEach(({ pins: p }, m) => {
      u16(block + m * BLOCK * 2, BLOCK).set([p.A_MEN[0], p.A_WEN[0], p.A_REN[0], ...some(p.A_ADDR, 9), ...some(p.A_DIN, 32), ...some(p.A_BM, 32), ...some(p.A_DOUT, 32)]);
    });
    const p = die.pins;
    u16(pin, 42).set([...p.ui_in, ...p.uio_in, ...p.rst_n, ...p.ena, ...p.uo_out, ...p.uio_out, ...p.uio_oe]);
    this.gated = tree.length / 2 - 1;
    this.flops = flops.length;
    u32(size, 5).set([this.levels, tree.length / 2, die.blocks.length, resets.length, die.blocks[0].delay ?? 0]);
    core.init(flops.length, n);
  }

  // one clock with levels on ui_in, uio_in and rst_n
  tick(ui, pads, up = 1) {
    this.core.tick(ui, pads, up);
  }

  outputs() {
    return this.core.outputs(); // uo_out, uio_out above bit 8, uio_oe above bit 16
  }

  // pins holds clock and levels in turn, uio_in above bit 8
  play(pins) {
    this.pins = pins;
    this.next = 0;
  }

  // on up to one clock
  run(to) {
    const { pins, log, core } = this;
    for (let n = log.length; n === log.length;) {
      for (n = 0; n < log.length && this.next < pins.length && pins[this.next] < to; n += 2, this.next += 2) {
        log[n] = pins[this.next];
        log[n + 1] = pins[this.next + 1];
      }
      core.run(n, n === log.length ? log[n - 2] : to);
    }
  }

  // everything our chip remembers, enough to go on from here later
  save() {
    return this.now.slice();
  }

  load(state) {
    this.now.set(state);
    this.next = 0;
  }
}
