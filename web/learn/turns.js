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

// requests and answers take turns on one wire
function alternate(rows) {
  const [chance, ways] = oneSided(rows), rests = waits(rows);
  if (chance < 1e-5 && ways[0].length > sum(rows.map((r) => r.length)) / 3) return ways; // short rows do not tell which one comes first
  const out = [], sure = parted(rests) || 0, got = byRest(rows, sure || jump(rests.flat(), rows[0][0].unit));
  if (got.length) out.push(got);
  const limit = sure ? null : parted(rows.map((row) => row.map((f) => f.units)));
  // a longest rest stands in front of a request
  const turns = rows.map((row, i) => [row, Number(rests[i].length > 2 && max(...every(rests[i], 0)) > max(...every(rests[i], 1)))]);
  const speeds = [0, 1].map((k) => turns.flatMap(([row, late]) => every(row, late + k)).filter((f) => f.units > 11).map((f) => f.unit));
  if (limit === null && speeds.every((s) => s.length)) {
    const [ask, say] = speeds.map(middle), apart = abs(ask - say);
    if (apart > 0.004 * ask) { // two clocks tell both sides apart
      const near = (f, unit) => abs(f.unit - unit) < apart / 2;
      for (const [x, y] of [[ask, say], [say, ask]]) out.push(rows.flatMap(next).filter(([a, b]) => near(a, x) && near(b, y)));
      return out;
    }
  }
  if (limit !== null) { // frames of one side are longer
    for (const long of [false, true]) out.push(rows.flatMap(next).filter(([a, b]) => a.units <= limit === long && b.units <= limit !== long));
  }
  if (!sure || rests.some((some) => next(some).some(([a, b]) => a <= sure === b <= sure))) {
    for (const k of [0, 1]) out.push(turns.flatMap(([row, late]) => every(next(row), late ^ k)));
  }
  return out;
}

// a limit which tells two kinds of numbers apart as these take turns in each row, null if there is none
function parted(rows) {
  const all = sorted(rows.flat()), pairs = rows.flatMap(next), n = all.length;
  if (pairs.length < 6) return null;
  const limits = range(floor(n / 4), min(floor(n * 3 / 4) + 1, n), 1 + floor(n / 100)).map((i) => all[i]);
  const [wrong, limit] = least(limits.map((x) => [pairs.filter(([a, b]) => a <= x === b <= x).length, x]));
  return wrong > 0.2 * pairs.length ? null : limit;
}

// a limit with no rest near it, as a pause is far longer than a wait for an answer, 0 if there is none
function jump(rests, unit) {
  const all = sorted(rests), few = floor(all.length / 8) + 1, low = all.slice(few), high = all.slice(few + 1, -few);
  if (!low.length || !high.length) return 0;
  const [times, limit] = most(high.map((b, i) => [b / max(low[i], unit), low[i]]));
  return times > 2.5 ? limit + unit / 100 : 0;
}

// rests between frames, for each row
const waits = (rows) => rows.map((row) => next(row).map(([a, b]) => b.start - a.end));

// rests of two kinds take turns, those below a limit stand in front of an answer
function byRest(rows, limit) {
  const out = [];
  if (limit) waits(rows).forEach((gone, r) => gone.forEach((rest, i) => {
    const long = (k) => k < 0 || k === gone.length || gone[k] > limit;
    if (rest <= limit && long(i - 1) && long(i + 1)) out.push([rows[r][i], rows[r][i + 1]]);
  }));
  return out;
}

// goes through all frames once more, now it is known how these look, returns pairs and how many frames do not suit
//
// known tells of some frames if these are requests, 0, or answers, 1
export function again(rows, two, ask, say, known) {
  const pairs = [];
  let odd = 0;
  for (const row of rows) {
    for (let i = 0; i < row.length; i++) {
      const v = known.get(row[i]) !== 1 ? ask(row[i]) : null;
      if (v === null) odd += known.get(row[i]) !== 1;
      else if (!two) pairs.push([row[i], null]);
      else if (i + 1 < row.length && known.get(row[i + 1]) !== 0 && say(row[i + 1], v)) pairs.push([row[i], row[++i]]);
    }
  }
  return [pairs, odd];
}

// clocks of a unit, long frames tell more
export function pace(frames) {
  const all = sum(frames.map((f) => square(f.units)));
  if (!all) throw new Error("no frame has a length");
  return sum(frames.map((f) => f.unit * square(f.units))) / all;
}

// a shortest pause, where what is much shorter than usual was none, as long as this is rare
function shortest(rests) {
  const all = sorted(rests);
  return first(all, (r) => r > 0.7 * all[floor(all.length / 16)]);
}

// bits which pass at least between two exchanges
export function quiet(rests) {
  if (!rests.length) return 16;
  const least = shortest(rests), more = least < 8 ? 0.3 : min(0.3 + 0.03 * least, 1.3); // edges stray, and a longer pause does no harm
  return max(1, trunc(rests.length > 5 ? least + more : min(least + 0.3, 48)));
}

// times of an exchange, bit holds units of a bit
export class Numbers {
  constructor(roles, pairs, bit) {
    const asks = pairs.map(([q]) => q), says = pairs.map(([, a]) => a).filter(Boolean);
    const ask = bit * pace(asks), say = says.length ? bit * pace(says) : ask;
    this.rate = round(2 * CLK / (ask + say));
    const apart = abs(ask - say) / (ask + say) * 100 + 0.05;
    [this.error, this.least] = [max(0.1, says.length ? apart : 1.05), max(0.1, apart - 0.06)]; // in percent, and as little as we heard
    const ends = new Map(pairs.map(([q, a]) => [q, (a ?? q).end])), starts = new Map(asks.map((q) => [q, q.start]));
    this.select = [];
    if (roles.select !== null) {
      const leads = [], lags = [];
      for (const [inside, on, off] of framed(roles, [...asks, ...says])) {
        const q = inside[0];
        if (!q || !starts.has(q)) continue;
        leads.push((q.start - on) / ask);
        lags.push((off - inside.at(-1).end) / ask);
        starts.set(q, on);
        ends.set(q, off);
      }
      if (!leads.length) throw new Unknown("a select wire never frames a whole exchange");
      const [lead, lag] = [leads, lags].map((x) => max(0, trunc(middle(x) + 0.7))); // half a bit more is no harm
      this.select = [`select  ${roles.active ? "high" : "low"} ${lead} ${lag}`];
    }
    const rests = [], wires = roles.select === null ? roles.data : [roles.select];
    const stray = 0.7 * max(ask, pace(asks)); // units may be finer than what an edge strays
    for (const q of asks) { // until a next exchange starts, maybe one we did not hear as a whole
      const end = ends.get(q), later = wires.map((d) => q.window.wires[d][before(q.window.wires[d], end + stray, true)]).filter(Boolean);
      if (later.length) rests.push((min(...later.map(([t]) => t)) - end) / ask);
    }
    this.gap = quiet(rests);
    this.short = rests.length ? shortest(rests) * ask * this.rate / CLK : 0; // a shortest pause we heard, and how many could have been this short
    this.many = rests.length ? min(rests.filter((r) => r < 2 * shortest(rests)).length, rests.length / 2) : 0; // a host may be slow at any time
    this.soon = this.first = this.late = this.last = this.safe = null;
    if (says.length) { // an answer may come earlier and later than any we heard
      const waits = pairs.map(([q, a]) => (a.start - q.end) / say), low = min(...waits), high = max(...waits);
      if (high - low < 0.5) throw new Unknown("an answer always comes after one time"); // nobody hits a place so well with a clock of its own
      const more = (high - low) * 10 / waits.length + 0.4;
      [this.first, this.last] = [trunc(low + 0.25), trunc(high + 0.8)];
      this.soon = min(max(Number(low > 0.7), trunc(low - more)), this.first);
      this.late = trunc(high + more) + 1;
      this.low = [low, low - 3 * (high - low) / waits.length];
      this.safe = 0.1 * low + 0.9 * high; // a last answer may look late since ends of long frames stray
    }
  }

  // how likely a next pause suits our controller, which rests own bits, and our device, which needs other
  //
  // a pause lasts up to twice as long as it has to be, so it may have to be shorter than all we heard
  fair(own, other) {
    const below = (bits) => (bits < this.short ? max(2 - this.short / max(bits, 0.1), 0) ** this.many : 1);
    return below(own + 0.2) * (1 - below(other + 0.1));
  }

  // may an answer come earlier than we say
  get tight() {
    return this.soon !== null && this.soon > this.low[1];
  }

  // did an answer come earlier than we say
  get missed() {
    return this.soon !== null && this.soon > this.low[0] + 0.3;
  }

  lines() {
    return [`rate    ${this.rate} ${fixed(this.error, 2)}%`, ...this.select, `gap     ${this.gap}`];
  }
}
