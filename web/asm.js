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
