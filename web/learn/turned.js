// finds a crc which takes each field from its other end, so places where fields end are part of this puzzle, a port of learn/turned.py
//
// a bit in place i of a field from a to b counts like one in place a + b - 1 - i of a common crc
import { after, Crc, crcOf, divisor, ending, lefts, power, rest, starts, times, turn, whole } from "./checks.js";
import { combinations, full, ones as many, range, size, sorted } from "./python.js";
import { columns, stills, WIDE } from "./rule.js";

const PROOF = 14; // so many bits have to fit beyond what cuts leave open, or all may do so by chance
const CUT = 5; // bits which one more cut leaves open
const KNOWN = new Map([ // large ones first, as these fit less by chance
  [16, [0x0589, 0x080b, 0x1021, 0x1dcf, 0x3d65, 0x5935, 0x6f63, 0x755b, 0x8005, 0x8bb7, 0xa097, 0xc867]],
  [15, [0x4599, 0x6815]], [14, [0x805, 0x202d, 0x372b]], [13, [0x1cf5]], [12, [0x80f, 0xd31, 0xf13]], [11, [0x307, 0x385]], [10, [0x175, 0x233, 0x3d9]],
  [8, [0x07, 0x1d, 0x2f, 0x31, 0x39, 0x49, 0x9b, 0xa7, 0xcf, 0xd5]], [7, [0x09, 0x45, 0x4f, 0x65]], [6, [0x03, 0x07, 0x19, 0x27, 0x2f]],
  [5, [0x05, 0x09, 0x15]], [4, [0x3, 0xf]], [3, [0x3]]]);

const { floor, max, min } = Math;
const narrow = (cuts, from = 0) => cuts.every((b, i) => b - (i ? cuts[i - 1] : from) <= WIDE); // no field is too long
const uniform = (rows) => rows.every((r) => r.length === rows[0].length);
const holds = (mask, i) => (mask >> BigInt(i) & 1n) === 1n;

// a frame with each field turned around, so a common crc fits
export function swap(row, cuts, word, k) {
  const end = row.length - k;
  let out = "", a = 0;
  for (const b of cuts) {
    out += turn(row.slice(a, b));
    a = b;
  }
  for (; word && a < end; a += word) out += turn(row.slice(a, a + word));
  return out + row.slice(end);
}

// takes all of a sum which some vectors explain, returns what stays and which vectors these are
function reduce(basis, v, by) {
  for (const [low, x, made] of basis) if (v & low) [v, by] = [v ^ x, by ^ made];
  return [v, by];
}

// each target as an xor of columns, returns a mask of these for each, or null
function solve(cols, targets) {
  const basis = [], out = [];
  cols.forEach((c, i) => {
    const [v, by] = reduce(basis, c, 1n << BigInt(i));
    if (v) basis.push([v & -v, v, by]);
  });
  for (const t of targets) {
    const [v, by] = reduce(basis, t, 0n);
    if (v) return null;
    out.push(by);
  }
  return out;
}

// where repeated words start and how long one is, none first
function shapes(side, k, step) {
  const long = side.base - k, w = side.each;
  if (w) return long >= w ? [[long, w], [long - w, w]] : [[long, w]];
  return [[long, 0], ...range(step, WIDE + 1, step).flatMap((w) => range(2, floor(long / w) + 1).map((n) => [long - n * w, w]))];
}

// frames of one length as columns, so many crcs are quick to try
class Flat {
  constructor(side, step) {
    const n = side.rows.length, cols = columns(side.rows, side.base);
    Object.assign(this, { side, step, cols, still: stills(cols, n) });
    this.basis = [[1n, full(n), 0n]]; // lowest bit of a column, a sum and which columns this is
    this.places = [-1]; // of these columns
    this.twins = new Map(); // columns which move with one in front of these only, as bits of a count from 1 to 2 do
    this.clear = 0; // up to this place all columns differ enough to tell what each does
    cols.forEach((c, i) => {
      if (this.clear === i && this.basis.length < n - 3) this.clear++;
      if (this.still[i]) return;
      const [v, by] = reduce(this.basis, c, 1n << BigInt(i));
      if (v) {
        this.basis.push([v & -v, v, by]);
        this.places.push(i);
        return;
      }
      const one = size(by ^ 1n << BigInt(i)) - 1;
      if (many(by) === 2 && !this.twins.has(one)) this.twins.set(one, i);
      else this.clear = min(this.clear, i);
    });
  }

  // columns in front of a place which add up to t, or null
  made(t, start) {
    const n = this.places.findIndex((i) => i >= start), [v, by] = reduce(n < 0 ? this.basis : this.basis.slice(0, n), t, 0n);
    return v ? null : by;
  }

  // ends of fields in front of repeated words, and bits of such a word, or null
  cuts(crc) {
    const { cols, step } = this, { base } = this.side, k = crc.bits, long = base - k, ups = powers(crc.g, long);
    const heard = range(0, k).map((b) => cols[crc.turned ? base - k + b : base - 1 - b]);
    // what words from a to long add to bit b of a check
    const word = (b, a, w, t) => {
      for (let i = a; i < a + w; i++) if (ups[long - 1 - (2 * a + w - 1 - i)] >> b & 1) t ^= cols[i];
      return t;
    };
    const target = (b, start, w) => {
      let t = heard[b];
      if (w) for (let a = start; a < long; a += w) t = word(b, a, w, t);
      return t;
    };
    const ways = long <= this.clear ? [[long, 0]] : [];
    for (let w = step; w <= WIDE; w += step) {
      let t = w <= long ? target(0, long - w, w) : 0n;
      for (let start = long - 2 * w; start >= 0; start -= w) {
        t = word(0, start, w, t);
        if (start % step === 0 && start <= this.clear && this.made(t, start) !== null) ways.push([start, w]);
      }
    }
    for (const [start, w] of ways) {
      const got = [];
      for (let b = 0; b < k; b++) {
        const by = this.made(target(b, start, w), start);
        if (by === null) break;
        got.push(by);
      }
      if (got.length < k) continue;
      const cuts = cutBy(ups, spelled(got, range(0, start).map((i) => (this.still[i] ? null : i))), 0, start, long, step, this.twins);
      if (cuts) return [cuts, w];
    }
    return null;
  }
}

// bits of a check which each name moves, masks tell for each bit of a check which columns move it, null for a name without a column
function spelled(masks, places) {
  const texts = masks.map((by) => by.toString(2));
  return places.map((i) => (i === null ? null : texts.reduce((out, text, b) => out | (text[text.length - 1 - i] === "1") << b, 0)));
}

// what a 1 so many places in front of a check adds to it
function powers(g, long) {
  const out = [power(size(g) - 1, g)];
  for (let i = 0; i <= long; i++) out.push(rest(out[i] << 1, g));
  return out;
}
