// sorts all wires, vias and cells of our layout by place once, so any view draws only what it sees
import { NONE, ROW, SITE, X, Y } from "./unpack.js";

const ACROSS = 406, UP = 464; // wire units, so a tile is as wide as it is high
export const TILE = ACROSS * X; // micrometres

// counts, then puts n things in order of their places, each is a number of its place or a list of these
function sorter(places) {
  const first = new Uint32Array(places + 1);
  return {
    first,
    count: (place) => first[place + 1]++,
    turn() {
      for (let i = 0; i < places; i++) first[i + 1] += first[i];
      const next = first.slice();
      return (place) => next[place]++;
    },
  };
}

export function sorted(die) {
  const nx = Math.ceil(die.width / TILE), ny = Math.ceil(die.height / TILE), all = nx * ny;
  const { wire, via } = die;

  // ---- wires, upper floors first since these hide lower ones, cut where a tile ends ----
  const by = sorter(all * 4);
  const cut = (put) => {
    for (let w = 0, i = 0; w < wire.n; w++, i += 4) {
      const [x0, y0, x1, y1] = [wire.ends[i], wire.ends[i + 1], wire.ends[i + 2], wire.ends[i + 3]];
      const floor = (4 - wire.about[i + 1]) * all, flat = y0 === y1, size = flat ? ACROSS : UP;
      const [a, b] = flat ? [x0, x1] : [y0, y1], low = Math.min(a, b), high = Math.max(a, b);
      const last = Math.max(Math.floor(low / size), Math.ceil(high / size) - 1);
      for (let t = Math.floor(low / size); t <= last; t++) {
        const from = Math.max(low, t * size), to = Math.min(high, (t + 1) * size);
        if (flat) put(floor + Math.floor(y0 / UP) * nx + t, w, from, y0, to, y0);
        else put(floor + t * nx + Math.floor(x0 / ACROSS), w, x0, from, x0, to);
      }
    }
  };
  cut(by.count);
  const place = by.turn(), n = by.first[all * 4], ends = new Uint16Array(n * 4), of = new Uint32Array(n);
  cut((p, w, x0, y0, x1, y1) => {
    const i = place(p);
    ends[i * 4] = x0;
    ends[i * 4 + 1] = y0;
    ends[i * 4 + 2] = x1;
    ends[i * 4 + 3] = y1;
    of[i] = w;
  });

  // ---- vias, upper ones first too ----
  const holes = sorter(all * 3), at = new Uint16Array(via.n * 2);
  const where = (v) => (3 - via.low[v]) * all + Math.floor(via.at[v * 4 + 1] / UP) * nx + Math.floor(via.at[v * 4] / ACROSS);
  for (let v = 0; v < via.n; v++) holes.count(where(v));
  const spot = holes.turn();
  for (let v = 0; v < via.n; v++) {
    const i = spot(where(v)) * 2;
    at[i] = via.at[v * 4];
    at[i + 1] = via.at[v * 4 + 1];
  }

  return { nx, ny, wires: { first: by.first, ends, of }, vias: { first: holes.first, at }, cells: cells(die, nx, ny) };
}

// cells by tile, with plain ones in gaps between
function cells(die, nx, ny) {
  const { cells: from, kinds } = die, list = [];
  const fills = kinds.map((k, i) => [i, k.wide, k.name]).filter(([, , name]) => /^fill/.test(name)).sort((a, b) => b[1] - a[1]);
  const [cols, rows] = [Math.floor(die.width / SITE), Math.floor(die.height / ROW)];
  const used = die.blocks.map(({ x, y, size: [w, h] }) => [x / 1000 / SITE, (x / 1000 + w) / SITE, y / 1000 / ROW, (y / 1000 + h) / ROW]);
  const inside = (site, row) => used.some(([a, b, c, d]) => site >= a - 1 && site < b + 1 && row >= c - 1 && row < d);
  const put = (site, row, kind, turn, one) => list.push([site, row, kind, turn, one]);
  const plain = (row, turn, site, to) => {
    for (const [kind, wide] of fills) {
      for (; site + wide <= to; site += wide) if (!inside(site, row) && !inside(site + wide - 1, row)) put(site, row, kind, turn, NONE);
    }
  };
  let row = -1, end = 0, turn = 0;
  for (let c = 0; c < from.n; c++) {
    if (from.row[c] !== row) {
      if (row >= 0) plain(row, turn, end, cols - 6);
      row = from.row[c];
      turn = from.turn[c] & 2;
      end = 6;
    }
    plain(row, turn, end, from.site[c]);
    put(from.site[c], row, from.kind[c], from.turn[c], c);
    end = from.site[c] + kinds[from.kind[c]].wide;
  }
  plain(row, turn, end, cols - 6);

  // in one tile by kind, since all of one kind are drawn at once
  const spot = ([site, r, kind]) => (Math.min(ny - 1, Math.floor((r + 0.5) * ROW / TILE)) * nx + Math.min(nx - 1, Math.floor((site + kinds[kind].wide / 2) * SITE / TILE)));
  const by = sorter(nx * ny * kinds.length), all = nx * ny, key = (one) => spot(one) * kinds.length + one[2];
  for (const one of list) by.count(key(one));
  const place = by.turn(), n = list.length, first = new Uint32Array(all + 1);
  const at = new Uint16Array(n * 4), of = new Uint32Array(n);
  for (const one of list) {
    const i = place(key(one)), [site, r, kind, way, c] = one;
    at[i * 4] = site;
    at[i * 4 + 1] = r;
    at[i * 4 + 2] = kind;
    at[i * 4 + 3] = way;
    of[i] = c;
  }
  for (let t = 0; t <= all; t++) first[t] = by.first[t * kinds.length];
  return { first, at, of, rows };
}
