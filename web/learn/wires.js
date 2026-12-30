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
    if (long < 1.2 * short || max(...leads) - min(...leads) > 2 * (long - short) + 10 * slack) return 0;
  }
  return rests.length && at(rests, 2) < least ? 0 : held;
}
