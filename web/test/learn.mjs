// our learner of learn/learn.py and its copy for our page get equal recordings, and have to write equal texts or give up for one reason
//   node web/test/learn.mjs paper pupil 300 1/4 [2]   recordings of 300 protocols drawn with seed pupil, a first of four parts [two at once]
//   node web/test/learn.mjs table part*.json          counts of all parts, fails if any differ
// paper stands for recordings of a model, torn for such with faults, and chip for our Verilog, which needs learn/build.sh and leaves out slow protocols
import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { isMainThread, parentPort, Worker, workerData } from "node:worker_threads";
import { Sheet } from "../describe/describe.js";
import { answer, encode, Wrong } from "../learn/bits.js";
import { Pair, words } from "../learn/exam.js";
import { learn, Unknown } from "../learn/learn.js";

function tried(f) {
  try {
    return f();
  } catch (e) {
    if (!(e instanceof Wrong)) throw e;
    return `# ${e.message}`;
  }
}

// what web/learn/exam.js makes of values which learn.py drew
function paired(text, said, scale, { memory, rows }) {
  const t = new Sheet(text), s = new Sheet(said), pair = tried(() => new Pair(t, s, scale));
  if (typeof pair === "string") return { pair, memory, rows: [] };
  return { pair: "", memory, rows: rows.map(({ v, new: w }) => {
    const ask = encode(t, t.send, v), say = t.reply.length ? encode(t, t.reply, answer(t, v, memory)) : "", got = tried(() => pair.heard(ask, say));
    if (typeof got === "string") return { v, ask, say, got };
    return { v, ask, say, got, words: [words(s.send, got[0]), got[1] && words(s.reply, got[1])], new: w, asked: tried(() => pair.asked(w)) };
  }) };
}

// one recording for both, python wrote its part already
function compared({ name, way, text, scale, lines, pairs, said: want, seconds: python }) {
  if (want.startsWith("! TimeoutError")) return { name, way, kind: "too long", why: want, python, ours: null, differ: null }; // our copy has no clock which stops it
  const start = performance.now();
  let said, fault = "", same = null;
  try {
    said = learn(lines);
  } catch (e) {
    said = e instanceof Unknown ? `# ${e.message}` : "!";
    fault = e.stack;
  }
  const ours = (performance.now() - start) / 1000, kind = { "#": "gave up", "!": "crashed" }[want[0]] ?? "learned";
  if (want[0] === "!" ? said !== "!" : said !== want) same = { python: want, ours: said === "!" ? fault : said };
  else if (pairs) {
    const got = paired(text, said, scale, pairs), i = pairs.rows.findIndex((row, n) => JSON.stringify(row) !== JSON.stringify(got.rows[n]));
    if (JSON.stringify(got) !== JSON.stringify(pairs)) same = { python: JSON.stringify(pairs.rows[i] ?? pairs), ours: JSON.stringify(got.rows[i] ?? got) };
  }
  if (same) {
    mkdirSync("differ", { recursive: true });
    writeFileSync(`differ/${way}-${name.replace("/", "-")}.json`, JSON.stringify({ name, text, lines, ...same }));
  }
  return { name, way, kind, why: kind === "learned" ? "" : want, python, ours, differ: same };
}

// a worker has a python of its own and both take turns, so no time counts double
function work({ seed, way }) {
  const python = spawn("python3", ["-B", join(import.meta.dirname, "learn.py"), seed, way], { stdio: ["pipe", "pipe", "inherit"] });
  const lines = createInterface({ input: python.stdout })[Symbol.asyncIterator]();
  parentPort.on("message", async (i) => {
    if (i === null) {
      python.stdin.end();
      return parentPort.close();
    }
    python.stdin.write(`${i}\n`);
    const { value, done } = await lines.next();
    if (done) throw new Error(`python stopped at ${seed}/${i}`);
    parentPort.postMessage(value === "null" ? null : compared(JSON.parse(value)));
  });
}

async function play(way, seed, count, share = "1/1", runs = availableParallelism()) {
  const [part, parts] = share.split("/").map(Number), rows = [];
  const left = Array.from({ length: Number(count) }, (_, i) => i).filter((i) => i % parts === part - 1), all = left.length;
  let seen = 0;
  await Promise.all(Array.from({ length: Math.min(runs, all) }, () => new Promise((done, fail) => {
    const worker = new Worker(new URL(import.meta.url), { workerData: { seed, way } }), next = () => worker.postMessage(left.shift() ?? null);
    worker.on("message", (row) => {
      if (row) rows.push(row);
      if (row?.differ) console.log(`${row.name} differs\npython says\n${row.differ.python}\nour page says\n${row.differ.ours}\n`);
      if (++seen % 50 === 0) console.log(`${seen} of ${all}`);
      next();
    });
    worker.on("error", fail);
    worker.on("exit", done);
    next();
  })));
  return rows;
}

function table(rows) {
  const seconds = (key, list) => {
    const all = list.map((r) => r[key]).filter((s) => s !== null).sort((a, b) => a - b);
    return [all[all.length >> 1], all.at(-1)].map((s) => s?.toFixed(2)).join(" | ");
  };
  const names = ["learned", "gave up", "crashed", "too long"], out = [];
  out.push(`| recordings | all | ${names.join(" | ")} | differ | python, middle s | longest s | our page, middle s | longest s |`, `|---${"|---:".repeat(10)}|`);
  for (const way of [...new Set(rows.map((r) => r.way)), "all"]) {
    const some = rows.filter((r) => way === "all" || r.way === way), kinds = names.map((kind) => some.filter((r) => r.kind === kind).length);
    out.push(`| ${[way, some.length, ...kinds, some.filter((r) => r.differ).length, seconds("python", some), seconds("ours", some)].join(" | ")} |`);
  }
  const why = {};
  for (const r of rows) if (r.why) why[r.why] = (why[r.why] ?? 0) + 1;
  out.push("", ...Object.entries(why).sort((a, b) => b[1] - a[1]).slice(0, 30).map(([text, n]) => `${n} times ${text}  `));
  for (const { name, way, differ } of rows.filter((r) => r.differ).slice(0, 30)) out.push(`\n${name} of ${way} differs, python and page\n`, differ.python, "--", differ.ours);
  return out.join("\n");
}

if (!isMainThread) work(workerData);
else {
  const [way, ...more] = process.argv.slice(2);
  const rows = way === "table" ? more.flatMap((name) => JSON.parse(readFileSync(name, "utf8"))) : await play(way, ...more);
  if (way !== "table") writeFileSync("part.json", JSON.stringify(rows));
  console.log(table(rows));
  process.exit(!rows.length || rows.some((r) => r.differ) ? 1 : 0);
}
