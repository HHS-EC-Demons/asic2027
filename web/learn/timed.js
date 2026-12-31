// bits of wires without a clock, told from how long each level lasts, a port of learn/timed.py
import { bisect, common, count, range, round, sorted, sum, tally } from "./python.js";
import { Unknown } from "./rule.js";
import { before } from "./tape.js";

export const STRAY = 0.32; // an edge may stand so many units away from its place, two of them stray and a clock is off
const LONGEST = 20; // units of a longest character with its stop bits

const { abs, floor, max, min } = Math;

// what one side says in one go, bits in order of time
export class Frame {
  constructor(wire, window, start, unit, units, bits, more, after) {
    Object.assign(this, { wire, window, start, unit }); // start and unit in clocks
    Object.assign(this, { units, bits }); // length and bits known for sure
    Object.assign(this, { more, after }); // bits which may follow without a level change, and clock of an edge behind it
    this.moves = null;
  }

  get end() {
    return this.start + this.units * this.unit;
  }

  // counted once, as after may change later on
  get changes() {
    this.moves ??= this.window.changes(this.wire, this.start - this.unit / 2, this.after);
    return this.moves;
  }
}

// middle of a group of shortest times
function firstClass(values) {
  const s = sorted(values);
  let i = 1;
  while (i < s.length && s[i] - s[i - 1] <= 0.06 * s[0] + (s[i] > 2048 ? 70 : 1.5)) i++;
  if (i < 4) i = bisect(s, 1.45 * s[0]); // a few stray too far for a group
  return sum(s.slice(0, i)) / i;
}

// clocks of a unit, so times are whole units, give or take a fifth, likely ones first
function unitsOf(marks, spaces) {
  const firsts = [], others = [], all = [...marks, ...spaces];
  for (const small of [firstClass(marks), firstClass(spaces)]) {
    let out = firsts;
    for (let n = 1; n < 9; n++) {
      const u = small / n, near = all.filter((t) => t < 9 * u);
      const good = near.filter((t) => abs(t / u - max(1, round(t / u))) <= 0.23 + 0.02 * (t / u) + 2 / u).length;
      if (near.length > 0.05 * all.length && good > 0.93 * near.length) {
        out.push(sum(near) / sum(near.map((t) => max(1, round(t / u)))));
        out = others;
      }
    }
  }
  if (!firsts.length) throw new Unknown("times between level changes are no multiples of one unit");
  return [...sorted(firsts).reverse(), ...sorted(others).reverse()];
}

// a line through edges, returns clock of place 0, clocks of a unit and how far edges stray
export function fit(times, places) {
  const n = times.length;
  if (n < 2 || places[0] === places.at(-1)) return null;
  const mt = sum(times) / n, mp = sum(places) / n;
  const pp = sum(places.map((p) => (p - mp) * (p - mp)));
  const u = sum(times.map((t, i) => (t - mt) * (places[i] - mp))) / pp, start = mt - u * mp;
  return [start, u, max(...times.map((t, i) => abs(t - start - u * places[i]))) / u];
}

// edges of data wires, cut where a line rests for long
export class Timed {
  constructor(roles) {
    this.roles = roles;
    const lines = roles.windows.flatMap((w) => roles.data.map((d) => w.wires[d]));
    const last = sorted(lines.flatMap((e) => e.slice(1).map((b, i) => 2 * (b[0] - e[i][0]) + e[i][1]))).slice(-10); // time and level in one
    this.rest = common(tally(last.map((x) => x % 2)), 1)[0][0];
    [this.marks, this.spaces] = [[], []];
    for (const e of lines) for (let i = 1; i + 1 < e.length; i++) (e[i][1] === this.rest ? this.spaces : this.marks).push(e[i + 1][0] - e[i][0]);
    if (this.marks.length < 20 || this.spaces.length < 20) throw new Unknown("too few level changes");
    this.units = unitsOf(this.marks, this.spaces);
    this.unit = this.units[0];
  }

  // clocks of edges without a rest of more than most units, first one leaves rest, with clock of an edge behind
  //
  // no burst starts at a clock in joined
  *bursts(most, joined = new Set()) {
    for (const w of this.roles.windows) {
      for (const d of this.roles.data) {
        const e = w.wires[d];
        let i = 1, last = w.start;
        while (i < e.length) {
          if (e[i][1] === this.rest) {
            last = e[i++][0];
            continue;
          }
          let j = i;
          while (j + 2 < e.length && (e[j + 2][0] - e[j + 1][0] <= most * this.unit || joined.has(e[j + 2][0]))) j += 2;
          const whole = e[i][0] - last > most * this.unit && j + 1 < e.length, after = j + 2 < e.length ? e[j + 2][0] : w.end;
          if (whole && after - e[j + 1][0] > most * this.unit) yield [d, w, e.slice(i, j + 2).map(([t]) => t), after];
          if (j + 1 >= e.length) break;
          [last, i] = [e[j + 1][0], j + 2];
        }
      }
    }
  }
}

// ---- manchester and biphase ----
// each bit has two halves, an edge in every middle or at every start, yields code, its opposite and frames
export function* halves(talk) {
  const counts = tally(talk.marks.map((m) => min(round(m / talk.unit), 9))), seen = [];
  if ((counts.get(1) ?? 0) + (counts.get(2) ?? 0) < 0.99 * talk.marks.length) return;
  for (const [d, w, times, after] of talk.bursts(2.6)) {
    const places = [0];
    for (let i = 1; i < times.length; i++) places.push(places[i - 1] + max(1, round((times[i] - times[i - 1]) / talk.unit)));
    const got = fit(times, places);
    if (got && got[2] < STRAY) seen.push([d, w, got, new Set(places), places.at(-1), after]);
  }
  for (const shift of [0, 1]) { // a first edge is a start of a bit, or its middle
    const frames = [];
    for (const [d, w, [start, unit], there, last, after] of seen) {
      if (!range(1 - shift, last + 1, 2).every((p) => there.has(p))) continue;
      const n = floor((last + shift + 1) / 2);
      let bits = "", level = shift ? talk.rest : 1 - talk.rest;
      for (let i = 0; i < n; i++) {
        if (!(i && there.has(2 * i - shift))) level ^= 1;
        bits += level;
      }
      frames.push(new Frame(d, w, start - shift * unit, unit, 2 * n, bits, 0, after));
    }
    if (seen.length && frames.length > 0.9 * seen.length) yield [["manchester rise"], ["manchester fall"], frames];
  }
  const frames = [];
  for (const [d, w, [start, unit], there, last, after] of seen) {
    if (!range(0, last + 1, 2).every((p) => there.has(p))) continue;
    const n = floor((last + 1) / 2), bits = range(0, n).map((i) => Number(there.has(2 * i + 1))).join("");
    frames.push(new Frame(d, w, start, unit, 2 * n, bits, 1 - last % 2, after));
  }
  if (seen.length && frames.length > 0.9 * seen.length) yield [["biphase 1"], ["biphase 0"], frames];
}

// ---- marks and spaces ----
// a mark and a space for each bit, of two kinds, maybe after a longer pair and with a last mark
export function* pulses(talk) {
  const done = [];
  for (const [part, u] of [...talk.units.map((u) => [1, u]), ...[2, 3].map((n) => [n, talk.unit / n])]) { // a longer pair may tell of a smaller unit
    const got = done.every((v) => abs(u / v - 1) > 0.03) ? marked(talk, u, part) : null;
    done.push(u);
    if (!got) continue;
    yield got;
    const [[code, ...lead], [opposite], frames] = got, first = frames[0].bits[0], words = code.split(" ");
    if (!lead.length && frames.every((f) => f.bits[0] === first)) { // a lead may look like a bit
      const more = `lead    ${(first === "0" ? words.slice(1, 3) : words.slice(3, 5)).join(" ")}`;
      yield [[code, more], [opposite, more], frames.map((f) => new Frame(f.wire, f.window, f.start, f.unit, f.units, f.bits.slice(1), 0, f.after))];
    }
    return;
  }
}

function marked(talk, u, partOf) {
  const rows = []; // clock, mark and space of each wire of each window
  for (const w of talk.roles.windows) {
    for (const d of talk.roles.data) {
      const e = w.wires[d], first = e.length > 1 && e[1][1] !== talk.rest ? 1 : 2;
      const row = range(first, e.length - 1, 2).map((i) => [e[i][0], e[i + 1][0], i + 2 < e.length ? e[i + 2][0] : null]);
      rows.push([d, w, row, e.length > first && (e.length - first) % 2 > 0]);
    }
  }
  const all = rows.flatMap((r) => r[2]), pair = ([a, b, c]) => `${round((b - a) / u)} ${round((c - b) / u)}`, close = ([, b, c]) => c - b < 12.5 * u;
  const read = (key) => key.split(" ").map(Number);
  const pairs = tally(all.filter((x) => x[2] && close(x)).map(pair));
  if (pairs.size < 2) return null;
  const kinds = sorted(common(pairs, 2).map(([key]) => read(key)));
  const near = (clocks, n) => abs(clocks / u - n) <= 0.3 + 0.035 * n + 1.5 / u;
  const like = ([a, b, c], kind) => near(b - a, kind[0]) && near(c - b, kind[1]);
  const usual = (x) => kinds.some((k) => like(x, k));

  const longest = max(...kinds.map((k) => k[1])) + 1.5, odd = all.filter((x) => x[2] && !usual(x));
  const rests = odd.filter(([, b, c]) => c - b > longest * u).length, short = odd.length - rests, others = tally(odd.filter(close).map(pair));
  let lead = null;
  if (others.size) {
    const first = read(common(others, 1)[0][0]);
    const alike = sum([...others].map(([key, n]) => (read(key).every((k, i) => near(k * u, first[i])) ? n : 0)));
    if (alike > 0.4 * rests) lead = first;
  }
  // is this a pause, an answer may come sooner than a longest space of a bit ends
  const rest = (x) => x[2] - x[1] > longest * u || short <= rests && !usual(x);

  const frames = [], ends = [];
  let broken = 0, plain = 0, far = 0;
  for (const [d, w, row, cut] of rows) {
    const heads = row.map((x) => Boolean(x[2] && lead && like(x, lead)));
    const starts = range(0, row.length).filter((i) => (lead ? heads[i] && !heads[i + 1] : i && rest(row[i - 1])));
    starts.forEach((i, k) => {
      const j = starts[k + 1] ?? row.length, part = row.slice(i + Boolean(lead), j);
      if (j === row.length && (cut || !part.length || w.end - part.at(-1)[1] < longest * u)) return;
      const bits = part.slice(0, -1).map((x) => {
        const fits = [0, 1].filter((n) => like(x, kinds[n]));
        return fits.length === 1 ? fits[0] : "?";
      }).join("");
      if (bits.includes("?")) {
        broken++;
        return;
      }
      const x = part.at(-1), [a, b, c] = x;
      far += (c || w.end) - b > longest * u;
      plain += Boolean(c) && usual(x);
      ends.push(round((b - a) / u));
      frames.push([d, w, row[i][0], part, bits, c || w.end]);
    });
  }
  if (!frames.length || 3 * frames.length < rests - rows.length || 4 * broken > frames.length || 2 * plain > frames.length || 3 * far < frames.length) return null;
  const marks = kinds.map((k) => k[0]), many = tally(ends), ones = marks.map((m) => many.get(m) ?? 0);
  let stop = common(many, 1)[0][0];
  if (marks[0] !== marks[1] && (ones[0] && ones[1] && ones[0] + ones[1] === frames.length || stop === max(...marks))) stop = 0; // a last mark as long as a longer one is a bit
  const out = [], leads = [];
  for (const [d, w, start, part, some, after] of frames) {
    const places = [], times = [], [a, b] = part.at(-1);
    let bits = some, at = 0;
    [...bits].forEach((bit, i) => {
      places.push(at, at + kinds[bit][0]);
      times.push(part[i][0], part[i][1]);
      at += kinds[bit][0] + kinds[bit][1];
    });
    if (stop) {
      if (!near(b - a, stop) || !bits) continue;
      places.push(at, at + stop);
      at += stop;
    } else {
      const bit = [0, 1].filter((n) => near(b - a, marks[n]));
      if (bit.length !== 1) continue;
      bits += bit[0];
      places.push(at, at + marks[bit[0]]);
      at += kinds[bit[0]][0] + kinds[bit[0]][1];
    }
    const got = fit([...times, a, b], places);
    if (!got || got[2] > 2 * STRAY) continue;
    if (lead) leads.push([(part[0][0] - start) / got[1], rowMark(start, w, d) / got[1]]);
    out.push(new Frame(d, w, start, got[1], round((got[0] - start) / got[1]) + at, bits, 0, after));
  }
  if (out.length < 0.8 * frames.length) return null;
  const head = [];
  let mark = 0, both = 0;
  if (lead) {
    [both, mark] = [0, 1].map((k) => sum(leads.map((x) => x[k])) / leads.length);
    if (max(abs(both - round(both)), abs(mark - round(mark))) > 0.2) return null; // a mean is precise, so a unit is smaller
    mark = round(mark);
    head.push(`lead    ${mark} ${round(both) - mark}`);
  }
  if (partOf > 1 && [...kinds.flat(), mark, round(both), stop].every((n) => n % partOf === 0)) return null;
  const tail = stop ? ` stop ${stop}` : "", [zero, one] = kinds.map((k) => k.join(" "));
  return [[`pulse ${zero} ${one}${tail}`, ...head], [`pulse ${one} ${zero}${tail}`, ...head], out];
}

// clocks of a first mark
const rowMark = (start, window, wire) => window.wires[wire][before(window.wires[wire], start, true)][0] - start;

// ---- characters ----
// a start bit, then bits and rest, all of one length
export function* characters(talk) {
  const { unit: u, rest } = talk;
  let best = null;
  for (let long = 5; long <= LONGEST; long++) {
    const frames = [];
    let links = 0, near = 0, wrong = 0;
    for (const w of talk.roles.windows) {
      for (const d of talk.roles.data) {
        const e = w.wires[d];
        let i = 1, frame = null, last = w.start;
        while (i < e.length) {
          if (e[i][1] === rest) {
            last = e[i++][0];
            continue;
          }
          const t = e[i][0];
          if (t + long * u > w.end) {
            frame = null;
            break;
          }
          if (frame && t - frame.t < (long + 0.45) * u) links++;
          else {
            near += Boolean(frame) && t - frame.t < (long + 2.5) * u;
            if (frame?.sure) frames.push({ ...frame, after: t });
            frame = { d, w, t, sure: t - last > long * u || Boolean(frame?.sure), chars: [] };
          }
          frame.t = t;
          let levels = "", k = i;
          for (let x = 1; x < long; x++) {
            while (k + 1 < e.length && e[k + 1][0] <= t + (x + 0.5) * u) k++;
            levels += e[k][1] === rest ? "1" : "0";
          }
          wrong += frame.sure && levels.at(-1) !== "1";
          frame.chars.push([t, levels]);
          for (; k < e.length && (e[k][0] <= t + (long - 0.5) * u || e[k][1] === rest); k++) if (e[k][1] === rest) last = e[k][0];
          i = k;
        }
        if (frame?.sure) frames.push({ ...frame, after: w.end });
      }
    }
    if (wrong * 200 > sum(frames.map((f) => f.chars.length)) || frames.length < 4) continue;
    if (links <= 0.7 * near) links = 0; // an answer comes at any time, so now and then right behind a character
    if (!best || links > 1.05 * best[0] + 1) best = [links, long, frames]; // a pause may end by chance where a longer character would
  }
  if (!best) return;
  const [, long, frames] = best, every = frames.flatMap((f) => f.chars.map((c) => c[1]));
  let stop = 1;
  while (stop < 4 && every.every((c) => c.at(-stop - 1) === "1")) stop++;
  const n = long - 1 - stop;
  for (const odd of [0, 1, null]) {
    const parity = odd !== null;
    if (n < 3 + parity || parity && every.some((c) => count(c.slice(0, n)) % 2 !== odd)) continue;
    const char = n - parity, out = [];
    for (const { d, w, chars, after } of frames) {
      const times = [], places = [], edges = w.wires[d];
      let k = 0;
      chars.forEach(([t, c], i) => { // every edge of a character tells how long a bit is
        const levels = `10${c}`;
        for (let x = 0; x <= c.length; x++) {
          if (levels[x] === levels[x + 1]) continue;
          while (k < edges.length && edges[k][0] < t + (x - 0.5) * u) k++;
          if (k === edges.length) continue;
          times.push(edges[k][0]);
          places.push(i * long + x);
        }
      });
      const got = fit(times, places) ?? [chars[0][0], u, 0];
      out.push(new Frame(d, w, got[0], got[1], long * chars.length, chars.map((c) => c[1].slice(0, char)).join(""), 0, after));
    }
    yield [[`uart ${char} stop ${stop}`, ...(parity ? [`parity  ${odd ? "odd" : "even"}`] : [])], null, out];
  }
}
