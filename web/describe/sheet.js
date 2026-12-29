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
