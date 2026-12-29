// two of our chips on shared wires speak a protocol from a description, one asks and one answers
import { write } from "./describe/describe.js";
import { frame } from "./describe/frame.js";
import * as lottery from "./describe/lottery.js";
import { Sheet, sum } from "./describe/sheet.js";
import { ns, Sim } from "./sim.js";

const PART = 6000; // clocks between two looks of our page
const TURNS = 6; // exchanges, and fewer if one takes long
const ENOUGH = 240000; // clocks after which no new exchange starts
const LONGEST = 9e6; // clocks of a whole run
const WATCHED = 4e6; // clocks of an exchange somebody can watch, 30 s on a laptop
const PLACES = 64; // words of memory an answer can read
const ROOM = 15; // words a queue takes at once

// numbers which follow from a seed, so a run can be seen again
export function dice(seed) {
  let s = seed >>> 0;
  return () => {
    s = s + 0x6d2b79f5 >>> 0;
    let t = Math.imul(s ^ s >>> 15, s | 1);
    t ^= t + Math.imul(t ^ t >>> 7, t | 61);
    return ((t ^ t >>> 14) >>> 0) / 2 ** 32;
  };
}

// ---- what both sides say, each field by its name with a list of its words ----
const times = (f, known) => !f.times ? 1 : (f.times[0] === null ? 0 : known[f.times[0]][0]) + f.times[1];

// any request, a first one with fewest words and a second one with most
export function request(s, roll, turn) {
  const sent = {}, counts = new Set([...s.send, ...s.reply].map((f) => f.times?.[0]));
  for (const f of s.send) {
    if (!f.name) continue;
    const edge = counts.has(f.name) && turn < 2 ? [f.low, f.high][turn] : null;
    sent[f.name] = Array.from({ length: times(f, sent) }, () => f.value ?? edge ?? f.low + Math.floor(roll() * (f.high - f.low + 1)));
  }
  return sent;
}

// what an answer to it has to be
export function reply(s, sent, memory) {
  const out = {};
  for (const f of s.reply) {
    if (!f.name) continue;
    const wide = f.bits > 16;
    const word = (_, i) => sum(f.expr, (name, place) => {
      if (name !== undefined) return sent[name][i] ?? sent[name][0];
      const at = sum(place, (from) => sent[from][0]) + i * (wide ? 2 : 1);
      return memory[at % PLACES] + (wide ? memory[(at + 1) % PLACES] * 65536 : 0);
    }) % 2 ** f.bits;
    out[f.name] = Array.from({ length: times(f, sent) }, word);
  }
  return out;
}

// fields a host sees, constants and checks stay on our chip
const open = (fields) => fields.filter((f) => f.name && (f.times || f.value === null));
const spoken = (fields, values) => open(fields).map((f) => values[f.name]);

// most clocks of one exchange, without bits a code stuffs in
function longest(s) {
  const parity = s.parity === null ? 0 : 1, [a, b, c, d] = s.pulse ?? [1, 0, 0, 0];
  const bit = s.char ? (s.char + 1 + s.stop) / s.char : Math.max(a + b, c + d);
  const bits = (fields) => fields.reduce((n, f) => n + (f.bits + parity) * (f.times ? s.words(f)[1] : 1), 0);
  const lead = s.pulse ? (s.lead[0] ?? 0) + (s.lead[1] ?? 0) : s.lead.length;
  return ((bits(s.send) + bits(s.reply)) * bit + 2 * (lead + s.gap) + s.after[1]) * ns(1e9) / s.rate;
}

// a protocol nobody has seen before, quick enough to watch
function drawn(seed) {
  for (let i = 0; ; i++) {
    const text = lottery.text(lottery.draw(seed, i));
    if (longest(new Sheet(text)) < ENOUGH) return text;
  }
}

// what our page tells about a description
function about(s) {
  return {
    wires: s.wires, send: open(s.send).map((f) => f.name), reply: open(s.reply).map((f) => f.name), answers: s.reply.length > 0,
    checked: s.parity !== null || [...s.send, ...s.reply].some((f) => !f.name),
  };
}

// one frame, its sender's clock may run slower by a share, and wire is where it begins to move
function placed(s, fields, values, slow = 0) {
  const { parts, changes, long, lag, bit } = frame(s, fields, values), t = 1 / (1 - slow), own = fields === s.reply && s.wires.includes("back") ? "back" : "data";
  return {
    wire: s.wires.indexOf(s.code === "clock" ? "clock" : own), lag: lag * t, long: long * t, bit: bit * t,
    parts: parts.map((p) => ({ ...p, from: p.from * t, to: p.to * t })), changes: changes.map(([at]) => at * t),
  };
}
