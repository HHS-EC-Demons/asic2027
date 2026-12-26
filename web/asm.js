// assembler for the page, a port of tools/asm.py with equal words and equal messages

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
    if (!has(names, t)) stop(`unknown name ${t}, define it with .equ or a label`);
    return names[t];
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

function burst(rest) {
  const m = /^(\d+)\s*((?:stream|now|\s)*)\{(.*)\}$/.exec(rest);
  if (!m) stop("write do as do 8 { p: get } or do 8 stream { p: put ; p: get }");
  const n = Number(m[1]);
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
  const base = parts.includes("my") ? 512n : 0n;
  const at = left.length ? number(left.join("+"), names) : 0n;
  return parts.includes("z") << 16 | fit(at + base, 16, "address");
}

function branch(cond, a, imm, target, claim = 0) {
  return 2 << 30 | claim << 29 | cond << 26 | (imm >> 8) << 21 | a << 17 | (imm & 255) << 9 | target;
}
