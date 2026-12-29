// finds what lies under a pointer in our layout, and all wires of its net
import { TILE } from "./tiles.js";
import { INSIDE, OUT } from "./switches.js";
import { NONE, ROW, SITE, X, Y } from "./unpack.js";

export const FLOORS = [[0.93, 0.4], [1.88, 0.45], [2.88, 0.45], [3.88, 0.45]]; // low end and thickness of each metal floor, in micrometres
const HALF = [0.08, 0.1, 0.1, 0.1]; // half as wide as wires of each floor
const WIRES = 5, CELLS = 7.5; // dots of a micrometre from which a pointer finds single wires, and shapes of cells
const EXACT = 2.5, CLOSE = 14; // dots between a pointer and a wire

export class Touch {
  constructor(data) {
    this.data = data;
    // length of all wires of each net, a view from far away picks long ones, and which net spans most of our chip
    const { wire: { ends }, from } = data, long = this.long = new Float32Array(from.length);
    for (let net = 0, most = 0; net < from.length - 1; net++) {
      let [x0, y0, x1, y1] = [Infinity, Infinity, 0, 0];
      for (let i = from[net] * 4; i < from[net + 1] * 4; i += 4) {
        const [a, b, c, d] = [ends[i], ends[i + 1], ends[i + 2], ends[i + 3]];
        long[net] += Math.abs(a - c) * X + Math.abs(b - d) * Y;
        x0 = Math.min(x0, a, c);
        x1 = Math.max(x1, a, c);
        y0 = Math.min(y0, b, d);
        y1 = Math.max(y1, b, d);
      }
      if (!long[net] || (x1 - x0) * (y1 - y0) <= most) continue;
      most = (x1 - x0) * (y1 - y0);
      this.widest = net;
    }
  }

  // net under a pointer, there tells which floors still stand, or none
  net(view, px, py, there) {
    const near = view.unit / view.high;
    if (near < WIRES) return this.far(view.ground(px, py, 0), 9 / near);
    const wire = (reach) => {
      for (let floor = 4; floor > 0; floor--) {
        if (there[floor - 1] < 0.5) continue;
        const [low, thick] = FLOORS[floor - 1], got = this.wire(floor, view.ground(px, py, low + thick), HALF[floor - 1] + reach / near);
        if (got !== NONE) return got;
      }
      return NONE;
    };
    // a wire right there, else a cell, else a wire close by
    let net = wire(EXACT);
    if (net === NONE && near >= CELLS) net = this.cell(view, px, py);
    return net === NONE ? wire(CLOSE) : net;
  }

  tiles([x, y], reach, use) {
    const { nx, ny } = this.data, to = (v, n) => Math.min(n - 1, Math.max(0, Math.floor(v / TILE)));
    for (let j = to(y - reach, ny); j <= to(y + reach, ny); j++) for (let i = to(x - reach, nx); i <= to(x + reach, nx); i++) use(j * nx + i);
  }

  // nearest wire of one floor within reach
  wire(floor, at, reach) {
    const { wires: { first, ends, of }, wire, nx, ny } = this.data, all = nx * ny;
    let best = NONE, least = reach;
    this.tiles(at, reach, (t) => {
      for (let p = first[(4 - floor) * all + t]; p < first[(4 - floor) * all + t + 1]; p++) {
        const i = p * 4, [a, b, c, d] = [ends[i] * X, ends[i + 1] * Y, ends[i + 2] * X, ends[i + 3] * Y];
        const far = Math.hypot(Math.max(Math.min(a, c) - at[0], at[0] - Math.max(a, c), 0), Math.max(Math.min(b, d) - at[1], at[1] - Math.max(b, d), 0));
        if (far < least) [least, best] = [far, wire.about[of[p] * 4]];
      }
    });
    return best;
  }

  // longest net that passes within reach
  far(at, reach) {
    const { wires: { first, ends, of }, wire, nx, ny } = this.data, all = nx * ny;
    let best = NONE, most = 0;
    this.tiles(at, reach, (t) => {
      for (let floor = 0; floor < 3; floor++) {
        for (let p = first[floor * all + t]; p < first[floor * all + t + 1]; p++) {
          const i = p * 4, a = ends[i] * X, b = ends[i + 1] * Y, c = ends[i + 2] * X, d = ends[i + 3] * Y;
          if (Math.min(a, c) - at[0] > reach || at[0] - Math.max(a, c) > reach || Math.min(b, d) - at[1] > reach || at[1] - Math.max(b, d) > reach) continue;
          const net = wire.about[of[p] * 4];
          if (this.long[net] > most) [most, best] = [this.long[net], net];
        }
      }
    });
    return best;
  }

  // net of a cell's node, power and what a cell keeps inside have none
  of(c, kind, node) {
    const { pins } = this.data;
    if (node < kind.ins) return pins.in[pins.firstIn[c] + node];
    return node >= OUT && node < OUT + kind.outs && node < INSIDE ? pins.firstOut[c] + node - OUT : NONE;
  }

  // shapes of one cell in micrometres, each with its sort and node
  shapes(i, use) {
    const { cells: { at }, kinds, box, what, node } = this.data, kind = kinds[at[i * 4 + 2]], turn = at[i * 4 + 3], wide = kind.wide * SITE, [x, y] = [at[i * 4] * SITE, at[i * 4 + 1] * ROW];
    for (let b = kind.first; b < kind.last; b++) {
      let [x0, y0, x1, y1] = [0, 1, 2, 3].map((k) => (box[b * 4 + k] - 100) / 200);
      if (turn & 1) [x0, x1] = [wide - x1, wide - x0];
      if (turn > 1) [y0, y1] = [ROW - y1, ROW - y0];
      use(x + x0, y + y0, x + x1, y + y1, what[b], node[b], kind);
    }
  }

  // metal or a gate right under a pointer, or what its cell sends out
  cell(view, px, py) {
    const { cells: { first, at, of }, kinds } = this.data;
    let out = NONE;
    for (const [sort, z] of [[3, 1.33], [1, 0.2]]) {
      const [x, y] = view.ground(px, py, z);
      let got = NONE;
      this.tiles([x, y], 6, (t) => {
        for (let i = first[t]; i < first[t + 1]; i++) {
          const left = at[i * 4] * SITE, row = at[i * 4 + 1] * ROW;
          if (of[i] === 0xffffffff || of[i] === NONE || x < left - 0.3 || x > left + kinds[at[i * 4 + 2]].wide * SITE + 0.3 || y < row - 0.3 || y > row + ROW + 0.3) continue;
          const kind = kinds[at[i * 4 + 2]];
          if (kind.outs && x > left && x < left + kind.wide * SITE && y > row && y < row + ROW) out = this.of(of[i], kind, OUT);
          this.shapes(i, (x0, y0, x1, y1, what, node) => {
            if (what === sort && x >= x0 && x <= x1 && y >= y0 && y <= y1) got = this.of(of[i], kind, node);
          });
        }
      });
      if (got !== NONE) return got;
    }
    return out;
  }

  // boxes of one net for silicon.js, wires and vias through all floors, and in a near view its metal and gates in cells
  boxes(net, view) {
    const { wire, via, from, cells: { first, at, of }, kinds, wires } = this.data, out = [], deep = (floor) => FLOORS[floor - 1];
    let reach = 0;
    for (let w = from[net]; w < from[net + 1]; w++) {
      const i = w * 4, [a, b, c, d] = [wire.ends[i] * X, wire.ends[i + 1] * Y, wire.ends[i + 2] * X, wire.ends[i + 3] * Y], floor = wire.about[i + 1], far = wire.about[i + 2];
      reach = Math.max(reach, far * 0.11 + Math.abs(a - c) + Math.abs(b - d));
      const [low, thick] = deep(floor);
      out.push(a, b, c, d, HALF[floor - 1], low, low + thick, far);
    }
    // vias come net by net too
    let low = 0, high = via.n;
    while (low < high) {
      const half = low + high >> 1;
      if (via.at[half * 4 + 2] < net) low = half + 1;
      else high = half;
    }
    for (let v = low; v < via.n && via.at[v * 4 + 2] === net; v++) {
      const x = via.at[v * 4] * X, y = via.at[v * 4 + 1] * Y, floor = via.low[v], [z, thick] = deep(floor);
      out.push(x, y, x, y, 0.095, z + thick, deep(floor + 1)[0], via.at[v * 4 + 3]);
    }
    if (view.unit / view.high > CELLS) {
      this.tiles([view.x, view.y], view.high * 1.6, (t) => {
        for (let i = first[t]; i < first[t + 1]; i++) {
          if (of[i] === NONE) continue;
          const kind = kinds[at[i * 4 + 2]];
          let mine = false;
          for (let n = 0; n < kind.ins && !mine; n++) mine = this.of(of[i], kind, n) === net;
          for (let n = 0; n < kind.outs && !mine; n++) mine = this.of(of[i], kind, OUT + n) === net;
          if (!mine) continue;
          this.shapes(i, (x0, y0, x1, y1, what, node) => {
            if (![1, 3].includes(what) || this.of(of[i], kind, node) !== net) return;
            const half = Math.min(x1 - x0, y1 - y0) / 2, [z, thick] = what === 3 ? FLOORS[0] : [0.02, 0.18], start = node >= OUT;
            out.push(x0 + half, y0 + half, x1 - half, y1 - half, half, z, z + thick, start ? 0 : Math.min(60000, reach / 0.11));
          });
        }
      });
    }
    return { boxes: out, reach: reach + 6 };
  }
}
