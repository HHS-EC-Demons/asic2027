// our page's compiler and lottery must say what tools/describe.py and invented/draw.py say, and any choice has to leave a text it can read
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { change, CHECKS, CODES, EXAMPLE, RATES } from "../choices.js";
import { write } from "../describe/describe.js";
import { draw, text } from "../describe/lottery.js";
import { Sheet } from "../describe/sheet.js";

const ROOT = join(import.meta.dirname, "../.."), SEED = "page", [drawn = 300, typed = 1500] = process.argv.slice(2);
const count = { programs: 0, limits: 0, mistakes: 0 };
let bad = 0;

function check(name, want, got) {
  if (want === got) return;
  if (++bad > 9) return;
  const a = want.split("\n"), b = got.split("\n"), i = a.findIndex((line, n) => line !== b[n]);
  console.log(`${name} differs at line ${i + 1}, python ${a[i]}, page ${b[i]}`);
}

const told = ({ text, poly, error, limit }) => (error === undefined ? `${text}polynomial ${poly}` : `${limit ? "limit" : "mistake"} ${error}`);

function page(sheet, role) {
  try {
    return write(sheet, role);
  } catch (e) {
    return { error: e.message, limit: Boolean(e.limit) };
  }
}

// numbers both compilers hold
const numbers = (file, name) => new RegExp(`^(?:export )?(?:const )?${name} = ([^#/;\\n]*)`, "m").exec(readFileSync(join(ROOT, file), "utf8"))[1].match(/\d[\de_.]*/g).map((n) => Number(n.replaceAll("_", ""))).join(" to ");
for (const [file, name, other = name] of [["describe", "MEMORY", "FREE"], ["describe", "TAPE"], ["describe", "HOST"], ["describe", "TURN"], ["lines", "CLK"], ["lines", "LONGEST"], ["lines", "WINDOW"], ["lines", "AFTER"]]) {
  check(name, numbers(`tools/${file}.py`, name), numbers(`web/describe/${file}.js`, other));
}

// each code with bits of 8 to 64 clocks, since too fast begins somewhere between
const given = Object.keys(CODES).flatMap((code) => Array.from({ length: 57 }, (_, i) => change(change(EXAMPLE, "code", code), "rate", Math.round(60e6 / (i + 8)))));
// and protocols which need a tight program
const again = readFileSync(join(ROOT, "invented/again.txt"), "utf8").match(/^\w+ \d+$/gm);
given.push(...again.map((line) => line.split(" ")).map(([seed, id]) => text(draw(seed, Number(id)))));
const how = { input: JSON.stringify(given), encoding: "utf8", maxBuffer: 2 ** 30 };
for (const line of execFileSync("python3", ["-B", join(import.meta.dirname, "describe.py"), SEED, drawn, typed], how).trim().split("\n")) {
  const { kind, i, sheet, said } = JSON.parse(line);
  if (kind === "drawn") check(`protocol ${i}`, sheet, text(draw(SEED, i)));
  said.forEach((want, k) => {
    const role = ["controller", "device"][k];
    check(`${role} of ${kind} protocol ${i}`, told(want), told(page(sheet, role)));
    count[want.error === undefined ? "programs" : want.limit ? "limits" : "mistakes"]++;
  });
}

let choices = 0;
const picks = Object.entries({ code: Object.keys(CODES), check: Object.keys(CHECKS), rate: RATES });
for (const sheet of [EXAMPLE, ...Array.from({ length: 200 }, (_, i) => text(draw(SEED, i)))]) {
  for (const [key, values] of picks) for (const value of values) {
    choices++;
    try {
      new Sheet(change(sheet, key, value));
    } catch (e) {
      if (++bad < 10) console.log(`${key} ${value} makes a text with ${e.message}\n${change(sheet, key, value)}`);
    }
  }
}

console.log(`${count.programs} programs, ${count.limits} limits and ${count.mistakes} mistakes, ${choices} choices, ${bad} differ`);
process.exit(bad ? 1 : 0);
