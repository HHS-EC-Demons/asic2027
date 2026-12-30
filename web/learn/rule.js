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
