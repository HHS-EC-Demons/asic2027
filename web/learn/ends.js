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

// yields rows of requests and answers with all their bits, and which exchanges these are, likely ones first
export function* lengths(asks, says, low, fill) {
  const sides = says?.length ? [asks, says] : [asks], n = asks.length;
  let out = [], fields = null;
  for (const late of product(...sides.map((s) => (s.some((f) => f.ways.length > 1) ? [false, true] : [false])))) {
    const some = sides.map((s, i) => (late[i] ? s.map((f) => f.late()) : s)), got = []; // a check may always end a line at rest
    for (const lost of [0, floor(n / 12)]) { // now and then two frames looked like one
      const flat = some.map((s) => alike(s, lost));
      if (flat.every((x) => x[0])) {
        const bad = union(flat.map((x) => x[2]));
        got.push([sum(flat.map((x) => x[1])) + 4 * bad.size / n, Array(n).fill(0), flat.map((x) => x[0]), bad, null]);
        if (got.at(-1)[0] < 1.6 * sides.length) break;
      }
      got.push(...counted(some, flat, low, lost, fill, fields));
      if (got.length && min(...got.map((o) => o[0])) < 4 * sides.length) break;
    }
    fields ??= got.map((o) => o[4]).filter(Boolean); // a count stands at one place in all of these
    out.push(...got.map((o) => [o[0] + sum(late) / 100, ...o.slice(1, 4), some]));
  }
  out = sorted(out, (o) => o[0]);
  const seen = [];
  for (const [, counts, sizes, bad, some] of out) {
    const all = range(0, n).filter((i) => !bad.has(i)), odd = broken(some, counts, sizes, all), keep = all.filter((i) => !odd.has(i));
    const rows = sizes.map(([base, each], s) => keep.map((i) => some[s][i].of(base + each * counts[i], fill)));
    if (!seen.some((x) => same(x, rows))) {
      seen.push(rows);
      yield [rows, keep];
    }
    if (seen.length === 3 + floor(out.length / 4)) return;
  }
}

// do more than a few frames have lengths which are nowhere near what a count tells
function far(totals, counts, i, each, lost) {
  let n = 0;
  for (let e = 0; e < totals.length; e++) if (abs(totals[e] - totals[i] - (counts[e] - counts[i]) * each) > 40 && ++n > lost) return true;
  return false;
}

// counts which tell how long frames are, fields are bits and places worth a try, all if null
function counted(sides, flat, low, lost, fill, fields = null) {
  const [asks] = sides, all = asks.length, out = [];
  const totals = asks.map((_, e) => sum(sides.map((s) => s[e].least))), order = sorted(range(0, all), (e) => totals[e]);
  const n = flat[0][0] ? flat[0][0][0] : min(...asks.map((f) => f.most), min(...asks.map((f) => f.least)) + 8);
  const i = order[floor(all / 8)], j = order.at(-1 - lost); // a few frames may have lost their end
  const rows = asks.map((f) => numbers((f.text + fill.repeat(MOST)).slice(0, n).padStart(low ? 0 : n, "0"), n, low)); // a last bit of a count may look like rest
  const usual = order.slice(lost, all - lost), mean = sum(usual.map((e) => totals[e])) / usual.length;
  const apart = Array(all).fill(0); // how far lengths are from a mean, without odd frames
  for (const e of usual) apart[e] = totals[e] - mean;
  const stray = sum(apart.map((x) => x * x)), ups = totals[j] - totals[i], parts = sides.map(weights);
  for (const [bits, at] of fields ?? range(1, 9).flatMap((b) => range(0, n - b + 1).map((at) => [b, at]))) {
    if (!low && at + bits > n) continue;
    const up = rows[j](at, bits) - rows[i](at, bits);
    if (up <= 0 || (ups - 16) / up > 2 * WIDE + 2 || (ups + 16) / up < 1) continue;
    const counts = rows.map((r) => r(at, bits)), middle = counts[floor(all / 2)];
    if (counts.filter((c) => c === middle).length > 0.95 * all) continue; // a few odd frames are no count
    const both = sum(counts.map((c, e) => c * apart[e])), total = sum(counts); // lengths have to go with a count
    if (both <= 0 || both * both < 0.15 * stray * (sum(counts.map((c) => c * c)) - total * total / all)) continue;
    const top = highest(range(0, all).filter((e) => counts[e] === counts[i] && totals[e] <= totals[j]), (e) => totals[e]); // least of a frame stays unseen here
    if (far(totals, counts, top, (totals[j] - totals[top]) / up, lost)) continue;
    const ways = sides.map((s, k) => {
      const [one, plain, odd] = flat[k], d = s[j].least - s[top].least, over = s[top].least > 7 ? 12 : 24; // a frame without words may be nearly all rest
      const some = grown(s, parts[k], counts, max(0, ceil((d - over) / up)), min(WIDE + 1, max(0, floor((d + 12) / up))), lost, 4 - sides.length);
      const [got, more] = some[0];
      return one && plain <= more + (got && got[1] > 2 ? 0.5 : 2.5) ? [[one, plain, odd]] : some; // words of a bit or two are chance
    });
    for (const some of product(...ways)) {
      const sizes = some.map((x) => x[0]), slack = sum(some.map((x) => x[1])), bad = union(some.map((x) => x[2]));
      if (!sizes.every(Boolean) || slack >= 3 * sides.length || !sizes.some((s) => s[1])) continue;
      out.push([slack + 0.5 + bits / 1000 + 4 * bad.size / all, counts, sizes, bad, [bits, at]]);
    }
  }
  return out;
}
