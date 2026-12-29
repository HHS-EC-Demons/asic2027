// draws wire protocols nobody has planned, a port of invented/draw.py, so equal seeds give equal descriptions

const ROUND = [1, 1.2, 1.25, 1.5, 1.6, 2, 2.4, 2.5, 3, 3.2, 4, 4.8, 5, 6, 6.4, 7.5, 8, 9.6];
const BAUD = [1200, 2400, 4800, 9600, 19200, 31250, 38400, 57600, 115200, 230400, 250000, 460800, 500000, 921600,
  1000000, 1500000, 2000000, 3000000];
const POLYS = { 4: [0x3, 0xf], 5: [0x05, 0x15, 0x09], 6: [0x03, 0x27, 0x2f], 7: [0x09, 0x65], 8: [0x07, 0x1d, 0x2f, 0x31, 0x9b, 0xd5],
  10: [0x233], 11: [0x385], 12: [0x80f], 14: [0x0805], 15: [0x4599], 16: [0x1021, 0x8005, 0x3d65, 0xc867] };
const RATES = [1000, 4_000_000];

const { floor, max, min } = Math;
const range = (a, b) => Array.from({ length: max(0, b - a) }, (_, i) => a + i);

// ---- sha256 ----
const primes = range(2, 312).filter((n) => range(2, n).every((d) => n % d));
const part = (x) => floor((x - floor(x)) * 2 ** 32); // first 32 bits behind a point
const KEYS = primes.slice(0, 64).map((p) => part(Math.cbrt(p))), START = primes.slice(0, 8).map((p) => part(Math.sqrt(p)));
const turn = (x, n) => x >>> n | x << 32 - n;

export function sha256(text) {
  const bytes = [...new TextEncoder().encode(text)], bits = bytes.length * 8;
  bytes.push(128);
  while (bytes.length % 64 !== 56) bytes.push(0);
  bytes.push(0, 0, 0, 0, ...[24, 16, 8, 0].map((n) => bits >>> n & 255));
  const state = [...START];
  for (let at = 0; at < bytes.length; at += 64) {
    const w = range(0, 16).map((i) => bytes[at + 4 * i] << 24 | bytes[at + 4 * i + 1] << 16 | bytes[at + 4 * i + 2] << 8 | bytes[at + 4 * i + 3]);
    let [a, b, c, d, e, f, g, h] = state;
    for (let i = 0; i < 64; i++) {
      if (i > 15) {
        const x = w[i - 15], y = w[i - 2];
        w[i] = w[i - 16] + w[i - 7] + (turn(x, 7) ^ turn(x, 18) ^ x >>> 3) + (turn(y, 17) ^ turn(y, 19) ^ y >>> 10) | 0;
      }
      const one = h + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + (e & f ^ ~e & g) + KEYS[i] + w[i] | 0;
      const two = (turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
      [a, b, c, d, e, f, g, h] = [one + two | 0, a, b, c, d + one | 0, e, f, g];
    }
    [a, b, c, d, e, f, g, h].forEach((v, i) => (state[i] = state[i] + v | 0));
  }
  return state.map((v) => v >>> 0);
}

// random numbers from sha256, alike on every machine
class Dice {
  constructor(seed) {
    Object.assign(this, { seed, n: 0, pool: [] });
  }

  below(n) {
    if (!this.pool.length) this.pool = sha256(`${this.seed}/${this.n++}`);
    const [high, low] = this.pool.splice(0, 2);
    return Number((BigInt(high) << 32n | BigInt(low)) % BigInt(n));
  }

  pick(...of) {
    return of[this.below(of.length)];
  }

  between(a, b) {
    return a + this.below(b - a + 1);
  }

  chance(percent) {
    return this.below(100) < percent;
  }

  weigh(of) {
    let k = this.below(Object.values(of).reduce((a, b) => a + b));
    for (const [name, w] of Object.entries(of)) {
      if (k < w) return name;
      k -= w;
    }
    return null;
  }

  mix(list) {
    return list.map((v) => [this.below(1 << 20), v]).sort((a, b) => a[0] - b[0]).map(([, v]) => v);
  }

  // on a log scale, mostly round numbers
  rate(low, high) {
    const r = low * (high / low) ** (this.below(2 ** 30) / 2 ** 30);
    if (this.chance(30)) return Math.trunc(Number(r.toExponential(2)));
    const step = 10 ** floor(Math.log10(r)), far = (v) => Math.abs(Math.log(v / r));
    return Math.trunc(ROUND.flatMap((k) => [k * step, k * step * 10]).reduce((a, b) => (far(b) < far(a) ? b : a)));
  }

  // size of a field, whole characters behind start bits
  field(char, few, many) {
    return char ? char * this.between(1, max(1, floor(min(many, 16) / char))) : this.between(few, many);
  }
}

// ---- one protocol ----
// drawn anew until it makes sense to anybody who builds it
export function draw(seed, number) {
  for (let again = 0; again < 1000; again++) {
    const p = attempt(new Dice(`${seed}/${number}/${again}`));
    if (p) return p;
  }
  throw new Error("no protocol in 1000 draws");
}

function attempt(d) {
  const code = d.weigh({ clock: 30, uart: 15, plain: 12, flip: 8, manchester: 12, biphase: 8, pulse: 15 });
  const p = { code, rest: d.pick("high", "low"), order: d.pick("low", "high"), wires: ["data"] }, twoWay = d.chance(75);
  let char = 0;
  if (twoWay && d.chance(code === "clock" ? 60 : 35)) p.wires.push("back");
  if (code === "clock") p.wires.push("clock");
  if (d.chance(code === "clock" ? 70 : 15)) {
    p.wires.push("select");
    p.select = [d.pick("low", "low", "low", "high"), d.between(1, 4), d.between(1, 4)];
  }
  p.wires = d.mix(p.wires);

  // ---- one bit ----
  if (code === "clock") {
    p.kind = [d.pick("first", "second")];
    p.rate = d.rate(...RATES);
  } else if (code === "uart") {
    char = Number(d.weigh({ 5: 5, 6: 5, 7: 15, 8: 60, 9: 15 }));
    p.kind = [char, "stop", d.pick(1, 1, 2)];
    p.rate = d.chance(60) ? d.pick(...BAUD) : d.rate(...RATES);
    p.rest = d.chance(85) ? "high" : "low";
    p.order = d.chance(90) ? "low" : "high";
  } else if (code === "pulse") pulses(d, p, twoWay);
  else {
    const kinds = { plain: [], flip: [d.pick(0, 1)], manchester: [d.pick("rise", "fall")], biphase: [d.pick(0, 1)] };
    p.kind = kinds[code];
    p.rate = d.rate(...RATES);
    p.lead = lead(d, p);
  }
  if (["plain", "flip"].includes(code) && d.chance(70)) {
    p.stuff = [d.between(3, 7), code === "plain" ? "equal" : p.kind[0] === 1 ? "zeros" : "ones"];
  }
  if (d.chance(code === "uart" ? 35 : 20)) p.parity = d.pick("even", "odd");
  return frames(d, p, char, twoWay);
}

function pulses(d, p, twoWay) {
  const a = d.between(1, 3), b = d.between(1, 4);
  let shape, stop;
  if (d.chance(50)) { // a mark tells a bit
    const c = a + d.between(1, 3), total = c + d.between(1, 3);
    const e = d.chance(60) ? total - a : b, f = d.chance(60) ? total - c : b;
    shape = [a, e, c, f];
    stop = d.pick(0, 0, a);
  } else { // a space tells a bit
    shape = [a, b, a, b + d.between(1, 3)];
    stop = d.between(1, 2);
  }
  if (d.chance(30)) shape = [...shape.slice(2), ...shape.slice(0, 2)];
  p.kind = [...shape, ...(stop ? ["stop", stop] : [])];
  p.rate = d.rate(...RATES);
  if (twoWay || d.chance(70)) p.lead = [d.between(4, 16), d.between(2, 8)];
}

// bits before a frame, so a receiver finds a first bit and its place
function lead(d, { code, kind, rest }) {
  const one = code === "plain" ? Number(rest === "low") : code === "flip" ? kind[0] : d.pick(0, 1);
  const long = d.pick(0, 0, 4, 8, 16, 24), turns = ["plain", "manchester"].includes(code);
  const bits = long ? range(0, long).map((i) => one ^ (turns ? i & 1 : 0)) : [one], word = d.pick(0, 1, 2, 4, 7, 8, 16);
  for (let i = 0; i < word; i++) bits.push(d.below(2));
  if (bits.length > 1 && long && !word) bits[bits.length - 1] ^= 1;
  return bits.join("");
}

// ---- what a frame holds, fields as name, bits, times and value ----
function frames(d, p, char, twoWay) {
  p.reply = [];
  const checked = d.chance(75);
  if (checked) p.check = check(d, p, char);
  let head = [];
  if (d.chance(50)) {
    const bits = d.field(char, 3, 16);
    head.push(["to", bits, "", `=${d.below(2 ** bits)}`]);
  }
  if (d.chance(60)) head.push(["op", d.field(char, 1, 8), "", ""]);
  if (d.chance(20)) head.push(["seq", d.field(char, 2, 12), "", ""]);
  let size = d.weigh({ count: 55, fixed: 30, none: 15 });
  const reads = twoWay && d.chance(50);
  if (reads) head.push(["reg", d.field(char, 3, 16), "", ""]);
  if (size === "count") {
    const bits = d.field(char, 3, 8), low = d.pick(0, 1, 1, 1), high = min(2 ** bits - 1, d.between(2, 16));
    head.push(["count", bits, "", `=${low}..${max(high, low + 1)}`]);
  }
  head = d.mix(head);
  let word = d.pick(8, 8, 8, 16, 16, 0, 0, 0, 0, 0) || d.between(3, 32);
  if (char) word = char * d.between(1, char === 8 ? 4 : 2);
  const plus = size === "count" ? d.pick("", "", "", "+1") : "";
  let times = size === "count" ? `*count${plus}` : `*${d.between(1, 8)}`;
  if ((!reads && size !== "none") || !head.length) {
    if (size === "none") [size, times] = ["fixed", `*${d.between(1, 8)}`];
    head.push(["word", word, times, ""]);
    const echo = d.chance(40);
    if (twoWay && echo) {
      p.reply.push(["word", word, times, `=${d.pick("word", `word^${d.below(2 ** min(word, 16))}`, word <= 16 ? `word+${d.below(2 ** word)}` : "word")}`]);
    }
  } else if (reads) p.reply.push(["word", word, size !== "none" ? times : "", `=memory[reg${d.pick("", "", "+1")}]`]);
  p.send = head;
  if (twoWay) answer(d, p, char);
  if (checked) {
    p.send.push("check");
    if (twoWay && d.chance(90)) p.reply.push("check");
  }
  return sane(d, p);
}

function answer(d, p, char) {
  const extra = [];
  for (const [name, bits] of p.send) {
    if (["to", "op", "seq"].includes(name) && d.chance(50)) {
      extra.push([name, bits, "", `=${d.pick(name, name, `${name}^${d.below(2 ** bits)}`, `${name}+1`)}`]);
    }
  }
  const status = (few) => {
    const bits = d.field(char, few, 8);
    return ["status", bits, "", `=${d.below(2 ** bits)}`];
  };
  if (d.chance(40)) extra.push(status(2));
  p.reply = [...extra, ...p.reply];
  if (!p.reply.length) p.reply.push(status(4));
  // bits until an answer, a clock makes that a whole number
  if (p.code === "clock") {
    const a = p.wires.includes("back") ? d.pick(0, 1, 2, 4, 8, 16) : d.pick(1, 1, 2, 4, 8, 16);
    p.after = [a, a];
  } else {
    const a = d.pick(1, 2, 2, 3, 4, 6, 8, 12, 16);
    p.after = [a, a + d.pick(2, 4, 4, 8, 8, 16, 32)];
  }
}

function check(d, { order }, char) {
  const kind = d.weigh({ crc: 60, sum: 25, xor: 15 });
  if (kind === "crc") {
    const sizes = range(4, 17).filter((n) => !char || n % char === 0), bits = d.pick(...sizes.flatMap((n) => Array(n === 8 || n === 16 ? 6 : 1).fill(n)));
    const known = POLYS[bits], poly = known && d.chance(60) ? d.pick(...known) : d.below(2 ** bits) | 1, full = 2 ** bits - 1;
    const low = (order === "low") !== d.chance(10);
    return { kind, bits, poly, init: d.pick(0, full, full, d.below(full)), refin: low, refout: low !== d.chance(5), xor: d.pick(0, 0, full, d.below(full)) };
  }
  const bits = char ? d.pick(char, char <= 8 ? char * 2 : char) : d.pick(4, 8, 8, 8, 16, 16), full = 2 ** bits - 1;
  return { kind, bits, init: d.pick(0, 0, d.below(full)), xor: d.pick(0, 0, full), negate: kind === "sum" && d.chance(30) };
}

// most bits of one frame
function long(p, fields) {
  const par = p.parity ? 1 : 0, count = Number(p.send.find((f) => f[0] === "count")?.[3].split("..")[1] ?? 0);
  return fields.reduce((sum, f) => {
    if (f === "check") return sum + p.check.bits + par;
    const [, bits, times] = f;
    return sum + (bits + par) * (!times ? 1 : times.startsWith("*count") ? count + (times.endsWith("+1") ? 1 : 0) : Number(times.slice(1)));
  }, 0);
}

// what a designer sees to, a clock error a receiver can stand and a pause it can tell from a frame
function sane(d, p) {
  const { code, stuff, reply } = p, longest = max(long(p, p.send), long(p, reply));
  if (longest > 560 || longest < 8) return null;
  const none = p.send.some((f) => f[0] === "count" && f[3].startsWith("=0"));
  if (none && reply.length && reply.every((f) => f !== "check" && f[2] === "*count")) return null; // an answer without a single bit
  const flat = code === "plain" || code === "flip";
  let run = 2;
  if (code === "uart") run = p.kind[0] + (p.parity ? 1 : 0) + 1 + p.kind[2];
  else if (flat) run = stuff ? stuff[0] + 1 : longest;
  else if (code === "pulse") run = max(...p.kind.slice(0, 4)) + max(...(p.lead ?? [0]));
  if (flat && !stuff && longest > 80) return null;
  // two clocks, each off by this much, may move a sample by a quarter of a bit
  const most = 25 / 2 / (run + 0.5), fits = [0.1, 0.25, 0.5, 1, 1.5, 2, 3, 5].filter((e) => e <= most && (code !== "pulse" || e <= 3));
  if (!fits.length) return null;
  p.error = d.pick(...fits.slice(-4));
  if (code === "clock") p.gap = p.select ? d.pick(2, 4, 8, 16) : d.pick(4, 8, 16, 32);
  else if (flat && !stuff) p.gap = d.pick(16, 24, 32, 48);
  else p.gap = run + d.pick(2, 4, 8, 16, 32);
  return p;
}

// ---- text ----
export function text(p) {
  const items = (fields) => fields.map((f) => (f === "check" ? f : `${f[0]}:${f.slice(1).join("")}`)).join(" ");
  const out = [["wires", p.wires.join(" ")], ["code", [p.code, ...p.kind].join(" ")], ["rate", `${p.rate} ${p.error}%`], ["rest", p.rest], ["order", p.order]];
  if (p.lead) out.push(["lead", typeof p.lead === "string" ? p.lead : p.lead.join(" ")]);
  for (const k of ["parity", "stuff", "select"]) if (p[k]) out.push([k, [p[k]].flat().join(" ")]);
  out.push(["send", items(p.send)]);
  if (p.reply.length) out.push(["reply", `after ${[...new Set(p.after)].join("..")} ${items(p.reply)}`]);
  if (p.check) {
    const { kind, bits, poly, ...c } = p.check, hex = (k, v) => ` ${k} 0x${v.toString(16)}`;
    out.push(["check", `${kind} ${bits}${poly === undefined ? "" : hex("poly", poly)}${["init", "xor"].map((k) => (c[k] ? hex(k, c[k]) : "")).join("")}${["refin", "refout", "negate"].map((k) => (c[k] ? ` ${k}` : "")).join("")}`]);
  }
  out.push(["gap", p.gap]);
  return out.map(([k, v]) => `${k.padEnd(8)}${v}\n`).join("");
}
