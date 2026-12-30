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
