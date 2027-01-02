// what one frame looks like on its wire, field by field and level by level in clocks of its sender, after invented/line.h
import { round } from "./lines.js";
import { bit } from "./sheet.js";

const CLK = 60e6;

// words of a frame in order, and a check over all before it
function words(s, fields, values) {
  const out = [];
  let state = s.check?.start();
  for (const { name, bits } of fields) {
    for (const value of name ? values[name] : [s.check.end(state)]) {
      out.push({ name: name || "check", value, bits });
      if (name && s.check) state = s.check.step(state, value, bits);
    }
  }
  return out;
}

const parity = (s, bits) => (s.parity === null ? [] : [(bits.reduce((a, b) => a + b, 0) + s.parity) % 2]);

// bits of a number in order of time
function inTime(s, value, bits) {
  const all = Array.from({ length: bits }, (_, i) => bit(value, s.lowFirst ? i : bits - 1 - i));
  return [...all, ...parity(s, all)];
}

// a line and how many clocks it went, our chip counts whole ones for each level
// a tight program has bits of two lengths, which spans tell one after another
class Track {
  constructor(s, spans) {
    const t = CLK / s.rate, bit = round(t), half = Math.floor(bit / 2);
    this.unit = s.pulse ? (n) => round(n * t) : spans ? (n) => this.next(n) : (n) => n * bit;
    Object.assign(this, { s, spans, half, other: bit - half, at: 0, level: Number(s.rest), changes: [], run: 0, last: -1, seen: 0 });
    this.bit = spans ? t : this.unit(1);
  }

  next(n) {
    let all = 0;
    for (; n > 0; n--) all += this.spans[this.seen++ % this.spans.length];
    return all;
  }

  put(level, clocks) {
    if (level !== this.level) this.changes.push([this.at, level]);
    this.level = level;
    this.at += clocks;
  }

  one(b) {
    const { s, level, unit, half, other } = this, own = Number(s.kind);
    if (s.pulse) {
      this.put(Number(!s.rest), unit(s.pulse[2 * b]));
      this.put(Number(s.rest), unit(s.pulse[2 * b + 1]));
    } else if (s.code === "flip") this.put(b === own ? 1 - level : level, unit(1));
    else if (s.code === "manchester") {
      const first = b ^ (s.kind === "rise");
      this.put(first, half);
      this.put(1 - first, other);
    } else if (s.code === "biphase") {
      this.put(1 - level, half);
      this.put(b === own ? level : 1 - level, other);
    } else this.put(b, unit(1));
  }

  // a bit, and one more of other value after a run a code does not allow
  add(b) {
    this.one(b);
    if (!this.s.stuff) return;
    const [most, kind] = this.s.stuff;
    this.run = b === this.last ? this.run + 1 : 1;
    this.last = b;
    if (this.run !== most || (kind !== "equal" && b !== Number(kind === "ones"))) return;
    if (this.spans) this.seen--; // it lasts as long as a bit before
    this.one(1 - b);
    Object.assign(this, { run: 1, last: 1 - b });
  }

  // characters behind a start bit, a one looks like rest
  characters(value, bits) {
    const { s, unit } = this, rest = Number(s.rest);
    for (let i = 0; i < bits; i += s.char) {
      const low = s.lowFirst ? i : bits - s.char - i;
      this.put(1 - rest, unit(1));
      for (const b of inTime(s, Math.floor(value / 2 ** low) % 2 ** s.char, s.char)) this.put(b ? rest : 1 - rest, unit(1));
      this.put(rest, unit(s.stop));
    }
  }
}

export function frame(s, fields, values, spans = null) {
  const track = new Track(s, spans), parts = [];
  const part = (name, value, draw) => {
    const from = track.at;
    draw();
    parts.push({ name, value, from, to: track.at });
  };
  if (s.pulse && s.lead.length) part("lead", null, () => [1 - s.rest, s.rest].forEach((v, i) => track.put(Number(v), track.unit(s.lead[i]))));
  else if (s.lead.length) part("lead", null, () => s.lead.forEach((b) => track.one(b)));
  for (const { name, value, bits } of words(s, fields, values)) {
    part(name, value, () => (s.char ? track.characters(value, bits) : inTime(s, value, bits).forEach((b) => track.add(b))));
  }
  if (s.pulse && s.stop) track.put(Number(!s.rest), track.unit(s.stop));
  if (s.code !== "clock") track.put(Number(s.rest), 0); // a clocked wire may keep its last level until nobody drives
  // how long after its start a wire shows a first change, and a clock may take its first bit in a middle
  const lag = s.code !== "clock" ? track.changes[0][0] : s.kind === "first" ? track.other : 0;
  return { parts, changes: track.changes, long: track.at, lag, bit: track.bit };
}
