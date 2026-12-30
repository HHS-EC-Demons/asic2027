// one or two of our chips, each with any program and a host of its own, on wires between both
import { AsmError, assemble, SLOTS } from "./asm.js";
import { ns, Sim } from "./sim.js";

const PART = 6000; // clocks between two looks of our page
const GLOW = ns(30000); // an infrared receiver holds its output low for this long after a flash
const PINS = { uio: [0, 8], uo: [8, 6], ui: [14, 5] }; // first bit and count, as bits of a chip's levels
export const ALL = 19;
const BY_NAME = [...Array(8).keys()].map((i) => `uio${i} uio${i}`).concat([...Array(5).keys()].flatMap((i) => [`uo${i} ui${i}`, `ui${i} uo${i}`])).join(", ");

const PIN = /^(uio|uo|ui)(\d)$/, CYCLE = /^[1-9]\d*$/;
function pin(name) {
  const [, kind, n] = PIN.exec(name) ?? [];
  if (!kind || n >= PINS[kind][1]) throw new AsmError(`Wires cannot take ${name}. Write a pin of chip A, then one of chip B, such as uo0 ui0.`);
  return PINS[kind][0] + Number(n);
}
export const named = (bit) => Object.entries(PINS).map(([kind, [first, count]]) => bit >= first && bit < first + count && `${kind}${bit - first}`).find(Boolean);

// wires such as tx uo0 ui0, rx ui0 uo0, first a name if a wire has one, then a pin of chip A and one of chip B
// if nobody says more, uio pins of one name are joined, and uo0 of each chip goes to ui0 of another
// each wire rests high and a low level wins, a last word says otherwise
//   low    rests low, and a high level wins
//   not    a ui pin hears its opposite
//   light  an infrared receiver stands before a ui pin and is low while light flickers, light60 for 60 clocks after a flash
//   uo0    rests high only while this pin of either chip is high, as a pull up which a chip turns on
//   +uo1   a driver with an enable pin behind each uo pin, which drives only while uo1 of its own chip is high, or low with -uo1
// a number in place of a pin is a clock from outside with so many clocks in each cycle, such as field ui0 480
export function nets(text) {
  let all = [];
  for (const part of (text.trim() || BY_NAME).split(",")) {
    const words = part.trim().split(/\s+/), name = PIN.test(words[0]) || CYCLE.test(words[0]) ? "" : words.shift(), [a, b, how = "", more] = words;
    if (!b || more) throw new AsmError(`Wires cannot take ${part.trim() || "an empty place"}. Write a pin of chip A, then one of chip B, such as uo0 ui0.`);
    const cycle = Number([a, b].find((word) => CYCLE.test(word)) ?? 0), ends = [a, b].flatMap((word, i) => (CYCLE.test(word) ? [] : [i * ALL + pin(word)]));
    const [, hold] = /^light(\d*)$/.exec(how) ?? [], [, on, enable] = /^([+-])(.+)$/.exec(how) ?? [];
    const pull = ["", "low", "not"].includes(how) || hold !== undefined || on ? null : pin(how) - 8, gate = on ? pin(enable) - 8 : null;
    if ([pull, gate].some((n) => n !== null && (n < 0 || n > 5))) throw new AsmError(`Wires cannot take ${how}. Only uo0 to uo5 can turn on a pull up or a driver.`);
    const old = all.filter((net) => net.pins.some((p) => ends.includes(p))); // a pin joins all its wires to one
    all = all.filter((net) => !old.includes(net));
    all.push({
      name: old.find((net) => net.name)?.name ?? name, pins: [...new Set([...old.flatMap((net) => net.pins), ...ends])],
      how: how || (old[0]?.how ?? ""), pull: pull ?? old[0]?.pull ?? null, gate: gate ?? old[0]?.gate ?? null, hold: Number(hold) || (old[0]?.hold ?? GLOW), until: 0, cycle: cycle || (old[0]?.cycle ?? 0),
    });
  }
  return all;
}

// what a host does, numbers and "text" go to queue 0, others name their place first
//   q2 5 6     these words go to queue 2
//   m16 7 8    memory from word 16 on, before a program starts
//   c1 0x8c    a polynomial for slot 1, before a program starts
//   go send    a program starts at this label and not at its first line, and more than one may start
//   wait 50    once both chips run and all words before are taken, 50 us pass
//   read 1     a host reads queue 1 too, where only a part of a program which it did not start would empty this queue
export function orders(text) {
  const out = { q: [], m: [], c: [], go: [], read: [] };
  let kind = "q", n = 0;
  const put = (v) => out[kind].push([kind === "q" ? n : n++, v]);
  const parts = text.match(/"[^"]*"|\S+/g) ?? [];
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i], place = /^([qmc])(\d+)$/.exec(part);
    if (part === "go") out.go.push(parts[++i] ?? "");
    else if (part === "wait" && parts[i + 1] <= 1e5) out.q.push(["wait", Number(parts[++i])]);
    else if (part === "read" && /^[0-7]$/.test(parts[i + 1])) out.read.push(Number(parts[++i]));
    else if (place && place[2] < { q: 8, m: 512, c: 2 }[place[1]]) [kind, n] = [place[1], Number(place[2])];
    else if (/^".*"$/.test(part)) for (const byte of new TextEncoder().encode(part.slice(1, -1))) put(byte);
    else {
      const v = /^(0x[\da-f]+|\d+)$/i.test(part) ? Number(part) : NaN;
      if (!(v < (kind === "c" ? 2 ** 32 : 65536))) throw new AsmError(`Input cannot take ${part}. Write numbers such as 0x41, or text in quotes.`);
      put(v);
    }
  }
  return out;
}

// a source with other constants, so slow wires become quick enough to watch, or other numbers where a program gives them no name
export function quicker(source, constants) {
  return Object.entries(constants).reduce((text, [name, v]) => (/^\d+$/.test(name) ? text.replace(new RegExp(`\\b${name}\\b`, "g"), v)
    : text.replace(new RegExp(`^(\\s*\\.equ\\s+${name}\\s+)[^\\s#]+`, "m"), `$1${v}`)), source);
}

// queues a program fills and never empties itself, so these are for its host
const SYSTEM = 3, PUSH = 4, PULL = 5;
function told(code) {
  const queues = (what) => code.filter((w) => w >>> 30 === SYSTEM && (w >>> 26 & 15) === what).map((w) => w & 7), emptied = queues(PULL);
  return [...new Set(queues(PUSH))].filter((q) => !emptied.includes(q)).sort();
}

const ROOM = 15; // words an empty queue takes at once
const memory = (core) => Uint16Array.from({ length: 512 }, (_, at) => core._data(at));

// loads a program, starts it, gives it words and reads all it tells
function* host(sim, { prog, todo }, got, ready, both) {
  yield* sim.load(prog);
  for (const [at, v] of todo.m) yield* sim.frame(2, { addr: at, words: [v] });
  for (const [slot, v] of todo.c) yield* sim.frame(10, { addr: 2 * slot, words: [v % 65536, Math.floor(v / 65536)] });
  while (!ready()) yield 100;
  got.before = memory(sim.core);
  for (const pc of todo.pcs) {
    yield* sim.frame(6, { words: [pc] });
    got.runs = true;
    yield 200;
  }
  got.from = sim.clock;
  const words = [...todo.q], queues = [...new Set([...told(prog.code), ...todo.read])];
  let to = 0, until = 0; // queue of our last words, and a clock before which no more go in
  for (;;) {
    got.left = words.filter(([q]) => q === 0).length;
    const now = (yield* sim.frame(8, { read: 4 }))[3]; // a bit for each queue with words in it, then one for each with room
    let still = true;
    if (words[0]?.[0] === "wait") {
      if (!(now >> to & 1) && both()) until = sim.clock + ns(1000 * words.shift()[1]);
    } else if (words.length && sim.clock >= until) {
      to = words[0][0];
      let n = now >> 8 + to & 1;
      while (n && !(now >> to & 1) && n < ROOM && words[n]?.[0] === to) n++;
      if (n) yield* sim.push(to, words.splice(0, n).map(([, v]) => v));
      still = !n;
    }
    for (const q of queues) {
      if (!(now >> q & 1)) continue;
      still = false;
      for (let v; (v = yield* sim.pull(q)) !== null;) got.words.push([q, v, sim.clock]);
    }
    if (still) yield 300;
  }
}

// ---- both chips and all wires between them ----
// each change of a trace holds a clock, pins of chip A and of chip B with a last 8 bits for uio pins which drive, a level of each wire,
// and on which wires chip A and on which chip B speaks
export const CHANGE = 6;
class Bench {
  constructor(cores, wires, got) {
    this.sims = cores.map((core) => new Sim(core));
    for (const sim of this.sims) sim.live = true;
    Object.assign(this, { nets: wires, got, was: [], due: Infinity, trace: [], last: [], said: [] });
    this.join();
  }

  get clock() {
    return this.sims[0].clock;
  }

  join() {
    const { sims: [a, b], was, clock, got } = this, outs = [a.core._pins(), b ? b.core._pins() : 0], up = got[0].runs;
    if (outs[0] === was[0] && outs[1] === was[1] && a.levels === was[2] && up === was[3] && clock < this.due) return;
    if (b) this.wire(outs);
    this.was = [...outs, a.levels, up];
    const pins = [a, b].map((sim, i) => (sim ? sim.seen() & 255 | sim.outputs() << 8 | sim.levels >> 8 << 14 | (outs[i] >> 16 & 255) << ALL : 0));
    if (!b) { // each pin of one chip alone is a wire, where a device speaks if our chip does not
      const level = pins[0] & (1 << ALL) - 1, mine = outs[0] >> 16 & 255 | 63 << 8;
      this.said = [level, mine, ~(level | mine) & 255 | 31 << 14];
    }
    const now = [...pins, ...this.said];
    if (now.every((v, i) => v === this.last[i])) return;
    this.last = now;
    this.trace.push(clock, ...now);
  }

  // gives each wire one level, and each pin which listens gets this level
  wire(outs) {
    const next = this.sims.map((sim) => sim.levels);
    const drives = (p) => { // 0 or 1, or null for a pin which lets go
      const chip = p < ALL ? 0 : 1, out = outs[chip], n = p % ALL;
      if (!this.got[chip].runs) return null; // a new chip holds uo pins high, which could be light, so it joins once its program runs
      return n >= 14 || n < 8 && !(out >> 16 + n & 1) ? null : out >> (n < 8 ? 8 + n : n - 8) & 1;
    };
    const enabled = (net, p) => net.gate === null || p % ALL < 8 || drives((p < ALL ? 0 : ALL) + 8 + net.gate) === Number(net.how[0] === "+");
    this.due = Infinity;
    this.said = [0, 0, 0];
    for (const [k, net] of this.nets.entries()) {
      const all = net.pins.map((p) => (enabled(net, p) ? drives(p) : null)), light = net.how.startsWith("light"), wins = Number(light || net.how === "low");
      const rest = net.pull === null ? 1 - wins : Number(outs.some((out) => out >> net.pull & 1));
      let level = all.includes(wins) ? wins : all.includes(1 - wins) ? 1 - wins : rest;
      if (net.cycle) {
        const half = net.cycle / 2, n = Math.floor(this.clock / half);
        level = n & 1;
        this.due = Math.min(this.due, Math.ceil((n + 1) * half));
      }
      // a chip speaks where its level wins, or where no other chip drives
      let some = 0, strong = 0; // 1 for chip A and 2 for chip B
      net.pins.forEach((p, i) => {
        if (all[i] !== null) some |= p < ALL ? 1 : 2;
        if (all[i] === wins) strong |= p < ALL ? 1 : 2;
      });
      const who = strong || some % 3;
      [level, who & 1, who >> 1].forEach((bit, i) => (this.said[i] |= bit << k));
      if (light) {
        if (level) net.until = this.clock + net.hold;
        level = Number(this.clock >= net.until);
        if (!level) this.due = Math.min(this.due, net.until);
      }
      net.pins.forEach((p, i) => {
        const chip = p < ALL ? 0 : 1, n = p % ALL;
        if (n >= 8 && n < 14) return;
        const alone = n < 8 && all[i] !== null && !all.some((v, k) => k !== i && v === 0); // a chip reads by itself what it drives alone
        const bit = 1 << (n < 8 ? n : n - 6), high = n >= 14 && net.how === "not" ? !level : alone || level;
        next[chip] = high ? next[chip] | bit : next[chip] & ~bit;
      });
    }
    this.sims.forEach((sim, i) => {
      if (sim.levels === next[i]) return;
      sim.levels = next[i];
      sim.send();
    });
  }

  run(clocks) {
    for (const end = this.clock + clocks; this.clock < end;) {
      for (const sim of this.sims) sim.run(1);
      this.join();
    }
    for (const sim of this.sims) {
      sim.core._drop();
      sim.pins.length = 0;
    }
  }
}

// runs a program on chip A for some clocks, beside chip B with a program of its own, or a device from outside, or nothing
//   sides holds { source, name, input } for each chip, device(sim) gives what an outside device does
export async function play(cores, { sides, wires = "", clocks }, device, tell, pause) {
  const all = sides.map(({ source, name, input }) => {
    const prog = assemble(source, name), todo = orders(input), { labels } = prog, none = todo.go.find((label) => !(label in labels));
    if (none !== undefined) throw new AsmError(`${name} has no label ${none || "behind go"}. Take one of ${Object.keys(labels).join(", ")}.`);
    const all = Object.values(prog.starts); // of a text with several programs, each starts
    return { prog, todo: { ...todo, pcs: todo.go.length ? todo.go.map((label) => labels[label]) : all.length ? all : [0] } };
  });
  const got = all.map(() => ({ words: [], told: 0, from: null }));
  const bench = new Bench(cores.slice(0, all.length), all.length > 1 ? nets(wires) : [], got);
  const talk = device?.(bench.sims[0]);
  // chip B starts first, so nobody speaks to a chip which does not run yet
  const run = (some) => some.every(({ from }) => from !== null);
  bench.sims.forEach((sim, i) => sim.start(host(sim, all[i], got[i], () => i || run(got.slice(1)), () => run(got))));
  let begun = false;
  const over = () => got[0].from !== null && bench.clock >= got[0].from + clocks;
  while (!over()) {
    bench.run(got[0].from === null ? 500 : Math.min(PART, got[0].from + clocks - bench.clock));
    if (talk && !begun && got[0].from !== null) {
      bench.sims[0].start(talk);
      begun = true;
    }
    tell({ trace: { clock: bench.clock, wires: Uint32Array.from(bench.trace.splice(0)) }, from: got[0].from, words: got.map((one) => one.words.slice(one.told, one.told = one.words.length)) });
    await pause?.();
  }
  const end = ({ core }, { words, before, left }) => {
    const { queues, threads } = state(core);
    return { queues, threads, words, before, after: memory(core), left: left + queues[0].length }; // words nobody has said yet
  };
  return { from: got[0].from, clock: bench.clock, sides: bench.sims.map((sim, i) => end(sim, got[i])) };
}

// queues and threads as they stand now
function state(core) {
  const queues = Array.from({ length: 8 }, (_, q) => {
    const both = core._queue(q), wp = both >> 5, rp = both & 31;
    return Array.from({ length: (wp - rp) & 31 }, (_, i) => core._data(128 + q * 16 + ((rp + i) & 15)));
  });
  const NAMES = ["alive", "alone", "x", "y", "z", "p", "q", "pc", "late"];
  const threads = Array.from({ length: SLOTS }, (_, n) => ({
    ...Object.fromEntries(NAMES.map((k, i) => [k, core._slot(n, i)])),
    page: Array.from({ length: 16 }, (_, i) => core._data(256 + n * 16 + i)),
  }));
  return { queues, threads };
}
