// plays recordings of our page to our chip and tells how each guess ended, no browser needed
// node web/test/story.mjs plays all, and node web/test/story.mjs clock scl=2 sda=0 only one, with all numbers for a picture
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { assemble } from "../asm.js";
import { meaning } from "../meaning.js";
import { long, Plan } from "../nine.js";
import { hide } from "../run.js";
import { BIT, FOREVER, Trace } from "../trace.js";
import { paced } from "../unknown.js";

const SITE = process.env.SITE ?? join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const core = await create(), prog = assemble(readFileSync(join(SITE, "programs/nine.s"), "utf8"));
const [only, ...roles] = process.argv.slice(2);
let bad = 0;

// wires of a guess, in an order its protocol gives them
const held = ({ kind, ...g }) => ({ ethernet: [g.wire], uart: [g.wire], can: [g.wire], debug: [g.clk, g.dat, g.tdo], jtag: [g.tck, g.tms, g.tdo],
  swd: [g.clk, g.dio], ps2: [g.clk, g.dat], i2c: [g.scl, g.sda], usb: [g.dm, g.dp], spi: [g.cs, g.sck, g.data] })[kind].filter((n) => n >= 0 && n < 4);

// drops points near a straight piece
function few(p, near = 2.5) {
  const [[x0, y0], [x1, y1]] = [p[0], p.at(-1)];
  const off = p.map(([x, y]) => Math.abs(y0 + (y1 - y0) * (x - x0) / (x1 - x0 || 1) - y)), most = Math.max(...off.slice(1, -1), 0), at = off.indexOf(most, 1);
  return most > near ? [...few(p.slice(0, at + 1)).slice(0, -1), ...few(p.slice(at))] : [p[0], p.at(-1)];
}

for (const [, name, kind, file] of readFileSync(join(SITE, "lab.html"), "utf8").matchAll(/value="?(\w+)"? data-of="?(\w+)"? data-file="?([\w/.]+)/g)) {
  if (only && only !== name) continue;
  const record = { name, ...JSON.parse(readFileSync(join(SITE, file), "utf8")) };
  const wires = roles.length ? roles.map((r) => r.split("=")).map(([role, n]) => [role, +n]) : record.wires.map((role, i) => [role, i]);
  const t = new Trace(new Plan(prog)), told = [];
  const r = await hide(core, prog, paced({ kind, ...Object.fromEntries(wires) }, record), null, (m) => (m.trace ? t.add(m.trace) : told.push(m)), undefined, record);
  const us = (clock) => Math.round((clock - t.mark) / 6) / 10, done = t.settled ?? FOREVER;
  const rounds = t.rounds.filter((round) => round.start <= done).map((round) => {
    const copies = new Map();
    for (const l of t.lanes.flat().filter((l) => l.round === round && l.guess)) {
      const c = copies.get(l.copy) ?? { wires: held(l.guess), end: "", at: 0 }, at = us(Math.min(l.end, done));
      const end = l === t.winner ? "left" : l.how === "failed" ? "wrong" : "open";
      if (c.end !== "left" && (end === "left" || at >= c.at)) Object.assign(c, { end, at }); // a guess may go on in two copies
      copies.set(l.copy, c);
    }
    return { title: round.title, start: us(round.start), guesses: [...copies].sort(([a], [b]) => a - b).map(([, c]) => c) };
  });
  const all = rounds.flatMap((round) => round.guesses), n = (end) => all.filter((g) => g.end === end).length;
  const named = told.find((m) => m.name), last = told.findLast((m) => m.words);
  bad += !named || !r.whole;
  console.log(`${named && r.whole ? "ok" : "FAIL"} ${name}, ${all.length} guesses in ${rounds.length} rounds, ${n("wrong")} proven wrong, ${n("open")} open, ${n("left")} left after ${us(t.settled)} us, ` +
    `name read after ${named && us(named.clock)} us, ${last?.words.length ?? 0} words by ${last && us(last.clock)} us, ${named ? long(r.name) : "no name"}. ${meaning(name, r.sent, last?.letters ?? [])}`);
  if (!only || !named) continue;
  for (const { title, start, guesses } of rounds) console.log(`${title} from ${start} us, ${guesses.map((g) => `${g.wires.join("")} ${g.end}${g.end === "open" ? "" : ` at ${g.at}`}`).join(", ")}`);
  // our tape plays four wires, so each edge there tells which moment our chip hears
  const edges = (bit) => [0, 1, 2, 3].map((w) => t.wires[bit + w]).map((w) => [...w.at.subarray(0, w.n)]);
  const real = edges(BIT.uio).map((at) => at.filter((c) => c >= t.mark - 60)), tape = edges(BIT.tape), begins = [...rounds.slice(1).map((_, i) => t.rounds[i + 1].start), t.settled];
  const lines = begins.map((from, i) => {
    const until = begins[i + 1] ?? last.clock, points = [];
    for (let w = 0; w < 4; w++) {
      const back = t.wires[BIT.tape + w].level(from) ^ t.wires[w].level(t.mark - 61); // a tape which starts again may move this wire once
      tape[w].filter((c) => c > from && c < until).slice(back).forEach((c, k) => real[w][k] !== undefined && points.push([us(c), us(real[w][k])]));
    }
    return points.length > 1 ? few(points.sort((a, b) => a[0] - b[0])) : points;
  });
  const live = [...t.wires[BIT.live].at.subarray(0, t.wires[BIT.live].n)].map(us);
  console.log(JSON.stringify({ first: [0, 1, 2, 3].map((w) => t.wires[w].level(t.mark - 61)), real: real.map((at) => at.map(us).filter((v) => v < 170)), begins: begins.map(us), lines, live, edges: real.map((at) => at.length) }));
}
process.exit(bad ? 1 : 0);
