// our learner of learn/learn.py and its copy for our page get equal recordings, and have to write equal texts or give up for one reason
//   node web/test/learn.mjs paper pupil 300 1/4 [2]   recordings of 300 protocols drawn with seed pupil, a first of four parts [two at once]
//   node web/test/learn.mjs table part*.json          counts of all parts, fails if any differ
// paper stands for recordings of a model, torn for such with faults, and chip for our Verilog, which needs learn/build.sh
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
