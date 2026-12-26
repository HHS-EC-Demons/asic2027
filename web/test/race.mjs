// plays unknown devices to a built site without a browser, every verdict and byte must be right
import { readFileSync } from "node:fs";
import { join } from "node:path";

const SITE = join(import.meta.dirname, "../../site");
const load = (name) => import(join(SITE, name));
const { default: create } = await load("core.js");
const { identify, truth } = await load("run.js");
const { sameGuess, short, guess, reason } = await load("names.js");
const { assemble } = await load("asm.js");
const { Trace } = await load("trace.js");

const core = await create();
const source = readFileSync(process.env.IDENTIFY ?? join(SITE, "programs/identify.s"), "utf8");
const prog = assemble(source);
const TEXT = "hello, which wire is this?";
let bad = 0, clocks = 0, seconds = 0;

// chip may pick a slower rate once a lane has won
const anyRate = (g) => ({ ...g, baud: 0 });

async function race(choice, text = TEXT) {
  const trace = new Trace();
  const words = []; // clocks on which words of queue 1 came
  const r = await identify(core, source, choice, [...new TextEncoder().encode(text)], (m) => {
    if (m.trace) trace.add(m.trace);
    else words.push(m.clock);
  });
  const want = truth(choice);
  const first = trace.winner && guess(trace.winner.round.y, trace.winner.copy);
  const faults = [];
  if (!r.verdict || !sameGuess(r.verdict, want)) faults.push(`verdict ${r.verdict ? short(r.verdict) : "none"}`);
  if (JSON.stringify(r.got) !== JSON.stringify(r.sent)) faults.push(`got ${r.got} of ${r.sent}`);
  if (r.lost) faults.push("recorder lost input");
  if (!first) faults.push("no lane won");
  else if (!sameGuess(anyRate(first), anyRate(want))) faults.push(`lane ${short(first)} won`);
  if (words[1] && !(trace.winner?.won <= trace.settled && trace.settled < words[1])) faults.push("answer came before it was settled");
  for (const e of trace.ends) faults.push(...lane(e));
  bad += faults.length > 0;
  clocks += r.clocks;
  seconds += r.seconds;
  const all = `${short(want)}, ${r.sent.length} bytes, ${trace.ends.length} guesses removed in ${trace.rounds.length} rounds` +
    (first && r.verdict && !sameGuess(first, r.verdict) ? `, ${first.baud} baud won first` : "");
  console.log(JSON.stringify(text), faults.length ? `FAIL ${all}, ${faults.join(", ")}` : `ok ${all}, ${r.clocks} clocks`);
}

// words on a lane must agree with wires its copy really held
function lane(end) {
  const g = guess(end.round.y, end.copy);
  const pins = [end.pins & 31, end.pins >> 5 & 31].map((n) => n - 20).filter((n) => n >= 0);
  const text = reason(end, prog);
  if (/undefined|NaN|broke a claim/.test(text)) return [`odd reason ${text}`];
  if (!g || text === "claim x < 12 failed") return g ? [`${short(g)} ended as a spare copy`] : [];
  const mine = g.kind === "uart" ? [g.wire] : g.kind === "i2c" ? [g.scl, g.sda] : [g.cs, g.sck, g.data];
  return pins.every((n) => mine.includes(n)) ? [] : [`${short(g)} used wires ${pins}`];
}

const quick = process.argv[2] === "quick";
const RATES = [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600];
// trial of odd messages, prints and never fails
if (process.argv[2] === "odd") {
  for (const text of ["a", "hi", "test", "UUUU", "0000", "\0", "\x7f\x7f", "aaaaaaaaaaaaaaaaaaaa", "@@@@", "1234567890"]) {
    for (const baud of RATES) await race({ kind: "uart", wire: 1, baud, inverted: false }, text);
    for (const baud of RATES.slice(1, 5)) await race({ kind: "uart", wire: 3, baud, inverted: true }, text);
  }
  console.log(`${bad} odd runs wrong`);
  process.exit(0);
}
for (const inverted of [false, true]) {
  for (const [i, baud] of RATES.entries()) {
    if (!quick || i % 3 === 0) await race({ kind: "uart", wire: i % 4, baud, inverted });
  }
}
for (let scl = 0; scl < 4; scl++) {
  for (let sda = 0; sda < 4; sda++) {
    if (scl !== sda && (!quick || scl === 0)) await race({ kind: "i2c", scl, sda, khz: (scl + sda) % 2 ? 100 : 400 });
  }
}
let mode = 0;
for (const cs of [0, 1, 2, 3]) for (const sck of [0, 1, 2, 3]) for (const mosi of [0, 1, 2, 3]) {
  if (new Set([cs, sck, mosi]).size < 3) continue;
  const miso = 6 - cs - sck - mosi;
  mode = (mode + 1) % 4;
  if (!quick || cs === mode) await race({ kind: "spi", cs, sck, mosi, miso, mode });
}
// short, dull and longest messages
for (const text of quick ? [] : ["a", "hi", "\0", "U".repeat(32)]) {
  for (const baud of [921600, 230400, 115200, 57600]) await race({ kind: "uart", wire: 1, baud, inverted: false }, text);
  await race({ kind: "uart", wire: 3, baud: 115200, inverted: true }, text);
  await race({ kind: "i2c", scl: 2, sda: 0, khz: 400 }, text);
  await race({ kind: "spi", cs: 1, sck: 0, mosi: 3, miso: 2, mode: 0 }, text);
  await race({ kind: "spi", cs: 2, sck: 3, mosi: 0, miso: 1, mode: 1 }, text);
}
await race({ kind: "uart", wire: 0, baud: 921600, inverted: false }, "U".repeat(40));
// dull messages look like other rates or levels too
for (const text of quick ? [] : ["hihihihihihihi", "aaaaaaaaaaaaaa", "00000000000000", "AT\r\n".repeat(4)]) {
  for (const inverted of [false, true]) {
    for (const baud of RATES) await race({ kind: "uart", wire: 1, baud, inverted }, text);
  }
}
console.log(`${clocks} clocks in ${seconds.toFixed(1)} s, ${Math.round(clocks / seconds)} clocks per second`);
console.log(`${bad} runs failed`);
process.exit(bad ? 1 : 0);
