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

// one value for all lengths, or null if these differ
function one(left, value) {
  let first = null;
  for (const [n, v] of left) {
    const x = value(n, v);
    if (first !== null && x !== first) return null;
    first = x;
  }
  return first;
}

// a first value and a last xor which explain what is left at each length, simple ones first
//
// returns 2 if one of these is simple, 1 if both are any numbers, or 0
export function starts(crc, left) {
  const { g } = crc, all = (1 << crc.bits) - 1, tries = [], last = (init) => one(left, (n, v) => v ^ times(init, power(n, g), g));
  for (const xor of [0, all]) {
    const init = one(left, (n, v) => times(v ^ xor, power(-n, g), g));
    if (init !== null) tries.push([init !== 0 && init !== all, xor > 0, init, xor]);
  }
  for (const init of [0, all]) {
    const xor = last(init);
    if (xor !== null) tries.push([true, init > 0, init, xor]);
  }
  const simple = tries.length > 0;
  if (!simple) {
    for (const init of solve(crc, left)) {
      const xor = last(init);
      if (xor !== null) tries.push([true, true, init, xor]);
    }
  }
  if (!tries.length) return 0;
  [, , crc.init, crc.xor] = least(tries);
  return 1 + simple;
}

// for each bit of v times something, which bits of this something move it
function moved(v, g) {
  const k = size(g) - 1, by = [];
  for (let i = 0; i < k; i++) {
    by.push(v);
    v = rest(v << 1, g);
  }
  return range(0, k).map((bit) => by.reduce((out, x, i) => out | (x >> bit & 1) << i, 0));
}

// first values for which all lengths ask for one last xor, linear over single bits
function solve(crc, left) {
  const { g, bits: k } = crc, [base, ...lengths] = sorted(left.keys()), solved = new Map();
  // each line is a mask of bits of a first value, and what these add up to
  const lines = lengths.flatMap((n) => moved(power(n, g) ^ power(base, g), g).map((mask, bit) => [mask, (left.get(n) ^ left.get(base)) >> bit & 1]));
  for (let [mask, v] of lines) {
    for (const [top, [m, w]] of solved) if (mask >> top & 1) [mask, v] = [mask ^ m, v ^ w];
    if (!mask) {
      if (v) return [];
      continue;
    }
    const top = size(mask) - 1;
    for (const [t, [m, w]] of [...solved]) if (m >> top & 1) solved.set(t, [m ^ mask, w ^ v]);
    solved.set(top, [mask, v]);
  }
  const free = range(0, k).filter((i) => !solved.has(i)).slice(0, 4);
  return range(0, 1 << free.length).map((pick) => {
    let init = free.reduce((out, f, i) => out | (pick >> i & 1) << f, 0);
    for (const [top, [m, w]] of solved) if (parity(m & init & ~(1 << top)) ^ w) init |= 1 << top;
    return init;
  });
}

// is this number of ones odd
function parity(v) {
  let out = 0;
  for (; v; v &= v - 1) out ^= 1;
  return out;
}

// polynomials without a divisor of their own whose product is g, only these with a degree up to most
function factors(g, most = 16) {
  const out = [];
  let x = 2;
  for (let d = 1; d <= most; d++) {
    x = g > 3 ? times(x, x, g) : 0; // x to 2^d, so x + this holds all factors of degree d
    const both = divisor(g, plus(x, 2));
    for (const f of both > 1 ? split(both, d) : []) {
      while (g > 1 && !rest(g, f)) {
        g = quotient(g, f);
        out.push(f);
      }
    }
    x = g > 1 ? rest(x, g) : 0;
  }
  return out;
}

// g is a product of different factors of degree d
function split(g, d) {
  if (size(g) - 1 <= d) return [g];
  for (let a = 2; a < 1 << 12; a++) {
    let s = rest(a, g), t = s;
    for (let i = 1; i < d; i++) {
      s = times(s, s, g);
      t = plus(t, s);
    }
    const f = divisor(g, t);
    if (f > 1 && f < g) return [...split(f, d), ...split(quotient(g, f), d)];
  }
  return [];
}

function quotient(a, g) {
  const n = size(g);
  let out = 0;
  for (let k = size(a) - n; k >= 0; k = size(a) - n) [out, a] = [plus(out, up(1, k)), plus(a, up(g, k))];
  return out;
}

// a divisor of g with one of these degrees, or null
function part(g, sizes) {
  const ways = new Map([[0, 1]]); // a product for each degree
  for (const f of factors(g)) {
    for (const [k, p] of [...ways].sort((a, b) => b[0] - a[0])) {
      const n = k + size(f) - 1;
      if (!ways.has(n)) ways.set(n, product(p, f));
    }
  }
  for (const k of sizes) if (ways.has(k)) return ways.get(k);
  return null;
}

// a product of two polynomials
function product(a, b) {
  let out = 0;
  for (; b; [a, b] = [up(a, 1), down(b)]) if (odd(b)) out = plus(out, a);
  return out;
}

// how many last bits have to be a check since these follow from others, fewest and most
function follows(rows) {
  const n = rows[0].length, cols = columns(rows, n), still = stills(cols, rows.length), basis = [full(rows.length)];
  let last = -1, first = null;
  for (let j = 0; j < n; j++) {
    if (still[j]) continue;
    let c = cols[j];
    for (const x of basis) if ((c ^ x) < c) c ^= x;
    if (c) {
      basis.push(c);
      last = j;
    } else first ??= j;
  }
  return first !== null && last < first ? [n - first, n - 1 - last] : [1, 0];
}

const SIZES = range(16, 2, -1);

// a crc whose bits stand in order of a line, its highest power first or last
export function crcOf(rows, sizes = SIZES) {
  const g = generator(rows), short = min(...rows.map((r) => r.length));
  if (sizes.includes(size(g) - 1) && odd(g)) return new Crc(g, false);
  for (const k of sizes) {
    if (short <= k) continue;
    const g = generator(rows.map((r) => ending(r, k)));
    if (size(g) - 1 === k) return new Crc(g, true);
  }
  return null;
}

// a crc of frames of one length with few values, so all which differs has more in common than a polynomial
//
// if values so far tell all others, each divisor does for these what a true polynomial does
export function crcOfFew(some, sizes = SIZES) {
  if (some.some((rows) => rows.some((r) => r.length !== rows[0].length))) return null;
  const ends = some.map((rows) => follows([...new Set(rows)])), few = max(...ends.map((e) => e[0])), most = min(...ends.map((e) => e[1]));
  const fit = sorted(sizes, (k) => [k !== 16 && k !== 8, -k]).filter((k) => few <= k && k <= most), top = max(...sizes);
  let g = fit.length ? generator(...some) : 0;
  const k = size(g) - 1;
  if (k > 2 && (fit.includes(k) || k > top)) {
    g = fit.includes(k) ? g : part(g, fit);
    if (g) return new Crc(g, false);
  }
  for (const k of fit) {
    g = generator(...some.map((rows) => rows.map((r) => ending(r, k))));
    if (size(g) - 1 !== k) g = size(g) - 1 > top ? part(g, [k]) : null;
    if (g) return new Crc(g, true);
  }
  return null;
}

// ---- sums ----
const WIDE = 32; // most bits of a field
const HEAD = 80; // most bits in front of repeated words

// a sum or an xor of pieces of k bits, each field cut from its low end
export class Sums {
  constructor(kind, bits, minus, cuts, start, word, init = 0) {
    Object.assign(this, { kind, bits, minus, init });
    this.cuts = cuts; // where fields of a head end, last one is where repeated words start
    Object.assign(this, { start, word });
  }

  // place of each column of a head in its piece
  weights(low, long) {
    const out = [], field = (n) => range(0, n).forEach((j) => out.push((low ? j : n - 1 - j) % this.bits));
    let a = 0;
    for (const b of this.cuts) {
      field(b - a);
      a = b;
    }
    for (; a < long; a += this.word) field(this.word);
    return out.slice(0, long);
  }
}

// what a field with value v adds
export function pieces(v, k, kind) {
  const mask = (1 << k) - 1;
  let out = 0;
  for (; v; v >>>= k) out = kind === "xor" ? out ^ v & mask : out + (v & mask);
  return out & mask;
}

// tells for each frame what all fields add, returns kinds of checks which suit with their first values
function fitting(rows, k, cuts, start, word, low, kinds) {
  const out = [], mask = (1 << k) - 1;
  for (const kind of kinds) {
    const ways = kind === "sum" ? [new Set(), new Set()] : [new Set()];
    for (const r of rows) {
      const c = number(r.slice(-k), low), last = r.length - k;
      let x = 0, a = 0;
      const field = (b) => {
        const v = pieces(number(r.slice(a, b), low), k, kind);
        x = kind === "xor" ? x ^ v : x + v;
        a = b;
      };
      cuts.forEach(field);
      if (word) for (let b = start + word; b <= last; b += word) field(b);
      ways.forEach((way, i) => way.add((kind === "xor" ? c ^ x : (i ? -c : c) - x) & mask));
      if (ways.every((way) => way.size > 1)) break;
    }
    const minus = ways.findIndex((way) => way.size === 1);
    if (minus >= 0) out.push([kind, minus > 0, [...ways[minus]][0]]);
  }
  return out;
}

// a first value may turn all bits of a column, so its lowest one is 0 here
const upright = (c, every) => (c & 1n ? c ^ every : c);

// a sum or an xor behind fields nobody has cut yet, stops are places where a field ends, known are whole fields
//
// lowest bit of a check is an xor of lowest bits of all pieces, which tells where these are
export function* sumsOf(side, low, step = 1, stops = [], known = [], sizes = SIZES, kinds = ["xor", "sum"]) {
  const { rows } = side, every = full(rows.length);
  const column = (bits) => upright(BigInt(`0b${bits.reverse().join("")}`), every);
  let cols = null, find = null;
  if (!side.may) {
    cols = columns(rows, side.base).map((c) => upright(c, every));
    const inside = new Set(known.flatMap(([a, b]) => range(a, b)));
    find = new Few(cols.slice(0, HEAD).map((c, i) => (inside.has(i) ? 0n : c)), rows.length - 3, low, step);
  }
  for (const k of sizes) {
    const long = side.base - k;
    if (long < (side.each ? 0 : 1) || k % step || side.may && !side.may.has(long)) continue;
    const last = rows[0].slice(-k);
    if (rows.every((r) => r.endsWith(last))) continue;
    const shapes = side.may ? [[sorted([...side.may].filter((p) => 0 < p && p <= long)), long, side.each]] : lowest(side, long, k, low, stops, known, cols, find, column, step);
    for (const [cuts, start, word] of shapes) {
      const got = fitting(rows, k, cuts, start, word, low, kinds);
      for (const [kind, minus, init] of got) yield new Sums(kind, k, minus, cuts, start, word, init);
      if (got.length) break;
    }
  }
}

// ways to cut frames whose lowest bits add up to a lowest bit of a check, few fields first
function lowest(side, long, k, low, stops, known, cols, find, column, step) {
  const { rows } = side, goal = column(rows.map((r) => r.at(low ? -k : -1))), tails = []; // start and bits of repeated words, and what their lowest bits add up to
  if (side.each) {
    const w = side.each;
    for (const start of [long, long - w]) {
      if (start < 0) continue;
      tails.push([start, w, column(rows.map((r) => {
        let out = 0;
        for (let p = start; p < r.length - k; p += w) for (let j = 0; j < w; j += k) out ^= r[low ? p + j : p + w - 1 - j] === "1";
        return out;
      }))]);
    }
  } else {
    tails.push([long, 0, 0n]);
    for (let w = max(3, step); w <= min(WIDE, long >> 1); w++) {
      if (w % step) continue;
      let x = 0n;
      for (let p = long - w; p >= 0; p -= w) {
        for (let j = 0; j < w; j += k) x ^= cols[low ? p + j : p + w - 1 - j];
        if (p + w < long) tails.push([p, w, x]);
      }
    }
  }
  const out = [];
  for (const [start, w, first] of tails) {
    if (start > HEAD) continue;
    let x = first;
    const sure = new Set(start ? [...stops].filter((p) => 0 < p && p < start).map((p) => (low ? p : p - 1)) : []);
    if (start) sure.add(low ? 0 : start - 1); // a field starts or ends here, so its lowest bit is known
    for (const [a, b] of known) {
      if (b > start) continue;
      stops = [...stops, a, b];
      for (const i of low ? range(a, b, k) : range(b - 1, a - 1, -k)) sure.add(i);
    }
    for (const i of sure) x ^= cols[i];
    const places = find.upto(start, goal ^ x, !w || side.each > 0);
    if (!places) continue;
    for (const picked of find.others(places, start)) {
      if (picked.some((p) => sure.has(p))) continue;
      const ends = new Set([...[...sure, ...picked].map((p) => (low ? p : p + 1)), ...[...stops].filter((p) => p < start), start]);
      ends.delete(0);
      out.push([picked.length + (w > 0), out.length, [shorter(sorted(ends), k, low), start, w]]);
    }
  }
  return out.sort(order).slice(0, 6).map((o) => o[2]);
}

// no field is longer than our language allows
function shorter(ends, k, low) {
  const out = [], most = Math.floor(WIDE / k) * k;
  let a = 0;
  for (const b of ends) {
    while (b - a > WIDE) {
      a += low ? most : mod(b - a, most) || most;
      out.push(a);
    }
    out.push(b);
    a = b;
  }
  return out;
}

// finds columns in front of a place which add up to a goal
class Few {
  constructor(cols, most, low, step) {
    Object.assign(this, { cols, most });
    this.at = range(0, cols.length).filter((i) => cols[i] && i % step === (low ? 0 : step - 1));
    [this.ones, this.twos] = [new Map(), new Map()]; // a sum, and columns of it, one with an early last column if there are more
    [this.lines, this.sizes] = [[], []]; // highest bit, a sum of columns and which these are, and how many lines each prefix has
    this.at.forEach((i, n) => {
      this.sizes.push(this.lines.length);
      let v = cols[i], who = 1n << BigInt(n);
      for (const [top, x, y] of this.lines) if (v & top) [v, who] = [v ^ x, who ^ y];
      if (v) this.lines.push([v & -v, v, who]);
      for (const j of this.at.slice(0, n)) {
        const both = cols[i] ^ cols[j];
        if (!this.twos.has(both)) this.twos.set(both, [j, i]);
      }
      if (!this.ones.has(cols[i])) this.ones.set(cols[i], i);
    });
    this.sizes.push(this.lines.length);
  }

  // columns which are alike tell nothing apart, returns up to 8 ways to pick these
  others(places, start) {
    let out = [[]];
    for (const p of places) {
      const alike = [p, ...this.at.filter((i) => i < start && i !== p && this.cols[i] === this.cols[p])];
      out = out.flatMap((o) => alike.map((i) => [...o, i])).slice(0, 8);
    }
    return out;
  }

  upto(start, goal, deep) {
    if (goal === 0n) return [];
    const { ones, twos, cols } = this, pair = (sum) => {
      const two = twos.get(sum);
      return two && two[1] < start ? two : null; // others come too late
    };
    if (ones.get(goal) < start) return [ones.get(goal)];
    if (pair(goal)) return pair(goal);
    let n = 0;
    for (const i of this.at) {
      if (i >= start) break;
      n++;
      const got = pair(goal ^ cols[i]);
      if (got && !got.includes(i)) return [...got, i];
    }
    if (n <= this.most) { // more frames than columns, so only one sum can fit
      let who = 0n;
      for (const [top, x, y] of this.lines.slice(0, this.sizes[n])) if (goal & top) [goal, who] = [goal ^ x, who ^ y];
      return goal ? null : this.at.filter((_, i) => i < n && who >> BigInt(i) & 1n);
    }
    if (deep) {
      for (const [v, two] of twos) {
        if (two[1] >= start) continue;
        const got = pair(goal ^ v);
        if (got && !got.some((i) => two.includes(i))) return [...got, ...two];
      }
    }
    return null;
  }
}
