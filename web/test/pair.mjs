// two chips of a built site talk without a browser, every message has to arrive and every level has to change where our page draws it
import { join } from "node:path";
import { change, CODES, EXAMPLE } from "../choices.js";
import * as lottery from "../describe/lottery.js";
import { Sheet } from "../describe/sheet.js";
import { converse } from "../pair.js";
import { Levels } from "../trace.js";

const { default: create } = await import(join(import.meta.dirname, "../../site/core.js"));
const cores = [await create(), await create()];
const [part = "talk", ...rest] = process.argv.slice(2); // talk <first language> <seconds>, or flip <codes>
const DRAW = "f0ebcb8c1cecf41385ffd8e2b34037549fad5b035d2374b947ac23c2adcc5cb6", TIGHT = [201, 272, 859, 922]; // one in code uart, three with long levels
const count = { languages: 0, limits: 0, messages: 0, levels: 0 };
let bad = 0;
const fault = (text) => {
  if (++bad < 10) console.log(`FAIL ${text}`);
};

// one conversation with all our page would get
async function run(choice) {
  const got = { turns: [], trace: new Levels(24), text: choice.text };
  await converse(cores, choice, ({ text, turn, trace }) => {
    got.text ??= text;
    if (turn) got.turns.push(turn);
    for (let i = 0; i < (trace?.wires.length ?? 0); i += 2) got.trace.addLevels(trace.wires[i], trace.wires[i + 1]);
  });
  return got;
}

// levels a frame wants against levels on its wire, both chips count whole clocks and hear each other late by a few
function levels({ at, long, changes }, wire, clocked, half) {
  const near = clocked ? 6 : 4, seen = [], end = at + long + (clocked ? -half : near);
  for (let i = wire.before(at - near); i < wire.n && wire.at[i] <= end; i++) seen.push(wire.at[i]);
  // a first bit stands before its clock moves
  const want = changes.map((clock) => at + clock).filter((clock) => !clocked || clock > at + near && clock < end);
  if (clocked) while (seen[0] <= at + near) seen.shift();
  count.levels += want.length;
  return want.length === seen.length && want.every((clock, i) => Math.abs(clock - seen[i]) <= near);
}

async function talk(name, choice) {
  const { text, turns, trace } = await run(choice).catch((e) => ({ text: e.message, turns: null, limit: e.limit || /too long to watch/.test(e.message) || fault(`${name} ended, ${e.stack}`) }));
  if (!turns) return count.limits++;
  const s = new Sheet(text), clocked = s.code === "clock";
  count.languages++;
  turns.forEach(({ right, frames }, i) => {
    count.messages++;
    if (!right) fault(`${name} lost message ${i + 1}\n${text}`);
    frames.forEach((frame, k) => {
      const wire = s.wires.indexOf(k && s.wires.includes("back") ? "back" : "data");
      if (!levels(frame, trace.wires[wire], clocked, 30e6 / s.rate)) fault(`${name} draws ${k ? "answer" : "message"} ${i + 1} off its levels\n${text}`);
    });
  });
}

// each bit of a first message flips once, and a wrong number may never get through a check
async function flip(code) {
  const text = change(EXAMPLE, "code", code), wire = new Sheet(text).wires.indexOf("data"), { turns: [{ frames: [ask] }] } = await run({ text, most: 1 });
  let noticed = 0, same = 0;
  for (let bit = 0; bit < Math.round(ask.long / ask.bit); bit++) {
    const { turns: [turn] } = await run({ text, most: 1, noise: [{ at: Math.round(ask.at + bit * ask.bit), wire, clocks: Math.round(ask.bit) }] });
    if (turn.right) same++;
    else if (turn.state) noticed++;
    else fault(`${code} lets a wrong number through once bit ${bit} flips, ${turn.said} became ${turn.heard}`);
  }
  console.log(`${code}, chip B notices ${noticed} flips and ${same} change nothing`);
}

// each bit of an answer flips once, so chip A may lift select early, and chip B has to let go of its wire before a next message
async function lift(code) {
  const text = change(change(EXAMPLE, "code", code), "rate", 1000000).replace(/^wires .*/m, "$& select").replace(/^send /m, "select  low 2 3\n$&");
  const wire = new Sheet(text).wires.indexOf("data"), { turns: [{ frames: [, answer] }] } = await run({ text, most: 2 });
  let broken = 0;
  for (let bit = 0; bit < Math.round(answer.long / answer.bit); bit++) {
    const { turns: [turn, next] } = await run({ text, most: 2, noise: [{ at: Math.round(answer.at + bit * answer.bit), wire, clocks: Math.round(answer.bit) }] });
    if (turn.state) broken++;
    if (next?.right) continue;
    fault(`${code} loses a next message once bit ${bit} of an answer flips`);
    break; // since a lost message may take minutes here
  }
  console.log(`${code}, chip A notices ${broken} flips in an answer`);
}

if (part === "flip") {
  for (const code of rest) {
    await flip(code);
    await lift(code);
  }
} else {
  const [first = 0, seconds = 60] = rest.map(Number);
  for (const code of Object.keys(CODES)) await talk(`our example in code ${code}`, { text: change(EXAMPLE, "code", code) });
  // a second host reads 40 words for a while after a short answer
  const long = EXAMPLE.replace(/^send .*$/m, "send    word:12*40").replace(/^reply .*$/m, "reply   after 3..9 status:4=1").replace(/^check .*\n/m, "");
  await talk("a long request", { text: long });
  // this device takes 35 bits by its own clock, which is 5 percent slow
  await talk("an answer at its last moment", { draw: "test 53", seed: 53 });
  // bits of a tight program have two lengths, and learned lines get simple programs only
  for (const n of TIGHT) {
    const text = lottery.text(lottery.draw(DRAW, n)), { limits } = count;
    await talk(`language ${n} of our first draw`, { text });
    await talk(`learned language ${n}`, { text, learned: `${text}\n` });
    if (count.limits !== limits + 1) fault(`language ${n} has no tight program, or also one for learned lines`);
  }
  for (let i = first; performance.now() < seconds * 1000; i++) await talk(`language ${i}`, { draw: `test ${i}`, seed: i });
  console.log(`${count.languages} languages with ${count.messages} messages and ${count.levels} level changes, ${count.limits} beyond our chip`);
}
console.log(`${bad} faults`);
process.exit(bad ? 1 : 0);
