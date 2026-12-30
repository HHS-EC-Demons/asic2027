// reads and writes frames of a description, as bits in order of time or as levels which last so many clocks, a port of learn/bits.py
import { count, round } from "./python.js";

export const CLK = 60e6;

// a frame does not suit a description
export class Wrong extends Error {}

const wrong = (text) => {
  throw new Wrong(text);
};

// ---- numbers ----
// how often a field comes
export function times(f, v) {
  if (!f.times) return 1;
  const [name, add] = f.times;
  return name === null ? add : v[name][0] + add;
}

const turned = (bits) => [...bits].reverse().join("");
const parity = (sheet, part) => String(count(part) + sheet.parity & 1);

// n bits of a number as these go out, with parity where a description has some
export function pack(sheet, x, n) {
  let bits = x.toString(2).padStart(n, "0"), out = "";
  if (sheet.lowFirst) bits = turned(bits);
  if (sheet.parity === null) return bits;
  const step = sheet.char || n;
  for (let at = 0; at < n; at += step) {
    const part = bits.slice(at, at + step);
    out += part + parity(sheet, part);
  }
  return out;
}

export function total(check, words) {
  let state = check.start();
  for (const [x, n] of words) state = check.step(state, x, n);
  return check.end(state);
}

// a frame without lead and stuffed bits, v holds a list of numbers for each field
export function encode(sheet, fields, v) {
  const words = [];
  let out = "";
  for (const f of fields) {
    const n = f.name ? f.bits : sheet.check.bits;
    for (const x of f.name ? v[f.name] : [total(sheet.check, words)]) {
      words.push([x, n]);
      out += pack(sheet, x, n);
    }
  }
  return out;
}

// bits as encode writes these
class Row {
  constructor(row) {
    Object.assign(this, { row, at: 0 });
  }

  take() {
    if (this.at === this.row.length) wrong("short");
    return this.row[this.at++];
  }

  over() {
    if (this.at < this.row.length) wrong("long");
  }
}

// numbers of a frame, asked are numbers of a request if this is its answer
export function decode(sheet, fields, row, asked = null) {
  if (typeof row === "string") row = new Row(row);
  const v = {}, words = [];
  for (const f of fields) {
    const n = f.name ? f.bits : sheet.check.bits, step = sheet.char || n, got = [];
    for (let left = times(f, asked ?? v); left > 0; left--) {
      let bits = "";
      for (let at = 0; at < n; at += step) {
        let part = "";
        for (let i = 0; i < step; i++) part += row.take();
        if (sheet.parity !== null && row.take() !== parity(sheet, part)) wrong("parity");
        bits += part;
      }
      const x = parseInt(sheet.lowFirst ? turned(bits) : bits, 2);
      if (!f.name && x !== total(sheet.check, words)) wrong("check");
      got.push(x);
      words.push([x, n]);
    }
    if (!f.name) continue;
    v[f.name] = got;
    if (f.value !== null && got.some((x) => x !== f.value)) wrong("constant");
    if (!f.times && (got[0] < f.low || got[0] > f.high)) wrong("range");
  }
  row.over();
  return v;
}

// a sum of terms, whose lowest 32 bits are right
const add = (out, op, y) => (op === "+" ? out + y : op === "-" ? out - y : out ^ y);

// first word of memory an answer reads
export const place = (expr, v) => expr.reduce((out, t) => add(out, t.op, t.field === undefined ? t.number : v[t.field][0]), 0);

const named = (fields) => new Map(fields.filter((f) => f.name).map((f) => [f.name, f]));

// what a device says to these numbers
export function answer(sheet, v, memory) {
  const sent = named(sheet.send), out = {};
  for (const f of sheet.reply) {
    if (!f.name) continue;
    out[f.name] = Array.from({ length: Math.max(0, times(f, v)) }, (_, i) => {
      let x = 0;
      for (const { op, number, field, memory: at } of f.expr) {
        let y = number;
        if (field !== undefined) y = v[field][sent.get(field).times ? i : 0];
        else if (at) {
          const wide = f.bits > 16, p = place(at, v) + i * (1 + wide);
          y = memory[p & 63] + (wide ? memory[p + 1 & 63] * 65536 : 0);
        }
        x = add(x, op, y);
      }
      return (x & f.mask) >>> 0;
    });
  }
  return out;
}

// throws Wrong unless an answer goes with its request, memory keeps words heard so far, each with known bits
export function follows(sheet, v, got, memory) {
  const sent = named(sheet.send);
  for (const f of sheet.reply) {
    if (!f.name) continue;
    if (f.expr[0].memory) {
      let p = place(f.expr[0].memory, v);
      for (const x of got[f.name]) {
        for (const [shift, n] of [[0, Math.min(16, f.bits)], [16, f.bits - 16]].slice(0, 1 + (f.bits > 16))) {
          const mask = (1 << n) - 1, y = x >>> shift & mask, [have, known] = memory.get(p & 63) ?? [0, 0];
          if ((have ^ y) & known & mask) wrong("memory");
          memory.set(p++ & 63, [have & ~mask | y, known | mask]);
        }
      }
      continue;
    }
    got[f.name].forEach((x, i) => {
      const out = f.expr.reduce((sum, { op, number, field }) => add(sum, op, field === undefined ? number : v[field][sent.get(field).times ? i : 0]), 0);
      if ((out & f.mask) >>> 0 !== x) wrong("answer");
    });
  }
}

// ---- levels ----
// clocks of a shortest level
export function unit(sheet) {
  const bit = CLK / sheet.rate;
  return ["manchester", "biphase", "clock"].includes(sheet.code) ? bit / 2 : bit;
}

// levels of a frame and how many units each lasts, row as encode writes it
export function shapes(sheet, row) {
  const rest = Number(sheet.rest), out = [];
  if (sheet.code === "uart") {
    const n = sheet.char + (sheet.parity !== null);
    for (let at = 0; at < row.length; at += n) {
      out.push([1 - rest, 1], ...[...row.slice(at, at + n)].map((b) => [b === "1" ? rest : 1 - rest, 1]), [rest, sheet.stop]);
    }
    return out;
  }
  row = stuffed(sheet, row);
  if (sheet.code === "pulse") {
    if (sheet.lead.length) out.push([1 - rest, sheet.lead[0]], [rest, sheet.lead[1]]);
    for (const b of row) out.push([1 - rest, sheet.pulse[2 * b]], [rest, sheet.pulse[2 * b + 1]]);
    if (sheet.stop) out.push([1 - rest, sheet.stop]);
    return out;
  }
  let level = rest;
  for (const b of [...sheet.lead, ...[...row].map(Number)]) {
    if (sheet.code === "plain") out.push([b, 1]);
    else if (sheet.code === "flip") {
      level ^= b === Number(sheet.kind);
      out.push([level, 1]);
    } else if (sheet.code === "manchester") {
      const first = b ^ (sheet.kind === "rise");
      out.push([first, 1], [1 - first, 1]);
    } else {
      out.push([1 - level, 1]);
      if (b !== Number(sheet.kind)) level = 1 - level;
      out.push([level, 1]);
    }
  }
  return out;
}

export function stuffed(sheet, row) {
  if (!sheet.stuff) return row;
  const [most, kind] = sheet.stuff;
  let out = "", run = 0, last = "";
  for (const b of row) {
    [run, last] = [b === last ? run + 1 : 1, b];
    out += b;
    if (run === most && (kind === "equal" || (last === "1") === (kind === "ones"))) {
      [run, last] = [1, b === "1" ? "0" : "1"];
      out += last;
    }
  }
  return out;
}

// levels and clocks of a frame, from where it leaves rest to where it comes back for good
export function runs(sheet, row, scale = 1) {
  const t = unit(sheet) * scale, out = [], rest = Number(sheet.rest);
  for (const [level, n] of shapes(sheet, row)) {
    if (out.length && out.at(-1)[0] === level) out.at(-1)[1] += n * t;
    else out.push([level, n * t]);
  }
  while (out.length && out.at(-1)[0] === rest) out.pop();
  return out.length && out[0][0] === rest ? out.slice(1) : out; // code manchester may start at rest
}

// bits of a frame a receiver takes from levels, stuffed ones left out
//
// known bits end where a line comes back to rest, fill is how rest reads on from there
export class Stream {
  constructor(sheet, heard) {
    Object.assign(this, { sheet, rest: Number(sheet.rest), known: "", fill: "", ends: null, at: 0, run: 0, last: "" });
    const t = unit(sheet), levels = [];
    if (!heard.length || heard[0][0] === this.rest) wrong("silence");
    if (sheet.code === "pulse") {
      this.pulses(heard, t);
      return;
    }
    for (const [level, clocks] of heard) {
      const n = Math.max(1, round(clocks / t));
      if (Math.abs(clocks - n * t) > 0.1 * t + sheet.error * clocks + 1) wrong("time");
      for (let i = 0; i < n; i++) levels.push(level);
    }
    this[sheet.code](levels);
    if (sheet.code !== "uart" && sheet.lead.map(() => this.raw()).join("") !== sheet.lead.join("")) wrong("lead");
  }

  plain(levels) {
    [this.known, this.fill] = [levels.join(""), String(this.rest)];
  }

  flip(levels) {
    const all = [this.rest, ...levels, this.rest], kind = Number(this.sheet.kind), flips = all.slice(1).map((b, i) => b !== all[i]);
    [this.known, this.fill] = [flips.map((f) => (f ? kind : 1 - kind)).join(""), String(1 - kind)];
    this.ends = [levels.length, flips.length];
  }

  manchester(levels) {
    const rise = this.sheet.kind === "rise";
    if ((this.sheet.lead[0] ^ rise) === this.rest) levels = [this.rest, ...levels]; // nobody sees a first half at rest
    if (levels.length % 2) levels = [...levels, this.rest];
    if (levels.some((b, i) => i % 2 && b === levels[i - 1])) wrong("code");
    this.known = levels.filter((_, i) => i % 2).map((b) => Number((b === 1) === rise)).join("");
  }

  biphase(levels) {
    const more = !(levels.length % 2), kind = Number(this.sheet.kind); // a last flip may start one more bit
    levels = [...levels, ...Array(more ? 2 : 1).fill(this.rest)];
    if (levels.some((b, i) => i % 2 === 0 && b === (i ? levels[i - 1] : this.rest))) wrong("code");
    this.known = levels.filter((_, i) => i % 2).map((b, i) => (levels[2 * i] !== b ? kind : 1 - kind)).join("");
    this.ends = [this.known.length - more, this.known.length];
  }

  uart(levels) {
    const s = this.sheet, n = s.char + (s.parity !== null), long = 1 + n + s.stop;
    for (let at = 0; at < levels.length; at += long) {
      const c = levels.slice(at, at + long);
      while (c.length < long) c.push(this.rest);
      if (c[0] === this.rest || c.slice(1 + n).some((x) => x !== this.rest)) wrong("character");
      this.known += c.slice(1, 1 + n).map((x) => Number(x === this.rest)).join("");
    }
  }

  pulses(heard, t) {
    const s = this.sheet, near = 0.1 * t + 1, like = (clocks, n) => Math.abs(clocks - n * t) <= near + s.error * clocks;
    if (s.lead.length) {
      if (heard.length < 3 || !like(heard[0][1], s.lead[0]) || !like(heard[1][1], s.lead[1])) wrong("lead");
      heard = heard.slice(2);
    }
    const marks = heard.filter((_, i) => i % 2 === 0).map((h) => h[1]), spaces = heard.filter((_, i) => i % 2).map((h) => h[1]);
    if (!s.stop) spaces.push(null);
    else if (!like(marks.pop(), s.stop)) wrong("stop");
    marks.slice(0, spaces.length).forEach((m, i) => {
      const p = spaces[i], fits = [0, 1].filter((b) => like(m, s.pulse[2 * b]) && (p === null || like(p, s.pulse[2 * b + 1])));
      if (fits.length !== 1) wrong("code");
      this.known += fits[0];
    });
  }

  raw() {
    const b = this.known[this.at++] || this.fill;
    if (!b) wrong("short");
    return b;
  }

  take() {
    const b = this.raw();
    if (this.sheet.stuff) {
      const [most, kind] = this.sheet.stuff;
      [this.run, this.last] = [b === this.last ? this.run + 1 : 1, b];
      if (this.run === most && (kind === "equal" || (b === "1") === (kind === "ones"))) {
        [this.run, this.last] = [1, this.raw()];
        if (this.last === b) wrong("stuffing");
      }
    }
    return b;
  }

  // nothing but rest may follow
  over() {
    const { at, ends, fill, known } = this;
    if (ends ? !ends.includes(at) && !(fill && at > ends[1]) : at < known.length || !fill && at !== known.length) wrong("long");
  }
}
