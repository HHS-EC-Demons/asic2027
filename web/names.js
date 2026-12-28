// words for what programs/identify.s knows only as numbers
import { BAUDS } from "./devices.js";

export const ROUNDS = 11;
const others = (a) => [0, 1, 2, 3].filter((b) => b !== a);

// what a round and copy number stand for, null for a copy without a guess
export function guess(round, copy) {
  if (round === 0) {
    const scl = Math.floor(copy / 3);
    return { kind: "i2c", scl, sda: others(scl)[copy % 3] };
  }
  if (round < 5) {
    const cs = Math.floor(copy / 3), i = copy % 3, left = others(cs);
    return { kind: "spi", cs, sck: left[(i + 1) % 3], data: left[(i + (round < 3 ? 0 : 2)) % 3], rise: round % 2 === 1 };
  }
  const baud = BAUDS[(round - 5) % 3 * 3 + (copy >> 2)];
  return baud ? { kind: "uart", wire: copy & 3, baud, inverted: round > 7 } : null;
}

// how 256 dots look when one guess reads them from a clock on, 16 in a row and high bit first
export function view(trace, g, from) {
  const out = new Uint8Array(32), put = (i, level) => (out[i >> 3] |= level << (7 - (i & 7)));
  if (!g) return out;
  if (g.kind === "uart") {
    const wire = trace.wires[g.wire], bit = 6e7 / g.baud;
    if (wire.before(from + bit * 256) === wire.before(from)) return out; // nothing to hear
    for (let i = 0; i < 256; i++) put(i, wire.level(from + bit * (i + 0.5)) ^ Number(g.inverted));
    return out;
  }
  const i2c = g.kind === "i2c", clock = trace.wires[i2c ? g.scl : g.sck], data = trace.wires[i2c ? g.sda : g.data], rise = Number(i2c || g.rise);
  for (let k = clock.before(from), i = 0; k < clock.n && i < 256; k++) {
    const at = clock.at[k];
    if (clock.level(at) !== rise) continue;
    const near = data.before(at + 3) !== data.before(at - 3); // a wire that moves right now reads as anything
    put(i, near ? i * 7919 >> 5 & 1 : data.level(at));
    i++;
  }
  return out;
}

export const sameGuess = (a, b) => JSON.stringify(a) === JSON.stringify(b);

export function short(g) {
  if (!g) return "no guess";
  if (g.kind === "i2c") return `i2c scl ${g.scl} sda ${g.sda}`;
  if (g.kind === "spi") return `spi cs ${g.cs} ck ${g.sck} d ${g.data} ${g.rise ? "rise" : "fall"}`;
  return `uart wire ${g.wire} ${g.baud}${g.inverted ? " inv" : ""}`;
}

export function long(g) {
  if (g.kind === "i2c") return `I2C, scl on wire ${g.scl}, sda on wire ${g.sda}`;
  if (g.kind === "spi") {
    return `SPI, select on wire ${g.cs}, clock on wire ${g.sck}, data on wire ${g.data}, read as clock ${g.rise ? "rises" : "falls"}`;
  }
  return `UART on wire ${g.wire}, ${g.baud} baud, ${g.inverted ? "inverted" : "normal"} levels`;
}

export function roundTitle(round) {
  if (round === 0) return "i2c";
  if (round < 5) return round % 2 ? "spi rise" : "spi fall";
  return `uart ${["fast", "mid", "slow"][(round - 5) % 3]}${round > 7 ? " inv" : ""}`;
}

// what each wire turned out to be
export function roles(g) {
  if (!g) return {};
  if (g.kind === "i2c") return { [g.scl]: "scl", [g.sda]: "sda" };
  if (g.kind === "spi") return { [g.cs]: "select", [g.sck]: "clock", [g.data]: "data" };
  return { [g.wire]: "uart" };
}

// ---- why a copy ended ----
export const WHY = { GUARD: 1, SILENCE: 2, MOVED: 3, LEVEL: 4, STUFFING: 5, CLAIM: 6 };
const NEEDS = { 1: "read 1 where 0 must be", 2: "read 0 where 1 must be", 5: "changed inside a bit", 6: "did not change" };

function wire(n) {
  if (n < 8) return n < 4 ? `wire ${n}` : `uio${n}`;
  if (n < 16) return `ui${n - 8}`;
  if (n < 20) return `net${n - 16}`;
  return n < 24 ? `wire ${n - 20}` : "no wire";
}

// text of one source line without its comment
export function code(prog, pc) {
  const line = prog.lines[pc];
  if (!line) return null;
  return { no: line[0], text: line[1].split("#")[0].replace(/^\s*\w+:(?!\s*(?:get|put))\s*/, "").trim() };
}

export function reason(end, prog) {
  const input = wire(end.pins & 31), clock = wire(end.pins >> 5 & 31);
  switch (end.why) {
    case WHY.GUARD: return `${wire(end.guard & 31)} went ${end.guard & 32 ? "high" : "low"} too early`;
    case WHY.SILENCE: return `${clock} stayed silent for ${(end.q / 60000).toFixed(1)} ms`;
    case WHY.MOVED: return `${input} moved before its clock edge`;
    case WHY.LEVEL: return `${input} ${NEEDS[end.cur & 7] ?? "broke a claim"}`;
    case WHY.STUFFING: return `${input} broke bit stuffing`;
    default: {
      const text = code(prog, end.pc)?.text ?? "";
      if (text === "fail") return "found nothing in time";
      if (text.startsWith("rewind")) return "recording lost its start";
      return `${text} failed`;
    }
  }
}
