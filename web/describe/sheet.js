// reads a short description of a wire protocol, a port of tools/sheet.py with equal messages

// each line and most words it takes
const KEYS = { wires: 4, code: 7, rate: 2, rest: 1, order: 1, lead: 64, parity: 1, stuff: 2,
  select: 3, send: 99, reply: 99, check: 12, gap: 1 };
const WIRES = ["select", "clock", "data", "back"];
const KINDS = { clock: ["first", "second"], flip: ["0", "1"], manchester: ["rise", "fall"], biphase: ["0", "1"] };

// a description we cannot read
export class Mistake extends Error {}
const stop = (text) => {
  throw new Mistake(text);
};
const has = (table, key) => Object.hasOwn(table, key);

// ---- whole numbers of up to 32 bits, since bit steps of javascript have a sign ----
export const ones = (n) => 2 ** n - 1;
export const cut = (v, at, n) => Math.floor(v / 2 ** at) % 2 ** n;
export const bit = (v, i) => cut(v, i, 1);

export function flip(v, bits) {
  let out = 0;
  for (let i = 0; i < bits; i++) out = out * 2 + bit(v, i);
  return out;
}

const WHOLE = /^[+-]?(0x(_?[\da-f])+|0b(_?[01])+|0o(_?[0-7])+|0(_?0)*|[1-9](_?\d)*)$/i;

function number(text = "", low = 0, high = 2 ** 32 - 1) {
  if (!WHOLE.test(text)) stop(`${text || "nothing"} is no number`);
  const v = Number(text.replace(/^[+-]|_/g, "")) * (text[0] === "-" ? -1 : 1);
  if (v < low || v > high) stop(`${text} does not fit, use ${low} to ${high}`);
  return v;
}

function percent(text) {
  const m = /^(\d+(?:\.\d+)?)%?$/.exec(text);
  if (!m || Number(m[1]) > 20) stop(`${text} is no clock error, use 0% to 20%`);
  return Number(m[1]);
}

// splits a sum such as status+1 or memory[place]^0x55
function terms(text, names) {
  const out = [];
  let op = "+";
  for (const [t] of text.matchAll(/memory\[[^\]]*\]|[\p{L}\p{N}_]+|\S/gu)) {
    if ("+-^".includes(t)) op = t;
    else if (/^\d/.test(t)) out.push({ op, number: number(t) });
    else if (t.startsWith("memory[")) out.push({ op, memory: terms(t.slice(7, -1), names) });
    else if (names.has(t)) out.push({ op, field: t });
    else stop(`${t} is no field of send`);
  }
  if (!out.length) stop("nothing stands after =");
  return out;
}

// fields an answer depends on
export function namesIn(expr) {
  const out = new Set();
  for (const { memory, field } of expr) for (const name of memory ? namesIn(memory) : field ? [field] : []) out.add(name);
  return out;
}

let made = 0;

// one item of a frame, a number, or as many words as times says
class Field {
  constructor(name, bits) {
    this.id = made++;
    this.name = name;
    this.bits = bits;
    this.value = null; // a constant
    this.low = 0;
    this.high = this.mask = ones(bits);
    this.times = null; // a count and what to add, or null and words
    this.expr = null; // what a device answers
  }
}

// a crc, sum or xor over all fields of a frame before it
class Check {
  constructor([kind, bits, ...more]) {
    this.kind = kind;
    if (!["crc", "sum", "xor"].includes(kind)) stop(`check ${kind} is unknown, use crc, sum or xor`);
    this.bits = number(bits, kind === "crc" ? 3 : 1, 16);
    this.mask = ones(this.bits);
    this.poly = this.init = this.xor = 0;
    this.refin = this.refout = this.negate = false;
    for (let i = 0; i < more.length; i++) {
      const w = more[i];
      if (["poly", "init", "xor"].includes(w)) this[w] = number(more[++i], 0, this.mask);
      else if (["refin", "refout", "negate"].includes(w)) this[w] = true;
      else stop(`check does not know ${w}, use poly, init, refin, refout, negate or xor`);
    }
    if (kind === "crc" && !(this.poly & 1)) stop("a crc needs a poly with its lowest bit set");
  }

  // state as our chip holds it, a crc with its highest power in bit 0
  start() {
    return this.kind === "crc" ? flip(this.init, this.bits) : this.init;
  }

  step(state, value, bits) {
    if (this.kind === "crc") {
      const poly = flip(this.poly, this.bits);
      for (let i = 0; i < bits; i++) state = state >> 1 ^ ((state ^ bit(value, this.refin ? i : bits - 1 - i)) & 1 ? poly : 0);
      return state;
    }
    for (let at = 0; at < bits; at += this.bits) {
      const part = cut(value, at, this.bits);
      state = this.kind === "sum" ? state + part & 0xffff : state ^ part;
    }
    return state;
  }

  end(state) {
    if (this.kind === "crc" && !this.refout) state = flip(state, this.bits);
    if (this.negate) state = -state;
    return (state ^ this.xor) & this.mask;
  }
}

// a description, read and checked
