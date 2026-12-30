// tells which frame is a request and which one is its answer, a port of learn/turns.py
import { first, fixed, least, most, range, round, same, sorted, sum, tally } from "./python.js";
import { Unknown } from "./rule.js";
import { before } from "./tape.js";

export const CLK = 60e6;

const { abs, floor, max, min, trunc } = Math;
const square = (x) => x * x;
const every = (list, from) => list.filter((_, i) => i >= from && (i - from) % 2 === 0); // each second one
const next = (row) => row.slice(1).map((b, i) => [row[i], b]); // each one with its next one

export const middle = (values) => sorted(values)[floor(values.length / 2)];

// frames which follow each other without a lost one
export function chains(frames) {
  const out = [];
  for (const f of sorted(frames, (f) => [f.window.start, f.start])) {
    const last = out.at(-1)?.at(-1);
    if (last && last.window === f.window && abs(last.after - f.start) < 2.5 * f.unit) out.at(-1).push(f);
    else out.push([f]);
  }
  return out;
}

// a select wire is active during one exchange, returns frames of each
export function framed(roles, frames) {
  const out = [];
  for (const w of roles.windows) {
    for (const [[a, v], [b]] of next(w.wires[roles.select].slice(1))) {
      if (v !== roles.active) continue;
      const inside = frames.filter((f) => f.window === w && f.start > a - f.unit && f.end < b + f.unit);
      out.push([sorted(inside, (f) => f.start), a, b]);
    }
  }
  return out;
}

// clock of a next change on any data wire behind each frame
function nextEdges(roles, frames) {
  if (roles.data.length !== 2) return;
  for (const f of frames) {
    const other = f.window.wires[roles.data[Number(f.wire === roles.data[0])]], later = other.slice(1).find(([t]) => t > f.end - f.unit);
    if (later) f.after = min(f.after, later[0]);
  }
}

// ways to share frames out, each a list of requests with their answers, null for no answer, likely ones first
export function shares(roles, frames) {
  if (frames.length < 6) throw new Unknown(`only ${frames.length} frames were heard as a whole`);
  nextEdges(roles, frames);
  if (roles.select !== null) {
    const groups = framed(roles, frames).map(([g]) => g);
    let two = groups.filter((g) => g.length === 2);
    if (two.length < 0.5 * groups.filter((g) => g.length).length) return [groups.filter((g) => g.length === 1).map(([f]) => [f, null])];
    if (roles.data.length === 2) {
      const [ask] = most(sorted(tally(two.map((g) => g[0].wire))), (x) => x[1]); // a lower wire if both start as often
      two = two.filter(([q, a]) => q.wire === ask && ask !== a.wire);
    }
    return [two];
  }
  const rows = chains(frames);
  if (roles.data.length === 2) {
    const ways = [];
    for (const ask of roles.data) {
      const pairs = rows.flatMap(next).filter(([q, a]) => q.wire === ask && ask !== a.wire);
      if (pairs.length > 3) ways.push([max(...pairs.map(([q, a]) => a.start - q.end)), pairs]);
    }
    return sorted(ways, (w) => w[0]).map((w) => w[1]);
  }
  const out = [];
  for (const way of [rows, unglued(rows)].filter(Boolean).flatMap(alternate)) {
    if (way.length > 3 && !out.some((x) => same(x, way))) out.push(way);
  }
  const ways = sorted(out, longest); // a pause between exchanges is longer now and then
  return ways.length && takeTurns(rows) ? ways : [...ways, sorted(frames, (f) => f.start).map((f) => [f, null])];
}

// how long most answers take at most, in units
export function longest(way) {
  const rests = sorted(way.map(([q, a]) => (a.start - q.end) / q.unit));
  return rests[floor(rests.length * 9 / 10)];
}

// rows cut at frames which look like a request and its answer in one, as these would swap both behind it, null without such frames
function unglued(rows) {
  const sizes = sorted(rows.flat().map((f) => f.units)), low = sizes[floor(sizes.length / 10)], high = sizes.at(-1 - floor(sizes.length / 8));
  const out = [];
  for (const row of rows) {
    out.push([]);
    for (const f of row) {
      if (f.units > max(2 * low + 1, high + low / 2)) out.push([]);
      else out.at(-1).push(f);
    }
  }
  const some = out.filter((row) => row.length > 1);
  return some.length && some.length !== rows.length ? some : null;
}

// ways to pick k of n
const comb = (n, k) => range(0, k).reduce((out, i) => out * (n - i) / (i + 1), 1);

// do frames take turns for sure, by rests in front of them or by speed
function takeTurns(rows) {
  let chance = 1; // rests of one kind may look like two kinds which take turns
  for (const rests of waits(rows).filter((r) => r.length > 1)) {
    const [a, b] = [0, 1].map((k) => every(rests, k));
    if (max(...a) >= min(...b) && max(...b) >= min(...a)) {
      chance = 1;
      break;
    }
    chance *= 2 / comb(rests.length, floor(rests.length / 2));
  }
  if (chance < 1e-5 || oneSided(rows)[0] < 1e-5) return true;
  const row = most(rows, (r) => r.length);
  if (row.length < 12) return false;
  const speeds = [0, 1].map((k) => every(row, k).map((f) => f.unit)), [ma, mb] = speeds.map((s) => sum(s) / s.length);
  const stray = sum(speeds.map((s, k) => sum(s.map((x) => square(x - [ma, mb][k]))) / s.length / (s.length - 1)));
  return square(ma - mb) > 49 * stray + square(0.0003 * ma);
}

// how likely all longest rests of a row stand at even places only, or at odd ones only, if frames do not take turns
//
// returns pairs of frames as well, with these rests between two pairs, and within each pair
function oneSided(rows) {
  const ways = [[], []];
  let chance = 1;
  waits(rows).forEach((rests, r) => {
    const places = sorted(range(0, rests.length), (i) => -rests[i]), other = places.findIndex((i) => (i ^ places[0]) & 1);
    const alike = other < 0 ? places.length : other;
    chance /= 2 ** max(alike - 1, 0);
    if (alike > 4) ways.forEach((way, k) => way.push(...every(next(rows[r]), places[0] + k + 1 & 1)));
  });
  return [chance, ways];
}
