// words for what programs/nine.s knows only as numbers, read from tables of that program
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
    this.won = labels.name; // a winner cuts all others here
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

  // a jtag guess tries both wires left over
  tdo({ guess: { clk, dat }, copy }, second) {
    const two = this.word(this.at("OTHERS") + copy);
    return { kind: "jtag", tck: clk, tms: dat, tdo: (second ? two >> 5 : two & 31) - 20 };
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
