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
