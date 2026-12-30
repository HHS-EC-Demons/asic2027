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

// first edges behind a frame far shorter than others, as a lead and zeros behind it make one longer rest
function stubs(talk, frames, most) {
  const out = new Set();
  if (!frames.length) return out;
  const usual = sorted(frames.map((f) => f.units))[floor(frames.length / 8)], head = common(frames.map((f) => filled(f.bits)), floor(frames.length / 4));
  for (const row of chains(frames)) {
    row.slice(1).forEach((b, i) => {
      const a = row[i];
      if (a.wire !== b.wire || b.start - a.end >= (most + 0.5) * talk.unit) return;
      if (3 * a.units < usual || head.length > 5 && a.units <= head.length && !filled(b.bits).startsWith(head)) out.add(b.first);
    });
  }
  return out;
}

// fits lines through any stretch of edges at once
class Sums {
  constructor(times, places, unit) {
    this.sums = [[0, 0, 0, 0, 0]];
    times.forEach((clock, i) => {
      const p = places[i], t = (clock - times[0]) / unit - p, [a, b, c, d, e] = this.sums[i]; // what a clock is off, in units
      this.sums.push([a + t, b + p, c + t * t, d + p * p, e + t * p]);
    });
  }

  // squares of what edges i to j stray from a best line, or from one with this pace
  miss(i, j, pace = null) {
    const a = this.sums[i], [t, p, ...squares] = this.sums[j].map((x, k) => x - a[k]), n = j - i;
    const tt = squares[0] - t * t / n, pp = squares[1] - p * p / n, tp = squares[2] - t * p / n;
    if (pace === null) return pp > 0 ? tt - tp * tp / pp : 0;
    return tt - 2 * pace * tp + pace * pace * pp;
  }
}

// looks for a place where an answer follows its request, returns how much better two lines are, and an edge or null
function halves(times, places, unit, paces) {
  const n = times.length, sums = new Sums(times, places, unit), [ask, say] = paces ?? [null, null], ways = [];
  for (let i = 4; i < n - 3; i += 2) if (times[i] - times[i - 1] > 0.8 * unit) ways.push([sums.miss(0, i, ask) + sums.miss(i, n, say), i]);
  if (!ways.length) return [0, null];
  ways.sort(order);
  const clear = ways.length === 1 || ways[1][0] - ways[0][0] > 0.05;
  return [sums.miss(0, n) - ways[0][0], clear ? ways[0][1] : null];
}

// frames with a rest of at most most units inside, bits are levels, 1 where a line is not at rest
export function cut(talk, most, joined = new Set()) {
  const rows = [], u = talk.unit, out = [];
  for (const [d, w, times, after] of talk.bursts(most + 0.5, joined)) {
    const places = [0];
    for (let i = 1; i < times.length; i++) places.push(places[i - 1] + max(1, round((times[i] - times[i - 1]) / u)));
    rows.push([d, w, times, places, after]);
  }
  // on one wire an answer may follow its request so soon, and then both look like one frame
  const parts = talk.roles.data.length === 1 ? split(rows, u) : rows.map((row) => [[0, row[2].length]]);
  rows.forEach(([d, w, times, places, after], n) => {
    for (const [a, b] of parts[n]) {
      const got = fit(times.slice(a, b), places.slice(a, b));
      if (!got || got[2] >= STRAY + 40 / u) continue;
      const f = new Frame(d, w, got[0] + got[1] * places[a], got[1], places[b - 1] - places[a], drawn(places.slice(a, b)), MOST, b < times.length ? times[b] : after);
      f.first = times[a];
      out.push(f);
    }
  });
  return out;
}

// levels of a frame up to a length, a line rests behind it
export const filled = (bits, n = 64) => bits.padEnd(n, "0");

// a level for each unit
export function drawn(places) {
  let out = "";
  for (let i = 1; i < places.length; i++) out += (i % 2 ? "1" : "0").repeat(places[i] - places[i - 1]);
  return out;
}

// edges of each frame, two frames where a line at one pace does not go through all edges
function split(rows, u) {
  const units = [[], []], edges = rows.map((row) => row[3]);
  for (const [, , times, places] of rows) {
    const [gain, i] = halves(times, places, u, null);
    if (!(gain > 0.15 && i && i > 5 && times.length - i > 5)) continue;
    [[0, i], [i, times.length]].forEach(([a, b], side) => {
      const f = fit(times.slice(a, b), places.slice(a, b));
      units[side].push([f[1] / u - 1, places[b - 1] - places[a]]);
    });
  }
  const paces = units[0].length > 3 ? units.map((side) => sum(side.map(([x, n]) => x * n * n)) / sum(side.map(([, n]) => n * n))) : null;
  const out = rows.map(([, , times, places]) => {
    const [gain, i] = paces ? halves(times, places, u, paces) : [0, null];
    if (gain > 0.08) return i ? [[0, i], [i, times.length]] : [];
    return [[0, times.length]];
  });
  const pieces = () => out.flatMap((parts, n) => parts.map(([a, b]) => drawn(edges[n].slice(a, b))));
  const head = common(pieces()), asks = out.flatMap((parts, n) => (parts.length === 2 ? [edges[n][parts[0][1] - 1]] : []));
  if (head.length > 9 || head.length > 5 && asks.length > 5) { // both start alike, which shows where an answer starts
    const more = new Map(), low = min(...asks) - 2, high = max(...asks) + 2;
    edges.forEach((places, n) => {
      if (out[n].length === 2) return;
      const bits = drawn(places);
      const at = range(2, places.length - 1, 2).filter((i) => places[i - 1] >= head.length && bits.startsWith(head, places[i]))
        .filter((i) => asks.length < 6 || low < places[i - 1] && places[i - 1] < high);
      if (at.length === 1) more.set(n, [[0, at[0]], [at[0], places.length]]);
    });
    const chance = sum(edges.map((places) => places.at(-1))) / 2 ** head.length; // words of an answer may look like a head now and then
    if (more.size > max(2 + 2 * chance, rows.length / 40)) for (const [n, parts] of more) out[n] = parts;
  }
  const left = new Map(out.flatMap((parts, n) => (parts.length === 2 ? [] : [[n, drawn(edges[n])]])));
  for (const [answer, some] of usual(tally(pieces()), 2)) { // an answer which never changes shows where it starts
    if (some < max(6, rows.length / 8)) break;
    const ends = [...left].filter(([, bits]) => bits.endsWith(`0${answer}`)).map(([n]) => n);
    const others = sorted([...left].filter(([n]) => !ends.includes(n)).map(([, bits]) => bits.length));
    const limit = others.length ? others[floor(others.length * 19 / 20)] : answer.length, long = ends.filter((n) => left.get(n).length > limit);
    if (long.length <= 2 + rows.length * 4 / 2 ** answer.length) continue;
    for (const n of long) {
      const i = edges[n].indexOf(left.get(n).length - answer.length);
      out[n] = [[0, i], [i, edges[n].length]];
    }
    break;
  }
  return like(rows, out, u);
}

// splits what looks like two frames of one length each, as others which were split by speed or by a long wait show both lengths
function like(rows, out, u) {
  const long = (row) => row[3].at(-1);
  const two = rows.flatMap((row, n) => (out[n].length === 2 ? [[row[3][out[n][0][1] - 1], long(row) - row[3][out[n][1][0]]]] : []));
  const left = range(0, out.length).filter((n) => out[n].length !== 2);
  let groups = [two];
  if (two.length < 6 && left.length > 7) {
    const sizes = sorted(left.map((n) => long(rows[n]))), few = floor(sizes.length / 8), spans = [[sizes[few], sizes.at(-1 - few)]];
    for (let i = few; i + 1 < sizes.length; i++) if (sizes[i + 1] > 1.4 * sizes[i] && 1.4 * sizes[i] > 14) spans.push([sizes[i + 1], sizes.at(-1)]);
    groups = spans.map(([low, high]) => rows.slice(1).flatMap((b, i) => {
      const a = rows[i], both = (b[2][0] - a[2][0]) / u + long(b);
      return a[0] === b[0] && a[1] === b[1] && low - 2 <= both && both <= high + 2 ? [[long(a), long(b)]] : [];
    }));
  }
  for (const two of groups) {
    const more = two.length > 1 ? apart(rows, left, two) : null;
    if (!more?.size) continue;
    for (const [n, parts] of more) out[n] = parts;
    break;
  }
  return out;
}

// cuts frames which are as long as two others with a wait between, null if this holds for few or if lengths of these others differ a lot
function apart(rows, left, two) {
  const [[a, b], [c, d]] = [0, 1].map((k) => {
    const x = sorted(two.map((t) => t[k])), few = floor(x.length / 16);
    return [x[few], x.at(-1 - few)];
  });
  if (b - a > 9 || d - c > 9) return null; // with a count nobody knows where a request ends
  const more = new Map();
  let long = 0;
  for (const n of left) {
    const places = rows[n][3], all = places.at(-1), at = [];
    if (all < max(b, d) + 2) continue;
    long++;
    for (let i = 2; i < places.length - 1; i += 2) {
      const ask = places[i - 1], say = all - places[i];
      if (a - 6 <= ask && ask <= b + 1 && c - 6 <= say && say <= d + 1) at.push([ask - places[i], i]);
    }
    at.sort(order);
    if (at.length === 1 || at.length && at[0][0] < at[1][0] - 1) more.set(n, [[0, at[0][1]], [at[0][1], places.length]]); // a wait is longer than other rests
  }
  return more.size > 0.6 * long ? more : null;
}

// bits of a longest run behind a lead in each row, shortest first, runs of zeros only unless same
export function longest(rows, start, same) {
  return sorted(rows.map((row) => {
    let most = 0, run = 0;
    for (let i = start; i < row.length; i++) {
      run = i > start && row[i] === row[i - 1] ? run + 1 : 1;
      if (run > most && (same || row[i] === "0")) most = run;
    }
    return most;
  }));
}

// data bits behind a lead without stuffed ones, a run at an end and its bit, or null if a stuffed bit is missing
export function taken(bits, start, most, same) {
  let out = "", run = 0, last = "";
  for (let i = start; i < bits.length; i++) {
    const b = bits[i];
    [run, last] = [b === last ? run + 1 : 1, b];
    out += b;
    if (run !== most || !same && b !== "0") continue;
    if (++i === bits.length) return [out, run, last];
    if (bits[i] === b) return null;
    [run, last] = [1, bits[i]];
  }
  return [out, run, last];
}

const KNOWN = new Map(); // frames as Loose and levels as flips, both asked for many times

function kept(key, make) {
  if (!KNOWN.has(key)) KNOWN.set(key, make());
  return KNOWN.get(key);
}

export const forget = () => KNOWN.clear();

// a frame as Loose, same for code plain with levels as bits, otherwise bits are 1 where a level flips
export const loose = (bits, start, most, same) => kept(`${bits} ${start} ${most} ${same}`, () => {
  if (same) {
    const got = most ? taken(bits, start, most, true) : [bits.slice(start), 0, ""];
    if (!got) return null;
    const [data, run, last] = got;
    if (!most) return new Loose([[data, MOST]]);
    return new Loose([[data, most - 1 - (run === most ? 1 : last === "0" ? run : 0)]]); // behind a whole run a stuffed bit follows and looks like rest
  }
  const back = count(bits) % 2 === 0; // a frame within its lead is back at rest and has no edge at its end
  if (!most) return new Loose(back ? [[bits.slice(start), MOST]] : [[bits.slice(start), 0], [`${bits.slice(start)}1`, MOST]]);
  const got = taken(bits, start, most, false);
  if (got && back) return new Loose([[got[0], most - 1 - (got[2] === "0" ? got[1] : 0)]]);
  const more = taken(`${bits}1`, start, most, false);
  if (!got || !more) return null;
  const ways = [[more[0], most - 1]];
  if (got[1] !== most || got[2] !== "0") ways.unshift([got[0], 0]); // an edge back to rest is no bit
  return new Loose(ways);
});

// 1 where a level differs from one before it
export const flips = (levels) => kept(levels, () => {
  let out = "";
  for (let i = 0; i < levels.length; i++) out += levels[i] === (levels[i - 1] ?? "0") ? "0" : "1";
  return out;
});

// bits all of these start with, up to a few which do not
export function common(rows, lost = floor(rows.length / 12)) {
  const few = floor(rows.length / 40) + 1;
  let left = rows, head = "";
  for (;;) {
    const n = head.length, ones = left.filter((r) => r[n] === "1").length, b = 2 * ones > left.length ? "1" : "0";
    const same = left.filter((r) => r[n] === b);
    if (same.length < max(rows.length - lost, 1) || n > 7 && left.length - same.length > few) return head; // odd frames differ in many places
    [left, head] = [same, head + b];
  }
}

// at how many places of a frame a run of most bits ends, by chance a longest run comes at few
//
// a longer run at rest would have cut a frame in two, so runs at another level count twice, and one word may come at many places
function places(rows, start, same, most) {
  const out = [new Set(), new Set()], near = [new Set(), new Set()];
  for (const row of rows) {
    let run = 0, last = "", level = count(row.slice(0, start)) % 2;
    for (let i = start; i < row.length; i++) {
      [run, last] = [row[i] === last ? run + 1 : 1, row[i]];
      level = same ? Number(last) : level ^ last;
      if (run !== most || !same && last !== "0") continue;
      out[level].add(i);
      near[level].add(row.slice(max(i - most - 2, 0), i + 5));
    }
  }
  return min(...[out, near].map(([a, b]) => min(new Set([...a, ...b]).size, 2 * b.size + 1)));
}

// a length of a lead and how many bits a stuffed one follows, 0 for none, likely ones first
//
// stuffing counts from an end of a lead, so a last run of it may belong to data
export function stuffings(head, rows, same) {
  const every = sorted(rows.map((r) => r.length)), long = every.filter((n) => n >= head.length);
  const sizes = long.length ? long : every.length ? every : [0], n = min(head.length, 64, max(sizes[floor(sizes.length / 4)] - 3, 1)); // a frame may be little more than a lead
  if (n < 1) return [];
  const ends = [];
  for (const start of new Set([min(head.length, 64), n])) { // last bits of a frame may look like rest, so some frames seem short
    ends.push(start);
    while ((same || head[start - 1] === "0") && ends.at(-1) > 1 && head[ends.at(-1) - 1] === head[start - 1]) ends.push(ends.at(-1) - 1);
  }
  const out = [];
  let odd = false;
  for (const start of ends) {
    const runs = longest(rows, start, same), k = runs.at(-1), less = runs.at(-1 - floor(rows.length / 25));
    if (2 <= k && k <= 16) out.push([places(rows, start, same, k), start, k]);
    if (less < 2 || less >= k) continue; // two frames may look like one, a bit of noise is no reason either
    const got = places(rows, start, same, less), end = runs.filter((r) => r === less).length, more = runs.filter((r) => r > less).length;
    if (got <= 16 || got <= 3 * places(rows, start, same, less + 1) || end - more <= 3 * sqrt(end + more)) continue; // by chance half of all runs go on
    out.push([got, start, less]);
    odd = true;
  }
  const sure = max(0, ...out.map((o) => o[0]));
  const best = sorted(out, (o) => [-o[0] - 3 * (o[1] === ends[0]), -o[1]]); // a bit or two more fit by chance, and most leads end where bits begin to move
  const got = best.filter(([p]) => 3 * p + 3 > sure).map(([, start, k]) => [start, k]), short = every[floor(rows.length / 8)];
  const bare = [[short < n ? max(short - 1, 1) : n, 0]]; // an answer may end within what all frames have in common
  if (sure > 16 && !odd) return got;
  return sure < 4 ? [...bare, ...got] : [...got, ...bare];
}

// bits on a wire behind a lead with stuffed ones
export function length(bits, most, same, zero) {
  let run = 0, last = "", n = 0;
  for (const b of bits) {
    [run, last, n] = [b === last ? run + 1 : 1, b, n + 1];
    if (run === most && (same || b === zero)) [run, last, n] = [1, b === "1" ? "0" : "1", n + 1];
  }
  return n;
}
