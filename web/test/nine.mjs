// hides devices of all nine kinds from a built site without a browser, every name, wire and word must be right
// nine.mjs quick tries each kind twice, nine.mjs part/parts tries many wire orders and rates, then recordings of real devices
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { assemble } from "../asm.js";
import { meaning } from "../meaning.js";
import { long, Plan, reason, sameGuess, short } from "../nine.js";
import { hide } from "../run.js";
import { spare, Trace } from "../trace.js";
import { DEVICES, paced, truth } from "../unknown.js";

const SITE = join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const core = await create();
const prog = assemble(readFileSync(join(SITE, "programs/nine.s"), "utf8"));
const plan = new Plan(prog);
const quick = process.argv[2] === "quick";
const [part, parts] = quick ? [0, 1] : (process.argv[2] ?? "0/1").split("/").map(Number);
const only = process.argv[3]?.split(",");
let bad = 0, runs = 0, clocks = 0, seconds = 0;

let seed = 7 + part;
const random = () => (seed = seed * 48271 % 2147483647) / 2147483647;
const any = (list) => list[Math.floor(random() * list.length)];
const mixed = () => [0, 1, 2, 3].map((v) => [random(), v]).sort((a, b) => a[0] - b[0]).map((p) => p[1]);

const RATES = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600];
const PICK = {
  uart: ([wire]) => ({ wire, baud: any(RATES), inverted: any([true, false]) }),
  spi: ([cs, sck, mosi, miso]) => ({ cs, sck, mosi, miso, mode: any([0, 1, 2, 3]) }),
  i2c: ([scl, sda]) => ({ scl, sda, khz: any([100, 400]) }),
  usb: ([dm, dp]) => ({ dm, dp }),
  ethernet: ([rd]) => ({ rd }),
  jtag: ([tck, tms, tdi, tdo]) => ({ tck, tms, tdi, tdo, id: any([0x4ba00477, 0x0362d093]) }),
  swd: ([clk, dio]) => ({ clk, dio, id: any([0x2ba01477, 0x0bc12477]) }),
  ps2: ([clk, dat]) => ({ clk, dat }),
  can: ([rx]) => ({ rx, rate: any([1000000, 500000, 250000, 125000, 100000, 83333]) }),
};
const TEXTS = ["hello, chip!", "which wire is this?", "Jane Street 2027"];

// words on a lane must agree with wires its copy really held
function lane(life) {
  if (spare(life)) return [];
  const text = reason(life, prog);
  if (/undefined|NaN|broke a claim/.test(text)) return [`odd reason ${text}`];
  const pins = [life.pins & 31, life.pins >> 5 & 31].map((n) => n - 20).filter((n) => n >= 0 && n < 4);
  const mine = Object.values(life.guess).filter((v) => typeof v === "number" && v < 4);
  return pins.every((n) => mine.includes(n)) ? [] : [`${short(life.guess)} used wires ${pins}`];
}

// a chip may begin in midst of a message, and a uart may tell some wrong bytes until it finds a first bit
function follows(kind, { got, sent }) {
  for (let skip = 0; skip <= (kind === "uart" ? 8 : 0); skip++) {
    if (sent.some((_, from) => got.slice(skip).every((w, i) => w === sent[(from + i) % sent.length]))) return true;
  }
  return false;
}

async function find(kind, record = null) {
  const order = mixed(), text = kind === "ps2" ? "hi chip" : any(TEXTS);
  const choice = record ? paced({ kind, ...Object.fromEntries(record.wires.map((name, i) => [name, order[i]])) }, record) : { kind, ...PICK[kind](order) };
  const trace = new Trace(plan), faults = [];
  let letters = [], at = 0;
  const r = await hide(core, prog, choice, [...new TextEncoder().encode(text)], (m) => {
    if (m.trace) trace.add(m.trace);
    if (m.name) at = m.clock - trace.mark;
    if (m.name && record) choice.told = m.wire;
    if (m.letters) letters = m.letters;
  }, undefined, record);
  const want = truth(choice);
  if (!r.name || !sameGuess(r.name, want)) faults.push(`name ${short(r.name)}`);
  if (!trace.winner) faults.push("no lane won");
  else if (r.name && !sameGuess(trace.winner.guess, r.name) && trace.winner.guess.kind !== "debug") faults.push(`lane ${short(trace.winner.guess)} won`);
  if (!r.whole) faults.push(`message not back, got ${r.got} of ${r.sent}`);
  if (!follows(kind, r)) faults.push(`got ${r.got} of ${r.sent}`);
  const said = record ? (record.letters.any ?? record.letters[choice.told]).join("") : kind === "i2c" ? text + text : text;
  if (letters.join("") !== said && (record || !["ethernet", "jtag", "swd"].includes(kind))) faults.push(`letters ${letters.join("")}`);
  if (record && !meaning(record.name, r.sent, letters)) faults.push("no meaning");
  for (const life of trace.ends) faults.push(...lane(life));
  runs++;
  bad += faults.length > 0;
  clocks += r.clocks;
  seconds += r.seconds;
  const all = `${record ? `${record.name}, ` : ""}${long(want)}, ${trace.ends.length} guesses ended in ${trace.rounds.length} rounds, name after ${(at / 60000).toFixed(2)} ms`;
  console.log(faults.length ? `FAIL ${all}, ${[...new Set(faults)].slice(0, 6).join(", ")}` : `ok ${all}`);
}

const tries = quick ? 2 : 8;
const wanted = (name) => !only || only.includes(name);
for (const kind of Object.keys(DEVICES).filter(wanted)) for (let i = 0; i < tries; i++) await find(kind);
for (const [, name, file] of readFileSync(join(SITE, "lab.html"), "utf8").matchAll(/value="?(\w+)"? data-of="?\w+"? data-file="?([\w/.]+)/g)) {
  const record = { name, ...JSON.parse(readFileSync(join(SITE, file), "utf8")) };
  if (wanted(name)) for (let i = 0; i < tries; i++) await find(record.kind, record);
}
console.log(`${clocks} clocks in ${seconds.toFixed(1)} s, ${Math.round(clocks / seconds)} clocks per second`);
console.log(`${bad} of ${runs} runs failed`);
process.exit(bad ? 1 : 0);
