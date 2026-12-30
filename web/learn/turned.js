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

// how each column in front of repeated words moves a check, null if these do not go together
//
// a count goes with a length, so nobody can tell its bits from what a first value and a last xor do, returns these too
function moves(side, crc, start, word) {
  const { rows } = side, { bits: k, g } = crc, n = rows.length, cols = columns(rows, start), still = stills(cols, n), sizes = new Map();
  const left = rows.map((row, e) => {
    const end = row.length - k;
    let words = "";
    if (word) for (let a = start; a < end; a += word) words += turn(row.slice(a, min(a + word, row.length)));
    sizes.set(end, (sizes.get(end) ?? 0n) | 1n << BigInt(e));
    return times(after(words, g, k) ^ crc.heard(row), power(start - end, g), g);
  });
  const alive = range(0, cols.length).filter((i) => !still[i]), lengths = [...sizes.values()];
  const counts = sizes.size > 1 ? alive.filter((i) => solve(lengths, [cols[i]])) : [], names = alive.filter((i) => !counts.includes(i));
  if (names.length + sizes.size > n) return null;
  const targets = range(0, k).map((b) => BigInt(`0b${left.map((r) => r >> b & 1).reverse().join("")}`));
  const got = solve([...names.map((i) => cols[i]), ...lengths], targets);
  if (!got) return null;
  const moved = Array(cols.length).fill(null);
  spelled(got, range(0, names.length)).forEach((v, j) => {
    moved[names[j]] = v;
  });
  return [moved, counts];
}

// cuts bits from first to last into fewest fields which suit all bits in motion, a check stands at place long
//
// twins holds bits which move together with another, so only what both add up to is known
function cutBy(ups, moved, first, last, long, step, twins = new Map()) {
  const best = new Map([[first, [0, []]]]), alive = (i) => i < moved.length && moved[i] !== null;
  const late = new Map([...twins].filter(([i, j]) => alive(i) && j < last).map(([i, j]) => [j, i]));
  // does a bit suit a field from a to b which holds it
  const suits = (i, a, b) => {
    if (late.has(i)) return a <= late.get(i);
    const twin = twins.get(i);
    if (!late.has(twin)) return moved[i] === ups[long - b + i - a];
    return a <= twin && twin < b && moved[i] === (ups[long - b + i - a] ^ ups[long - b + twin - a]);
  };
  for (let b = first + step; b <= last; b += step) {
    for (let a = max(first, b - WIDE); a < b; a += step) {
      if (!best.has(a)) continue;
      let inside = 0, fits = true;
      for (let i = a; fits && i < b; i++) if (alive(i)) [inside, fits] = [inside + 1, suits(i, a, b)];
      if (!fits) continue;
      const cost = best.get(a)[0] + (inside === 0 || inside === b - a ? 1 : 5); // a field which moves has no still bits
      if (!best.has(b) || cost < best.get(b)[0]) best.set(b, [cost, [...best.get(a)[1], b]]);
    }
  }
  return best.get(last)?.[1] ?? null;
}

// could these cuts fit by chance, never so if each frame which may come was heard
function proved(side, crc, cuts, word) {
  const n = spread(side);
  if (new Set(side.rows).size === 2 ** n) return true;
  const still = stills(columns(side.rows, max(0, ...cuts)), side.rows.length);
  const ends = cuts.filter((b, i) => still.slice(i ? cuts[i - 1] : 0, b).includes(false)).length + 2 * (word > 0 && !side.each);
  return n * crc.bits - CUT * ends >= PROOF;
}

// in how many ways frames of one length differ, each tests a crc once
export function spread(...sides) {
  const basis = [];
  for (const side of sides) {
    const first = new Map();
    for (const r of side.rows) {
      const x = BigInt(`0b${r}`);
      if (!first.has(r.length)) first.set(r.length, x);
      const [v] = reduce(basis, x ^ first.get(r.length), 0n);
      if (v) basis.push([v & -v, v, 0n]);
    }
  }
  return basis.length;
}

// bits which would have to fit by chance if this crc was wrong, a rare polynomial has to be told first
export function proof(crc, sides) {
  const rare = !KNOWN.get(crc.bits)?.includes(crc.g ^ 1 << crc.bits);
  return (spread(...sides) - rare) * crc.bits;
}

// yields ends of fields in front of repeated words, and bits of such a word
//
// a field with a count starts at its lowest bit if low, else ends there, and low may be null
function* cutsFor(side, crc, step, flat, low = null) {
  if (crc.bits % step || side.base < crc.bits + !side.each) return;
  if (flat) {
    const cuts = flat.cuts(crc);
    if (cuts && proved(side, crc, ...cuts)) yield cuts;
    return;
  }
  for (const [start, word] of shapes(side, crc.bits, step)) {
    const got = start % step === 0 ? moves(side, crc, start, word) : null;
    if (!got) continue;
    const [moved, counts] = got, ups = powers(crc.g, start);
    if (!counts.length) {
      const cuts = cutBy(ups, moved, 0, start, start, step);
      if (!cuts || !proved(side, crc, cuts, word)) continue;
      yield [cuts, word];
      return;
    }
    const a = floor(counts[0] / step) * step, b = (floor(counts.at(-1) / step) + 1) * step;
    const empty = (i) => moved[i] === null && side.rows[0][i] !== "1"; // zeros around a count may belong to it
    for (let x = a; x >= (low ? a : max(a - 16, 0)); x -= step) {
      for (let y = b; y <= (low === false ? b : min(b + 16, start)); y += step) {
        if (y - x > WIDE || ![...range(x, a), ...range(b, y)].every(empty)) break;
        const front = cutBy(ups, moved, 0, x, start, step), back = cutBy(ups, moved, y, start, start, step);
        if (front && back && proved(side, crc, [...front, y, ...back], word)) yield [[...front, y, ...back], word];
      }
    }
  }
}

// ---- polynomials ----
// a polynomial from frames of one length with few bits in motion, as a check then is a sum of columns
function* alone(side) {
  const n = side.rows.length, cols = columns(side.rows, side.base), still = stills(cols, n);
  if (side.each || still.filter((x) => !x).length > n + 12) return;
  const basis = [[1n, full(n), 0n]], free = new Set(), tied = new Map();
  cols.forEach((c, i) => {
    if (still[i]) return;
    const [v, by] = reduce(basis, c, 1n << BigInt(i));
    if (v) {
      basis.push([v & -v, v, by]);
      free.add(i);
    } else tied.set(i, by ^ 1n << BigInt(i));
  });
  let k = 0;
  while (tied.has(side.base - 1 - k)) k++;
  if (k < 3 || k > 16 || n - free.size < 9) return; // a count of 1 or 2 has two bits which go together
  for (const turned of [false, true]) {
    const votes = new Map(), names = range(0, side.base - k).map((i) => (free.has(i) ? i : null));
    const moved = spelled(range(0, k).map((b) => tied.get(turned ? side.base - k + b : side.base - 1 - b)), names);
    moved.slice(1).forEach((after, i) => { // a later bit of a field counts as x times one before it
      if (moved[i] === null || after === null || !(moved[i] >> k - 1)) return;
      const g = moved[i] << 1 ^ after;
      if (g & 1) votes.set(g, (votes.get(g) ?? 0) + 1);
    });
    for (const g of sorted(votes.keys(), (g) => -votes.get(g)).slice(0, 4)) yield new Crc(g, turned);
  }
}

// a polynomial of degree k in all of these texts of bits, or 0
function common(texts, k) {
  let g = 0;
  for (const text of texts) {
    g = divisor(g, whole(text));
    if (g && size(g) <= k) return 0;
  }
  if (!g) return 0;
  while (typeof g === "number" ? !(g & 1) : !(g & 1n)) g = whole(g.toString(2).slice(0, -1));
  return size(g) === k + 1 ? g : 0;
}

// sets of frames whose heads add up to nothing, each as a mask
function cancelled(vectors) {
  const basis = [], out = [];
  vectors.forEach((h, e) => {
    const [v, by] = reduce(basis, h, 1n << BigInt(e));
    if (v) basis.push([v & -v, v, by]);
    else out.push(by);
  });
  return out;
}

// an xor of values of such a set, as a text of bits
const added = (values, set, long) => values.reduce((out, v, e) => (holds(set, e) ? out ^ v : out), 0n).toString(2).padStart(long, "0");

// a polynomial from frames of many lengths, all but repeated words cancel in sums of some
//
// a place counts from where words start, so powers go down and a polynomial comes out turned around
function* byCount(side, step) {
  const rows = [...new Set(side.rows)], w = side.each, lengths = sorted(new Set(rows.map((r) => r.length)));
  for (let k = 16; k > 2; k--) {
    for (const start of [side.base - k, side.base - k - w]) {
      if (k % step || start < 0 || start % step) continue;
      const heads = rows.map((r) => BigInt(`0b${r.slice(0, start) || 0}`) << BigInt(lengths.length) | 1n << BigInt(lengths.indexOf(r.length)));
      const sets = cancelled(heads).slice(0, 12);
      if (sets.length < 4) continue;
      const words = rows.map((r) => range(start, r.length - k, w).map((a) => turn(r.slice(a, min(a + w, r.length)))).join(""));
      for (const turned of [false, true]) {
        const values = rows.map((r, e) => BigInt(`0b${turn(words[e] + (turned ? turn(r.slice(-k)) : r.slice(-k)))}`));
        const g = common(sets.map((some) => added(values, some, 1)), k);
        if (g) yield new Crc(number(g), turned);
      }
    }
  }
}

// a polynomial with its highest power last
const number = (g) => parseInt(turn(g.toString(2)), 2);

// a polynomial from sums of frames in which all but repeated words cancel
function* byWords(side, step) {
  const rows = [...new Set(side.rows)], seen = new Map(), values = rows.map((r) => BigInt(`0b${r}`));
  for (let k = 16; k > 2; k--) {
    if (k % step) continue;
    for (const [start, word] of shapes(side, k, step).slice(1)) {
      if (!seen.has(start)) {
        const sets = cancelled(rows.map((r) => BigInt(`0b${r.slice(0, start)}1`))).slice(0, 9);
        seen.set(start, sets.map((some) => added(values, some, side.base)));
      }
      if (seen.get(start).length < 4) continue;
      const swapped = seen.get(start).map((r) => swap(r, start ? [start] : [], word, k));
      for (const turned of [false, true]) {
        const g = common(turned ? swapped.map((r) => ending(r, k)) : swapped, k);
        if (g) yield new Crc(g, turned);
      }
    }
  }
}

// how pairs of frames of one length differ, short ones first
function differences(side) {
  const first = new Map(), pairs = new Set();
  for (const r of side.rows) {
    const other = first.get(r.length) ?? r;
    if (other === r) first.set(r.length, r);
    else pairs.add([...r].map((b, i) => Number(b !== other[i])).join(""));
  }
  return sorted(pairs, (p) => p.length);
}

// ends of fields in front of a place, with up to most cuts between bits in motion
function* fewCuts(pairs, start, step, most) {
  const alive = range(0, start).map((i) => pairs.some((p) => p[i] === "1")), first = alive.includes(true) ? alive.indexOf(true) : start;
  const ends = range(first + 1, start).filter((p) => p % step === 0 && (alive[p - 1] || alive[p]));
  for (let begin = first; begin > max(first - 4, -1); begin--) {
    for (let n = 0; n < (begin === first ? most + 1 : 2); n++) {
      if (begin % step || start - begin > WIDE * (n + 1)) continue;
      for (const cuts of combinations(ends, n)) {
        const all = sorted(new Set([begin, ...cuts, start])).filter(Boolean);
        if (narrow(all, begin)) yield all;
      }
    }
  }
}

function* some(source, n) {
  for (const x of source) {
    if (!n--) return;
    yield x;
  }
}

// a polynomial from pairs of frames of one length, with a few cuts tried one after another
function* byCuts(side, step) {
  const pairs = differences(side).slice(0, 9);
  if (pairs.length < 4) return;
  for (let k = 16; k > 2; k--) {
    if (k % step) continue;
    for (const [start, word] of shapes(side, k, step).slice(0, 1 + (side.each > 0))) {
      for (const all of some(fewCuts(pairs, start, step, 2), 500)) {
        const rows = pairs.map((r) => swap(r, all, word, k));
        for (const turned of [false, true]) {
          const g = common(turned ? rows.map((r) => ending(r, k)) : rows, k);
          if (g) yield new Crc(g, turned);
        }
      }
    }
  }
}

// yields cuts for a crc which another direction told, as frames which are few or much alike leave many of these open
function* guessed(side, crc, step) {
  const k = crc.bits, pairs = differences(side);
  if (k % step || side.base <= k || !pairs.length) return;
  for (const [start, word] of shapes(side, k, step).slice(0, 1 + (side.each > 0))) {
    for (const all of some(fewCuts(pairs, start, step, 3), 12000)) {
      const fits = pairs.every((r) => {
        const row = swap(r, all, word, k);
        return !after(crc.turned ? ending(row, k) : row, crc.g, 0);
      });
      if (!fits || !proved(side, crc, all, word)) continue;
      yield [all, word];
      return;
    }
  }
}

// keeps what a generator yields for a next time
class Again {
  constructor(source) {
    Object.assign(this, { source, items: [] });
  }

  *[Symbol.iterator]() {
    for (let i = 0; ; i++) {
      if (i === this.items.length) {
        const { value, done } = this.source.next();
        if (done) return;
        this.items.push(value);
      }
      yield this.items[i];
    }
  }
}

export const SEEN = new Map(); // polynomials of some frames, also of these read from their other end or with each bit inverted

// polynomials worth a try
function crcs(sides, step, deep) {
  const key = [step, deep, ...sides.map(({ rows }) => {
    if (!uniform(rows)) return rows.join();
    const first = BigInt(`0b${rows[0]}`);
    return rows.map((r) => (BigInt(`0b${r}`) ^ first).toString(36)).join(" ");
  })].join("|");
  if (!SEEN.has(key)) SEEN.set(key, new Again(polynomials(sides, step, deep)));
  return SEEN.get(key);
}

const usual = (step) => [...KNOWN].flatMap(([k, polys]) => (k % step ? [] : polys.flatMap((poly) => [false, true].map((turned) => [1 << k | poly, turned]))));

function* polynomials(sides, step, deep) {
  for (const side of sides) yield* side.each ? byCount(side, step) : alone(side);
  if (!deep || sides.some((side) => side.each)) return;
  for (const one of usual(step)) yield new Crc(...one);
  for (const side of sides) yield* byWords(side, step);
  for (const side of sides) yield* byCuts(side, step);
}

// takes what is left at each length if this suits all known before
function joined(left, got) {
  for (const [n, v] of got) {
    if (!left.has(n)) left.set(n, v);
    else if (left.get(n) !== v) return false;
  }
  return true;
}

// a crc in order of a line for frames so few or so much alike, where only a polynomial of common use can be told
export function known(sides, step) {
  for (const one of usual(step)) {
    const crc = new Crc(...one), k = crc.bits, some = [];
    let left = new Map();
    for (const s of sides) {
      const got = min(...s.rows.map((r) => r.length)) > k && (!s.may || s.may.has(s.base - k)) ? lefts(crc, s.rows) : null, next = new Map(left);
      if (!got || !joined(next, got)) continue;
      left = next;
      some.push(s);
    }
    if (some.length && max(...some.map((s) => spread(s))) * k >= PROOF && starts(crc, left)) return [crc, some];
  }
  return null;
}

// may last bits of all frames follow from those in front, as a crc does
export function hopeful(side) {
  if (!uniform(side.rows)) return true;
  const n = side.rows.length, cols = columns(side.rows, side.base), basis = [[1n, full(n), 0n]];
  let last = 0;
  for (const c of cols) {
    const [v] = reduce(basis, c, 0n);
    last++;
    if (!v) continue;
    basis.push([v & -v, v, 0n]);
    last = 0;
  }
  if (basis.length > 8 && stills(cols.slice(-3), n).every(Boolean)) return false; // most bits of a crc move with others
  return last > 2 || basis.length > n - 4;
}

// ---- all of it ----
// a direction with its cuts, and how many ones it may start earlier
class Swapped {
  constructor(side, cuts, word, ones = 0) {
    Object.assign(this, { side, cuts, word, ones });
  }

  left(crc, cuts, more) {
    return lefts(crc, this.side.rows.map((r) => swap("1".repeat(more) + r, cuts, this.word, crc.bits)));
  }

  // these cuts behind so many ones, and if wide other cuts within bits which never change, or one cut in another place of these
  *others(more, wide, step, k) {
    const { side, word } = this;
    let cuts = this.cuts.map((c) => c + more);
    yield more ? [more, ...cuts] : cuts;
    if (wide && word && !side.each) cuts = [...cuts, ...range((cuts.at(-1) ?? 0) + word, side.base + more - k, word)]; // words of a head may be fields of other sizes
    const still = [...Array(more).fill(true), ...stills(columns(side.rows, (cuts.length ? max(...cuts) : more) - more), side.rows.length)];
    const places = wide ? range(step, still.length, step).filter((p) => still[p - 1] && still[p]) : [];
    if (more && places.includes(more)) yield cuts; // these ones may be a part of a first field
    else if (more) cuts = [more, ...cuts];
    for (const p of places) yield sorted(cuts.includes(p) ? new Set(cuts.filter((c) => c !== p)) : new Set([...cuts, p]));
    for (const c of cuts.slice(0, -1)) {
      if (c - more === side.lowest) continue; // a field with a count starts or ends here
      let a = c, b = c;
      while (a && still[a - 1]) a--;
      while (b < still.length && still[b]) b++;
      for (const p of places) if (a < p && p < b && !cuts.includes(p)) yield sorted(new Set([...cuts.filter((x) => x !== c), p]));
    }
  }
}

// a first value and a last xor for all directions, parts holds ways to cut each, constant bits may be cut in others
function both(crc, parts, step) {
  const options = (ways, wide) => ways.flatMap((p) => range(0, p.ones + 1).flatMap((more) => [...p.others(more, wide, step, crc.bits)].filter((cuts) => narrow(cuts))
    .map((cuts) => ({ p, cuts, more, left: p.left(crc, cuts, more) })))).filter((o) => o.left);

  // ways with a simple first value, or else others
  const pick = (asks, says) => {
    let plain = null;
    for (const one of asks) {
      for (const last of says) {
        const left = new Map(one.left), got = !last || joined(left, last.left) ? starts(crc, left) : 0;
        if (got === 2) return [2, [one, last], left];
        if (got && !plain) plain = [1, [one, last], left];
      }
    }
    return plain;
  };

  const near = parts.map((ways) => options(ways, false)), none = [null];
  let got = pick(near[0], near[1] ?? none);
  if (got?.[0] === 1 && parts.at(-1).some((p) => p.ones)) { // a place where an answer starts may need another cut
    const far = options(parts.at(-1), true), more = far.length * 16 <= 1 << crc.bits ? pick(near[0], far) : null;
    if (more?.[0] === 2) got = more;
  }
  if (!got) {
    const far = parts.map((ways) => options(ways, true));
    got = pick(far[0], far[1] ?? none);
  }
  if (!got) return null;
  starts(crc, got[2]);
  return got[1].filter(Boolean).map((o) => [o.cuts, o.p.word, o.more]);
}

// a crc which takes fields from their other end, returns it, which directions have it, with cuts and words of each, or null
//
// say is an answer which may start so many ones earlier, near takes crcs with no first value for both directions, low tells an order of bits
export function find(sides, step, { say = null, ones = 0, deep = true, near = null, low = null } = {}) {
  if (sides.some((s) => s.may)) return knownCuts(sides, step); // parity bits have shown all fields
  const flat = sides.map((s) => (uniform(s.rows) ? new Flat(s, step) : null)), tried = new Set();
  let best = null;
  for (const crc of crcs(sides, step, deep)) {
    const name = 2 * crc.g + crc.turned;
    if (tried.has(name)) continue;
    tried.add(name);
    let parts = sides.map((side, i) => [side, [...cutsFor(side, crc, step, flat[i], low)].map((way) => new Swapped(side, ...way, side === say && sides.length > 1 ? ones : 0))]);
    if (parts.some(([, ways]) => ways.length)) {
      parts = parts.map(([side, ways]) => [side, ways.length ? ways : [...guessed(side, crc, step)].map((way) => new Swapped(side, ...way, side === say ? ones : 0))]);
    }
    parts = parts.filter(([, ways]) => ways.length);
    const cuts = parts.length ? both(crc, parts.map((p) => p[1]), step) : null;
    if (cuts?.length) {
      const some = parts.map((p) => p[0]), sure = proof(crc, some);
      if (some.length === sides.length || sure > 60) return [crc, some, cuts];
      if (!best || sure > best[0]) best = [sure, [crc, some, cuts]]; // few answers fit many a crc, so one which suits both directions may follow
    } else if (near && parts.length > 1) near.push(crc);
  }
  return best && best[1];
}

// a crc of both directions if there is one, else of one, few frames of one direction may not tell a polynomial
export function knownCuts(sides, step) {
  for (let k = 16; k > 2; k--) {
    const some = sides.filter((s) => k % step === 0 && s.may?.has(s.base - k));
    const cuts = some.map((s) => sorted([...s.may].filter((p) => 0 < p && p <= s.base - k)));
    const rows = some.map((s, n) => s.rows.map((r) => swap(r, cuts[n], s.each, k))), crcs = rows.map((one) => crcOf(one, [k])), all = range(0, some.length);
    for (const pick of [all, ...(some.length > 1 ? all.map((n) => [n]) : [])]) {
      for (const found of pick.map((n) => crcs[n]).filter(Boolean)) {
        const left = new Map(), fits = pick.every((n) => {
          const got = lefts(found, rows[n]);
          return got && joined(left, got);
        });
        if (fits && starts(found, left)) return [found, pick.map((n) => some[n]), pick.map((n) => [cuts[n], some[n].each, 0])];
      }
    }
  }
  return null;
}
