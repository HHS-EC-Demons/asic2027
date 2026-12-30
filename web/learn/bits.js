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
