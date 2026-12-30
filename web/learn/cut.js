// cuts frames into fields of our language, once it is known what their bits do, a port of learn/cut.py
import { pieces } from "./checks.js";
import { first, least, most, order, range, same, size as wide, sorted, sum } from "./python.js";
import { columns, moving, number, PIECE, PLACES, stills, Unknown, WIDE } from "./rule.js";

const { ceil, floor, max, min } = Math;
const signed = (n) => (n < 0 ? "" : "+") + n;

// a field of a frame, src tells where an answer gets it from
export class Item {
  constructor(name, bits, times = "", { value = null, src = "", span = null } = {}) {
    Object.assign(this, { name, bits, times, value, src, span });
  }

  toString() {
    return `${this.name}:${this.bits}${this.times}${this.src ? `=${this.src}` : this.value !== null ? `=${this.value}` : ""}`;
  }
}

// a count with more values than were heard, since a longest frame may not have come yet
//
// room tells how many bits of an exchange fit a tape, as longer ones never come as a whole, tight takes no zeros above it
export class Range {
  constructor(ask, count, low, step, least, room = null, tight = false) {
    const still = quiet(ask);
    let [a, b] = [count.at, count.at + count.bits];
    if (step > 1) [a, b] = [floor(a / step) * step, ceil(b / step) * step];
    else if (ask.may) {
      if (b > max(...ask.may)) throw new Unknown("a count stands behind all fields");
      [a, b] = [max(...[...ask.may].filter((p) => p <= a)), min(...[...ask.may].filter((p) => p >= b))];
    }
    const values = ask.rows.map((r) => number(r.slice(a, b), low)), few = min(...values), top = max(...values), more = count.values[0] - values[0];
    this.heard = [few, top];
    if (values.some((v, e) => v + more !== count.values[e])) throw new Unknown("a count shares its field with other bits");

    // share of frames with this count which fit
    const [base, each] = [sum(count.base), sum(count.each)], heard = (v) => (room ? max(0, 1 - (base + each * (v + more)) / room) : 1);

    const rate = values.length / max(sum(range(few, top + 1).map(heard)), 0.5);
    this.high = top;
    for (let left = 8; left > 0 && this.high < 255;) { // 1 of 3,000 times a longest one lies above this
      const share = heard(++this.high);
      left -= rate * share;
      if (!share) this.high = 255;
    }
    this.low = max(0, least - more); // a shortest one may not have come either, and no frame gets another reading by this
    this.grown = false;
    while (b - a < wide(this.high) && step === 1 && !ask.may && !tight) {
      const at = low ? b : a - 1; // zeros above a count belong to it
      if (at < 0 || at >= ask.head || !still[at] || ask.rows[0][at] === "1" || ask.must.has(low ? b : a)) break;
      [a, b] = low ? [a, b + 1] : [a - 1, b];
      this.grown = true;
    }
    [this.wish, this.high] = [this.high, min(this.high, 2 ** (b - a) - 1)]; // a field may be too short for what we expect
    [this.a, this.b, this.add] = [a, b, more];
  }
}

const quiet = (side) => stills(columns(side.rows, side.head), side.rows.length);

// places where fields of a head end
class Cuts {
  constructor(side, low, step, weights, k, still) {
    if (!weights?.length) weights = null;
    Object.assign(this, { side, low, step, still, weights, unit: weights ? k : step });
    this.at = new Set([0, side.head, ...[...side.must].filter((p) => p < side.head)]);
    this.solid = []; // numbers nobody may cut
    for (let j = 1; j < side.head; j++) {
      if (still[j] !== still[j - 1]) {
        if (!side.may || side.may.has(j)) this.at.add(j);
      } else if (weights && !still[j]) {
        const x = weights[j - 1], y = weights[j];
        if (low ? y !== (x + 1) % k : x !== (y + 1) % k) this.at.add(j);
      }
    }
  }

  // one number from a to b
  keep(a, b) {
    this.solid.push([a, b]);
    this.at = new Set([...[...this.at].filter((p) => p <= a || p >= b || this.side.must.has(p)), a, b]);
  }

  // may a field have its lowest bit at this end
  allows(p) {
    if (this.side.may) return this.side.may.has(p);
    if (!this.weights) return p % this.step === 0;
    const i = this.low ? p : p - 1;
    return i < 0 || i >= this.side.head || this.still[i] || this.weights[i] === 0;
  }

  broken() {
    const at = [...this.at], { may } = this.side;
    if (this.solid.some(([a, b]) => at.some((p) => a < p && p < b))) return true;
    return may ? at.some((p) => !may.has(p)) : at.some((p) => p % this.step);
  }

  whole(a, b) {
    return this.solid.some(([x, y]) => x === a && y === b);
  }

  spans() {
    const ends = sorted(this.at);
    return ends.slice(1).map((b, i) => [ends[i], b]);
  }
}

// a cut in a copy is a cut in what was copied
function join(ask, say, links) {
  for (let size = 0; size !== ask.at.size + say.at.size;) {
    size = ask.at.size + say.at.size;
    for (const k of links) {
      for (let t = 0; t <= k.bits; t++) {
        if (!say.at.has(k.to + t) && !ask.at.has(k.at + t)) continue;
        say.at.add(k.to + t);
        ask.at.add(k.at + t);
      }
    }
  }
}

// cuts a long piece, into parts of one size if all of it repeats
function shorten(cuts, a, b, flips = "") {
  const n = b - a, { unit } = cuts, best = max(floor(PIECE / unit) * unit, unit);
  let size = best;
  if (n > 2 * PIECE) { // many tiny words keep a host busy
    const repeats = (w) => n % w === 0 && w % unit === 0 && flips.slice(0, max(flips.length - w, 0)) === flips.slice(w);
    size = [...range(best, 5, -1), ...range(best + 1, WIDE + 1), 5, 4, 3].find(repeats) ?? best;
  }
  for (const p of cuts.low ? range(a + size, b, size) : range(b - size, a, -size)) cuts.at.add(p);
}
