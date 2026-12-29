// turns a short description of a wire protocol into a program for our chip, a port of tools/describe.py

import { assemble, AsmError } from "../asm.js";
import { chunks, fixed, KINDS, Limit, round, WINDOW } from "./lines.js";
import { bit, cut, flip, Mistake, namesIn, ones, Sheet } from "./sheet.js";

export { Limit, Mistake, Sheet };

const FREE = [288, 512]; // words of memory for a program, pages of slots nobody uses
const TAPE = 480; // changes our tape holds, less a few
const HOST = 260; // clocks a host takes for a word once a queue is full
const ACTS = { "+": "add", "-": "sub", "^": "xor" };

const { ceil, floor, max, min } = Math;
const stop = (text) => {
  throw new Limit(text);
};
const within = (few, all) => [...few].every((name) => all.has(name));
const tally = (v) => Array.from({ length: 32 }, (_, i) => bit(v, i)).reduce((a, b) => a + b);

// a check on its way through a frame, a plain number until a first value enters
class Run {
  constructor(check, cell) {
    this.check = check;
    this.cell = cell;
    this.known = check ? check.start() : 0;
    this.dirty = false; // x holds more than memory
  }
}

// collects lines of a program, and path, its steps in time
class Maker {
  constructor(sheet, role, { turn, boost, ahead, helped }) {
    Object.assign(this, { s: sheet, role, turn, boost, ahead, helped }); // helped by a second thread which makes words of an answer
    this.made = new Set();
    [this.extra, this.side, this.lines, this.path, this.todo] = [[], [], [], [], []];
    this.have = {};
    this.labels = 0;
    this.cells = new Map();
    this.top = FREE[1];
    this.handler = null;
    const there = sheet.wires.includes("back") ? "back" : "data";
    const [hear, talk] = role === "controller" ? [there, "data"] : ["data", there];
    this.shared = sheet.reply.length > 0 && there === "data";
    this.code = new KINDS[sheet.code](this, sheet, this.wired("tape", hear), this.wired("uio", talk));
    this.speed = this.code.speed();
    this.sent = new Map();
    const checked = (fields) => fields.some((f) => !f.name) ? sheet.check : null;
    this.run = new Run(checked(sheet.send), "run");
    this.back = new Run(checked(sheet.reply), "back");
    this.pair = role === "device" && Boolean(this.run.check && this.back.check);
    this.both = false; // a loop steps both checks
    this.counted = false; // z holds a count for an answer
  }

  // ---- lines ----
  line(text, note = "") {
    text = `        ${text}`;
    this.lines.push(note ? `${text.padEnd(40)}# ${note}` : text);
  }

  op(...texts) {
    for (const text of texts) this.noted(text);
  }

  noted(text, note = "") {
    this.line(text, note);
    this.path.push({ kind: "op" });
  }

  // so many instructions, then an event due so many clocks after one before
  wait(ops, first) {
    for (let i = 0; i < ops; i++) this.path.push({ kind: "op" });
    if (first !== null) this.path.push({ kind: "drive", first, clocks: first });
  }

  // a burst in tape time, which lasts so many clocks of a line
  hear(text, clocks, quiet = false, note = "") {
    this.line(text, note);
    this.path.push({ kind: "hear", clocks, quiet });
  }

  // a burst in real time, due so many clocks after a last event, or null for any time
  drive(text, first, { note = "", clocks = 0 } = {}) {
    this.line(text, note);
    this.path.push({ kind: "drive", first, clocks: max(clocks, first ?? 0) });
  }

  name(stem) {
    this.labels += 1;
    return `${stem}${this.labels}`;
  }

  label(name, note = "") {
    this.lines.push(note ? `${`${name}:`.padEnd(40)}# ${note}` : `${name}:`);
    this.have = {};
  }

  set(reg, value) {
    if (this.have[reg] === value) return;
    this.op(`mov ${reg}, ${value}`);
    this.have[reg] = value;
  }

  lose(...regs) {
    for (const r of regs) delete this.have[r];
  }

  setting(name, text) {
    if (this.have[name] === text) return;
    this.op(`${name} ${text}`.trimEnd());
    this.have[name] = text;
  }

  mode(...flags) {
    this.setting("mode", flags.filter(Boolean).join(" "));
  }

  // a false claim or a missing edge goes on there
  broken(name) {
    this.op(`mov h, ${name}`);
    this.handler = name;
  }

  wire(ends) {
    this.setting("wire", Object.entries(ends).filter(([, v]) => v).map(([k, v]) => `${k}=${v}`).join(" "));
  }

  wired(kind, role) {
    return `${kind}${this.s.wires.indexOf(role)}`;
  }

  // a claim, a false one goes on at h
