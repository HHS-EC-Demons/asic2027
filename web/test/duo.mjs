// two chips of a built site run each pair of programs, and both hosts have to hear what they should
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { CHANGE, orders, play, quicker } from "../duo.js";
import { PAIRS } from "../pairs.js";

const SITE = process.env.SITE ?? join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const cores = [await create(), await create()];
const [, , of = 1, given = 1, only = ""] = process.argv, part = Number(given); // plays every <of>th pair from <part> on, or those with a name in it
const places = [join(import.meta.dirname, "../../programs"), join(SITE, "programs")]; // a site also holds joined programs
const source = (name, constants = {}) => quicker(readFileSync(places.map((place) => join(place, `${name}.s`)).find(existsSync), "utf8"), constants);
// a joined program counts as all programs its plan names
const plan = (name) => join(places[0], `${name}.txt`);
const parts = (name) => (existsSync(plan(name)) ? readFileSync(plan(name), "utf8").match(/^\w+/gm) : [name]);
const list = (words) => words.map((v) => `0x${v.toString(16)}`).join(" ") || "nothing";
let bad = 0, clocks = 0;

// how often each chip moves a wire between both, so an answer is counted and not guessed
function counter() {
  const moves = [0, 0];
  let last = null;
  const tell = ({ trace: { wires }, from }) => {
    for (let i = 0; i < wires.length; i += CHANGE) {
      const now = wires.subarray(i, i + CHANGE);
      if (last && from !== null) [4, 5].forEach((at, chip) => (moves[chip] += ((now[3] ^ last[3]) & (now[at] | last[at])) !== 0));
      last = now;
    }
  };
  return { moves, tell };
}

for (const [i, { name, a, b, wires, say, quick = [], ms, heard }] of PAIRS.entries()) {
  if (only ? !`${a} ${b}`.includes(only) : i % of !== part - 1) continue;
  const began = performance.now(), faults = [];
  const sides = [a, b].map((name, k) => ({ name: `${name}.s`, source: source(name, quick[k]), input: say[k] }));
  const { moves, tell } = counter(), out = await play(cores, { sides, wires, clocks: ms * 60000 }, null, tell).catch((e) => faults.push(e.message) && null);
  out?.sides.forEach(({ words, after }, k) => {
    const want = orders(heard[k]), who = [a, b][k];
    for (const q of new Set(want.q.map(([q]) => q))) {
      const all = words.filter(([from]) => from === q).map(([, v]) => v), first = want.q.filter(([from]) => from === q).map(([, v]) => v);
      if (first.some((v, n) => all[n] !== v)) faults.push(`${who} told ${list(all)} in queue ${q} and not ${list(first)}`);
    }
    for (const [at, v] of want.m) if (after[at] !== v) faults.push(`${who} holds ${after[at]} and not ${v} in word ${at}`);
    if (only) console.log(`${who} told ${[...new Set(words.map(([q]) => q))].map((q) => `queue ${q} ${list(words.filter(([from]) => from === q).map(([, v]) => v))}`).join(", ") || "nothing"}`);
  });
  clocks += (out?.clock ?? 0);
  bad += faults.length > 0;
  console.log(`${faults.length ? "FAIL" : "ok"} ${name}, ${a} with ${b}, ${moves[1] ? "both speak" : "one way"} after ${moves.join(" and ")} moves, ${ms} ms in ${((performance.now() - began) / 1000).toFixed(1)} s${faults.map((f) => `\n  ${f}`).join("")}`);
}
if (part === 1 && !only) {
  const names = new Set(PAIRS.map(({ name }) => name)), files = readdirSync(places[0]), used = new Set(PAIRS.flatMap(({ a, b }) => [a, b]).flatMap(parts));
  const all = files.filter((file) => file.endsWith(".s"));
  console.log(`${PAIRS.length} talks with ${all.filter((file) => used.has(file.slice(0, -2))).length} of our ${all.length} programs`);
  if (names.size < PAIRS.length) console.log(`FAIL ${PAIRS.length - names.size} names stand twice`), bad++;
}
console.log(`${bad} faults`);
process.exit(bad ? 1 : 0);
