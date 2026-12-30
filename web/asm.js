// assembler for the page, a port of tools/asm.py with equal words and equal messages

export const SLOTS = 14; // threads of this chip
const REGS = { x: 0, y: 1, z: 2, p: 3, q: 4, io: 5, t: 6, h: 7, pins: 8, mode: 9, guard: 10, id: 11,
  stat: 12, pc: 13, now: 14, zero: 15 };
const WRITABLE = ["x", "y", "z", "p", "q", "io", "h", "pins", "mode", "guard"];
const READABLE = ["x", "y", "z", "p", "q", "io", "t", "pins", "id", "stat", "pc", "now", "zero"];
const SECOND = ["x", "y", "z", "p", "q", "io"];

const ALU = { mov: 0, add: 1, sub: 2, and: 3, or: 4, xor: 5, shl: 6, shr: 7, rev: 8, par: 9 };
const COND = { beq: 0, bne: 1, blt: 2, bge: 3, bset: 4, bclr: 5, dec: 6 };
const CLAIM = { "==": 0, "!=": 1, "<": 2, ">=": 3, set: 4, clear: 5 };
const TRIG = { none: 0, now: 1, p: 2, q: 3, rise: 4, fall: 5, edge: 6, high: 7 };
const DATA = { put: 1, putn: 2, d0: 3, d1: 4, dz: 5, dcopy: 6, dflip: 7 };
const CLOCK = { c0: 1, c1: 2, cz: 3 };
const CHECK = { is0: 1, is1: 2, isout: 3, ismatch: 4, issame: 5, isflip: 6, ispair: 7 };
const MODE = { inv_in: 1, inv_ck: 2, inv_out: 4, lsb: 8, nrzi: 16, diff: 32, od: 64, sync: 128,
  limit: 256, same: 4096, tape: 8192 };
const TAPE = { uio0: 0, uio4: 1, ui0: 2, net0: 3 };
const PLAIN = { halt: 0, cut: 2, solo: 3, irq: 10, idle: 11, sync: 12 };
const LEVELS = { low: 1, high: 2, off: 3 };

const WIRES = { none: 31 };
for (let i = 0; i < 8; i++) {
  WIRES[`uio${i}`] = i;
  WIRES[`ui${i}`] = 8 + i;
}
for (let i = 0; i < 6; i++) WIRES[`uo${i}`] = 8 + i;
for (let i = 0; i < 4; i++) {
  WIRES[`net${i}`] = 16 + i;
  WIRES[`tape${i}`] = 20 + i;
}

export class AsmError extends Error {}

const has = (table, key) => Object.hasOwn(table, key);
const stop = (text) => {
  throw new AsmError(text);
};
const words = (text) => text.split(/\s+/).filter(Boolean);
const items = (text) => words(text.replaceAll(",", " "));
const args = (text) => (text.trim() ? text.split(",").map((a) => a.trim()) : []);

// text before and after first cut
function split(text, cut) {
  const i = text.indexOf(cut);
  return i < 0 ? [text, ""] : [text.slice(0, i), text.slice(i + cut.length)];
}

// ---- numbers, worked out with whole numbers of any size as python does ----
const LEVEL = [["|"], ["^"], ["&"], ["<<", ">>"], ["+", "-"], ["*", "//", "/", "%"]];
const floor = (a, b) => (a % b !== 0n && a < 0n !== b < 0n ? a / b - 1n : a / b);
const OPS = {
  "|": (a, b) => a | b,
  "^": (a, b) => a ^ b,
  "&": (a, b) => a & b,
  "<<": (a, b) => a << b,
  ">>": (a, b) => a >> b,
  "+": (a, b) => a + b,
  "-": (a, b) => a - b,
  "*": (a, b) => a * b,
  "//": floor,
  "/": floor,
  "%": (a, b) => a - floor(a, b) * b,
};

function number(text, names) {
  const bad = () => stop(`cannot read number ${text}`);
  const token = /\s*(0[xX][\da-fA-F]+|0[bB][01]+|0[oO][0-7]+|\d+|[A-Za-z_]\w*|<<|>>|\/\/|[-+*/%|&^~()])/y;
  const list = [];
  const src = text.trim();
  while (token.lastIndex < src.length) {
    const m = token.exec(src);
    if (!m) bad();
    list.push(m[1]);
  }
  let at = 0;

  function atom() {
    const t = list[at++];
    if (t === undefined) bad();
    if (t === "-") return -atom();
    if (t === "~") return ~atom();
    if (t === "(") {
      const v = level(0);
      if (list[at++] !== ")") bad();
      return v;
    }
    if (/^\d/.test(t)) return /^0\d*[1-9]/.test(t) ? bad() : BigInt(t);
    if (!/^[A-Za-z_]/.test(t)) bad();
    if (has(names, t)) return names[t];
    if (READABLE.includes(t)) stop(`${t} is a register, but a number belongs here`);
    if (has(REGS, t)) stop(`${t} can only be written, so keep a copy in x, y, z, p or q`);
    stop(`unknown name ${t}, define it with .equ or a label`);
  }

  function level(n) {
    if (n === LEVEL.length) return atom();
    let v = level(n + 1);
    while (LEVEL[n].includes(list[at])) {
      const op = list[at++];
      const b = level(n + 1);
      if (b === 0n && (op === "/" || op === "//" || op === "%")) bad();
      if (b < 0n && (op === "<<" || op === ">>")) bad();
      v = OPS[op](v, b);
    }
    return v;
  }

  const v = level(0);
  if (at !== list.length) bad();
  return v;
}

function fit(v, bits, what) {
  const top = 1n << BigInt(bits);
  if (v < -(top >> 1n) || v >= top) stop(`${what} ${v} does not fit in ${bits} bits`);
  return Number(v & (top - 1n));
}

function reg(name, allowed, what) {
  if (!allowed.includes(name)) {
    stop(`${name} cannot be a ${what}, use one of ${[...allowed].sort().join(" ")}`);
  }
  return REGS[name];
}

// ---- bursts ----
function event(text) {
  if (!text.includes(":")) stop(`event ${text.trim()} needs a trigger, such as p: get`);
  const [left, acts] = split(text, ":");
  const trig = left.trim();
  if (!has(TRIG, trig)) stop(`unknown trigger ${trig}, use one of ${Object.keys(TRIG).join(" ")}`);
  let v = TRIG[trig] << 9;
  const seen = new Set();
  for (const a of items(acts)) {
    let kind, bits;
    if (a === "get") [kind, bits] = ["get", 1 << 8];
    else if (has(DATA, a)) [kind, bits] = ["data", DATA[a] << 5];
    else if (has(CLOCK, a)) [kind, bits] = ["clock", CLOCK[a] << 3];
    else if (has(CHECK, a)) [kind, bits] = ["check", CHECK[a]];
    else stop(`unknown action ${a}`);
    if (seen.has(kind)) stop(`two ${kind} actions in one event, split them`);
    seen.add(kind);
    v |= bits;
  }
  return v;
}

function burst(rest, names) {
  const m = /^(\S.*?)\s*((?:\b(?:stream|now)\b\s*)*)\{(.*)\}$/.exec(rest);
  if (!m) stop("write do as do 8 { p: get } or do 8 stream { p: put ; p: get }");
  const n = Number(number(m[1], names));
  const flags = words(m[2]);
  const body = m[3].split(";");
  if (n < 1 || n > 16) stop("do count must be 1 to 16");
  if (body.length > 2) stop("do takes one or two events");
  const a = event(body[0]);
  const b = body.length === 2 ? event(body[1]) : 0;
  const first = flags.includes("now") || a >> 9 === 1;
  if (a >> 9 === 0 && !first) stop("first event needs a trigger");
  if (body.length === 2 && b >> 9 === 0) stop("second event needs a trigger");
  return first << 29 | flags.includes("stream") << 28 | (n - 1) << 24 | a << 12 | b;
}

function address(text, names) {
  const m = /^\[(.*)\]$/.exec(text.trim());
  if (!m) stop(`write an address as [z+1], [my+1] or [my+z], not ${text}`);
  const parts = m[1].split("+").map((p) => p.trim());
  const left = parts.filter((p) => p !== "z" && p !== "my");
  const at = left.length ? number(left.join("+"), names) : 0n;
  return parts.includes("z") << 16 | parts.includes("my") << 9 | fit(at, 9, "address");
}

function branch(cond, a, imm, target, claim = 0) {
  return 2 << 30 | claim << 29 | cond << 26 | (imm >> 8) << 21 | a << 17 | (imm & 255) << 9 | target;
}

// ---- one instruction ----
const system = (fn, target, source, low) => 3 << 30 | fn << 26 | target << 21 | source << 17 | low;

function compute(op, a, need, names) {
  const fn = ALU[op];
  if (op === "mov") {
    need(2);
    if (READABLE.includes(a[1]) && !SECOND.includes(a[1])) {
      // these registers only reach input a, so or with zero moves them
      return 1 << 30 | 4 << 26 | 1 << 25 | reg(a[0], WRITABLE, "target") << 21 | REGS[a[1]] << 17;
    }
    a = [a[0], "zero", a[1]];
  } else if (a.length === 2) a = [a[0], a[0], a[1]];
  need(3, a);
  const w = 1 << 30 | fn << 26 | reg(a[0], WRITABLE, "target") << 21 | reg(a[1], READABLE, "source") << 17;
  if (SECOND.includes(a[2])) {
    if (op === "rev") stop("rev takes a fixed bit count, such as rev x, 8");
    return w | REGS[a[2]];
  }
  if (READABLE.includes(a[2])) stop(`${a[2]} can only be a first source`);
  let v = number(a[2], names);
  if (op === "rev") {
    if (v < 1n || v > 16n) stop("rev bit count must be 1 to 16");
    v = 16n - v;
  }
  return w | 1 << 25 | fit(v, 16, "number");
}

function crc(a, names) {
  const flags = a.slice(2);
  if (a.length < 2 || a.length > 4) stop("write crc as crc io, 8, slot1, wide");
  const n = number(a[1], names);
  if (n !== 1n && n !== 8n) stop("crc takes 1 or 8 bits at a time");
  return 1 << 30 | 10 << 26 | 1 << 25 | reg(a[0], READABLE, "source") << 17 | Number(n) |
    flags.includes("slot1") << 4 | flags.includes("wide") << 5;
}

function wire(rest) {
  const v = { in: 31, ck: 31, out: 31 };
  for (const item of items(rest)) {
    const [k, name] = split(item, "=");
    if (!has(v, k) || !has(WIRES, name)) stop(`cannot read ${item}, write wire in=ui0 ck=ui1 out=uo0`);
    v[k] = WIRES[name];
  }
  return v.in | v.ck << 5 | v.out << 10;
}

function mode(rest, names) {
  let v = 0;
  for (const item of items(rest)) {
    if (item.startsWith("stuff=")) v |= fit(number(item.slice(6), names), 3, "number") << 9;
    else if (has(MODE, item)) v |= MODE[item];
    else stop(`unknown mode ${item}`);
  }
  return v;
}

function guard(rest) {
  if (rest.trim() === "off") return 0;
  const [w, level] = split(rest.trim(), " ");
  if (!has(WIRES, w) || !["low", "high"].includes(level.trim())) {
    stop("write guard uio3 high, or guard off");
  }
  return 64 | (level.trim() === "high") << 5 | WIRES[w];
}

function encode(op, rest, names) {
  let a = args(rest);
  const num = (t, bits = 16) => fit(number(t, names), bits, "number");
  const need = (n, list = a) => {
    if (list.length !== n) stop(`${op} takes ${n} operands, got ${list.length}`);
  };

  if (op === "do") return burst(rest, names);
  if (has(ALU, op)) return compute(op, a, need, names);
  if (op === "crc") return crc(a, names);
  if (op === "wire") return encode("mov", `pins, ${wire(rest)}`, names);
  if (op === "mode") return encode("mov", `mode, ${mode(rest, names)}`, names);
  if (op === "guard") return encode("mov", `guard, ${guard(rest)}`, names);
  if (op === "ld") {
    need(2);
    return 1 << 30 | 11 << 26 | 1 << 25 | reg(a[0], WRITABLE, "target") << 21 | 15 << 17 | address(a[1], names);
  }
  if (op === "st") {
    need(2);
    return 1 << 30 | 12 << 26 | 1 << 25 | 15 << 21 | reg(a[0], READABLE, "source") << 17 | address(a[1], names);
  }

  if (op === "dec") {
    need(2);
    const both = WRITABLE.filter((r) => READABLE.includes(r));
    return branch(6, reg(a[0], both, "counter"), 0, num(a[1], 9));
  }
  if (op === "jmp") {
    need(1);
    return branch(7, 15, 0, num(a[0], 9));
  }
  if (has(COND, op)) {
    need(3);
    return branch(COND[op], reg(a[0], READABLE, "source"), num(a[1], 13), num(a[2], 9));
  }
  if (op === "claim") {
    const m = /^(\S+)\s+(\S+)\s+(.+)$/.exec(rest);
    if (!m || !has(CLAIM, m[2])) {
      stop("write claim x == 5, claim x != 5, claim x < 5, claim x >= 5 or claim x set 3");
    }
    return branch(CLAIM[m[2]], reg(m[1], READABLE, "source"), num(m[3], 13), 0, 1);
  }
  if (op === "fail") return branch(1, 15, 0, 0, 1);

  if (has(PLAIN, op)) {
    need(0);
    return system(PLAIN[op], 15, 15, 0);
  }
  if (op === "mark") {
    need(1);
    if (!has(TAPE, a[0])) stop(`mark takes first of four wires, one of ${Object.keys(TAPE).join(" ")}`);
    return system(13, 15, 15, TAPE[a[0]] << 1);
  }
  if (op === "rewind") {
    need(1);
    const step = [1n, 2n, 4n, 8n, 16n, 32n, 64n, 128n].indexOf(number(a[0], names));
    if (step < 0) stop("rewind speed must be 1, 2, 4, 8, 16, 32, 64 or 128");
    return system(13, 15, 15, step << 1 | 1);
  }
  if (op === "fork") {
    need(1);
    const n = number(a[0], names);
    if (n < 2n || n > BigInt(SLOTS)) stop(`fork count must be 2 to ${SLOTS}`);
    return system(1, 15, 15, Number(n));
  }
  if (op === "push") {
    need(2);
    return system(4, 15, reg(a[1], READABLE, "source"), num(a[0], 3));
  }
  if (op === "pull") {
    need(2);
    return system(5, reg(a[0], WRITABLE, "target"), 15, num(a[1], 3));
  }
  if (op === "pin") {
    need(2);
    if (!has(WIRES, a[0]) || !has(LEVELS, a[1])) stop("write pin uio3, low or high or off");
    return system(6, 15, 15, LEVELS[a[1]] << 5 | WIRES[a[0]]);
  }
  if (op === "spawn") {
    need(1);
    return system(7, 15, 15, num(a[0], 9));
  }
  if (op === "jr") {
    if (a.length === 1) a = [a[0], "0"];
    need(2);
    return system(8, 15, reg(a[0], READABLE, "source"), num(a[1], 9));
  }
  if (op === "jal") {
    need(2);
    return system(9, reg(a[0], WRITABLE, "target"), 15, num(a[1], 9));
  }
  stop(`unknown instruction ${op}`);
}

// ---- whole program ----
// code holds words, data maps address to word, lines gives line number and text of each word, names every constant,
// starts a first address of each program behind a line such as .program uart_tx
function fresh(name, names) {
  if (has(REGS, name) || name === "my") stop(`name ${name} is reserved, pick another`);
  if (name in names) stop(`name ${name} is already defined`);
}

// one thread for each clean line, which copies a wire's level to a net some clocks after an edge
function filters(cleans, names, at) {
  const out = [];
  cleans.forEach(([no, raw, net, wire, still], i) => {
    fresh(`_${net}`, names);
    names[`_${net}`] = BigInt(at + out.length);
    const lines = [`wire in=${wire} ck=${wire} out=${net}`, `mov p, ${still}`];
    if (i + 1 < cleans.length) lines.push("jmp _clean");
    else {
      fresh("_clean", names);
      names._clean = BigInt(at + out.length + 2);
      lines.push("mode", "guard off", "do 1 stream now { edge: ; p: dcopy }", "sync");
    }
    for (const line of lines) out.push([no, raw, ...split(line, " ")]);
  });
  return out;
}

export function assemble(text, name = "input") {
  let names = Object.create(null), top = names, scope = "", cleans = [];
  const prog = { code: [], data: new Map(), labels: {}, lines: [], names, starts: {} };
  const todo = [];
  const later = [];
  const at = (no, work) => {
    try {
      work();
    } catch (e) {
      if (!(e instanceof AsmError)) throw e;
      const err = new AsmError(`${name} line ${no}, ${e.message}`);
      err.line = no;
      throw err;
    }
  };

  const close = () => todo.push(...filters(cleans, names, todo.length).map((line) => [...line, names]));
  text.split(/\r\n|\n|\r/).forEach((raw, i) => at(i + 1, () => {
    let line = raw.split("#")[0].trim();
    let m = /^([A-Za-z_]\w*):(?!\s*(?:get|put))\s*(.*)/.exec(line);
    while (m && !line.startsWith("do ")) {
      fresh(m[1], names);
      names[m[1]] = BigInt(todo.length);
      prog.labels[scope + m[1]] = todo.length;
      line = m[2];
      m = /^([A-Za-z_]\w*):\s*(.*)/.exec(line);
    }
    if (!line) return;
    const [op, rest] = split(line, " ");
    if (op === ".program") {
      const k = rest.trim();
      if (!/^[A-Za-z_]\w*$/.test(k)) stop("write a name behind .program, such as .program uart_tx");
      if (has(prog.starts, k)) stop(`program ${k} is already here, pick another name`);
      if (!Object.keys(prog.starts).length) top = Object.assign(Object.create(null), names); // names above hold in each program
      close();
      prog.starts[k] = prog.labels[k] = todo.length;
      [scope, names, cleans] = [`${k}.`, Object.assign(Object.create(null), top), []];
    } else if (op === ".equ") {
      const [k, v] = split(rest.trim(), " ");
      fresh(k, names);
      names[k] = number(v, names);
    } else if (op === ".word") later.push([i + 1, ...split(rest.trim(), " "), names]);
    else if (op === "clean") {
      const a = args(rest);
      if (a.length !== 3 || !/^net[0-3] (uio?[0-7]|net[0-3])$/.test(`${a[0]} ${a[1]}`) || has(REGS, a[2]))
        stop("write clean net0, uio2, 4 to keep pulses of up to 4 clocks out");
      if (cleans.some((c) => c[2] === a[0])) stop(`${a[0]} already holds another wire`);
      cleans.push([i + 1, raw, ...a]);
      todo.push([i + 1, raw, "spawn", `_${a[0]}`, names]);
    }
    else todo.push([i + 1, raw, op, rest.trim(), names]);
  }));

  close();
  if (todo.length > 512) stop(`${name} has ${todo.length} instructions, at most 512 fit`);
  for (const [no, raw, op, rest, names] of todo) at(no, () => {
    prog.code.push(encode(op, rest, names) >>> 0);
    prog.lines.push([no, raw]);
  });
  for (const [no, where, vals, names] of later) at(no, () => {
    const base = Number(number(where, names));
    items(vals).forEach((v, i) => prog.data.set(base + i, fit(number(v, names), 16, "word")));
  });
  return prog;
}

// same text as tools/asm.py prints
export function listing(prog) {
  const hex = (v, n) => v.toString(16).padStart(n, "0");
  const data = [...prog.data].sort((a, b) => a[0] - b[0]);
  return prog.code.map((w) => `${hex(w, 8)}\n`).join("") +
    data.map(([k, v]) => `@${hex(k, 3)} ${hex(v, 4)}\n`).join("") +
    Object.values(prog.starts).map((v) => `>${hex(v, 3)}\n`).join("");
}
