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

// ---- parity ----
// what bits of a frame add up to in front of each column
export function even(cols) {
  const out = [0n];
  for (const c of cols) out.push(out.at(-1) ^ c);
  return out;
}

// does a bit of n frames in order of time change as rarely as a high one of a number which counts frames
const rises = (c, n) => 5 * ones((c ^ c >> 1n) & full(n - 1)) < n;

// how odd a word from a to b would be, its last bit is a parity bit, counts holds columns of a count
function price(cols, still, sums, a, b, low, counts, frames) {
  const moves = [], every = sums.at(-1);
  for (let i = a; i < b; i++) if (!still[i]) moves.push(i);
  if (!moves.length) return cols.slice(a, b).some(Boolean) ? 0.5 : 3;
  let inside = 0;
  for (let p = moves[0] + 1; p <= moves.at(-1); p++) {
    const v = sums[p] ^ sums[a];
    inside += v === 0n || v === every;
  }
  const last = still[b - 1] ? moves.at(-1) : moves.length > 1 ? moves.at(-2) : a - 1;
  const high = low ? cols.slice(last + 1, b - 1) : cols.slice(a, moves[0]);
  const gone = b - 1 - a - moves.filter((i) => i < b - 1).length;
  const cost = 1 + 6 * inside + 6 * still[b - 1]; // bits which add up to one number end a word
  if (gone && high.length === gone && !high.some(Boolean)) { // a small number, zeros above belong to it
    const top = cols.at(low ? last : moves[0]);
    if (counts.has(top) && b - a < 10) return cost - gone / 16; // a long frame was too long to be heard, so a count may go higher
    if (counts.has(top) || rises(top, frames)) return cost + gone / 16;
  }
  return cost + 8 * gone;
}

// cuts bits into words with a parity bit each, yields a price and ends of all words, up to most ways, best ones first
//
// solid is first and last place of a count, which shares its word with nothing else in motion, counts holds its columns
function tiles(cols, frames, odd, low, most = 1, solid = null, counts = new Set()) {
  const every = full(frames), sums = [...even(cols), every], want = odd ? every : 0n, still = stills(cols, frames), best = new Map([[0, [[0, []]]]]);
  for (let b = 2; b <= cols.length; b++) {
    const ways = [];
    for (let a = b - 2; a >= max(0, b - WIDE - 1); a--) {
      if (!best.has(a) || (sums[a] ^ sums[b]) !== want || solid && !alone(still, a, b, ...solid)) continue;
      const cost = price(cols, still, sums, a, b, low, counts, frames);
      for (const [c, ends] of best.get(a)) ways.push([c + cost, [...ends, b]]);
    }
    if (ways.length) best.set(b, sorted(ways, (w) => w[0]).slice(0, most));
  }
  return best.get(cols.length) ?? [];
}

// does a word from a to b hold no part of a count, or all of it and nothing else in motion
function alone(still, a, b, first, last) {
  if (b <= first || a >= last) return true;
  return a <= first && last < b && [...range(a, first), ...range(last, b - 1)].every((i) => still[i]);
}

// do all repeated words behind a head have a right parity bit
const steady = (rows, each, head, values, odd) => !each || rows.every((r, e) => {
  for (let at = head; at < head + values[e] * each; at += each) if (count(r.slice(at, at + each)) % 2 !== +odd) return false;
  return true;
});

// places near a start of all frames from where these are words with a parity bit each, with a price of all words behind
export class Words {
  constructor(rows, each, base, values, odd, ends, low, counts = new Set()) {
    const every = this.every = full(rows.length), cols = columns(rows, base);
    Object.assign(this, { want: odd ? every : 0n, cols, low, counts, frames: rows.length });
    const sums = [...even(cols), every], still = stills(cols, rows.length);
    const last = new Set(ends.map((end) => base - end).filter((at) => at >= 0 && steady(rows, each, at, values, odd)));
    this.cost = new Map([...last].map((at) => [at, 0]));
    for (let a = (last.size ? max(...last) : 0) - 2; a >= 0; a--) {
      if (last.has(a)) continue;
      let least = null;
      for (let b = a + 2; b <= min(a + WIDE + 1, base); b++) {
        if (!this.cost.has(b) || (sums[a] ^ sums[b]) !== this.want) continue;
        const cost = price(cols, still, sums, a, b, low, counts, rows.length) + this.cost.get(b);
        if (least === null || cost < least) least = cost;
      }
      if (least !== null) this.cost.set(a, least);
    }
  }

  // price of all words with these bits in front, which may be a word alone, null if nothing suits
  first(front, alone = false) {
    const n = front.length;
    if (!n) return this.cost.get(0) ?? null;
    const cols = [...[...front].map((b) => (b === "1" ? this.every : 0n)), ...this.cols.slice(0, WIDE + 1 - n)];
    const sums = [...even(cols), this.every], still = stills(cols, this.frames);
    let least = null;
    for (let b = max(2, n + !alone); b <= cols.length; b++) {
      if (!this.cost.has(b - n) || sums[b] !== this.want) continue;
      const cost = price(cols, still, sums, 0, b, this.low, this.counts, this.frames) + this.cost.get(b - n);
      if (least === null || cost < least) least = cost;
    }
    return least;
  }
}

// sizes a last word may have, its parity bit counts too
export function tails(rows, odd) {
  const n = min(18, ...rows.map((r) => r.length)), want = odd ? full(rows.length) : 0n;
  const back = even(range(0, n).map((i) => BigInt("0b" + rows.map((r) => r[r.length - 1 - i]).reverse().join(""))));
  return range(2, n + 1).filter((i) => back[i] === want && i < 18);
}

// takes a parity bit away behind each word, tail bits hold a check, yields up to most ways to do so
export function* unparity(rows, each, base, values, odd, tail, low, most = 1, solid = null, counts = new Set()) {
  const head = base - tail, frames = rows.length;
  if (head < 0 || !steady(rows, each, head, values, odd)) return;
  const end = columns(rows.map((row) => row.slice(row.length - tail)), tail);
  const last = tail ? price(end, stills(end, frames), [...even(end), full(frames)], 0, tail, low, counts, frames) : 0;
  for (const [cost, ends] of tiles(columns(rows, head), frames, odd, low, most, solid, counts)) {
    const out = rows.map((row, e) => {
      const cuts = [...ends, ...range(0, values[e]).map((i) => head + each * (i + 1)), ...(tail ? [row.length] : [])];
      return cuts.map((b, i) => row.slice(i ? cuts[i - 1] : 0, b - 1)).join("");
    });
    const side = new Side(out, max(each - 1, 0), base - ends.length - (tail > 0), values);
    side.must = new Set([...ends.map((b, i) => b - i - 1), ...(tail ? [side.base] : [])]);
    side.may = new Set([0, ...side.must]);
    [side.price, side.last] = [cost, last];
    yield side;
  }
}

// ---- what an answer holds ----
// bits of an answer which come from bits of a request
class Link {
  constructor(to, at, bits, kind, add) {
    Object.assign(this, { to, at, bits, kind, add }); // first place in an answer and in a request, then xor or sum, and with what
    [this.two, this.spare] = [false, 0]; // may this be two numbers, and how many bits at its high end are copies
  }
}

const text = (list) => list.map(Number).join("");

// copies in a head of an answer, returns these and places nobody explains
export function links(ask, say) {
  const n = ask.rows.length, every = full(n), qs = columns(ask.rows, ask.head), cs = columns(say.rows, say.head), where = new Map();
  const put = (c, j) => (where.has(c) ? where.get(c).push(j) : where.set(c, [j]));
  const known = stills(qs, n), quiet = stills(cs, n);
  qs.forEach((c, j) => known[j] || [c, c ^ every].forEach((x) => put(x, j)));
  const froms = cs.map((c, i) => (quiet[i] ? [] : where.get(c) ?? []));
  let out = [];
  for (let i = 0; i < cs.length;) {
    let most = 0, src = null;
    for (const j of froms[i]) {
      let k = 1;
      while (i + k < cs.length && froms[i + k].includes(j + k)) k++;
      if (k > most) [most, src] = [k, j];
    }
    if (most) out.push(new Link(i, src, most, "xor", text(range(0, most).map((k) => cs[i + k] !== qs[src + k]))));
    i += max(most, 1);
  }
  const dark = range(0, cs.length).filter((i) => !quiet[i] && !froms[i].length), alive = moving(ask);
  for (let i = 1; i < out.length; i++) { // a copied bit in between never changed by chance
    const x = out[i - 1], y = out[i], a = x.to + x.bits, b = y.to, by = x.at - x.to;
    if (y.at - y.to === by && a < b && quiet.slice(a, b).every(Boolean) && alive.slice(a + by, b + by).every(Boolean)) {
      y.add = x.add + text(range(a, b).map((i) => cs[i] !== qs[i + by])) + y.add;
      [y.at, y.to, y.bits, x.bits] = [x.at, x.to, y.to + y.bits - x.to, 0];
    }
  }
  out = out.filter((x) => x.bits);
  if (sum(out.map((k) => k.bits * (n - 1) - log2(2 * qs.length))) < -12) throw new Unknown(ORPHAN); // few frames, so many bits go with others by chance
  if (ask.may && say.may) {
    for (const k of out) { // a parity bit tells where fields end, so constant bits next to a copy belong to it
      const x = k.to - max(...[...say.may].filter((p) => p <= k.to)), end = k.to + k.bits, ends = [...say.may].filter((p) => p >= end);
      const y = ends.length ? min(...ends) - end : 0;
      if (!(x + y) || !ask.may.has(k.at - x) || !ask.may.has(k.at + k.bits + y) || k.at + k.bits + y > qs.length || end + y > cs.length) continue;
      if ([...range(k.to - x, k.to), ...range(end, end + y)].every((i) => quiet[i] && known[k.at + i - k.to])) {
        [k.to, k.at, k.bits] = [k.to - x, k.at - x, k.bits + x + y];
        k.add = text(range(0, k.bits).map((i) => (i < x || i >= k.bits - y ? cs[k.to + i] !== qs[k.at + i] : k.add[i - x])));
      }
    }
  }
  return [out, dark, quiet];
}

export function runs(places) {
  const out = [];
  for (const i of places) {
    if (out.length && out.at(-1)[1] === i) out.at(-1)[1] = i + 1;
    else out.push([i, i + 1]);
  }
  return out;
}

// what an answer adds to a number of its request, or null if this is not always one number
function differ(ask, say, at, to, bits, low) {
  const mask = (1 << bits) - 1;
  let add = null;
  for (let e = 0; e < ask.rows.length; e++) {
    const d = number(say.rows[e].slice(to, to + bits), low) - number(ask.rows[e].slice(at, at + bits), low) & mask;
    if (add === null) add = d;
    else if (d !== add) return null;
  }
  return add;
}

// finds numbers of an answer which are a number of a request and something more
//
// a bit in a number which always turns may start one more, surely if both parts add one number, or if they shall be apart,
// step holds bits of a character, as a number ends where one ends
export function added(ask, say, low, out, dark, solid, apart = false, step = 1) {
  const left = [], turns = new Set(), owner = new Map();
  for (const k of out) {
    for (let i = k.to; i < k.to + k.bits; i++) {
      owner.set(i, k.at + i - k.to);
      if (k.kind === "xor" && k.add[i - k.to] === "1") turns.add(i);
    }
  }

  // does a next number, which starts behind n bits, add as much as these do
  const again = (i, j, n, add) => {
    for (let m = n; m > 0; m--) { // it may be shorter
      const [x, at] = low ? [i + n, j + n] : [i + 1 - n - m, j + 1 - n - m];
      const d = min(x, at) >= 0 && x + m <= say.head && at + m <= ask.head ? differ(ask, say, at, x, m, low) : null;
      if (d !== null) return d === (add & (1 << m) - 1) && [0, (1 << n - m) - 1].includes(add >> m);
    }
    return false;
  };

  const still = stills(columns(ask.rows, ask.head), ask.rows.length);
  while (dark.length) {
    const [a, b] = runs(dark).at(low ? 0 : -1);
    let got = null;
    for (let t = 1; t < PIECE; t++) { // a lowest bit is a copy or its opposite
      const i = low ? a - t : b + t - 1;
      if (!owner.has(i) || got) break;
      const j = owner.get(i);
      let most = 0, add = 0;
      for (let n = 1; n <= PIECE; n++) {
        const [x, at] = low ? [i, j] : [i + 1 - n, j + 1 - n];
        if (x < 0 || at < 0 || x + n > say.head || at + n > ask.head || range(at, at + n).some((p) => solid.has(p))) break;
        if ([...say.must].some((p) => x < p && p < x + n) || [...ask.must].some((p) => at < p && p < at + n)) break;
        const d = differ(ask, say, at, x, n, low);
        if (d === null) break;
        [most, add] = [n, d];
      }
      const two = range(t + 1, most).filter((n) => turns.has(low ? i + n : i - n));
      most = two.find((n) => apart || again(i, j, n, add & (1 << n) - 1)) ?? most;
      most -= mod(low ? i + most : most - i - 1, step);
      // a rare carry into higher bits may not have been heard, so these belong to this number as well
      let top = max(0, ...range(1, most + 1).filter((n) => dark.includes(low ? i + n - 1 : i + 1 - n)));
      if (top > t) {
        const heard = top;
        while (top < most && !still[low ? j + top : j - top]) top++;
        most = top;
        const [x, at] = low ? [i, j] : [i + 1 - most, j + 1 - most];
        got = new Link(x, at, most, "sum", add & (1 << most) - 1);
        [got.two, got.spare] = [two.some((n) => n < most), most - heard];
      }
    }
    if (!got) {
      left.push(...range(a, b));
      dark = dark.filter((i) => i < a || i >= b);
      continue;
    }
    const keep = [], end = got.to + got.bits;
    for (const k of out) { // what of a copy is not part of this number
      if (k.kind === "sum") {
        keep.push(k);
        continue;
      }
      for (const [x, y] of [[k.to, min(k.to + k.bits, got.to)], [max(k.to, end), k.to + k.bits]]) {
        if (x < y) keep.push(new Link(x, k.at + x - k.to, y - x, "xor", k.add.slice(x - k.to, y - k.to)));
      }
    }
    out.splice(0, out.length, ...keep, got);
    for (let i = got.to; i < end; i++) owner.delete(i);
    dark = dark.filter((i) => i < got.to || i >= end);
  }
  return left;
}

// words of an answer which come from memory
class Reads {
  constructor(to, bits, times, at, size, hits) {
    Object.assign(this, { to, bits, times }); // first bit in a head, bits of a word, words in a head
    Object.assign(this, { at, size, hits }); // which bits of a request tell a place
  }
}

// how many bits of these words were heard twice, or -1 if a place holds two different words
function walk(places, words, w) {
  const memory = new Int32Array(64), seen = new Int32Array(64), parts = [[0, min(w, 16)], ...(w > 16 ? [[16, w - 16]] : [])];
  let hits = 0, e = 0;
  for (const row of words) {
    let p = places[e++];
    for (const x of row) {
      for (const [shift, n] of parts) {
        const mask = (1 << n) - 1, v = x >>> shift & mask, both = seen[p & 63] & mask;
        if ((memory[p & 63] ^ v) & both) return -1;
        hits += ones(both);
        memory[p & 63] |= v;
        seen[p++ & 63] |= mask;
      }
    }
  }
  return hits;
}

// may words of w bits stand from x to y
function suits(side, x, y, w) {
  const ends = new Set(range(x, y + 1, w));
  return !side.may || [...ends].every((p) => side.may.has(p)) && [...side.must].every((p) => p <= x || p >= y || ends.has(p));
}

// yields bits of a request which may tell a place, as rows with one place agree in all dark bits of an answer
function* agreeing(ask, say, low, dark) {
  const moves = stills(columns(ask.rows, ask.head), ask.rows.length).map((x) => !x), asks = ask.rows.map((q) => numbers(q, ask.head, low));
  const held = say.rows.map((row) => dark.map((i) => row[i]).join(""));
  for (let size = PLACES; size > 0; size--) {
    for (let at = 0; at <= ask.head - size; at++) {
      const n = sum(moves.slice(at, at + size)); // with few frames one bit of a place may never change
      if (n !== size && (n !== PLACES - 1 || ask.rows.length >= 24) || ask.may && !ask.may.has(low ? at : at + size)) continue;
      const places = asks.map((q) => q(at, size)), first = new Map();
      if (places.every((p, e) => (first.has(p) ? first.get(p) === held[e] : first.set(p, held[e])))) yield [size, at, places];
    }
  }
}

// do bits in front of any check and of a last number follow from no part of a request, whatever a check may be
export function hopeless(ask, say, low) {
  if (say.each || say.base < 64) return false;
  const end = say.base - 48;
  let dark;
  say.check = 16;
  try {
    const [look, some] = links(ask, say);
    dark = added(ask, say, low, look, some, new Set()).filter((i) => i < end);
  } finally {
    say.check = 0;
  }
  return dark.length > 0 && agreeing(ask, say, low, dark).next().done;
}

export const KNOWN = new Map(); // what recalled found before, as many sums get a try with equal bits

// a number for these frames, one for each content
function token(rows) {
  const key = rows.join();
  if (!KNOWN.has(key)) KNOWN.set(key, KNOWN.size);
  return KNOWN.get(key);
}

const all = (set) => (set ? sorted(set).join() : null);

// a place in a request with which words of an answer go, more if repeated words come from memory too
export function recalled(ask, say, low, dark, more, step) {
  const both = [token(ask.rows), token(say.rows)];
  const key = ["recalled", both, ask.head, say.head, low, dark, more, step, all(say.must), all(ask.may), all(say.may)].join("|");
  if (!KNOWN.has(key)) {
    try {
      KNOWN.set(key, memory(ask, say, low, dark, more, step, both));
    } catch (e) {
      if (!(e instanceof Unknown)) throw e;
      KNOWN.set(key, e);
    }
  }
  const got = KNOWN.get(key);
  if (got instanceof Unknown) throw got;
  return got;
}

// looks for a place and words, as recalled does, both are numbers of these frames
function memory(ask, say, low, dark, more, step, both) {
  const key = ["agreeing", both, ask.head, low, dark, all(ask.may)].join("|");
  if (!KNOWN.has(key)) KNOWN.set(key, [...agreeing(ask, say, low, dark)]);
  const ways = KNOWN.get(key), shapes = []; // first bit, bits of a word, words in a head
  if (more) {
    const w = say.each, a = dark.length ? min(...dark) : say.head, n = Math.floor((say.head - a + w - 1) / w);
    if (say.head - n * w >= 0) shapes.push([say.head - n * w, w, n]);
  } else {
    const a = min(...dark), b = max(...dark) + 1;
    for (let over = 0; over < 5; over++) { // a bit of a word may be constant or a copy by chance
      for (let x = a; x >= a - over; x--) {
        const y = b + over - a + x;
        if (x < 0 || y > say.head || (y - x) % step) continue;
        for (let w = step; w <= WIDE; w += step) if ((y - x) % w === 0 && suits(say, x, y, w)) shapes.push([x, w, (y - x) / w]);
      }
    }
  }
  let best = null;
  function* words(to, w, n) {
    for (let e = 0; e < say.rows.length; e++) {
      const got = [...range(to, to + n * w, w).map((i) => say.rows[e].slice(i, i + w)), ...(more ? say.words(e) : [])];
      yield got.map((x) => number(x, low));
    }
  }
  for (const [to, w, n] of ways.length ? shapes.slice(0, max(16, Math.floor(4000 / ways.length))) : []) { // with few exchanges any bits may tell a place
    const over = max(more ? say.head - to : n * w - dark.length, 0);
    for (const [size, at, places] of ways) {
      const key = ["walk", both, low, size, at, to, w, n, more && [say.head, say.each]].join("|");
      if (!KNOWN.has(key)) KNOWN.set(key, walk(places, words(to, w, n), w)); // most places show soon who is wrong
      const hits = KNOWN.get(key);
      if (hits > 8 && (!best || order([-over, hits], best[0]) > 0)) best = [[-over, hits], new Reads(to, w, n, at, size, hits)];
    }
  }
  if (!best) throw new Unknown(ORPHAN);
  return best[1];
}
