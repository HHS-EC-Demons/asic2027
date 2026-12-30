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
