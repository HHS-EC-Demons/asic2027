// works out every gate of our chip clock by clock, from what its layout holds
import { NONE } from "./unpack.js";

export class Gates {
  constructor(die) {
    const { cells, kinds, nets } = die;
    const at = (cell, pin) => cells.in[cells.firstIn[cell] + pin];
    const role = (cell) => kinds[cells.kind[cell]].role;
    const n = cells.n;
    this.value = new Uint8Array(nets + 1); // last one stays 0 for pins without a net
    this.none = nets;
    this.moved = new Uint32Array(nets * 2); // nets that toggled on last clock
    this.count = 0;

    // which cell drives a net
    const driver = new Int32Array(nets).fill(-1);
    for (let c = 0; c < n; c++) for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) driver[o] = c;

    // ---- clock tree, each flip-flop and clock gate finds a clock gate above, or none ----
    this.gates = []; // [enable net, clock gate above]
    const above = new Map();
    const climb = (net) => {
      const cell = net === NONE ? -1 : driver[net];
      if (cell < 0) return -1;
      if (!above.has(cell)) {
        const up = climb(at(cell, 0));
        above.set(cell, role(cell) === "clock gate" ? this.gates.push([this.net(at(cell, 1)), up]) - 1 : up);
      }
      return above.get(cell);
    };
    const flops = [], logic = [];
    for (let c = 0; c < n; c++) {
      if (role(c) === "flop") flops.push([climb(at(c, 0)), c]);
      else if (role(c) === "gate" || role(c) === "tie") logic.push(c);
    }
    flops.sort((a, b) => a[0] - b[0]); // ones that share a clock gate stay together
    const list = (fn) => Int32Array.from(flops, ([, c]) => fn(c));
    this.flops = { n: flops.length, d: list((c) => this.net(at(c, 1))), reset: list((c) => this.net(at(c, 2))),
      q: list((c) => cells.firstOut[c]), cell: list((c) => c), change: new Int32Array(flops.length),
      not: list((c) => (cells.firstOut[c + 1] - cells.firstOut[c] > 1 ? cells.firstOut[c] + 1 : this.none)) };
    this.open = new Uint8Array(this.gates.length + 1).fill(1); // first entry is for flip-flops without a gate
    this.from = new Int32Array(this.gates.length + 2);
    for (const [gate] of flops) this.from[gate + 2]++;
    for (let i = 0; i <= this.gates.length; i++) this.from[i + 1] += this.from[i];
    this.resets = [...new Set(this.flops.reset)];

    // ---- logic in order of depth, a net lists gates that read from this net ----
    const depth = new Int32Array(n).fill(-1), reads = new Uint32Array(nets + 2);
    const deep = (first) => {
      const path = [first];
      while (path.length) {
        const c = path.at(-1);
        let most = 0, wait = false;
        for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) {
          const up = cells.in[i] === NONE ? -1 : driver[cells.in[i]];
          if (up < 0 || (role(up) !== "gate" && role(up) !== "tie")) continue;
          if (depth[up] < 0) {
            path.push(up);
            wait = true;
          } else most = Math.max(most, depth[up] + 1);
        }
        if (wait) continue;
        depth[c] = most;
        path.pop();
      }
    };
    for (const c of logic) {
      if (depth[c] < 0) deep(c);
      for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) reads[this.net(cells.in[i]) + 1]++;
    }
    for (let i = 0; i <= nets; i++) reads[i + 1] += reads[i];
    const fill = reads.slice();
    this.reads = reads;
    this.reader = new Uint32Array(reads[nets + 1]); // cell and which of its inputs
    for (const c of logic) {
      for (let i = cells.firstIn[c], bit = 0; i < cells.firstIn[c + 1]; i++, bit++) this.reader[fill[this.net(cells.in[i])]++] = c * 8 + bit;
    }
    this.levels = logic.reduce((m, c) => Math.max(m, depth[c]), 0) + 1;
    this.depth = depth;
    this.first = new Uint32Array(this.levels + 1); // room for each depth in one queue
    for (const c of logic) this.first[depth[c] + 1]++;
    for (let i = 0; i < this.levels; i++) this.first[i + 1] += this.first[i];
    this.queue = new Uint32Array(logic.length);
    this.waiting = new Uint32Array(this.levels);
    this.dirty = new Uint8Array(n);
    this.mix = new Uint8Array(n); // inputs of each cell as one number
    this.low = new Uint32Array(n);
    this.high = new Uint32Array(n);
    this.out = new Uint32Array(n);
    for (const c of logic) {
      const table = kinds[cells.kind[c]].tables[0];
      this.low[c] = Number(table & 0xffffffffn);
      this.high[c] = Number(table >> 32n);
      this.out[c] = cells.firstOut[c];
      this.wait(c);
    }

    // ---- memories ----
    this.memories = die.blocks.map(({ pins: p }) => {
      const nets = (name) => Uint32Array.from(p[name], (v) => this.net(v));
      return { addr: nets("A_ADDR"), din: nets("A_DIN"), mask: nets("A_BM"), en: nets("A_MEN")[0], we: nets("A_WEN")[0], re: nets("A_REN")[0],
        dout: nets("A_DOUT"), next: 0, data: new Uint32Array(1 << p.A_ADDR.length) };
    });
    this.pins = Object.fromEntries(Object.entries(die.pins).map(([k, v]) => [k, Uint32Array.from(v, (b) => this.net(b))]));
    for (const net of this.flops.not) this.flip(net);
    this.settle();
  }

  net(id) {
    return id === NONE ? this.none : id;
  }

  wait(cell) {
    if (this.dirty[cell]) return;
    this.dirty[cell] = 1;
    const d = this.depth[cell];
    this.queue[this.first[d] + this.waiting[d]++] = cell;
  }

  flip(net) {
    if (net === this.none) return;
    this.value[net] ^= 1;
    this.moved[this.count++] = net;
    for (let i = this.reads[net]; i < this.reads[net + 1]; i++) {
      const r = this.reader[i], cell = r >> 3;
      this.mix[cell] ^= 1 << (r & 7);
      this.wait(cell);
    }
  }

  settle() {
    for (let d = 0; d < this.levels; d++) {
      for (let i = 0; i < this.waiting[d]; i++) {
        const c = this.queue[this.first[d] + i], m = this.mix[c];
        this.dirty[c] = 0;
        const v = (m > 31 ? this.high[c] >>> (m - 32) : this.low[c] >>> m) & 1;
        if (v !== this.value[this.out[c]]) this.flip(this.out[c]);
      }
      this.waiting[d] = 0;
    }
  }

  read(nets) {
    let v = 0;
    for (let i = 0; i < nets.length; i++) v |= this.value[nets[i]] << i;
    return v >>> 0;
  }

  write(nets, v) {
    for (let i = 0; i < nets.length; i++) if ((v >>> i & 1) !== this.value[nets[i]]) this.flip(nets[i]);
  }

  // one clock, a wire is low if our chip or anyone outside pulls low
  tick(ui, pads, reset = 1) {
    const { pins: p } = this;
    this.count = 0;
    const own = this.read(p.uio_out) | ~this.read(p.uio_oe);
    this.write(p.rst_n, reset);
    this.write(p.ena, 1);
    this.write(p.ui_in, ui);
    this.write(p.uio_in, pads & own);
    this.settle();
    this.edge();
    this.settle();
  }

  outputs() {
    const { pins: p } = this;
    return this.read(p.uo_out) | this.read(p.uio_out) << 8 | this.read(p.uio_oe) << 16;
  }

  edge() {
    const { value, open, from, flops: f } = this;
    for (let i = 0; i < this.gates.length; i++) {
      const [enable, up] = this.gates[i];
      open[i + 1] = value[enable] & open[up + 1];
    }
    const reset = this.resets.some((net) => !value[net]);
    let n = 0;
    for (let g = 0; g < open.length; g++) {
      if (!open[g] && !reset) continue;
      for (let i = from[g]; i < from[g + 1]; i++) {
        const next = (open[g] ? value[f.d[i]] : value[f.q[i]]) & (reset ? value[f.reset[i]] : 1);
        if (next !== value[f.q[i]]) f.change[n++] = i;
      }
    }
    for (const m of this.memories) {
      if (!value[m.en]) continue;
      const a = this.read(m.addr);
      if (value[m.we]) {
        const mask = this.read(m.mask);
        m.data[a] = m.data[a] & ~mask | this.read(m.din) & mask;
      }
      if (value[m.re]) m.next = m.data[a];
    }
    for (let i = 0; i < n; i++) {
      this.flip(f.q[f.change[i]]);
      this.flip(f.not[f.change[i]]);
    }
    for (const m of this.memories) this.write(m.dout, m.next);
  }

  // everything our chip remembers, enough to go on from here later
  save() {
    return { flops: Uint8Array.from(this.flops.q, (net) => this.value[net]), pins: this.read(this.pins.ui_in) | this.read(this.pins.uio_in) << 8,
      memories: this.memories.map((m) => ({ data: m.data.slice(), next: m.next })) };
  }

  load({ flops, pins, memories }) {
    this.count = 0;
    this.write(this.pins.rst_n, 1);
    this.write(this.pins.ena, 1);
    this.write(this.pins.ui_in, pins & 255);
    this.write(this.pins.uio_in, pins >> 8);
    flops.forEach((v, i) => {
      if (this.value[this.flops.q[i]] === v) return;
      this.flip(this.flops.q[i]);
      this.flip(this.flops.not[i]);
    });
    this.memories.forEach((m, i) => {
      m.data.set(memories[i].data);
      m.next = memories[i].next;
      this.write(m.dout, m.next);
    });
    this.settle();
  }
}
