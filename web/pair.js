// two of our chips on shared wires speak a protocol from a description, one asks and one answers
import { write } from "./describe/describe.js";
import { frame } from "./describe/frame.js";
import * as lottery from "./describe/lottery.js";
import { Sheet, sum } from "./describe/sheet.js";
import { encode, Wrong } from "./learn/bits.js";
import { Pair as Readings } from "./learn/exam.js";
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
export function longest(s) {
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
export function about(s) {
  return {
    wires: s.wires, send: open(s.send).map((f) => f.name), reply: open(s.reply).map((f) => f.name), answers: s.reply.length > 0,
    checked: s.parity !== null || [...s.send, ...s.reply].some((f) => !f.name),
  };
}

// clocks each bit of a frame lasts if a tight program says it, or nothing if all last equally long
function lasts(side, fields, values) {
  const f = fields.find((g) => g.times?.[0]);
  return side.spans(f ? values[f.name].length - f.times[1] : 0);
}

// one frame, its sender's clock may run slower by a share, and wire is where it begins to move
export function placed(s, fields, values, slow = 0, spans = null) {
  const { parts, changes, long, lag, bit } = frame(s, fields, values, spans), t = 1 / (1 - slow), own = fields === s.reply && s.wires.includes("back") ? "back" : "data";
  return {
    wire: s.wires.indexOf(s.code === "clock" ? "clock" : own), lag: lag * t, long: long * t, bit: bit * t,
    parts: parts.map((p) => ({ ...p, from: p.from * t, to: p.to * t })), changes: changes.map(([at]) => at * t), levels: changes.map(([at, level]) => [at * t, level]),
  };
}

// ---- two chips and their wires ----
class Pair {
  // a second clock runs slower by a share, and each noise flips one wire for some clocks
  constructor(cores, s, slow, noise) {
    this.sims = cores.map((core) => new Sim(core));
    Object.assign(this, { slow, noise, debt: 0, was: [-1, -1, -1], trace: [], moves: s.wires.map(() => []), level: null });
    const free = s.code === "clock" || s.rest; // a data wire beside a clock rests high, as in our judge
    const rest = { select: s.select && !s.select[0], clock: s.rest, data: free, back: free };
    this.rest = s.wires.reduce((v, wire, i) => v | rest[wire] << i, 0) | 255 << s.wires.length & 255;
    this.join();
  }

  get clock() {
    return this.sims[0].clock;
  }

  // each wire has one level for both, low if both drive and one of them says low
  join() {
    const { sims: [a, b], was, clock } = this, one = a.core._pins(), two = b.core._pins();
    let flip = 0;
    for (const { at, wire, clocks } of this.noise) if (clock >= at && clock < at + clocks) flip |= 1 << wire;
    if (one === was[0] && two === was[1] && flip === was[2]) return;
    this.was = [one, two, flip];
    const mine = one >> 16 & 255, yours = two >> 16 & 255, driven = mine | yours;
    const own = (this.rest & ~driven | (one >> 8 | ~mine) & (two >> 8 | ~yours) & driven) & 255, level = own ^ flip;
    this.moves.forEach((at, i) => (own ^ (this.level ?? own)) >> i & 1 && at.push(clock));
    this.level = own;
    this.wire(a, level | mine & ~yours); // a chip reads by itself what it drives alone
    this.wire(b, level | yours & ~mine);
    this.trace.push(clock, level | mine << 8 | yours << 16);
  }

  // when a wire next moves, noise aside
  after(wire, clock) {
    return this.moves[wire].find((at) => at >= clock) ?? this.clock;
  }

  wire(sim, pads) {
    if ((sim.levels & 255) === pads) return;
    sim.levels = sim.levels & ~255 | pads;
    sim.send();
  }

  run(clocks) {
    const [a, b] = this.sims;
    for (const end = this.clock + clocks; this.clock < end;) {
      a.run(1);
      this.debt += 1 - this.slow;
      for (; this.debt >= 1; this.debt--) b.run(1);
      this.join();
    }
  }
}

// one message in both descriptions, which only works if a learner was right
const mistaken = (why) => Object.assign(new Error(`This language was learned wrongly, ${why}`), { wrong: true });
function both(real, learned, scale) {
  try {
    return new Readings(real, learned, scale);
  } catch (e) {
    throw e instanceof Wrong ? mistaken(e.message) : e;
  }
}

// ---- both hosts ----
function* load(sim, { prog, poly }, memory = []) {
  if (memory.length) yield* sim.frame(2, { addr: 0, words: memory });
  yield* sim.load(prog);
  if (poly) yield* sim.frame(10, { addr: 0, words: [poly, 0] });
}

function* pull(sim) {
  for (let word; ; yield 40) if ((word = yield* sim.pull(1)) !== null) return word;
}

// words of one frame, a field before them says how many there are
function* hear(sim, fields, known, got) {
  for (const f of open(fields)) {
    const all = got[f.name] = [];
    for (let n = times(f, known); all.length < n;) {
      const low = yield* pull(sim);
      all.push(low + (f.bits > 16 ? 65536 * (yield* pull(sim)) : 0));
    }
  }
}

function* say(sim, fields, values) {
  const all = open(fields).flatMap((f) => values[f.name].flatMap((v) => (f.bits > 16 ? [v % 65536, Math.floor(v / 65536)] : [v])));
  for (let i = 0; i < all.length; i += ROOM) {
    while (i && (yield* sim.status())[3] & 1) yield 300; // until our chip took all before
    yield* sim.push(0, all.slice(i, i + ROOM));
  }
}

const fixed = (fields) => Object.fromEntries(fields.filter((f) => f.name && !f.times && typeof f.value === "number").map((f) => [f.name, [f.value]]));

// runs both programs, and tells what was said, heard and answered in each turn
// chip A may speak this language as somebody learned it from two strangers, then its fields have names and borders of their own,
// chip B keeps a second stranger's clock, which runs as much fast as scale says a first one's runs slow, and a test may spoil its program
export async function converse(cores, { draw, text = drawn(draw), learned = text, scale = 1, spoiled = learned, seed = 1, noise = [], most = TURNS }, tell, pause) {
  if (draw) tell({ text });
  const s = new Sheet(text), own = new Sheet(learned), roll = dice(seed), least = longest(s) / WATCHED;
  tell({ sheet: about(s) });
  // learned lines are never exact, so both chips then keep simple programs, which have time to spare
  const taught = learned !== text, tries = taught ? [0] : undefined;
  const sides = [write(spoiled, "controller", tries), write(text, "device", tries)];
  tell({ programs: sides.map((side) => ({ text: side.text, size: side.prog.code.length })) });
  if (least > 1) throw new Error(`One exchange takes ${Math.round(longest(s) / 6e4)} ms, too long to watch here. Take a rate of ${Math.ceil(s.rate * least / 1000) * 1000} or more, then press Run.`);
  await pause?.();
  const slow = s.error * (roll() < 0.5 ? 1 : -1);
  const pair = new Pair(cores, s, taught ? 1 - 1 / (2 - scale) : slow, noise), [one, two] = pair.sims;
  const memory = Array.from({ length: PLACES }, () => Math.floor(roll() * 65536));
  const readings = taught && both(s, own, scale);
  const heard = [], clocked = s.code === "clock", waits = open(own.send).length > 0; // for values from its host, or it talks on its own
  let ready = false, from = null, over = false, n = 0, last = 0, unsaid = 0;

  // where both frames of an exchange lie, a next one starts once a wire moves after a last one has ended
  function where(frames, at) {
    for (const [i, f] of frames.entries()) {
      f.at = i && clocked ? frames[0].at + frames[0].long + s.after[0] * f.bit : pair.after(f.wire, Math.max(at, last)) - f.lag;
      last = f.at + f.long + 3;
    }
    return frames;
  }

  // a request and its answer as chip B means these, and as chip A does, or nothing if chip A never learned to say so
  function message(turn) {
    const said = request(s, roll, turn), told = reply(s, said, memory);
    if (!readings) return [said, told, said, told];
    try {
      return [said, told, ...readings.heard(encode(s, s.send, said), encode(s, s.reply, told))];
    } catch (e) {
      if (!(e instanceof Wrong)) throw e;
    }
  }

  function* asks() {
    yield* load(one, sides[0]);
    while (!ready) yield 200;
    yield 2 * s.gap * ns(1e9) / s.rate; // wires rest before a first frame
    yield* one.go();
    for (from = pair.clock; n < most && pair.clock - from < ENOUGH; n++) {
      const all = message(n), got = {}, at = pair.clock, before = heard.length;
      if (!all) {
        unsaid++;
        continue;
      }
      const [said, told, mine, due] = all;
      yield* say(one, own.send, mine);
      const state = yield* pull(one); // 0 for a good answer, 1 for a broken one and 2 for none
      if (state === 0) yield* hear(one, own.reply, mine, got);
      // our second chip may tell its host later, and each word takes a while
      const words = open(own.send).reduce((n, f) => n + mine[f.name].length * (f.bits > 16 ? 2 : 1), 0);
      for (let i = 0; i < 40 + 2 * words && heard.length === before; i++) yield 250;
      const [ask] = heard.splice(before), answer = ask && reply(s, ask, memory), same = (a, b) => String(a) === String(b);
      const answers = ask && s.reply.length ? [placed(s, s.reply, answer, clocked ? 0 : pair.slow, lasts(sides[1], s.reply, answer))] : [];
      const frames = where([placed(s, s.send, said, 1 - 1 / scale, lasts(sides[0], s.send, said)), ...answers], waits ? at : 0), room = s.gap * frames[0].bit / 2;
      const good = state === 0 && same(spoken(own.reply, got), spoken(own.reply, due)); // a wrong answer has no names which chip B knows
      const turn = {
        at: waits ? at : Math.round(frames[0].at - room), end: waits ? pair.clock : Math.round(last + room), state, frames,
        said: spoken(s.send, said), heard: ask && spoken(s.send, ask), answer: state !== 0 ? null : !readings ? spoken(s.reply, got) : good ? spoken(s.reply, told) : null,
      };
      tell({ turn: { ...turn, right: good && ask !== undefined && same(turn.said, turn.heard) } });
    }
    over = true;
  }
  function* answers() {
    yield* load(two, sides[1], memory);
    yield* two.go();
    for (ready = true; ;) {
      const got = fixed(s.send);
      if (open(s.send).length) yield* hear(two, s.send, got, got);
      else yield* pull(two);
      heard.push(got);
    }
  }

  one.start(asks());
  two.start(answers());
  while (!over && pair.clock < LONGEST) {
    pair.run(PART);
    tell({ trace: { wires: Uint32Array.from(pair.trace.splice(0)) }, clock: pair.clock, from });
    await pause?.();
  }
  if (n && unsaid === n) throw mistaken("chip A has no words for any of these messages");
  return { from, clock: pair.clock, turns: n, unsaid };
}
