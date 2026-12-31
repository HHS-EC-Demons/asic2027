// two strangers talk in a drawn language, our simulated chip only listens, our learner writes this language down,
// and then a chip which has only these learned lines speaks with one which has true ones
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { EXAMPLE } from "../choices.js";
import * as lottery from "../describe/lottery.js";
import { Sheet } from "../describe/sheet.js";
import { learn, Unknown } from "../learn/learn.js";
import { listen } from "../learned.js";
import { converse, dice, longest } from "../pair.js";

const { default: create } = await import(join(import.meta.dirname, "../../site/core.js"));
const source = readFileSync(join(import.meta.dirname, "../../site/programs/ear.s"), "utf8");
const cores = [await create(), await create()];
const [first = 0, seconds = 60] = process.argv.slice(2).map(Number);
const count = { languages: 0, unknown: 0, wrong: 0, limits: 0, messages: 0, right: 0, planted: 0, noticed: 0 };
let bad = 0;
const fault = (text) => {
  if (++bad < 10) console.log(`FAIL ${text}`);
};

async function take(text, learned, scale, seed, spoiled) {
  const turns = [];
  const { unsaid } = await converse(cores, { text, learned, scale, spoiled, seed }, ({ turn }) => turn && turns.push(turn));
  return { turns, unsaid };
}

// one bit of a learned constant or check flips in our chip's program only, so some message has to get lost
function spoil(text, seed) {
  const roll = dice(seed), places = [...text.matchAll(/=(\d+)(?= |$)|(?:poly|init|xor) 0x([0-9a-f]+)/gm)];
  if (!places.length) return null;
  const at = places[Math.floor(roll() * places.length)], digits = at[1] ?? at[2], base = at[1] ? 10 : 16;
  const bit = at[0].startsWith("poly") ? 2n : 1n; // a polynomial always has its lowest bit set
  const other = (BigInt(at[1] ? digits : `0x${digits}`) ^ bit).toString(base), from = at.index + at[0].length - digits.length;
  return text.slice(0, from) + other + text.slice(from + digits.length);
}

async function one(name, text, seed) {
  let heard, learned;
  try {
    heard = await listen(cores[0], { text, seed, source }, () => {});
  } catch (e) {
    if (!/too long/.test(e.message)) fault(`${name} ended, ${e.stack}\n${text}`);
    return count.limits++;
  }
  count.languages++;
  const from = performance.now();
  try {
    learned = learn(heard.lines);
  } catch (e) {
    if (!(e instanceof Unknown)) fault(`${name} ended, ${e.stack}\n${text}`);
    count.unknown++;
    return console.log(`${name} stays unknown, ${e.message}`);
  }
  const took = performance.now() - from;
  if (took > 10000) console.log(`${name} took ${Math.round(took / 1000)} s to learn`);
  try {
    const { turns, unsaid } = await take(text, learned, heard.scale, seed), right = turns.filter((turn) => turn.right).length;
    count.messages += turns.length + unsaid;
    count.right += right;
    if (right < turns.length + unsaid) {
      count.wrong++;
      return console.log(`${name} got ${right} of ${turns.length + unsaid} messages right\n${text}\n${learned}`);
    }
    const wrong = spoil(learned, seed);
    if (!wrong) return;
    count.planted++;
    if ((await take(text, learned, heard.scale, seed, wrong)).turns.some((turn) => !turn.right)) count.noticed++;
    else console.log(`${name} goes on with a planted mistake\n${text}\n${learned}\n${wrong}`);
  } catch (e) {
    if (e.limit) count.limits++;
    else if (e.wrong) {
      count.wrong++;
      console.log(`${name}, ${e.message}\n${text}\n${learned}`);
    } else fault(`${name} ended, ${e.stack}\n${text}\n${learned}`);
  }
}

await one("our example", EXAMPLE, 1);
const end = Date.now() + 1000 * seconds;
for (let n = first; Date.now() < end; n++) {
  let text;
  for (let i = 0; ; i++) if (longest(new Sheet((text = lottery.text(lottery.draw(String(n), i))))) < 240000) break; // as our page draws
  await one(`language ${n}`, text, n + 1);
}
const learned = count.languages - count.unknown - count.wrong;
console.log(`${learned} of ${count.languages} languages learned, ${count.unknown} unknown, ${count.wrong} wrong, ${count.right} of ${count.messages} messages right, `
  + `${count.noticed} of ${count.planted} planted mistakes noticed, ${count.limits} stopped at a limit`);
if (learned < 0.6 * count.languages) fault("our learner misses too many");   // of about ten here, so one more unknown language is luck
if (bad) process.exit(1);
