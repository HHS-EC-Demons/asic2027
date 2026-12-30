// finds a crc, a sum or an xor at an end of frames without knowing any of its numbers, a port of learn/checks.py
//
// a row is a frame as a text of 0 and 1 in order of time, its last bits are its check
import { full, least, mod, order, range, size, sorted } from "./python.js";
import { columns, number, stills } from "./rule.js";

const { max, min } = Math;

export const turn = (bits) => {
  let out = "";
  for (let i = bits.length - 1; i >= 0; i--) out += bits[i];
  return out;
};

// a row with k last bits in their other order
export const ending = (row, k) => row.slice(0, -k) + turn(row.slice(-k));

// a row as one number, a polynomial with its first bit on top
export const whole = (row) => plain(BigInt(`0b${row || 0}`));

// ---- crc ----
// polynomials of up to 31 bits are numbers, longer ones big numbers
const plain = (a) => (typeof a === "bigint" && a < 2147483648n ? Number(a) : a);
const plus = (a, b) => (typeof a === "number" && typeof b === "number" ? a ^ b : plain(BigInt(a) ^ BigInt(b)));
const up = (a, n) => plain(BigInt(a) << BigInt(n));
const down = (a) => (typeof a === "number" ? a >> 1 : plain(a >> 1n));
const odd = (a) => (typeof a === "number" ? a & 1 : Number(a & 1n));

// what is left of a polynomial
export function rest(a, g) {
  const n = size(g);
  if (typeof a === "number") {
    if (typeof g === "number") for (let over = size(a) - n; over >= 0; over = size(a) - n) a ^= g << over;
    return a;
  }
  if (typeof g === "number") return after(a.toString(2), g, 0);
  for (let over = size(a) - n; over >= 0; over = size(a) - n) a ^= g << BigInt(over);
  return plain(a);
}

// what is left of a text of bits with so many zeros behind it, g has up to 31 bits
export function after(text, g, zeros) {
  const top = 1 << size(g) - 1;
  let out = 0;
  for (let i = 0; i < text.length + zeros; i++) {
    out = out << 1 | (i < text.length ? text.charCodeAt(i) & 1 : 0);
    if (out & top) out ^= g;
  }
  return out;
}

export function divisor(a, b) {
  while (b) [a, b] = [b, rest(a, b)];
  return a;
}

// two frames of one length differ by a multiple of a crc polynomial, whatever its first value is
export function generator(...sides) {
  let g = 0;
  for (const rows of sides) {
    const first = new Map();
    for (const r of rows) {
      const v = BigInt(`0b${r || 0}`), d = v ^ (first.get(r.length) ?? v);
      if (!first.has(r.length)) first.set(r.length, v);
      if (!d) continue;
      g = divisor(g, plain(d / (d & -d))); // a crc polynomial has a 1 at its low end, so zeros there tell nothing
      if (g < 8) return 0;
    }
  }
  return g;
}

export function times(a, b, g) {
  let out = 0;
  if (typeof a === "number" && typeof b === "number" && g < 0x40000000) {
    const top = 1 << size(g) - 1;
    for (; b; b >>= 1) {
      if (b & 1) out ^= a;
      a <<= 1;
      if (a & top) a ^= g;
    }
    return out;
  }
  for (; b; b = down(b)) {
    if (odd(b)) out = plus(out, a);
    a = rest(up(a, 1), g);
  }
  return out;
}

const POWERS = new Map();

// x to n, also for n below 0, as x times half of a polynomial is 1
export function power(n, g) {
  const key = g * 65536 + n;
  if (!POWERS.has(key)) {
    let out = rest(1, g), step = rest(n >= 0 ? 2 : g & 1 ? g >> 1 : 0, g);
    for (let left = Math.abs(n); left; left >>= 1) {
      if (left & 1) out = times(out, step, g);
      step = times(step, step, g);
    }
    POWERS.set(key, out);
  }
  return POWERS.get(key);
}

// poly with its highest power, first value and a last xor, all with highest power on top
export class Crc {
  constructor(g, turned) {
    Object.assign(this, { g, bits: size(g) - 1, turned, init: 0, xor: 0 });
    this.swapped = false; // takes each field from its other end
  }

  heard(row) {
    return number(row.slice(-this.bits), this.turned);
  }

  // what first value and last xor add to this frame
  left(row) {
    return after(row.slice(0, -this.bits), this.g, this.bits) ^ this.heard(row);
  }

  // copies with a simple first value or a simple last xor, which say no other for n bits of data
  alike(n) {
    const { g, init, xor } = this, all = (1 << this.bits) - 1, out = [], left = times(init, power(n, g), g) ^ xor;
    for (const simple of [0, all]) {
      for (const [init, xor] of [[simple, left ^ times(simple, power(n, g), g)], [times(left ^ simple, power(-n, g), g), simple]]) {
        out.push(Object.assign(new Crc(g, this.turned), this, { init, xor }));
      }
    }
    return out;
  }
}

// what is left for each length, or null if frames of one length differ
export function lefts(crc, rows) {
  const out = new Map();
  for (const r of rows) {
    const v = crc.left(r), n = r.length - crc.bits;
    if (!out.has(n)) out.set(n, v);
    else if (out.get(n) !== v) return null;
  }
  return out;
}
