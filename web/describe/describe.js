// turns a short description of a wire protocol into a program for our chip, a port of tools/describe.py

import { assemble, AsmError } from "../asm.js";
import { chunks, fixed, KINDS, Limit, round, WINDOW } from "./lines.js";
import { bit, cut, flip, Mistake, namesIn, ones, Sheet } from "./sheet.js";

export { Limit, Mistake, Sheet };

const FREE = [288, 512]; // words of memory for a program, pages of slots nobody uses
const TAPE = 480; // changes our tape holds, less a few
const HOST = 260; // clocks a host takes for a word once a queue is full
const TURN = 36; // fewest clocks between two turns it takes at our memory, formal/apart.sby proves this
const ACTS = { "+": "add", "-": "sub", "^": "xor" };
// a device with a clock leaves its tape one edge before its answer, or before a last bit of a request
const EARLY = 2, LAND = 3, TRIES = [0, 1, EARLY, LAND];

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
  constructor(sheet, role, { turn, boost, ahead, helped, tight }) {
    Object.assign(this, { s: sheet, role, turn, boost, ahead, helped }); // helped by a second thread which makes words of an answer
    this.tight = tight; // above 0 for a protocol which a simpler program cannot play
    this.remain = ""; // loads an answer but for its first bit, which goes out while a device lands
    this.landed = false; // a device is back on pads before its request has ended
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
    this.path.push({ kind: "op", shared: ["ld", "st", "push", "pull"].includes(text.split(" ")[0]) });
  }

  // so many instructions, then an event due so many clocks after one before
  wait(ops, first) {
    for (let i = 0; i < ops; i++) this.path.push({ kind: "op", shared: false });
    if (first !== null) this.path.push({ kind: "drive", first, clocks: first });
  }

  // a burst in tape time, which lasts so many clocks of a line
  // quiet is true if its levels stay, or how many changes come in a clock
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
  must(reg, value) {
    if (value < 8192) this.op(`claim ${reg} == ${value}`);
    else {
      this.op(`xor q, ${reg}, ${value}`, "claim q == 0");
      this.lose("q");
    }
  }

  // body for each word of a field, z counts down to 1, first stands for a first one
  loop(f, body, first = null) {
    const none = this.s.words(f)[0] === 0, done = none || first ? this.name("done") : "";
    if (none) this.op(`beq z, 0, ${done}`);
    if (first) {
      first();
      this.op(`dec z, word${this.labels + 1}`, `jmp ${done}`);
    }
    const { labels, path: outer } = this, lines = this.lines.length, keep = { ...this.have }, { soon, off } = this.code;
    for (;;) {
      this.lines.length = lines;
      Object.assign(this, { labels, have: { ...keep }, path: [] });
      Object.assign(this.code, { soon, off: { ...off } });
      const top = this.name("word");
      this.lines.push(`${top}:`);
      body();
      this.op(`dec z, ${top}`);
      const lost = Object.keys(keep).filter((k) => this.have[k] !== keep[k]);
      if (!lost.length) break;
      for (const k of lost) delete keep[k];
    }
    this.path = [...outer, { kind: "loop", field: f, steps: this.path, first: Number(Boolean(first)) }];
    if (!done) return;
    this.lose(...Object.keys(this.have).filter((k) => this.have[k] !== keep[k]));
    this.lines.push(`${done}:`);
  }

  // ---- memory ----
  // address of a word, or of so many
  cell(name, words = 1) {
    if (!this.cells.has(name)) {
      this.top -= words;
      if (this.top < FREE[0]) stop("too long, words of one frame do not fit our memory");
      this.cells.set(name, this.top);
    }
    return this.cells.get(name);
  }

  // where n words of a field live, one set for each time it comes
  places(f, what, n) {
    const most = f.times ? this.s.words(f)[1] : 1, out = [];
    for (let i = 0; i < n; i++) {
      const at = this.cell(`${f.id} ${what} ${i}`, most);
      out.push(f.times ? `[z+${at - 1}]` : `[${at}]`);
    }
    return out;
  }

  halves(f) {
    return this.places(f, "value", f.bits > 16 ? 2 : 1);
  }

  // a field of a request
  field(name) {
    return this.s.send.find((g) => g.name === name);
  }

  // ---- a field as numbers of up to 16 bits ----
  // shift, data bits and parity of each number in order of time, parity covers a field or a character
  pieces(f) {
    const { parity, lowFirst, char } = this.s, par = Number(parity !== null), cuts = [];
    for (let at = 0; at < f.bits; at += char || 16) cuts.push([at, char || min(16, f.bits - at), char ? par : 0]);
    if (!lowFirst) cuts.reverse();
    if (char || !par) return cuts;
    if (cuts.at(-1)[1] < 16) cuts.at(-1)[2] = 1;
    else cuts.push([0, 0, 1]);
    return cuts;
  }

  // most bits of a frame without its lead
  length(fields) {
    const par = Number(this.s.parity !== null);
    return fields.reduce((n, f) => n + (f.bits + par) * (f.times ? this.s.words(f)[1] : 1), 0);
  }

  // a number of a constant field as io holds it
  constant(f, [at, n, par]) {
    const { char, parity, lowFirst } = this.s;
    let v = cut(f.value, at, n);
    if (par) {
      const odd = tally(char ? v : f.value) + parity & 1;
      v = lowFirst ? v | odd << n : v << 1 | odd;
    }
    return this.code.number(v, n + par);
  }

  // ---- one word of a field comes in ----
  // leaves it in y if it has up to 16 bits, and in memory
  word(f) {
    const { char, parity, lowFirst } = this.s, cuts = this.pieces(f), where = this.halves(f);
    const odd = `[${this.cell("odd")}]`, begun = new Set();
    cuts.forEach(([at, n, par], k) => {
      this.code.hear(n + par);
      if (par && (char || cuts.length === 1)) {
        this.op("par q, y, 0xffff", `claim q == ${parity}`);
        this.lose("q");
      } else if (parity !== null && !char) {
        if (k) {
          this.op(`ld q, ${odd}`, "xor q, y");
          this.lose("q");
        }
        if (k === cuts.length - 1) this.op("par q, q, 0xffff", `claim q == ${parity}`);
        else this.op(`st ${k ? "q" : "y"}, ${odd}`);
      }
      if (par && n) this.op(lowFirst ? `and y, ${ones(n)}` : "shr y, 1");
      if (cuts.length === 1) {
        if (f.name && f.value === null) this.op(`st y, ${where[0]}`);
      } else if (n) this.gather(where, begun, at, n);
    });
    if (cuts.length > 1 && f.bits <= 16) this.op(`ld y, ${where[0]}`);
  }

  // n bits in y join a value in memory
  gather(where, begun, at, n) {
    for (const half of new Set([floor(at / 16), floor((at + n - 1) / 16)])) {
      const shift = at - 16 * half, reg = shift ? "q" : "y";
      if (shift) this.op(shift > 0 ? `shl q, y, ${shift}` : `shr q, y, ${-shift}`);
      if (begun.has(half)) {
        this.op(`ld p, ${where[half]}`, `or ${reg}, p`);
        this.lose("p");
      }
      this.op(`st ${reg}, ${where[half]}`);
      begun.add(half);
      this.lose("q");
    }
  }

  // ---- checks, x holds one ----
  enter(run) {
    if (this.have.x === run && run.known === null) return;
    this.spill();
    this.op(run.known !== null ? `mov x, ${run.known}` : `ld x, [${this.cell(run.cell)}]`);
    run.known = null;
    this.have.x = run;
  }

  spill() {
    const other = this.have.x;
    if (!other?.dirty) return;
    this.op(`st x, [${this.cell(other.cell)}]`);
    other.dirty = false;
  }

  // x goes to memory once another check needs x, or at once in a loop with both
  leave(run) {
    run.dirty = this.pair && !this.both;
    if (this.both) this.op(`st x, [${this.cell(run.cell)}]`);
  }

  // a loop needs a check in x, or in memory if two take turns there
  before(run) {
    if (!run.check || (this.both && run.known === null && this.have.x !== run)) return;
    this.enter(run);
    this.leave(run);
  }

  // a value enters a check, it stands in y, or in memory above 16 bits
  step(run, f, { constant = false, fresh = false } = {}) {
    const { check } = run, where = this.halves(f), wide = f.bits > 16;
    if (!check) return;
    if (constant && run.known !== null) {
      run.known = check.step(run.known, f.value, f.bits);
      return;
    }
    if (constant && !fresh) {
      where.forEach((place, half) => this.op(`mov y, ${cut(f.value, 16 * half, 16)}`, ...(wide ? [`st y, ${place}`] : [])));
    }
    this.enter(run);
    if (check.kind === "crc") {
      const parts = [[where[0], min(16, f.bits)], ...(wide ? [[where[1], f.bits - 16]] : [])];
      for (const [place, n] of check.refin ? parts : parts.reverse()) {
        if (wide) this.op(`ld y, ${place}`);
        this.crc(check, n);
      }
    } else {
      for (let at = 0; at < f.bits; at += check.bits) {
        if (at || wide) this.part(where, at, check.bits, f.bits);
        this.op(`${check.kind === "sum" ? "add" : "xor"} x, ${at || wide ? "q" : "y"}`);
      }
    }
    this.lose("q");
    this.leave(run);
  }

  // q gets n bits of a value from at on, others may stand above, y may change if it has over 16 bits
  part(where, at, n, bits) {
    if (bits <= 16) {
      this.op(at ? `shr q, y, ${at}` : "mov q, y");
      return;
    }
    const half = floor(at / 16), shift = at % 16;
    this.op(`ld q, ${where[half]}`, ...(shift ? [`shr q, ${shift}`] : []));
    if (half === 0 && shift + n > 16) this.op(`ld y, ${where[1]}`, `shl y, ${16 - shift}`, "or q, y");
  }

  // n bits of y enter a crc in x, crc takes low bits first
  crc(check, n) {
    let r = "y", at = 0;
    const down = (by) => {
      this.op(`shr q, ${r}, ${by}`);
      r = "q";
    };
    if (!check.refin) {
      this.op(`rev q, y, ${n}`);
      r = "q";
    }
    for (; n - at >= 8; at += 8) {
      if (at) down(8);
      this.op(`crc ${r}, 8`);
    }
    const left = n - at;
    if (left && at) down(8);
    if (left > 1 && check.bits + 8 - left <= 16) { // zeros first change nothing
      this.op(`shl x, ${8 - left}`, `shl q, ${r}, ${8 - left}`, "crc q, 8");
      return;
    }
    for (let i = 0; i < left; i++) {
      if (i) down(1);
      this.op(`crc ${r}, 1`);
    }
  }

  // x gets a check as a frame holds it
  total(run) {
    const { check } = run;
    if (run.known !== null) {
      this.spill();
      this.op(`mov x, ${check.end(run.known)}`);
    } else {
      this.enter(run);
      if (check.kind === "crc" && !check.refout) this.op(`rev x, x, ${check.bits}`);
      if (check.negate) this.op("xor x, 0xffff", "add x, 1"); // -x is ~x + 1
      if (check.xor) this.op(`xor x, ${check.xor}`);
      if (check.bits < 16 && (check.kind !== "crc" || check.negate)) this.op(`and x, ${check.mask}`);
    }
    this.lose("x");
    run.dirty = false;
  }

  // ---- a frame comes in ----
  // z gets how often a field comes
  count(f) {
    const [name, add] = f.times, c = this.field(name);
    if (!c || c.value !== null) this.op(`mov z, ${add + (c ? c.value : 0)}`);
    else this.op(`ld z, ${this.halves(c)[0]}`, ...(add ? [`add z, ${add & 0xffff}`] : []));
  }

  take(fields, run) {
    const known = new Set();
    let begun = false;
    for (const f of fields) {
      if (f.times) {
        this.answer(known);
        const also = this.beside(f, known);
        this.count(f);
        this.both = Boolean(also) && this.pair;
        this.before(run);
        if (also) this.before(this.back);
        this.loop(f, () => {
          this.word(f);
          this.step(run, f);
          if (also) this.make(also, f);
        });
        this.both = false;
      } else if (!f.name) { // all that can be done before a check comes is done by then
        this.total(run);
        this.countAhead();
        const { code } = this, tight = this.tight && !code.mixedIn && !code.uneven && !code.slow();
        if (tight && (this.s.select || code.still()[0])) this.match(f); // what goes on after a wrong bit should not look like a rest
        else {
          this.word(f);
          this.op("xor x, y", "claim x == 0");
        }
        this.lose("x");
      } else {
        this.word(f);
        if (f.value === null) {
          if (f.high < f.mask) this.op(`claim y < ${f.high + 1}`);
          if (f.low) this.op(`claim y >= ${f.low}`);
          this.step(run, f);
        } else {
          this.right(f);
          this.step(run, f, { constant: true, fresh: true });
        }
      }
      if (!begun && (!f.times || this.s.words(f)[0] > 0)) { // one which may come 0 times starts nothing
        this.code.settled();
        begun = true;
      }
      known.add(f.name);
      this.answer(known);
    }
  }

  // a check in x is compared bit by bit as it comes in, so nothing is left to do after its last bit
  match(f) {
    const cuts = this.pieces(f), low = this.s.lowFirst, alone = cuts.length === 2 && !cuts[1][1];
    this.op("mov y, x");
    for (const [i, [at, n, par]] of cuts.entries()) {
      if (this.tight === LAND && alone && lands(this)) { // a last bit is a parity bit alone
        this.op("mov io, y");
        this.piece(f, null, ...cuts[1]);
        land(this, n, 0);
        return;
      }
      this.piece(f, null, ...cuts[i]);
      if (this.tight === LAND && i === cuts.length - 1 && lands(this)) {
        this.op(low ? "mov io, q" : "shr io, q, 1");
        land(this, n + par - 1, low ? n + par - 1 : 0);
        return;
      }
      this.op(`mov ${this.code.held}, q`);
      this.lose("p", "q");
      this.code.same(n + par);
    }
  }

  // z for an answer, once nothing else needs z
  countAhead() {
    if (this.role !== "device" || this.todo.length) return;
    this.ready(this.s.reply);
    this.counted = true;
  }

  // a constant has to be right
  right(f) {
    this.halves(f).forEach((place, half) => {
      if (f.bits > 16) this.op(`ld y, ${place}`);
      this.must("y", cut(f.value, 16 * half, 16));
    });
  }

  // ---- a frame goes out ----
  // makes numbers to send from a value in y or in memory
  build(f) {
    const cuts = this.pieces(f), where = this.halves(f), out = [];
    this.sent.set(f, out);
    cuts.forEach(([at, n, par], k) => {
      if (n && !par && at % 16 === 0 && !this.code.turned) {
        if (f.bits <= 16) this.op(`st y, ${where[0]}`);
        out.push(where[floor(at / 16)]);
        return;
      }
      this.piece(f, where, at, n, par);
      const place = this.places(f, "sent", cuts.length)[k];
      this.op(`st q, ${place}`);
      this.lose("p", "q");
      out.push(place);
    });
    this.path.push({ kind: "made", field: f });
  }

  // q gets one number to send, p is spare
  piece(f, where, at, n, par) {
    const { char, parity, lowFirst } = this.s;
    if (par && !char) {
      if (f.bits > 16) this.op(`ld y, ${where[0]}`, `ld q, ${where[1]}`, "xor y, q", "par p, y, 0xffff");
      else this.op(`par p, y, ${f.mask}`);
    }
    if (n) this.part(where, at, n, f.bits);
    if (par) {
      if (n && lowFirst && f.bits > n) this.op(`and q, ${ones(n)}`);
      if (char) this.op(`par p, q, ${ones(n)}`);
      if (parity) this.op("xor p, 1");
      if (!n) this.op("mov q, p");
      else if (lowFirst) this.op(`shl p, ${n}`, "or q, p");
      else this.op("shl q, 1", "or q, p");
    }
    if (this.code.turned) this.op(`xor q, ${ones(n + par)}`);
  }

  // fields of a frame go out, due is a time for its first number if it has one of its own
  give(fields, due = 0, rest = null) {
    if (this.tight && this.code.chains) {
      this.chain(fields);
      return;
    }
    const say = (n, load, at) => {
      const left = rest;
      rest = null;
      if (!left) this.code.say(n, load, at);
      else if (n > 1) this.code.say(n - 1, left, at);
    };
    const size = (f) => {
      const all = new Set(this.pieces(f).map((c) => c[1] + c[2]));
      return all.size === 1 ? [...all][0] : 0;
    };
    const todo = [...fields];
    let held = null;
    while (todo.length) {
      const f = todo.shift(), cuts = this.pieces(f);
      if (f.value !== null && !f.times) {
        for (const c of cuts) {
          const v = this.constant(f, c);
          say(c[1] + c[2], (reg) => this.op(`mov ${reg}, ${v}`), due);
          due = 0;
        }
        continue;
      }
      const body = (at = 0) => {
        this.path.push({ kind: "need", field: f });
        cuts.forEach((c, k) => {
          say(c[1] + c[2], (reg) => this.op(f === held ? `mov ${reg}, y` : `ld ${reg}, ${this.sent.get(f)[k]}`), k ? 0 : at);
        });
      };
      if (f.times && this.tight && this.code.flows && !rest && this.s.words(f)[0] && size(f)) {
        const more = []; // fields right behind may belong to this stream too
        while (todo.length && !todo[0].times && size(todo[0]) === size(f)) more.push(todo.shift());
        const [next] = todo;
        if (next && !next.times && next.value === null && this.pieces(next).length === 1) held = next; // y holds this number before a stream ends
        this.flow(f, cuts, more, held, due);
      } else if (f.times) this.loop(f, () => body(), due !== 0 || rest ? () => body(due) : null);
      else body(due);
      due = 0;
    }
  }

  // fields of a code whose bits differ in length, where a next number is loaded while a last mark before it stands
  chain(fields) {
    const rows = fields.map((f) => this.pieces(f).map((c, k) => (
      [c[1] + c[2], this.sent.has(f) ? `ld y, ${this.sent.get(f)[k]}` : `mov y, ${this.constant(f, c)}`]))); // bits of a number and what loads it
    const load = (f, n, text) => {
      if (f) this.path.push({ kind: "need", field: f }); // a first number of this field
      this.op(text);
      if (n > 1) this.op(`mov x, ${n - 1}`);
    };
    this.path.push({ kind: "left", clocks: this.code.space });
    let ready = false; // y holds a next number
    fields.forEach((f, i) => {
      const row = rows[i], after = row.slice(1).map((number) => [null, ...number]);
      if (!ready) load(f, ...row[0]);
      let top, done, path;
      if (f.times) { // z counts down behind this
        const [n, text] = row[0], at = text.lastIndexOf("+") + 1;
        after.push([f, n, `${text.slice(0, at)}${parseInt(text.slice(at), 10) - 1}]`]);
        top = this.name("word");
        done = this.name("done");
        if (this.s.words(f)[0] === 0) {
          this.code.marks(); // a jump past all words skips this too
          this.op(`beq z, 0, ${done}`);
        }
        ({ path } = this);
        this.path = [];
        this.lines.push(`${top}:`);
      } else after.push(i + 1 < rows.length ? [fields[i + 1], ...rows[i + 1][0]] : null);
      row.forEach(([n], k) => this.code.bits(n, () => after[k] && load(...after[k])));
      ready = !f.times;
      if (!f.times) return;
      this.op(`dec z, ${top}`);
      this.path = [...path, { kind: "loop", field: f, steps: this.path, first: 0 }];
      this.lines.push(`${done}:`);
    });
    this.lose("p", "q", "x", "y");
  }

  // words of a field go out as one stream, so there is no time between two of these in which a next one has to be loaded
  flow(f, cuts, more, held, due) {
    const n = cuts[0][1] + cuts[0][2], { code } = this, words = this.sent.get(f).map((place) => `ld io, ${place}`);
    const top = this.name("word"), on = this.name("on"), need = { kind: "need", field: f };
    let last = { kind: "drive", first: null, clocks: code.lasts(cuts.length * n) };
    this.path.push(need);
    this.op(words[0]);
    this.drive(`do ${n} stream { ${code.out} }`, code.starts(due));
    for (const word of [...words.slice(1), `jmp ${on}`]) this.line(word);
    this.lines.push(`${top}:`);
    for (const word of words) this.line(word);
    this.lines.push(`${on}:`);
    this.line(`dec z, ${top}`);
    this.path.push({ kind: "loop", field: f, steps: [need, last], first: 1 }); // a next word is loaded as soon as one before has begun
    for (const g of more) {
      const numbers = this.pieces(g);
      numbers.forEach((c, k) => this.line(g.value === null ? `ld io, ${this.sent.get(g)[k]}` : `mov io, ${this.constant(g, c)}`));
      this.path.push({ kind: "need", field: g }, last);
      last = { kind: "drive", first: null, clocks: code.lasts(numbers.length * n) };
    }
    if (held) {
      this.line(`ld y, ${this.sent.get(held)[0]}`);
      this.lose("y");
      this.path.push({ kind: "need", field: held });
    }
    this.path.push(last);
    this.op("sync"); // takes a turn more once a stream has ended
  }

  // z counts words of a frame before it starts, so nothing but its bits takes time
  ready(fields) {
    for (const f of fields) if (f.times) this.count(f);
  }

  // ---- what a device answers ----
  needs(f) {
    if (!f.name || this.tight && f.value !== null && !f.times) return new Set(); // a constant waits for nothing
    const names = namesIn(f.expr);
    if (f.times?.[0]) names.add(f.times[0]);
    return names;
  }

  // makes each field of a reply once all it depends on is there
  answer(known) {
    while (this.todo.length && within(this.needs(this.todo[0]), known)) {
      if (this.helped && this.todo[0].times && this.todo.every((g) => within(this.needs(g), known))) {
        this.apart(known);
        return;
      }
      const f = this.todo.shift();
      if (!f.name) {
        this.total(this.back);
        this.op("mov y, x");
        this.build(f);
      } else if (f.times) {
        for (const { memory } of f.expr) {
          if (!memory) continue;
          this.value(memory);
          this.op("and y, 63", `st y, [${this.cell("place")}]`);
        }
        this.count(f);
        this.before(this.back);
        this.loop(f, () => this.make(f));
      } else if (f.value !== null) this.step(this.back, f, { constant: true });
      else this.make(f);
    }
  }

  // a second thread makes all that is left of an answer, while this one listens on
  apart(known) {
    if (this.have.x === this.back) {
      this.spill();
      this.lose("x");
    }
    this.op("spawn maker");
    this.path.push({ kind: "spawn" });
    const { lines, path, have } = this;
    Object.assign(this, { lines: [], path: [], have: {}, helped: false, made: new Set(this.todo) });
    this.label("maker", "a second thread makes words of an answer");
    this.op("mode");
    this.answer(known);
    this.op("halt");
    Object.assign(this, { extra: this.lines, side: this.path, lines, path, have });
  }

  // a repeated field of a reply which can be made as each word of f comes in
  beside(f, known) {
    const [g] = this.todo;
    if (!g?.times || g.times.some((v, i) => v !== f.times[i])) return null;
    if (g.expr.some((t) => t.memory) || !within(this.needs(g), new Set([...known, f.name]))) return null;
    return this.todo.shift();
  }

  // one word of a reply, now is a request field whose word stands in y
  make(f, now = null) {
    if (f.bits > 16) {
      const where = this.halves(f);
      if (f.expr.slice(1).some(({ op }) => op !== "^")) {
        stop(`our program adds numbers of up to 16 bits, and ${f.name} has ${f.bits}`);
      }
      for (const half of [0, 1]) {
        this.value(f.expr, null, half, f);
        if (half && f.bits < 32) this.op(`and y, ${ones(f.bits - 16)}`);
        this.op(`st y, ${where[half]}`);
      }
    } else {
      this.value(f.expr, now, 0, f);
      if (f.bits < 16 && !this.exact(f)) this.op(`and y, ${f.mask}`);
    }
    this.step(this.back, f);
    this.build(f);
  }

  // a copy has no bits above its field
  exact(f) {
    const [{ field }, ...more] = f.expr;
    return !more.length && field !== undefined && this.field(field).bits <= f.bits;
  }

  // y gets 16 bits of a sum over fields of a request, numbers and memory
  value(expr, now = null, half = 0, f = null) {
    expr.forEach(({ op, number, field, memory }, i) => {
      if (memory) {
        if (i) stop("our program reads memory first and adds to that, not before");
        this.recall(f, memory, half);
        return;
      }
      let place = null, v = number;
      if (field !== undefined) {
        const g = this.field(field);
        if (g === now && i === 0 && g.bits <= 16) return;
        v = g.value ?? 0;
        if (g.value === null) place = this.halves(g)[half] ?? null;
      }
      v = cut(v, 16 * half, 16);
      if (i === 0) this.op(place ? `ld y, ${place}` : `mov y, ${v}`);
      else if (place) {
        this.op(`ld q, ${place}`, `${ACTS[op]} y, q`);
        this.lose("q");
      } else this.op(`${ACTS[op]} y, ${v}`);
    });
  }

  // y gets a word of memory, a repeated field walks through it
  recall(f, expr, half) {
    if (f.times) {
      const place = `[${this.cell("place")}]`, spare = `[${this.cell("spare")}]`;
      this.op(`st z, ${spare}`, `ld z, ${place}`, "ld y, [z]", "add z, 1", "and z, 63", `st z, ${place}`, `ld z, ${spare}`);
    } else if (half) this.op("add z, 1", "and z, 63", "ld y, [z]");
    else {
      this.value(expr);
      this.op("and y, 63", "mov z, y", "ld y, [z]");
    }
  }

  // ---- a host ----
  // values of a frame come from a host
  fetch() {
    const one = (f) => {
      for (const place of this.halves(f)) this.op("pull y, 0", `st y, ${place}`);
      this.step(this.run, f);
      this.build(f);
    };
    for (const f of this.s.send) {
      if (!f.name) {
        this.total(this.run);
        this.op("mov y, x");
        this.build(f);
      } else if (f.times) {
        this.count(f);
        this.before(this.run);
        this.loop(f, () => one(f));
      } else if (f.value === null) one(f);
      else this.step(this.run, f, { constant: true });
    }
  }

  // values of a frame go to a host
  tell(fields) {
    const one = (f) => {
      for (const place of this.halves(f)) {
        this.op(`ld y, ${place}`, "push 1, y");
        this.path.push({ kind: "push" });
      }
    };
    const free = fields.filter((f) => f.name && (f.times || f.value === null));
    for (const f of free) {
      if (f.times) {
        this.count(f);
        this.loop(f, () => one(f));
      } else one(f);
    }
    return free.length > 0;
  }

  // ---- both roles ----
  // so many clocks of real time from last event
  pause(clocks, act = "") {
    const n = ceil(clocks / WINDOW);
    this.set("p", max(2, round(clocks / n)));
    for (const k of chunks(n - 1)) this.drive(`do ${k} { p: }`, this.have.p);
    this.drive(`do 1 { p: ${act} }`, this.have.p);
  }

  // clocks our chip plays per clock while it catches up
  play(speed) {
    this.op("mark uio0", `rewind ${speed}`);
    this.path.push({ kind: "speed", speed });
  }

  frame(fields) {
    this.code.sayLead();
    this.code.sayBody();
    this.give(fields);
  }
}

function device(m) {
  const { s, code: c } = m;
  m.todo = [...s.reply];
  m.play(m.speed);
  if (m.speed > 1 || !s.reply.length) m.broken("hunt");
  else { // at speed 1 a program which fell behind stays behind, but answers in time
    m.broken("lost");
    m.label("lost", "after a false claim no answer is due, so there is time to reach real time");
    m.op("mark uio0", "rewind 8");
    m.mode();
    m.op(`pin ${m.wired("uio", "data")}, off`, ...(m.boost ? [] : ["mark uio0", "rewind 1"]));
  }
  m.label("hunt", "after a frame");
  if (m.boost) m.play(8);
  const gap = s.gap * c.t * (1 - s.error) - 0.5 * c.t;
  let left;
  if (s.select) {
    const chip = m.wired("tape", "select"), [high] = s.select;
    m.op("guard off");
    // select may have cut an answer short, and then our chip still drives its wire
    if (s.reply.length) m.op(`pin ${m.wired("uio", s.wires.includes("back") ? "back" : "data")}, off`);
    m.wire({ ck: chip });
    m.mode(high ? "inv_ck" : "", "tape");
    m.set("p", 4);
    m.hear("do 1 { high: ; fall: }", gap, true, "select");
    m.noted(`guard ${chip} ${high ? "low" : "high"}`, "a frame ends with its select");
    left = s.select[1] * c.t;
    if (s.code !== "clock") {
      m.wire({ in: c.hearOn, ck: c.hearOn });
      m.mode(...c.rx(c.nrz(), c.low));
    }
  } else {
    const inside = c.still()[0] * (1 + s.error); // a rest longer than any within a frame
    const least = inside > 0 && inside < s.gap ? (inside + s.gap) / 2 : 0.7 * s.gap;
    if (m.tight === LAND) m.op(`pin ${c.talkOn}, off`); // a clock may have stopped within an answer
    c.quiet(least);
    left = gap - least * c.t;
  }
  c.settle();
  if (m.boost) m.play(m.speed);
  if (c.first) m.hear(`do 1 { ${c.first}: }`, left, true);
  else m.path.push({ kind: "rest", clocks: left });
  if (s.code === "clock") m.wire({ in: c.hearOn, ck: c.watch });
  c.lead(null);
  c.body();
  m.take(s.send, m.run);
  m.path.push({ kind: "asked" });
  if (!m.landed) c.finish();
  if (s.reply.length) {
    reply(m);
    m.op("mode tape"); // nothing is missed while values go to a host
    m.have.mode = "tape";
  }
  if (!m.tell(s.send)) m.op("push 1, zero");
  m.op("jmp hunt");
  m.lines.push(...m.extra);
}

// whether a device can be back on pads before a last bit of a request, and an answer right behind it needs its first word
function lands(m) {
  const { s } = m, [f] = s.reply;
  if (m.role !== "device" || s.code !== "clock" || !f || !m.counted) return false;
  return s.after[0] > 0 || (!m.made.has(f) && (!f.times || s.words(f)[0] > 0));
}

// n bits of a request have to be as in io, and a last one as in q at this place, before which a device goes back to pads
// so nothing is left to do after that bit but to load an answer, and if this starts at once its first bit goes out
// within that same burst, so each level of both bits has lines of its own
function land(m, n, place) {
  const { s, code: c } = m, low = s.lowFirst, [f] = s.reply, now = !s.after[0], on = m.name("on"), [cut] = m.pieces(f);
  const top = low ? 0 : cut[1] + cut[2] - 1;
  const each = (reg, bit, then) => {
    const one = m.name("one"), { path: before, have } = m;
    m.op(`bset ${reg}, ${bit}, ${one}`);
    const path = [...before];
    for (const level of [0, 1]) {
      Object.assign(m, { path: [...path], have: { ...have } });
      if (level) m.lines.push(`${one}:`);
      then(level);
    }
  };
  const last = (act) => each("q", place, (level) => {
    m.set("p", c.hold);
    c.same(n);
    m.wire({ in: m.wired("uio", "data"), ck: m.wired("uio", "clock"), out: c.talkOn });
    m.mode(...c.tx(), s.select ? "" : "limit");
    m.drive(`do 1 { ${c.take}: is${level} ; ${c.shift}: ${act} }`, c.soonest(2));
    m.op(`jmp ${on}`);
  });
  m.lose("p", "q");
  if (!now) last("");
  else if (f.value !== null && !f.times) {
    const v = m.constant(f, cut);
    m.remain = `mov io, ${low ? v >> 1 : v}`;
    last(`d${(v >> top) & 1}`);
  } else {
    const [word] = m.sent.get(f);
    m.remain = `ld io, ${word}`;
    m.op(`ld p, ${word}`);
    if (low) {
      m.remain = `ld io, [${m.cell("rest")}]`;
      m.op("shr y, p, 1", `st y, [${m.cell("rest")}]`);
    }
    each("p", top, (level) => last(`d${level}`));
  }
  m.lines.push(`${on}:`);
  m.landed = true;
}

// a device answers
function reply(m) {
  const { s, code: c } = m, [a, b] = s.after;
  if (!m.counted) m.ready(s.reply);
  if (s.code === "clock") {
    const hold = m.tight ? c.hold : max(2, floor(c.T / 4));
    if (m.landed) { // one edge has passed
      for (const k of chunks(max(a - 1, 0))) m.drive(`do ${k} { ${c.shift}: }`, c.soonest(2), { clocks: c.soonest(2 * k) });
    } else {
      if (a) m.set("p", hold);
      let late = 1; // a first of these edges comes after half a clock
      const early = m.tight === EARLY; // a last one comes on a pad, and wires change before
      for (const k of chunks(a - Number(early))) {
        m.hear(`do ${k} { ${c.shift}: }`, c.soonest(2 * k - late), m.tight && (2 * k + 1) / (k * c.t)); // only a clock runs on, and data may go back to rest
        late = 0;
      }
      m.wire({ ck: m.wired("uio", "clock"), out: c.talkOn });
      m.mode(...c.tx());
      if (early) m.drive(`do 1 { ${c.shift}: }`, c.soonest(2));
    }
    m.give(s.reply, m.remain ? 0 : c.soonest(a ? 2 : 1), m.remain ? () => m.op(m.remain) : null);
    m.set("p", hold);
    if (m.tight) m.drive("do 1 { p: dz }", hold); // a master takes this bit half a clock later, and a wire is free before a next one
    else m.drive(`do 1 { ${c.take}: ; p: dz }`, c.soonest(1));
    return;
  }
  if (m.boost) m.play(8);
  // a level takes 3 clocks to reach us on tape, ours takes 1 to reach a pad, and time stands
  // still for 8 more while our program leaves its tape
  const loose = 0.1 + s.error * (c.still()[1] + 1) + 2 / c.t; // bits by which an end of a request looks late to us
  let aim = a + m.turn * (b - a);
  if (a < b) aim = max(a, min(aim, b + 0.25 - loose));
  const total = c.tail + aim * c.t - 12, ahead = c.leadIn() + m.ahead, left = total - ahead;
  if (left < 2) stop(`too fast, an answer is due ${fixed(total)} clocks after a last sample and our program needs ${ahead + 2}`);
  const n = ceil(left / WINDOW);
  m.set("p", round(left / n));
  for (const k of chunks(n)) m.hear(`do ${k} { p: ${c.rest} }`, left * k / n, true);
  c.begin(ahead, total - c.tail - c.ahead > c.t);
  m.frame(s.reply);
  c.end(true);
}

function controller(m) {
  const { s, code: c } = m;
  if (s.code === "clock") {
    clocked(m);
    return;
  }
  if (s.select) {
    m.wire({ out: m.wired("uio", "select") });
    m.drive(`do 1 { now: ${s.select[0] ? "d0" : "d1"} }`, null);
  }
  m.wire({ out: c.talkOn });
  m.drive(`do 1 { now: ${c.rest} }`, null);
  m.label("next", "a host gives values of one frame");
  m.fetch();
  if (s.reply.length) {
    m.label("rest", "a line rests so long before a frame");
    m.broken("rest");
    c.quiet(s.gap + c.still()[1] + 0.5, true);
    m.path.push({ kind: "free" });
  } else {
    m.mode();
    m.path.push({ kind: "free" });
    m.pause(s.gap * c.t + 30);
  }
  m.ready(s.send);
  m.mode();
  if (s.select) {
    const [high, lead] = s.select;
    m.wire({ out: m.wired("uio", "select") });
    m.drive(`do 1 { now: ${high ? "d1" : "d0"} }`, null);
    c.begin(max(round(lead * c.t), c.leadIn() + 40));
  } else {
    m.drive("do 1 { now: }", null);
    c.begin(c.leadIn() + 40);
  }
  m.frame(s.send);
  const off = c.end(m.shared, m.tight > 0);
  if (s.reply.length) hearReply(m, off);
  else {
    if (off < 0) m.pause(-off);
    m.op("push 1, zero");
  }
  m.label("over");
  if (s.select) {
    const [high, , lag] = s.select;
    m.mode();
    m.wire({ out: m.wired("uio", "select") });
    m.pause((lag + 1) * c.t + 20, high ? "d0" : "d1");
  }
  m.op("jmp next");
}

// a controller which drives a clock, one thread for bits and one for clock and select
function clocked(m) {
  const { s, code: c } = m;
  m.op("spawn clock");
  m.label("next", "a host gives values of one frame");
  m.fetch();
  pulses(m);
  m.wire({ ck: m.wired("uio", "clock"), out: c.talkOn });
  m.mode(...c.tx());
  m.ready(s.send);
  m.noted("push 4, y", "our clock starts");
  m.path.push({ kind: "free" });
  m.give(s.send, null);
  if (s.reply.length) {
    const leave = m.shared ? "dz" : c.rest;
    if (s.after[0]) m.drive(`do 1 { ${c.shift}: ${leave} ; ${c.take}: }`, c.T);
    else m.drive(`do 1 { ${c.take}: }`, floor(c.T / 2));
    hearReply(m, 0);
  } else {
    m.drive(`do 1 { ${c.take}: }`, floor(c.T / 2));
    m.op("push 1, zero");
  }
  m.label("over", "our clock has stopped");
  m.op("pull y, 5", "jmp next");
  clock(m);
}

// y gets how many clocks an exchange takes
function pulses(m) {
  const { s } = m;
  let fixedOnes = s.after[0], each = 0, count = "";
  for (const f of [...s.send, ...s.reply]) {
    const n = f.bits + Number(s.parity !== null), [name, add] = f.times ?? [null, 1], c = m.field(name);
    fixedOnes += n * (add + (c?.value ?? 0));
    if (c && c.value === null) {
      each += n;
      [count] = m.halves(c);
    }
  }
  if (each) m.op(`ld x, ${count}`);
  m.op(`mov y, ${fixedOnes & 0xffff}`);
  for (let k = 0; each >> k; k++) if (each >> k & 1) m.op(...(k ? [`shl q, x, ${k}`, "add y, q"] : ["add y, x"]));
  m.lose("x", "q");
}

// a thread of its own drives clock and select
function clock(m) {
  const { s, code: c } = m;
  if (c.T < 14) stop(`too fast, a clock lasts ${c.T} clocks of our chip and our program needs 14`);
  const [first, second] = s.rest ? ["c0", "c1"] : ["c1", "c0"], [high, lead, lag] = s.select ?? [false, 1, 1];
  const [on, off] = high ? ["d1", "d0"] : ["d0", "d1"];
  m.label("clock", "a thread of its own");
  m.wire({ ck: m.wired("uio", "clock"), out: s.select ? m.wired("uio", "select") : "" });
  m.mode();
  m.drive(`do 1 { now: ${off} ${second} }`, null);
  m.label("ticks");
  m.noted("pull y, 4", "clocks of one exchange");
  m.drive(`do 1 { now: ${on} }`, null);
  m.pause(max(lead * c.t, 40));
  m.set("p", c.T - floor(c.T / 2));
  m.set("q", floor(c.T / 2));
  m.op("mov io, zero");
  m.drive(`do 1 stream now { p: ${first} ${high ? "putn" : "put"} ; q: ${second} }`, null, { note: "put keeps select" });
  m.lines.push("more:");
  m.op("dec y, feed", "sync");
  m.pause(max(lag * c.t, 20), off);
  m.pause(s.gap * c.t);
  m.op("push 5, zero", "jmp ticks");
  m.lines.push("feed:");
  m.noted("mov io, zero", "one word is one clock");
  m.op("jmp more");
}

// a controller gets an answer, off tells how far its last event stands behind a last bit
function hearReply(m, off) {
  const { s, code: c } = m, [a, b] = s.after, clocks = s.code === "clock";
  let n = 1;
  if (!c.marked) m.op("mark uio0"); // play starts anew from here
  m.path.push({ kind: "turn", first: clocks ? c.T : (a * (1 - s.error) - 0.25) * c.t - off });
  const play = [`rewind ${m.speed}`, "mode tape"];
  m.op(...(c.marked ? play.reverse() : play)); // no time goes by on tape before we listen
  m.have.mode = "tape";
  if (clocks) {
    m.broken("broken");
    m.wire({ in: c.hearOn, ck: c.watch });
    c.lead(null);
    for (const k of chunks(max(a - 1, 0))) m.hear(`do ${k} { ${c.take}: }`, k * c.t);
  } else {
    const window = (b / (1 - s.error) + 1) * c.t + c.late - off; // a device counts b bits by its own clock
    n = ceil(window / WINDOW);
    m.wire({ in: c.hearOn, ck: c.hearOn });
    m.mode(...c.rx(c.nrz(), c.low));
    c.settle();
    if (n > 1) {
      m.op(`mov z, ${n}`);
      m.broken("again");
    } else m.broken("none");
    m.mode(...c.rx([...c.nrz(), "limit"], c.low));
    m.set("q", round(window / n));
    m.lines.push("wait:");
    if (!c.first) m.op("mark uio0"); // looks once more from here, now for bits
    m.hear(`do 1 { ${c.first ?? "fall"}: }`, max(0, a * c.t - off) + c.late, true);
    m.broken("broken");
    if (!c.first) {
      m.op(`rewind ${m.speed}`);
      m.hear("do 1 { now: }", 1);
    }
    c.lead(min(round(window / n) + 1000, 65000));
    c.body();
  }
  m.take(s.reply, m.back);
  c.finish();
  if (s.select && c.tail > c.t) { // a frame ends well after its last sample
    const parts = ceil(c.tail / WINDOW);
    m.set("p", round(c.tail / parts));
    m.hear(`do ${parts} { p: }`, c.tail);
  }
  m.mode(); // a slow host stops no time on tape
  m.noted("push 1, zero", "a good answer, its values follow");
  m.path.push({ kind: "push" });
  m.tell(s.reply);
  m.op("jmp over");
  m.path.push({ kind: "end" });
  if (!clocks) {
    if (n > 1) {
      m.label("again");
      m.op("dec z, wait");
    }
    m.label("none", "no answer");
    m.op("mov y, 2", "push 1, y", "jmp over");
  }
  m.label("broken", "a broken answer");
  m.op("mov y, 1", "push 1, y");
}

// ---- time ----
// instructions a second thread has run once each word of an answer is made, and how many it runs in all
function making(m, count) {
  const made = new Map();
  let took = 0;
  const walk = (steps) => {
    for (const step of steps) {
      if (step.kind === "op") took += 1;
      else if (step.kind === "made") made.set(step.field, [...(made.get(step.field) ?? []), took]);
      else if (step.kind === "loop") for (let i = m.s.words(step.field, count) - step.first; i > 0; i--) walk(step.steps);
    }
  };
  walk(m.side);
  return { made, took };
}

// delays of each bit of a frame, heard and said
function delays(m, count) {
  const ways = { in: [], out: [] };
  const walk = (steps) => {
    for (const step of steps) {
      if (step.kind === "bits") ways[step.way].push(...step.steps);
      else if (step.kind === "loop") for (let i = m.s.words(step.field, count) - step.first; i > 0; i--) walk(step.steps);
    }
  };
  walk(m.path);
  return [ways.in, ways.out];
}

// walks steps of frames with these counts in a row, stops where our program comes late
function timing(m, counts) {
  const { s, code: { density } } = m, used = new Map();
  let count, made, took;
  let behind = 0, queue = 0, worst = 0, { speed } = m, line = 0, start = 0, left = null;
  let spawned = null, job = 0, bursts = 0;
  let late, ops, turns, next; // instructions from here on, turns a host may take at our memory, and an instruction which may meet a next one
  const begin = (clocks = 0) => {
    late = clocks;
    ops = turns = next = 0;
  };
  // clocks a second thread takes at most, as each burst of ours may cost it one, and each turn of a host
  const side = (n) => {
    const clocks = 3 * n + bursts + 1;
    return clocks + floor((clocks + TURN) / (TURN - 1));
  };
  // clocks since a last event, and how many of these went to a host or to another thread of ours
  const spent = () => {
    let waits = turns;
    if (spawned !== null && line < spawned + side(job)) {
      waits = 2 + floor(3 * ops / TURN); // both threads may want one clock, and a turn may meet either
    } else if (m.role === "controller" && s.code === "clock") {
      waits += 1 + floor(3 * (ops + waits + 3) / m.code.T); // a thread for our clock runs 3 instructions in each period
    }
    waits += late;
    const now = { clocks: behind + 5 + 3 * ops + waits, waits };
    bursts += 1;
    begin();
    return now;
  };
  // an event is due so many clocks after one before or at any time, and a level which begins late still ends on time
  const meet = (first, what, clocks) => {
    const now = spent(), due = first === "left" ? left : first;
    if (due !== null && now.clocks - min(now.waits, m.code.spare) > due) {
      stop(`too fast, ${what} ${fixed(due)} clocks after one before and our program needs ${fixed(now.clocks)}`);
    }
    behind = 0;
    if (due !== null) begin(max(0, now.clocks - max(due, clocks)));
  };
  const acts = {
    op({ shared }) {
      if (shared && ops >= next) {
        turns += 1;
        next = ops + ceil((TURN - 1) / 3); // a turn costs a clock, and an instruction takes 3
      }
      ops += 1;
    },
    loop({ field, steps, first }) {
      for (let i = s.words(field, count) - first; i > 0; i--) if (walk(steps)) return true;
      return false;
    },
    speed(step) {
      speed = step.speed;
    },
    push() {
      queue += 1;
      if (queue > 16) behind += HOST;
    },
    spawn() { // a thread rests for 10 clocks, and a new one starts after up to 26
      spawned = line + behind + 5 + 3 * ops + turns + 26;
      ops += 3;
      job = took;
      bursts = 0;
    },
    asked() {
      if (took && side(took) > line - start) stop(`too fast, an answer takes ${side(took)} clocks to make and a next request may come sooner`);
    },
    need({ field }) {
      const at = used.get(field) ?? 0, words = made.get(field) ?? [];
      if (words.length <= at) return;
      const due = spawned + side(words[at]);
      used.set(field, at + 1);
      if (due > line) stop(`too fast, a word of an answer is due ${fixed(due - line)} clocks before it is made`);
    },
    rest({ clocks }) {
      line += clocks * (1 - s.error);
      worst = max(worst, behind);
      behind = max(0, behind - clocks * (1 - s.error) * (1 - 1 / speed));
    },
    hear({ clocks, quiet }) {
      const now = spent().clocks;
      line += clocks * (1 - s.error);
      worst = max(worst, now);
      let share = 1 / speed;
      if (quiet !== true) share += (speed > 1 ? 3 : 2) * (quiet || density); // each change takes time of its own
      behind = max(0, now - clocks * (1 - s.error) * (1 - share));
    },
    drive({ first, clocks }) {
      meet(first, "a next bit is due", clocks);
      line += clocks;
    },
    left({ clocks }) { // a next event is due so many clocks after one before
      left = clocks;
    },
    turn({ first }) {
      meet(first, "an answer may come", Infinity);
    },
    leave() { // what our program is behind would shift all that follows
      if (behind > 1) stop(`too fast, our program is ${fixed(behind)} clocks behind when an answer is due`);
      begin();
    },
    free() {
      behind = 0;
      begin();
    },
    end: () => true,
  };
  const walk = (steps) => steps.some((step) => acts[step.kind]?.(step));

  begin();
  const ends = [];
  for (count of counts) {
    ({ made, took } = making(m, count));
    queue = 0;
    start = line;
    for (const f of m.made) used.set(f, 0);
    walk(m.path);
    ends.push(behind);
  }
  const more = ends[3] - ends[2];
  if (counts[3] === counts[2] && ends[3] > ends[2] + 1) stop(`too fast, our program falls ${fixed(more)} clocks further behind with each frame`);
  if (worst * density > TAPE) {
    stop(`too long, our program falls ${fixed(worst)} clocks behind and our tape holds ${TAPE} level changes`);
  }
}

// a program for one role, and a polynomial for a host to load, a tight one only if no simpler one will do
export function write(text, role, tries = TRIES) {
  const s = new Sheet(text);
  if (role !== "controller" && role !== "device") throw new Mistake(`role ${role} is unknown, use controller or device`);
  const answers = role === "device" && s.reply.length > 0;
  const room = answers ? s.after[1] - s.after[0] : 0;
  const turns = room ? [0.5, 0.8, 1 - 0.25 / room, 1 - 0.1 / room, 1] : [0.5]; // an edge strays by 0.1 bits
  const helps = answers && s.reply.some((f) => f.times) ? [false, true] : [false];
  const early = answers && s.code === "clock" && s.after[0] > 1;
  const ways = tries.filter((tight) => tight !== EARLY || early).flatMap((tight) => helps.flatMap((helped) => [false, true].flatMap((boost) => turns.flatMap((turn) => (
    (answers ? [12, 20, 30] : [12]).map((ahead) => ({ tight, helped, boost, turn, ahead })))))));
  let why = null;
  for (const way of ways) {
    try {
      const m = new Maker(s, role, way);
      if (way.boost && m.speed === 8) continue;
      (role === "controller" ? controller : device)(m);
      if ((way.helped && !m.side.length) || (way.tight === LAND && !m.landed)) continue;
      const counts = s.counts(), most = max(...counts);
      for (const count of counts) {
        if (m.code.mixedIn || m.code.mixedOut) m.code.check(...delays(m, count));
        timing(m, [count, count, count, count]);
        if (count < most) timing(m, [most, most, most, count]); // a short frame leaves less time to catch up after long ones
      }
      const all = m.lines.join("\n"), poly = s.check?.kind === "crc" ? flip(s.check.poly, s.check.bits) : 0;
      return { text: `${all}\n`, prog: assemble(all), poly, spans: (count) => m.code.spans(delays(m, count)[1]) };
    } catch (e) {
      const long = e instanceof AsmError && e.message.includes("512");
      if (!long && !(e instanceof Limit)) throw e;
      why ??= long ? new Limit(`too long, ${e.message}`) : e;
      if (long && !way.tight) throw why;
    }
  }
  throw why;
}
