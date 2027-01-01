// draws digits to a built site without a browser, every byte must come back and each drawing must get its right name
// number.mjs quick tries some of all wires, number.mjs part/parts tries every one
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { assemble } from "../asm.js";
import { sameGuess, short } from "../names.js";
import { dots, SAMPLES } from "../number.js";
import { number, truth } from "../run.js";
import { Sim } from "../sim.js";
import { sums } from "./plain.mjs";

const SITE = join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const core = await create();
const source = readFileSync(join(SITE, "programs/number.s"), "utf8");
const prog = assemble(source);
const DOTS = 16; // as in number.s
const quick = process.argv[2] === "quick";
const [part, parts] = quick ? [0, 7] : (process.argv[2] ?? "0/1").split("/").map(Number);
let bad = 0, runs = 0;

let seed = 1 + part;
const random = () => (seed = seed * 48271 % 2147483647) / 2147483647;
const near = (most) => (random() * 2 - 1) * most;
const rows = (bytes) => Array.from({ length: 16 }, (_, i) => bytes[2 * i] << 8 | bytes[2 * i + 1]);

// a sample turned, slanted, shaken and of another size
function bent(digit) {
  const turn = near(0.25), slant = near(0.3), wide = 1 + near(0.3), shake = 0.03;
  return SAMPLES[digit].map((stroke) => stroke.map(([x, y]) => {
    const a = (x - 0.5) * wide - (y - 0.5) * slant + near(shake), b = y - 0.5 + near(shake);
    return [a * Math.cos(turn) - b * Math.sin(turn), a * Math.sin(turn) + b * Math.cos(turn)];
  }));
}

// nothing, one dot, a corner, all ink, bars, a chess board and noise
const ODD = [() => 0, (i) => (i === 9 ? 64 : 0), (i) => (i < 5 ? 0xf800 : 0), () => 0xffff, (i) => (i & 2 ? 0xffff : 0),
  (i) => (i & 1 ? 0xaaaa : 0x5555), () => random() * 65536 | 0].map((f) => Array.from({ length: 16 }, (_, i) => f(i)));

// a last race out of recorded events
class Race {
  constructor() {
    this.copies = new Map();
    this.drops = [];
    this.answer = null;
  }

  add(events) {
    for (let i = 0; i < events.length; i += 6) {
      const what = events[i + 2], kind = what & 255, slot = what >> 8 & 255;
      if (kind === 1 && (events[i + 4] & 65535) === 32) this.copies.set(slot, events[i + 5] & 15);
      if ((kind !== 3 && kind !== 4) || !this.copies.has(slot)) continue;
      this.drops.push(this.copies.get(slot));
      if (kind === 4) this.answer = this.copies.get(slot);
      this.copies.delete(slot);
    }
  }

  // worst digit drops first, and best one stays
  faults(sum, digit) {
    const out = [], best = sum.indexOf(Math.max(...sum));
    if (digit !== best || this.answer !== best) out.push(`named ${digit}, last copy ${this.answer}, best sum ${best}`);
    if (this.drops.length !== 11) out.push(`${this.drops.length} drops`);
    if (this.drops.some((d, i) => i && sum[this.drops[i - 1]] > sum[d])) out.push(`drops ${this.drops} for sums ${sum}`);
    return out;
  }
}

function check(name, faults) {
  runs++;
  bad += faults.length > 0;
  if (faults.length) console.log(`FAIL ${name}, ${faults.join(", ")}`);
}

// from wires to a name
async function draw(choice, bytes, digit) {
  const race = new Race();
  const r = await number(core, source, choice, bytes, (m) => m.trace && race.add(m.trace.events));
  const faults = race.faults(sums(rows(bytes), prog), r.digit);
  if (!r.verdict || !sameGuess(r.verdict, truth(choice))) faults.push(`verdict ${r.verdict ? short(r.verdict) : "none"}`);
  if (digit !== null && r.digit !== digit) faults.push(`digit ${r.digit} for ${digit}`);
  const got = r.got.map((w) => (choice.kind === "i2c" ? w >> 1 & 255 : w));
  if (bytes.some((b, i) => got[r.first + i] !== b) || r.got.some((w, i) => w !== r.sent[i])) faults.push(`got ${r.got} of ${r.sent}`);
  if (r.lost) faults.push("recorder lost input");
  check(short(truth(choice)), faults);
}

const WIRES = [0, 1, 2, 3], mixes = [];
for (const wire of WIRES) for (const baud of [460800, 230400, 115200]) for (const inverted of [false, true]) mixes.push({ kind: "uart", wire, baud, inverted });
for (const scl of WIRES) for (const sda of WIRES) for (const khz of [100, 400]) if (scl !== sda) mixes.push({ kind: "i2c", scl, sda, khz });
for (const cs of WIRES) for (const sck of WIRES) for (const mosi of WIRES) for (const mode of WIRES) {
  if (new Set([cs, sck, mosi]).size === 3) mixes.push({ kind: "spi", cs, sck, mosi, miso: 6 - cs - sck - mosi, mode });
}
for (const [i, choice] of mixes.entries()) {
  if (i % parts !== part) continue;
  await draw(choice, dots(SAMPLES[i % 10]), i % 10);
  if (quick) continue;
  await draw(choice, dots(bent(random() * 10 | 0)), null);
  await draw(choice, Uint8Array.from(ODD[(i / parts | 0) % ODD.length].flatMap((r) => [r >> 8, r & 255])), null);
}
console.log(`${runs} drawings sent over ${quick ? "some" : "all"} of ${mixes.length} wire mixes, part ${part} of ${parts}, ${bad} failed`);

// many more drawings straight into memory
const sim = new Sim(core);
let done = false;
function* host() {
  yield* sim.load(prog);
  for (let n = 0; n < (quick ? 60 : 400); n++) {
    const drawing = n < ODD.length ? ODD[n] : n % 5 ? rows(dots(bent(n % 10))) : Array.from({ length: 16 }, () => random() * 65536 & random() * 65536);
    const race = new Race();
    yield* sim.frame(2, { addr: DOTS, words: drawing });
    sim.take();
    yield* sim.go(prog.labels.digit);
    let word = null;
    for (let i = 0; word === null && i < 100; i++) {
      yield 1000;
      word = yield* sim.pull(1);
    }
    race.add(sim.take().events);
    check(`drawing ${drawing.map((r) => r.toString(16))}`, race.faults(sums(drawing, prog), word === null ? null : word & 15));
  }
  done = true;
}
sim.start(host());
while (!done) sim.run(20000);
console.log(`${runs} drawings named, ${bad} failed`);
process.exit(bad ? 1 : 0);
