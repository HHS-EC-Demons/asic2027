// finds how long frames are if their last bits look like rest, a port of learn/ends.py
import { most as highest, order as compare, product, range, same, sorted, sum, tally } from "./python.js";
import { numbers, WIDE } from "./rule.js";

export const MOST = 80; // bits which may stay unseen at an end of a frame
const LONG = 14; // so many more than usual do not come by chance

const { abs, ceil, floor, max, min } = Math;
const union = (sets) => new Set(sets.flatMap((s) => [...s]));

// a frame with bits known for sure and some more which look like rest, in one or two ways
export class Loose {
  constructor(ways) {
    this.ways = ways; // known bits, how many more may follow
    this.spans = ways.map(([b, room]) => [b.length, b.length + room]);
    this.least = min(...this.spans.map((s) => s[0]));
    this.most = max(...this.spans.map((s) => s[1]));
    this.text = highest(ways, (w) => w[0].length)[0];
  }

  // a frame whose last edge is a bit, not only a way back to rest
  late() {
    return new Loose(this.ways.slice(-1));
  }

  turned() {
    return new Loose(this.ways.map(([bits, room]) => [bits.replace(/./g, (b) => 1 - b), room]));
  }

  of(n, fill) {
    for (const [bits, room] of this.ways) if (bits.length <= n && n <= bits.length + room) return bits.padEnd(n, fill);
    return null;
  }

  // how many bits may follow n bits and still look like rest
  spare(n) {
    return max(0, ...this.spans.filter(([a, b]) => a <= n && n <= b).map((s) => s[1] - n));
  }

  may(n) {
    for (const [a, b] of this.spans) if (a <= n && n <= b) return true;
    return false;
  }
}

// how much each frame counts, as frames which read alike tell a length only once
function weights(frames) {
  const seen = tally(frames.map((f) => f.text));
  return frames.map((f) => 1 / seen.get(f.text));
}

// frames which cannot be as long as size says, null if these are more than a few
function misfits(frames, lost, size) {
  const bad = new Set();
  for (let i = 0; i < frames.length; i++) if (!frames[i].may(size(i)) && bad.add(i).size > lost) return null;
  return bad;
}

// one length for all but a few, how many bits stay unseen on average, and which frames do not suit
function alike(frames, lost) {
  const sizes = sorted(frames.map((f) => f.least)).reverse();
  for (let n = sizes[min(lost, sizes.length - 1)]; n < sizes[0] + 8; n++) {
    const bad = misfits(frames, lost, () => n);
    if (bad) return [[n, 0], sum(frames.map((f, i) => (bad.has(i) ? 0 : n - f.least))) / frames.length, bad];
  }
  return [null, 1e9, new Set()];
}
