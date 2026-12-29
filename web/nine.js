// words for what programs/nine.s knows only as numbers, read from tables of that program
import { code, reason as plainly } from "./names.js";

const KINDS = [null, "uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"];
const RATES = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600, 500000, 250000, 125000, 100000, 83333, 0, 0,
  31250, 4800, 2400, 1200];
const WATCH = 0x8000; // a copy that only ends its round in time

// bits 14 to 10, 9 to 5 and 4 to 0, wires begin at 20
const parts = (word) => [word >> 10 & 31, word >> 5 & 31, word & 31];

function make(kind, word, turned) {
  const [a, b, c] = parts(word), [x, y, z] = [a - 20, b - 20, c - 20];
  switch (kind) {
    case "uart": return { kind, wire: y, baud: RATES[c], inverted: turned };
    case "spi": return { kind, cs: z, sck: x, data: y, rise: !turned };
    case "i2c": return { kind, scl: x, sda: y };
    case "usb": return { kind, dm: x, dp: y };
    case "ethernet": return { kind, wire: y };
    case "jtag": return { kind, tck: x, tms: y, tdo: z };
    case "swd": return { kind, clk: x, dio: y };
    case "ps2": return { kind, clk: x, dat: y };
    case "can": return { kind, wire: y, baud: RATES[c] };
    default: return { kind, clk: x, dat: y }; // jtag or swd, both begin alike
  }
}

// what our chip told in its first two words
export const answer = (name, wires) => make(KINDS[name], wires, wires >> 15 === 1);

const STARTS = { debug: "debug", usb: "usb", idle: "can", i2c: "i2c", spi: "spi", uart: "uart", ps2: "ps2", lost: "swd" };

// tells what each fork of nine.s is for and what each copy stands for
export class Plan {
  constructor(prog) {
    const { labels, names, data, lines } = prog;
    this.at = (name) => Number(names[name]);
    this.word = (at) => data.get(at) ?? 0;
    this.starts = Object.fromEntries(Object.entries(labels).map(([name, pc]) => [pc, STARTS[name]]));
    this.won = lines.findIndex(([, text], pc) => pc >= labels.name && /^[^#]*\bcut\b/.test(text)); // a winner cuts all others here
    this.begun = labels.begun;
    this.forks = {};
    lines.forEach(([, text], pc) => {
      const n = /^[^#]*\bfork (\d+)/.exec(text)?.[1];
      if (n) this.forks[pc] = n === "4" ? "edge" : n === "13" ? "round" : pc < labels.shift ? "tdo" : "twin";
    });
  }

  // an ethernet reader goes on here once its preamble ends
  steps(pc) {
    return pc === this.begun - 2 || pc === this.begun - 1;
  }

  // a copy of one round, null for one that only watches time
  guess(round, copy) {
    const word = this.word(this.word(this.at("WHERE") + round) + copy);
    if (word & WATCH) return null;
    return make(this.starts[this.word(this.at("ROUNDS") + round)], word, this.word(this.at("MODES") + round) >> 15 === 1);
  }

  // a jtag guess tries both wires left over, lower one first
  tdo({ guess: { clk, dat } }, second) {
    const left = [0, 1, 2, 3].filter((wire) => wire !== clk && wire !== dat);
    return { kind: "jtag", tck: clk, tms: dat, tdo: left[second ? 1 : 0] };
  }

  title(round) {
    const kinds = [...Array(13).keys()].map((copy) => this.guess(round, copy)).filter(Boolean), [g] = kinds;
    if (g.kind === "debug") return "jtag swd";
    if (g.kind === "spi") return `spi ${g.rise ? "rise" : "fall"}`;
    if (g.kind === "uart") return `uart ${Math.min(...kinds.map((k) => k.baud))}${g.inverted ? " inv" : ""}`;
    return g.kind;
  }
}

export const sameGuess = (a, b) => JSON.stringify(a) === JSON.stringify(b);

export function short(g) {
  switch (g?.kind) {
    case undefined: return "no guess";
    case "uart": return `uart wire ${g.wire} ${g.baud}${g.inverted ? " inv" : ""}`;
    case "spi": return `spi cs ${g.cs} ck ${g.sck} d ${g.data} ${g.rise ? "rise" : "fall"}`;
    case "i2c": return `i2c scl ${g.scl} sda ${g.sda}`;
    case "usb": return `usb d- ${g.dm} d+ ${g.dp}`;
    case "ethernet": return `ethernet wire ${g.wire}`;
    case "jtag": return `jtag tck ${g.tck} tms ${g.tms} tdo ${g.tdo}`;
    case "can": return `can wire ${g.wire} ${g.baud}`;
    case "debug": return `jtag or swd ck ${g.clk} d ${g.dat}`;
    default: return `${g.kind} ck ${g.clk} d ${g.dio ?? g.dat}`;
  }
}

export function long(g) {
  switch (g.kind) {
    case "uart": return `UART on wire ${g.wire}, ${g.baud} baud, ${g.inverted ? "inverted" : "normal"} levels`;
    case "spi": return `SPI, select on wire ${g.cs}, clock on wire ${g.sck}, data on wire ${g.data}, read as clock ${g.rise ? "rises" : "falls"}`;
    case "i2c": return `I2C, clock on wire ${g.scl}, data on wire ${g.sda}`;
    case "usb": return `USB, D\u2212 on wire ${g.dm}, D+ on wire ${g.dp}`;
    case "ethernet": return `Ethernet on wire ${g.wire}`;
    case "jtag": return `JTAG, clock on wire ${g.tck}, mode on wire ${g.tms}, answers on wire ${g.tdo}`;
    case "swd": return `SWD, clock on wire ${g.clk}, data on wire ${g.dio}`;
    case "ps2": return `PS/2, clock on wire ${g.clk}, data on wire ${g.dat}`;
    default: return `CAN on wire ${g.wire}, ${g.baud / 1000} kbit/s`;
  }
}

// what each wire turned out to be
export function roles(g) {
  switch (g?.kind) {
    case undefined: return {};
    case "spi": return { [g.cs]: "select", [g.sck]: "clock", [g.data]: "data" };
    case "i2c": return { [g.scl]: "scl", [g.sda]: "sda" };
    case "usb": return { [g.dm]: "D\u2212", [g.dp]: "D+" };
    case "jtag": return { [g.tck]: "tck", [g.tms]: "tms", [g.tdo]: "tdo" };
    case "swd": case "ps2": return { [g.clk]: "clock", [g.dio ?? g.dat]: "data" };
    default: return { [g.wire]: g.kind };
  }
}

// ---- why a copy ended, for claims that are more than one level ----
const WRONG = {
  ethernet: { "claim x != 0": "its sender and its type are alike" },
  usb: { "claim x == 64": "no packet begins like this", "claim x == 15": "both halves of a packet name must be opposites" },
  jtag: { "claim x set 0": "an id begins with a one", "claim x != 255": "no maker has this number", "claim z != 0": "no id ends in zeros", "claim y < 10": "too many ones on its mode wire came behind an id" },
  can: { "claim z < 9": "a frame has 8 bytes at most", "claim y != 0": "a steady wave looks like this", "claim x == 0": "its checksum is wrong" },
  ps2: { "claim x set 9": "a key ends with a one", "claim x == 1": "its parity is wrong", "claim x >= 117": "this clock is too fast" },
  i2c: { "claim x >= 32": "no device has an address below 8" },
  uart: { "claim z != 0": "a first byte has to fit", "claim x != 0": "a resting wire is no start bit", "claim y clear 8": "8 bytes in a row did not fit" },
};

export function reason(life, prog) {
  const text = code(prog, life.pc)?.text ?? "";
  return WRONG[life.guess.kind]?.[text] ?? plainly(life, prog);
}

// told words as a visitor reads each one, hex digits and a letter
const hex = (v, n) => v.toString(16).toUpperCase().padStart(n, "0");
export function cells(kind, words, letters = []) {
  const out = [];
  words.forEach((word, i) => {
    const text = letters[i] ?? "", add = (v, n) => out.push([hex(v, n), text]);
    if (kind === "i2c") add(word >> 1 & 255, 2);
    else if (kind === "ethernet") add(word & 255, 2), add(word >> 8, 2);
    else if (kind === "can" && word >= WATCH) add(word & 2047, 3);
    else if (kind === "jtag" || kind === "swd" && i % 3) { // a number of 32 bits comes as two words, low half first
      if (i % 3 === (kind === "jtag" ? 0 : 1)) add(word, 4);
      else out.at(-1)[0] = hex(word, 4) + out.at(-1)[0];
    } else add(word & 255, 2);
  });
  return out;
}
