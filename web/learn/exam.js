// takes values of a true description to those of a learned one and back, a port of a part of learn/exam.py
//
// a learned description may cut a frame into other fields, so each frame goes from true values to bits to learned values
import { decode, encode, runs, Stream, times, Wrong } from "./bits.js";

// values as words of 16 bits, a host gets no constants
export function words(fields, v) {
  const out = [];
  for (const f of fields) {
    if (!f.name || !f.times && f.value !== null) continue;
    for (const x of v[f.name]) out.push(x & 0xffff, ...(f.bits > 16 ? [x >>> 16] : []));
  }
  return out;
}

// numbers of a frame, or null if it does not suit
function tried(...frame) {
  try {
    return decode(...frame);
  } catch (e) {
    if (!(e instanceof Wrong)) throw e;
    return null;
  }
}

// a true and a learned description of one line, with clocks of both strangers
export class Pair {
  constructor(real, learned, scale = 1) {
    Object.assign(this, { true: real, learned, scale });
    if (real.wires.join() !== learned.wires.join()) throw new Wrong("other wires");
    if (real.rest !== learned.rest || (real.code === "clock") !== (learned.code === "clock")) throw new Wrong("another code");
    if (real.code === "clock" && real.kind !== learned.kind) throw new Wrong("another edge");
    if (!real.reply.length !== !learned.reply.length) throw new Wrong("an answer is there in one description only");
    [this.clocked, this.shared] = [real.code === "clock", !real.wires.includes("back")];
  }

  // what a learned description reads in a request and its answer, both as bits of a true one
  heard(ask, say) {
    const { true: t, learned: s, scale } = this;
    if (this.clocked) {
      [ask, say] = this.cut(ask, say);
      const v = decode(s, s.send, ask);
      return [v, s.reply.length ? decode(s, s.reply, say, v) : null];
    }
    const v = decode(s, s.send, new Stream(s, runs(t, ask, scale)));
    return [v, s.reply.length ? decode(s, s.reply, new Stream(s, runs(t, say, 2 - scale)), v) : null];
  }

  // what a true device reads in a request with these learned values
  asked(v) {
    const { true: t, learned: s } = this, row = encode(s, s.send, v);
    return decode(t, t.send, this.clocked ? this.back(row, v) : new Stream(t, runs(s, row)));
  }

  // ---- clocks of one exchange have no pause where a request ends ----
  // level of a wire behind a request
  held(row) {
    return this.shared ? "1" : row.at(-1);
  }

  size(sheet, v) {
    return sheet.reply.reduce((sum, f) => sum + ((f.name ? f.bits : sheet.check.bits) + (sheet.parity !== null)) * times(f, v), 0);
  }

  cut(ask, say) {
    const { true: t, learned: s, shared } = this;
    if (!t.reply.length) return [ask, say];
    const pause = "1".repeat(t.after[0]), line = ask + pause + say;
    const out = ask + this.held(ask).repeat(t.after[0] + say.length), back = "1".repeat(ask.length) + pause + say;
    for (let n = 1; n <= out.length; n++) {
      const row = (shared ? line : out).slice(0, n), v = tried(s, s.send, row);
      if (!v) continue;
      const m = n + s.after[0];
      if (m + this.size(s, v) !== out.length || (shared ? line.slice(n, m) : back.slice(0, m)).includes("0")) continue;
      if (shared || new Set(out.slice(n - 1)).size === 1) return [row, (shared ? line : back).slice(m)];
    }
    throw new Wrong("no place where a request ends");
  }

  back(row, v) {
    const { true: t, learned: s } = this;
    if (!s.reply.length) return row;
    const long = row.length + s.after[0] + this.size(s, v);
    const held = this.shared || !s.after[0] ? this.held(row) : String(Number(s.rest)); // our chip puts a wire of its own to rest
    const out = row + held.repeat(long - row.length);
    for (let n = 1; n <= long; n++) {
      const w = tried(t, t.send, out.slice(0, n));
      if (w && n + t.after[0] + this.size(t, w) === long) return out.slice(0, n);
    }
    throw new Wrong("no place where a request ends");
  }
}
