// two strangers talk in a described language, each with a clock of its own and edges which stray, as models in learn/talk.py do
import { Sheet } from "./describe/sheet.js";
import { encode } from "./learn/bits.js";
import { dice, placed, reply, request } from "./pair.js";
import { ns } from "./sim.js";

const PLACES = 64; // words of memory an answer can read
const ANY = 2; // request() then draws any values

export class Strangers {
  // longer is how many clocks every other pause may last on top
  constructor(text, seed, longer = 24000) {
    const s = this.s = new Sheet(text), roll = this.roll = dice(seed), at = (wire) => s.wires.indexOf(wire);
    Object.assign(this, { longer, bit: ns(1e9) / s.rate, clock: at("clock"), select: at("select"), data: at("data"), back: at("back") < 0 ? at("data") : at("back") });
    this.unit = ["manchester", "biphase", "clock"].includes(s.code) ? this.bit / 2 : this.bit;
    this.slow = s.error / 2 * (roll() < 0.5 ? 1 : -1); // one side is slow and one is fast, so both lie as far apart as this text allows
    const rest = { select: s.select && !s.select[0], clock: s.rest, data: s.code === "clock" || s.rest, back: s.code === "clock" || s.rest };
    this.idle = s.wires.reduce((v, wire, i) => v & ~(1 << i) | rest[wire] << i, 255);
    this.memory = Array.from({ length: PLACES }, () => this.any(65536));
    this.edges = []; // clock, wire and level
    this.holds = []; // clock, who, and wires this one drives from here on
    this.turns = []; // for a page, as converse() in pair.js tells these
  }

  any(n) {
    return Math.floor(this.roll() * n);
  }

  stray(clocks) {
    return clocks * (2 * this.roll() - 1);
  }

  drive(at, wire, level) {
    this.edges.push([at, wire, Number(level)]);
  }

  hold(at, who, ...wires) {
    this.holds.push([at, who, wires.reduce((all, wire) => (wire < 0 ? all : all | 1 << wire), 0)]);
  }

  // one frame, returns when it ends
  frame(at, placed) {
    for (const [clock, level] of placed.levels) this.drive(at + clock + this.stray(0.1 * this.unit), placed.wire, level);
    return at + placed.long;
  }

  // both frames of a clocked exchange, a wire moves a little after its clock
  clocked(at, out, answer) {
    const { s, bit, clock, data, back } = this, first = out.length + s.after[0], whole = answer.length ? first + answer.length : out.length;
    const t = bit * (1 + this.slow), h = t / 2, early = s.kind === "first";
    if (!s.select) at += t;
    const edge = Array.from({ length: 2 * whole }, (_, i) => at + i * h + this.stray(0.1 * h));
    for (let i = 0; i < whole; i++) {
      const shift = !early ? edge[2 * i] : i ? edge[2 * i - 1] : at - h / 2;
      if (i < out.length) this.drive(shift + 0.1 * t * this.roll(), data, out[i]);
      if (i === out.length && back === data) this.drive(shift + 0.1 * t * this.roll(), data, 1);
      if (i >= first) this.drive(shift + 0.02 * t + 0.08 * t * this.roll(), back, answer[i - first]);
      this.drive(edge[2 * i], clock, !s.rest);
      this.drive(edge[2 * i + 1], clock, s.rest);
    }
    if (answer.length) this.drive(edge.at(-1) + 0.1 * t, back, 1);
    return edge.at(-1);
  }

  exchange(at) {
    const { s, slow } = this, said = request(s, this.roll, ANY), told = reply(s, said, this.memory), start = at;
    const ask = placed(s, s.send, said, slow / (1 + slow)), say = s.reply.length ? placed(s, s.reply, told, -slow / (1 - slow)) : null;
    const [active, lead, lag] = s.select ?? [];
    if (s.select) {
      this.drive(at, this.select, active);
      at += lead * ask.bit;
    }
    ask.at = at;
    let end;
    if (s.code === "clock") {
      end = this.clocked(at, encode(s, s.send, said), say ? encode(s, s.reply, told) : "");
      if (say) say.at = at + ask.long + s.after[0] * ask.bit;
    } else {
      end = this.frame(at, ask);
      if (say) end = this.frame(say.at = end + (s.after[0] + (s.after[1] - s.after[0]) * this.roll()) * say.bit, say);
    }
    if (s.select) this.drive(end += lag * ask.bit, this.select, !active);
    this.hold(start, 0, this.select, this.clock, this.data);
    this.hold(at + ask.long, 0, this.select, this.clock);
    if (say) {
      this.hold(say.at, 1, this.back);
      this.hold(say.at + say.long, 1);
    }
    this.hold(end, 0);
    this.turns.push({ at: start, end, said, told, frames: say ? [ask, say] : [ask] });
    return end;
  }

  // clock and levels of each change, wires nobody uses stay high
  talk(count, at = 1000) {
    for (let i = 0; i < count; i++) {
      at = this.exchange(at) + this.s.gap * this.bit * (1 + this.slow) * (1 + this.roll()) + 2;
      if (this.roll() < 0.5) at += this.roll() * this.longer;
    }
    this.edges.sort((a, b) => a[0] - b[0]);
    const out = [];
    let now = this.idle;
    for (const [t, wire, level] of this.edges) {
      const next = now & ~(1 << wire) | level << wire, clock = Math.floor(t) + 1;
      if (next === now) continue;
      if (out.at(-1)?.[0] === clock) out.pop();
      out.push([clock, now = next]);
    }
    return out;
  }
}
