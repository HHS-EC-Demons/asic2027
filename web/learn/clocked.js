// bits of wires with a clock, and where a request ends and its answer starts, a port of learn/clocked.py
import { bisect, first as one, least as lowest, lgamma, round, sorted, sum } from "./python.js";
import { counted, Unknown } from "./rule.js";
import { quiet } from "./turns.js";

const CLK = 60e6;
const FEW = 6; // exchanges we need at least
const PAUSE = 1.6; // a clock rests if nothing moves for so many half periods
const PARTS = 10; // a longest delay behind an edge of a clock is cut into so many, to compare two sides

const { floor, max, min, trunc } = Math;
const every = (list, from) => list.filter((_, i) => i % 2 === from); // each second one

// log of how likely such counts are if nothing is known about their shares
const habit = (counts) => lgamma(counts.length) - lgamma(counts.length + sum(counts)) + sum(counts.map((n) => lgamma(1 + n)));

// one exchange, clocks without a pause, with a level of each data wire at each bit
class Group {
  constructor(times, window, early, after) {
    Object.assign(this, { times, window, after, start: times[0], end: times.at(-1), size: floor(times.length / 2), take: every(times, early ? 0 : 1) });
  }

  bits(edges) {
    let out = "", i = 0;
    for (const t of this.take) {
      while (i + 1 < edges.length && edges[i + 1][0] < t) i++;
      out += edges[i][1];
    }
    return out;
  }
}

// all exchanges heard from start to end
export class Clocked {
  constructor(roles) {
    this.roles = roles;
    const { windows, clock, data } = roles, steps = sorted(windows.flatMap((w) => w.wires[clock].slice(2).map(([t], i) => t - w.wires[clock][i + 1][0])));
    if (!steps.length) throw new Error("a clock has no steps");
    const half = this.half = steps[floor(steps.length / 2)], all = [];
    for (const w of windows) {
      let run = [], last = w.start;
      for (const [t] of w.wires[clock].slice(1)) {
        if (run.length && t - run.at(-1) > PAUSE * half) {
          all.push([w, last, run, t]);
          [last, run] = [run.at(-1), []];
        }
        run.push(t);
      }
      if (run.length) all.push([w, last, run, w.end]);
    }
    const runs = all.filter(([, a, t, b]) => t[0] - a > PAUSE * half && b - t.at(-1) > PAUSE * half && t.length % 2 === 0);
    if (runs.length < FEW) throw new Unknown(`only ${runs.length} exchanges were heard as a whole`);
    const [w, , times] = runs[0];
    this.rest = 1 - one(w.wires[clock], ([t]) => t === times[0])[1];
    this.half = sum(runs.map(([, , t]) => t.at(-1) - t[0])) / sum(runs.map(([, , t]) => t.length - 1));
    this.early = this.changes(runs);
    this.groups = runs.map(([w, , t, end]) => new Group(t, w, this.early, end));
    this.rows = new Map(data.map((d) => [d, this.groups.map((g) => g.bits(g.window.wires[d]))]));
    this.late = data.length === 1 ? this.lags(data[0]) : [];
    this.back = null; // a wire of answers
  }

  // data changes behind one kind of edge of a clock, a receiver takes bits at another
  changes(runs) {
    const votes = [0, 0];
    for (const [w, , times] of runs) {
      for (const d of this.roles.data) {
        let i = 0;
        for (const [t] of w.wires[d].slice(1)) {
          while (i < times.length && times[i] <= t) i++;
          if (0 < i && i < times.length) votes[i & 1]++; // 1 behind a first edge
        }
      }
    }
    if (!votes[0] && !votes[1]) throw new Unknown("no data moves while a clock runs");
    return votes[0] > votes[1];
  }

  // for each exchange, which bit starts with each change of a wire and how long this comes behind an edge of a clock
  lags(wire) {
    return this.groups.map((g) => {
      const edges = every(g.times, Number(this.early)), row = [];
      for (const [t] of g.window.wires[wire].slice(1)) {
        const i = bisect(edges, t) - 1;
        if (g.start < t && t <= g.end && i >= 0) row.push([i + this.early, (t - edges[i]) / this.half]);
      }
      return row;
    });
  }

  // does another side move a shared wire behind a request, odds in nats, as each side has habits of its own in how late it moves
  driven(asks, after) {
    const most = this.late.reduce((out, row) => max(out, ...row.map(([, lag]) => lag)), 0) + 1e-9;
    const two = [Array(PARTS).fill(0), Array(PARTS).fill(0)];
    asks.forEach((ask, e) => {
      for (const [i, lag] of this.late[e]) two[Number(i >= ask.length + after)][min(max(trunc(lag / most * PARTS), 0), PARTS - 1)]++;
    });
    return habit(two[0]) + habit(two[1]) - habit(two[0].map((n, i) => n + two[1][i]));
  }

  // lines rate, select and gap, in bits of a controller
  numbers() {
    const t = 2 * this.half, { roles } = this, leads = [], lags = [], rests = [], out = [`rate    ${round(CLK / t)} 1%`];
    for (const g of this.groups) {
      let { end, after } = g;
      if (roles.select !== null) {
        const edges = g.window.wires[roles.select].slice(1), on = [], off = [];
        for (const [c, v] of edges) {
          if (v === roles.active && c <= g.start + t / 4) on.push(c);
          if (v !== roles.active && c >= g.end - t / 4) off.push(c);
        }
        if (on.length) leads.push((g.start - max(...on)) / t);
        if (!off.length) continue;
        end = min(...off);
        lags.push((end - g.end) / t);
        after = edges.find(([c, v]) => v === roles.active && c > end)?.[0] ?? g.window.end;
      }
      if (after < g.window.end) rests.push((after - end) / t - (roles.select === null));
    }
    if (roles.select !== null) {
      if (!leads.length || !lags.length) throw new Unknown("a select wire never frames a whole exchange");
      const [lead, lag] = [leads, lags].map((x) => max(0, round(sum(x) / x.length)));
      out.push(`select  ${roles.active ? "high" : "low"} ${lead} ${lag}`);
    }
    return [...out, `gap     ${quiet(rests)}`];
  }
}

// how words of a count may be shared out between a request and its answer
function grows(count) {
  if (!count) return [0];
  const [each] = count.each;
  return [each, 0, ...(each % 2 === 0 ? [each / 2] : [])];
}

// places where all rows stay at 1, places move by up for each repeated word
function runsOfOnes(rows, up, values, first, last) {
  const out = [];
  let start = null;
  for (let x = first; x <= last; x++) {
    const quiet = x < last && rows.every((r, e) => r[x + up * values[e]] === "1");
    if (quiet) start ??= x;
    else if (start !== null) {
      out.push([start, x]);
      start = null;
    }
  }
  return out;
}

// ways to share clocks between a request and an answer, yields requests, answers, clocks between, ones an answer may hold more
export function* splits(clocked, low) {
  const { roles } = clocked;
  if (roles.data.length === 2) {
    yield* apart(clocked, low);
    return;
  }
  const rows = clocked.rows.get(roles.data[0]), count = counted(rows, rows.map(() => ""), low), values = count ? count.values : rows.map(() => 0);
  for (const up of grows(count)) {
    for (const [a, b] of runsOfOnes(rows, up, values, count ? count.at + count.bits : 1, count ? count.base[0] : clocked.groups[0].size)) {
      const asks = rows.map((r, e) => r.slice(0, a + up * values[e])), rest = rows.map((r, e) => r.slice(b + up * values[e]));
      if (rest.some(Boolean)) { // something has to come behind this rest
        yield [asks, rest, b - a, b - a];
        continue;
      }
      for (let n = 1; n < min(b - a, 4); n++) yield [asks, rows.map(() => "1".repeat(n)), b - a - n, 0]; // or an answer looks like rest
    }
  }
  yield [rows, null, 0, 0];
}

// an answer has a wire of its own, which rests at 1 until then, and a request leaves its last bit standing
function* apart(clocked, low) {
  const pair = clocked.roles.data, ends = new Map(), begins = new Map();
  for (const d of pair) {
    ends.set(d, clocked.rows.get(d).map((r) => max(r.lastIndexOf("01"), r.lastIndexOf("10")) + 1)); // where a last level starts
    begins.set(d, clocked.rows.get(d).map((r) => (r.includes("0") ? r.indexOf("0") : r.length)));
  }
  const [d, a] = lowest([pair, [...pair].reverse()], (p) => sum(ends.get(p[0]).map((e, i) => e > begins.get(p[1])[i])));
  const rows = clocked.rows.get(d), says = clocked.rows.get(a), count = counted(rows, rows.map(() => ""), low, max(...ends.get(d)) + 1);
  const values = count ? count.values : rows.map(() => 0), least = count ? count.at + count.bits : 1;
  for (const up of grows(count)) {
    const x = max(least, ...ends.get(d).map((e, i) => e + 1 - up * values[i])), y = min(...begins.get(a).map((b, i) => b - up * values[i]));
    if (x > y) continue;
    clocked.back = a;
    yield [rows.map((r, e) => r.slice(0, x + up * values[e])), says.map((r, e) => r.slice(y + up * values[e])), y - x, y - x];
  }
}
