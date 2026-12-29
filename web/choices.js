// a choice of a visitor changes a line of a description, and whatever else that line needs

export const EXAMPLE = `# a soil probe on one wire
wires   data
code    manchester rise
rate    250000 1.5%
rest    high
lead    10101011
send    to:8=0x51 count:4=1..8 word:12*count check
reply   after 3..9 status:4=1 word:12*count=word+341 check
check   crc 8 poly 0x2F init 0xFF
gap     12
`;

export const CODES = {
  plain: "A level", flip: "A flip or none", manchester: "An edge up or down", biphase: "One flip or two",
  pulse: "A short or long pulse", uart: "A level after a start bit", clock: "A level beside a clock",
};
export const CHECKS = { none: "None", "sum 8": "Sum", "xor 8": "XOR", "crc 8": "CRC 8", "crc 16": "CRC 16" };
export const RATES = [100000, 250000, 500000, 1000000, 2000000, 3000000, 4000000];

const FULL = { "crc 8": "crc 8 poly 0x2F init 0xFF", "crc 16": "crc 16 poly 0x1021 init 0xFFFF" };
// a code line, bits a receiver finds its place by, and what keeps a level from lasting too long
const CODE = {
  plain: ["plain", (rest) => (rest === "low" ? "10101100" : "01010011"), "5 equal"],
  flip: ["flip 1", () => "11111110", "5 zeros"],
  manchester: ["manchester rise", () => "10101011"],
  biphase: ["biphase 1", () => "00000001"],
  pulse: ["pulse 1 3 3 1 stop 1", () => "9 4"],
  uart: ["uart 8 stop 1"],
  clock: ["clock first"],
};
const ORDER = ["wires", "code", "rate", "rest", "order", "lead", "parity", "stuff", "select", "send", "reply", "check", "gap"];

// lines of a description by their first word
class Lines {
  constructor(text) {
    this.lines = text.replace(/\n+$/, "").split("\n");
  }

  at(key) {
    return this.lines.findIndex((line) => line.trim().split(/\s/)[0] === key);
  }

  get(key) {
    const line = this.lines[this.at(key)] ?? "";
    return line.split("#")[0].trim().split(/\s+/).slice(1).join(" ");
  }

  // a new line comes behind its neighbours, and null takes one away
  set(key, value) {
    const at = this.at(key), line = `${key.padEnd(8)}${value}`;
    if (at >= 0) this.lines.splice(at, 1, ...(value === null ? [] : [line]));
    else if (value !== null) {
      const before = ORDER.slice(0, ORDER.indexOf(key)).map((k) => this.at(k));
      this.lines.splice(Math.max(...before) + 1, 0, line);
    }
  }

  toString() {
    return `${this.lines.join("\n")}\n`;
  }
}

// what a description says about our three choices
export function read(text) {
  const of = new Lines(text), check = of.get("check").split(" ").slice(0, 2).join(" ");
  return { code: of.get("code").split(" ")[0], rate: Number(of.get("rate").split(" ")[0]), check: check || "none" };
}

const checkless = (items) => items.split(" ").filter((item) => item !== "check").join(" ");
const widths = (of) => {
  const all = ["send", "reply"].flatMap((key) => [...of.get(key).matchAll(/[a-z]\w*:(\d+)/g)].map((m) => Number(m[1])));
  return of.get("check") ? [...all, Number(of.get("check").split(" ")[1])] : all;
};
const common = (a, b) => (b ? common(b, a % b) : a);

function setCheck(of, value) {
  of.set("check", value === "none" ? null : FULL[value] ?? value);
  for (const key of ["send", "reply"]) {
    const items = checkless(of.get(key));
    if (!items) continue;
    // an answer of nothing but a check needs something else to say
    const least = key === "reply" && items.split(" ").length < 3 ? `${items} ok:4=1` : items;
    of.set(key, value === "none" ? least : `${items} check`);
  }
}

function setCode(of, value) {
  const [code, lead, stuff = null] = CODE[value];
  const wires = of.get("wires").split(" ").filter((wire) => wire !== "clock");
  of.set("wires", (value === "clock" ? [...wires, "clock"] : wires).join(" "));
  of.set("code", code);
  of.set("lead", lead ? lead(of.get("rest")) : null);
  of.set("stuff", stuff);
  if (Number(of.get("gap") || 8) < 16) of.set("gap", 16);
}

// characters fit fields if these hold a whole number of characters, else fields grow
function fitCharacters(of) {
  const most = widths(of).reduce(common);
  let char = [8, 15, 14, 13, 12, 11, 10, 9, 7, 6, 5, 4].find((n) => most % n === 0);
  if (!char) {
    const grown = (items) => items.replace(/([a-z]\w*:)(\d+)/g, (_, name, bits) => name + Math.ceil(bits / 8) * 8);
    for (const key of ["send", "reply"]) if (of.get(key)) of.set(key, grown(of.get(key)));
    if (of.get("check")) setCheck(of, "crc 8");
    char = 8;
  }
  of.set("code", `uart ${char} stop ${of.get("code").split(" ")[3] ?? 1}`);
}

export function change(text, key, value) {
  const of = new Lines(text);
  if (key === "rate") of.set("rate", [value, ...of.get("rate").split(" ").slice(1)].join(" "));
  if (key === "check") setCheck(of, value);
  if (key === "code") setCode(of, value);
  const { code } = read(String(of)), [, char] = of.get("code").split(" ");
  if (code === "uart" && (key === "code" || widths(of).some((bits) => bits % char))) fitCharacters(of);
  return String(of);
}
