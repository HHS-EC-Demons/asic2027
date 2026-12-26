// finds which thread each cell works for, by what it feeds and what feeds it
import { NONE } from "./unpack.js";

export const SHARED = 255;
const THREADS = 16; // slot numbers from here on are not threads

export function owners({ cells, kinds, nets, slot }) {
  const own = new Uint8Array(cells.n).fill(SHARED), driver = new Int32Array(nets).fill(-1);
  const first = new Uint32Array(nets + 1); // sinks of each net
  for (let c = 0; c < cells.n; c++) {
    for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) driver[o] = c;
    for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) if (cells.in[i] !== NONE) first[cells.in[i] + 1]++;
  }
  for (let i = 0; i < nets; i++) first[i + 1] += first[i];
  const sink = new Uint32Array(first[nets]), fill = first.slice();
  for (let c = 0; c < cells.n; c++) for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) if (cells.in[i] !== NONE) sink[fill[cells.in[i]]++] = c;

  // one owner all neighbours on one side agree on
  const below = (c) => {
    let all = -1;
    for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) {
      for (let i = first[o]; i < first[o + 1]; i++) {
        if (all >= 0 && own[sink[i]] !== all) return SHARED;
        all = own[sink[i]];
      }
    }
    return all < 0 ? SHARED : all;
  };
  const above = (c) => {
    let all = -1;
    for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) {
      const up = cells.in[i] === NONE ? -1 : driver[cells.in[i]];
      if (up < 0) return SHARED;
      if (all >= 0 && own[up] !== all) return SHARED;
      all = own[up];
    }
    return all < 0 ? SHARED : all;
  };

  const next = [];
  const give = (c, who) => {
    own[c] = who;
    for (let i = cells.firstIn[c]; i < cells.firstIn[c + 1]; i++) if (cells.in[i] !== NONE && driver[cells.in[i]] >= 0) next.push(driver[cells.in[i]]);
    for (let o = cells.firstOut[c]; o < cells.firstOut[c + 1]; o++) for (let i = first[o]; i < first[o + 1]; i++) next.push(sink[i]);
  };
  const sure = new Uint8Array(cells.n);
  for (let c = 0, f = 0; c < cells.n; c++) {
    if (kinds[cells.kind[c]].role !== "flop") continue;
    const who = slot[f++];
    if (who < THREADS) give(c, who);
    sure[c] = who < THREADS || who === SHARED ? 1 : 0;
  }
  while (next.length) {
    const c = next.pop();
    if (sure[c] || own[c] !== SHARED) continue;
    const who = below(c), from = who === SHARED ? above(c) : who;
    if (from !== SHARED) give(c, from);
  }
  return own;
}
