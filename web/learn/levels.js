// frames of codes plain and flip, where a level may last for any number of bits, a port of learn/levels.py
import { Loose, MOST } from "./ends.js";
import { common as usual, count, order, range, round, sorted, sum, tally } from "./python.js";
import { fit, Frame, STRAY } from "./timed.js";
import { chains } from "./turns.js";

const { abs, floor, max, min, sqrt } = Math;

// units a longest rest within a frame may have
function inside(talk) {
  const u = talk.unit, marks = tally(talk.marks.map((m) => round(m / u)));
  const near = sorted(talk.spaces.filter((s) => s < 40 * u).map((s) => s / u));
  const all = tally(near.map(round)), some = tally(near.filter((x) => abs(x - round(x)) < 0.25).map(round));
  const rests = (n) => all.get(n) ?? 0, whole = (n) => some.get(n) ?? 0;
  const longest = max(...[...marks].filter(([k, v]) => v > 1 || k < 4).map(([k]) => k));
  const out = [longest, longest + 1]; // a pause between frames is no multiple of a unit, so half of these would be whole
  out.push(...sorted(all.keys()).filter((n) => 2 * whole(n) - rests(n) > 3 * sqrt(rests(n)) + (n <= longest ? 0 : 3)).slice(-1));
  let best = [0, 0, 0], more = 0, every = 0;
  for (let n = longest + 1; n < 40; n++) { // a few of each length tell as much as many of one
    [more, every] = [more + 2 * whole(n) - rests(n), every + rests(n)];
    if (more - best[0] > 3 * sqrt(every - best[1]) + 3) best = [more, every, n];
  }
  if (best[2] > 0) out.push(best[2]);
  out.push(...range(2, longest).filter((n) => rests(n) > 7 && rests(n + 1) < 0.2 * rests(n)).slice(-1)); // stuffed bits end a run
  const last = near.find((a, i) => a > longest + 0.5 && (near[i + 1] ?? 40) > 1.3 * a + 1); // no rest is a little longer, so all of these belong to frames
  if (last !== undefined) out.push(round(last));
  return sorted(new Set(out));
}

// frames for each longest rest worth a try, best ones first, all frames should start alike
export function cuts(talk) {
  const every = new Map(), likely = inside(talk);
  for (const n of [...likely, ...range(likely[0] + 2, likely[0] + 7).filter((n) => !likely.includes(n))]) {
    let frames = cut(talk, n);
    const head = common(frames.map((f) => filled(f.bits))).slice(0, 64);
    if (!likely.includes(n) && head.length < 6) continue; // a short lead tells nothing about a cut
    const odd = stubs(talk, frames, 2 * n + 1);
    if (head.length > 5) for (const f of frames) if (!filled(f.bits).startsWith(head)) odd.add(f.first); // what starts in another way belongs to a frame before it
    if (odd.size) frames = cut(talk, n, odd);
    if (frames.length > 11) every.set(frames.map((f) => `${f.start} ${f.units}`).join(), frames);
  }
  const good = [...every.values()].map((frames) => {
    const head = common(frames.map((f) => filled(f.bits))).slice(0, 64), some = frames.filter((f) => filled(f.bits).startsWith(head)).length;
    return [(2 * some / frames.length - 1) * head.length * sqrt(frames.length), frames];
  });
  const best = sorted(good, (g) => -g[0]);
  return best.filter(([n]) => 2 * n > best[0][0]).map((g) => g[1]).slice(0, 3);
}
