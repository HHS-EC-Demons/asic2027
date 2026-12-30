// two chips of a built site run each pair of programs, and both hosts have to hear what they should
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { orders, play, quicker } from "../duo.js";
import { PAIRS } from "../pairs.js";

const SITE = process.env.SITE ?? join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const cores = [await create(), await create()];
const [of = 1, part = 1, only = ""] = process.argv.slice(2); // plays every <of>th pair from <part> on, or those with a name in it
const source = (name, constants = {}) => quicker(readFileSync(join(import.meta.dirname, "../../programs", `${name}.s`), "utf8"), constants);
const list = (words) => words.map((v) => `0x${v.toString(16)}`).join(" ") || "nothing";
let bad = 0, clocks = 0;

for (const [i, { a, b, wires, say, quick = [], ms, heard }] of PAIRS.entries()) {
  if (only ? !`${a} ${b}`.includes(only) : i % of !== part - 1) continue;
  const began = performance.now(), faults = [];
  const sides = [a, b].map((name, k) => ({ name: `${name}.s`, source: source(name, quick[k]), input: say[k] }));
  const out = await play(cores, { sides, wires, clocks: ms * 60000 }, null, () => {}).catch((e) => faults.push(e.message) && null);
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
  console.log(`${faults.length ? "FAIL" : "ok"} ${a} with ${b}, ${ms} ms in ${((performance.now() - began) / 1000).toFixed(1)} s${faults.map((f) => `\n  ${f}`).join("")}`);
}
console.log(`${bad} faults`);
process.exit(bad ? 1 : 0);
