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

// a base and so many bits for each word, up to ways nearly as good ones if frames have only two or three lengths
function grown(frames, shares, counts, few, most, lost, ways = 2) {
  const best = new Map(), n = sum(shares), all = new Map(); // of all frames with one count, as only outermost ones matter
  frames.forEach((f, i) => {
    if (!all.has(counts[i])) all.set(counts[i], [[], []]);
    const [long, short] = all.get(counts[i]);
    long.push([f.least, shares[i]]);
    short.push(f.most);
  });
  const longest = [...all].flatMap(([c, [some]]) => sorted(some).slice(-lost - 1).map(([x, w]) => [c, x, w]));
  const shortest = [...all].flatMap(([c, [, some]]) => sorted(some).slice(0, lost + 1).map((x) => [c, x]));
  const every = sum(frames.map((f, i) => f.least * shares[i])), words = sum(counts.map((c, i) => c * shares[i])), rare = all.size < 4;
  let least = 1e9;
  for (let each = few; each <= most; each++) {
    const bases = longest.map(([c, x, w]) => [x - each * c, w]).sort(compare).slice(-lost - 1).reverse();
    const ends = shortest.map(([c, x]) => x - each * c).sort((a, b) => a - b).slice(0, lost + 1);
    if (bases.at(-1)[0] > ends.at(-1)) continue;
    for (const base of new Set(bases.map((b) => b[0]))) {
      const slack = base + (each * words - every + sum(bases.filter(([b]) => b > base).map(([b, w]) => (b - base) * w))) / n;
      if (slack >= (rare ? min(least + 1.5, best.get(each)?.[1] ?? 1e9) : least)) continue;
      const bad = misfits(frames, lost, (i) => base + each * counts[i]);
      if (!bad) continue;
      best.set(each, [[base, each], slack, bad]);
      least = min(least, slack);
    }
  }
  return best.size ? sorted(best.values(), (b) => b[1]).slice(0, rare ? ways : 1) : [[null, 1e9, new Set()]];
}

// a few frames which seem to end at rest far longer than chance allows, as a long rest inside looked like an end
function broken(sides, counts, sizes, keep) {
  const odd = new Set();
  sizes.forEach(([base, each], s) => {
    const rests = keep.map((i) => base + each * counts[i] - sides[s][i].least), usual = sorted(rests)[floor(rests.length / 2)];
    keep.forEach((i, k) => rests[k] > usual + LONG && odd.add(i));
  });
  return odd.size <= floor(keep.length / 7) ? odd : new Set();
}
