// finds rules in bits of many frames, which bits never change, which count words or check others, and what an answer holds
//
// a row is a frame, a text of 0 and 1 in order of time, without a lead and without stuffed bits
// a column is one place of all frames, a big number whose bit e stands for frame e
import { count, full, least, mod, most, ones, order, range, sorted, sum } from "./python.js";

export const WIDE = 32; // most bits of a field
export const PLACES = 6; // bits of a place in memory, 64 words of 16 bits
export const ORPHAN = "an answer holds bits which follow from no part of its request";
export const PIECE = 16; // our fields hold no more bits than this if nothing speaks against a cut

const { abs, log2, max, min } = Math;

// a part which these frames do not tell
export class Unknown extends Error {}

// up to 53 bits, any more call for a big number
export function number(bits, low) {
  let out = 0;
  if (low) for (let i = bits.length - 1; i >= 0; i--) out = 2 * out + (bits.charCodeAt(i) & 1);
  else for (let i = 0; i < bits.length; i++) out = 2 * out + (bits.charCodeAt(i) & 1);
  return out;
}

// numbers of up to 16 bits from any place of a row, as many get read
export function numbers(row, n, low) {
  const out = new Uint16Array(max(n, 0) + 1);
  for (let i = n - 1; i >= 0; i--) out[i] = low ? out[i + 1] << 1 | row[i] : out[i + 1] >> 1 | row[i] << 15;
  return low ? (at, bits) => out[at] & (1 << bits) - 1 : (at, bits) => out[at] >> 16 - bits;
}

export const columns = (rows, n) => (rows.length ? kept(rows, n) : Array(max(n, 0)).fill(0n));

const COLUMNS = new WeakMap();

// columns of frames, as many rules look at each
function kept(rows, n) {
  if (!COLUMNS.has(rows)) COLUMNS.set(rows, new Map());
  const known = COLUMNS.get(rows);
  if (!known.has(n)) {
    known.set(n, range(0, min(n, ...rows.map((r) => r.length))).map((i) => {
      let bits = "0b";
      for (let e = rows.length - 1; e >= 0; e--) bits += rows[e][i];
      return BigInt(bits);
    }));
  }
  return known.get(n);
}

// which columns never change
export function stills(cols, frames) {
  const every = full(frames);
  return cols.map((c) => c === 0n || c === every);
}

// places of a head which change, also what by chance never did in so few frames, as bits around this do
export function moving(side) {
  const n = new Set(side.rows).size, out = stills(columns(side.rows, side.head), side.rows.length).map((x) => !x);
  if (n < 20) {
    const many = sum(out);
    for (const [a, b] of runs(range(0, out.length).filter((i) => !out[i]))) {
      if (0 < a && b < out.length && many * 2 ** ((a - b) * (n - 1)) > 0.001) out.fill(true, a, b);
    }
  }
  return out;
}

// ---- how long a frame is ----
// a field of a request which tells how many words follow
class Count {
  constructor(at, bits, values, each, base) {
    Object.assign(this, { at, bits, values, each, base }); // bits for each word and bits without words, of a request and of an answer
  }
}

// looks for a number in each request, in front of end, which goes with lengths of both frames, null if all are alike
export function counted(asks, says, low, end = 1 << 30) {
  const sizes = asks.map((q, e) => [q.length, says[e].length]), both = sizes.map(([q, a]) => q + a);
  if (sizes.every(([q, a]) => q === sizes[0][0] && a === sizes[0][1])) return null;
  const n = min(end, ...asks.map((q) => q.length)), moves = stills(columns(asks, n), asks.length).map((x) => !x);
  const i = 0, j = both.indexOf(most(both, (x) => abs(x - both[0]))), rows = asks.map((q) => numbers(q, n, low));
  let best = null;
  for (let bits = 1; bits < 17; bits++) {
    for (let at = 0; at <= n - bits; at++) {
      const a = rows[i](at, bits), b = rows[j](at, bits);
      if (a === b) continue;
      const each = [], base = [];
      for (const side of [0, 1]) {
        const up = (sizes[i][side] - sizes[j][side]) / (a - b) + 0;
        if (!Number.isInteger(up) || up < 0) break;
        each.push(up);
        base.push(sizes[i][side] - up * a);
      }
      if (each.length < 2 || base[0] + each[0] < at + bits || base[1] + each[1] < 0) continue; // no frame has less than no words
      const values = rows.map((r) => r(at, bits));
      if (values.some((c, e) => each[0] * c + base[0] !== sizes[e][0] || each[1] * c + base[1] !== sizes[e][1])) continue;
      const rank = [sum(moves.slice(at, at + bits)), -bits];
      if (!best || order(rank, best[0]) > 0) best = [rank, new Count(at, bits, values, each, base)];
    }
  }
  if (!best) throw new Unknown("no field tells how long a frame is");
  return best[1];
}

// ---- one direction ----
// all requests or all answers without parity bits, a head, then repeated words, then a check
export class Side {
  constructor(rows, each, base, values) {
    Object.assign(this, { rows, each, base, values }); // values tell how many repeated words each frame has
    this.check = 0; // bits of a check at its end
    this.may = null; // places where a field may end, or null for any
    this.must = new Set(); // and where one has to
    this.lowest = null; // an end of a field next to a lowest bit of a count
    this.price = this.last = 0; // how odd its words are, if these have a parity bit, and how odd a last one is without a check
  }

  get head() {
    return this.base - this.check;
  }

  // repeated words of a frame
  words(e) {
    const row = this.rows[e], w = this.each;
    return range(this.head, this.head + w * this.values[e], w).map((at) => row.slice(at, at + w));
  }
}
