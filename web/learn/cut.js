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
