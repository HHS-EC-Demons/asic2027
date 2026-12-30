// bits of wires without a clock, told from how long each level lasts, a port of learn/timed.py
import { bisect, common, count, range, round, sorted, sum, tally } from "./python.js";
import { Unknown } from "./rule.js";
import { before } from "./tape.js";

export const STRAY = 0.32; // an edge may stand so many units away from its place, two of them stray and a clock is off
const LONGEST = 20; // units of a longest character with its stop bits

const { abs, floor, max, min } = Math;

// what one side says in one go, bits in order of time
export class Frame {
  constructor(wire, window, start, unit, units, bits, more, after) {
    Object.assign(this, { wire, window, start, unit }); // start and unit in clocks
    Object.assign(this, { units, bits }); // length and bits known for sure
    Object.assign(this, { more, after }); // bits which may follow without a level change, and clock of an edge behind it
    this.moves = null;
  }

  get end() {
    return this.start + this.units * this.unit;
  }

  // counted once, as after may change later on
  get changes() {
    this.moves ??= this.window.changes(this.wire, this.start - this.unit / 2, this.after);
    return this.moves;
  }
}

// middle of a group of shortest times
function firstClass(values) {
  const s = sorted(values);
  let i = 1;
  while (i < s.length && s[i] - s[i - 1] <= 0.06 * s[0] + (s[i] > 2048 ? 70 : 1.5)) i++;
  if (i < 4) i = bisect(s, 1.45 * s[0]); // a few stray too far for a group
  return sum(s.slice(0, i)) / i;
}

// clocks of a unit, so times are whole units, give or take a fifth, likely ones first
function unitsOf(marks, spaces) {
  const firsts = [], others = [], all = [...marks, ...spaces];
  for (const small of [firstClass(marks), firstClass(spaces)]) {
    let out = firsts;
    for (let n = 1; n < 9; n++) {
      const u = small / n, near = all.filter((t) => t < 9 * u);
      const good = near.filter((t) => abs(t / u - max(1, round(t / u))) <= 0.23 + 0.02 * (t / u) + 2 / u).length;
      if (near.length > 0.05 * all.length && good > 0.93 * near.length) {
        out.push(sum(near) / sum(near.map((t) => max(1, round(t / u)))));
        out = others;
      }
    }
  }
  if (!firsts.length) throw new Unknown("times between level changes are no multiples of one unit");
  return [...sorted(firsts).reverse(), ...sorted(others).reverse()];
}

// a line through edges, returns clock of place 0, clocks of a unit and how far edges stray
export function fit(times, places) {
  const n = times.length;
  if (n < 2 || places[0] === places.at(-1)) return null;
  const mt = sum(times) / n, mp = sum(places) / n;
  const pp = sum(places.map((p) => (p - mp) * (p - mp)));
  const u = sum(times.map((t, i) => (t - mt) * (places[i] - mp))) / pp, start = mt - u * mp;
  return [start, u, max(...times.map((t, i) => abs(t - start - u * places[i]))) / u];
}

// edges of data wires, cut where a line rests for long
export class Timed {
  constructor(roles) {
    this.roles = roles;
    const lines = roles.windows.flatMap((w) => roles.data.map((d) => w.wires[d]));
    const last = sorted(lines.flatMap((e) => e.slice(1).map((b, i) => 2 * (b[0] - e[i][0]) + e[i][1]))).slice(-10); // time and level in one
    this.rest = common(tally(last.map((x) => x % 2)), 1)[0][0];
    [this.marks, this.spaces] = [[], []];
    for (const e of lines) for (let i = 1; i + 1 < e.length; i++) (e[i][1] === this.rest ? this.spaces : this.marks).push(e[i + 1][0] - e[i][0]);
    if (this.marks.length < 20 || this.spaces.length < 20) throw new Unknown("too few level changes");
    this.units = unitsOf(this.marks, this.spaces);
    this.unit = this.units[0];
  }

  // clocks of edges without a rest of more than most units, first one leaves rest, with clock of an edge behind
  //
  // no burst starts at a clock in joined
  *bursts(most, joined = new Set()) {
    for (const w of this.roles.windows) {
      for (const d of this.roles.data) {
        const e = w.wires[d];
        let i = 1, last = w.start;
        while (i < e.length) {
          if (e[i][1] === this.rest) {
            last = e[i++][0];
            continue;
          }
          let j = i;
          while (j + 2 < e.length && (e[j + 2][0] - e[j + 1][0] <= most * this.unit || joined.has(e[j + 2][0]))) j += 2;
          const whole = e[i][0] - last > most * this.unit && j + 1 < e.length, after = j + 2 < e.length ? e[j + 2][0] : w.end;
          if (whole && after - e[j + 1][0] > most * this.unit) yield [d, w, e.slice(i, j + 2).map(([t]) => t), after];
          if (j + 1 >= e.length) break;
          [last, i] = [e[j + 1][0], j + 2];
        }
      }
    }
  }
}
