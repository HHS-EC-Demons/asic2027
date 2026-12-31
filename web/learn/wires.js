// tells roles of wires apart by when each of them moves, a port of learn/wires.py
import { bisect, most, range, sorted } from "./python.js";
import { Unknown } from "./rule.js";
import { FULL, WIRES } from "./tape.js";

const { abs, floor, max, min } = Math;
const at = (list, part) => sorted(list)[floor(list.length / part)];

// times between two changes of one wire
export function gaps(windows, wire) {
  return windows.flatMap((w) => w.wires[wire].slice(2).map(([t], i) => t - w.wires[wire][i + 1][0]));
}

// a clock has even steps, and pauses which are longer
export function regular(times) {
  if (times.length < 16) return false;
  const m = at(times, 3);
  const near = times.filter((t) => 0.75 * m - 1.5 <= t && t <= 1.25 * m + 1.5).length, far = times.filter((t) => t > 1.25 * m + 1.5).length;
  return near + far >= 0.998 * times.length && near > 6 * far;
}

// other wires move only while this one has another level than this, and pauses between differ more than when a first one of these moves
//
// no such pause is shorter than least
export function framing(windows, wire, others, level, slack, least = 0) {
  let held = 0;
  const rests = [], leads = [];
  for (const w of windows) {
    const edges = w.wires[wire], times = others.flatMap((o) => w.wires[o].slice(1).map(([t]) => t)).sort((a, b) => a - b);
    let i = 0;
    for (let n = 0; n < edges.length; n++) {
      const [t, v] = edges[n], last = n + 1 === edges.length, end = last ? w.end : edges[n + 1][0];
      const a = t + (n ? slack : -1), b = end - (last ? -1 : slack);
      while (i < times.length && times[i] < t - slack) i++;
      let inside = 0, first = null;
      for (; i < times.length && times[i] <= end + slack; i++) {
        if (times[i] >= end - slack && !last && v === level) break;
        if (a < times[i] && times[i] < b) [inside, first] = [inside + 1, first ?? times[i]];
      }
      if (v === level && inside) return 0;
      if (!n || last) continue;
      if (v === level) rests.push(end - t);
      else {
        if (inside < 2) return 0;
        held++;
        leads.push(first - t);
      }
    }
  }
  if (rests.length > 7) {
    const long = max(...rests), short = min(...rests);
    if (long >= 1.2 * short && !leads.length) throw new Error("nothing to compare");
    if (long < 1.2 * short || max(...leads) - min(...leads) > 2 * (long - short) + 10 * slack) return 0;
  }
  return rests.length && at(rests, 2) < least ? 0 : held;
}

// which wire is what, data holds one or two wires in no order
export class Roles {
  constructor(windows) {
    this.windows = windows;
    const used = range(0, WIRES).filter((w) => windows.some((x) => x.wires[w].length > 1));
    if (!used.length || used.at(-1) !== used.length - 1) throw new Unknown("no wire moves, or one between others never does");
    this.count = used.length;
    this.steps = used.map((w) => gaps(windows, w));
    const busy = most(used, (w) => this.steps[w].length);
    this.clock = used.length > 1 && regular(this.steps[busy]) ? busy : null;
    this.share(used);
    if (this.clock !== null && this.data.some((w) => this.alone(w))) {
      this.clock = null; // a wire full of leads looks even as well
      this.share(used);
    }
    if (this.data.length < 1 || this.data.length > 2) {
      const sizes = windows.map((w) => w.clocks.length), cut = sizes.length > 1 && at(sizes, 2) > FULL - 9;
      throw new Unknown(cut ? "an exchange is longer than our tape" : "roles of wires stay open");
    }
  }

  // tells a select wire from data
  share(used) {
    const rest = used.filter((w) => w !== this.clock);
    [this.select, this.active] = [null, null];
    if (rest.length > 1) {
      let best = 0;
      const tick = this.clock !== null ? at(this.steps[this.clock], 3) : 0;
      for (const w of rest) {
        const others = used.filter((o) => o !== w), some = others.filter((o) => this.steps[o].length);
        const small = some.length ? min(...some.map((o) => at(this.steps[o], 20))) : 0;
        for (const level of [0, 1]) {
          const held = framing(this.windows, w, others, level, 0.4 * small, 1.5 * tick);
          if (held > best) [best, this.select, this.active] = [held, w, 1 - level];
        }
      }
    }
    this.data = rest.filter((w) => w !== this.select);
  }

  // does a wire move while its clock rests
  alone(wire) {
    const step = 2 * at(this.steps[this.clock], 3);
    let far = 0, every = 0;
    for (const w of this.windows) {
      const ticks = w.wires[this.clock].slice(1).map(([t]) => t);
      for (const [t] of w.wires[wire].slice(1)) {
        const i = bisect(ticks, t);
        every++;
        far += ticks.slice(max(i - 1, 0), i + 1).every((x) => abs(x - t) > step);
      }
    }
    return 2 * far > every;
  }
}
