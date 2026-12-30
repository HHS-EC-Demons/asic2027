// reads what a logic analyzer or an oscilloscope saved, .sr of sigrok, .vcd and .csv, and nothing leaves a visitor's browser
const TIMES = { s: 1, ms: 1e-3, us: 1e-6, "\u00b5s": 1e-6, "\u03bcs": 1e-6, ns: 1e-9, ps: 1e-12, fs: 1e-15 };
const TENS = { "": 1, k: 1e3, m: 1e6, g: 1e9 };
const CLOCK = 60e6; // of our chip
const MOST = 4e6; // changes we keep of one file
const PAUSE = 60e-6; // a part ends in a pause at least this long, so no message is cut in two
const BEFORE = 12000; // clocks of rest before a first change
const WIDE = 32; // channels of one file
const TEXT = 5e7; // bytes of a text file

export class Fault extends Error {} // tells a visitor what to change

const hertz = (text) => {
  const m = /^\s*([\d.]+)\s*([kmg]?)(hz)?\s*$/i.exec(text ?? "");
  return m ? m[1] * TENS[m[2].toLowerCase()] : 0;
};

// changes of all channels, at holds seconds and levels one bit for each channel
class Capture {
  constructor(names) {
    if (!names.length) throw new Fault("This file holds no digital wire.");
    Object.assign(this, { names, at: [], levels: [], end: 0 });
  }

  // false once we have enough
  add(time, level) {
    const last = this.at.length - 1;
    if (time === this.at[last]) this.levels[last] = level;
    else if (level !== this.levels[last]) this.at.push(time), this.levels.push(level);
    this.end = time;
    return this.at.length < MOST;
  }
}

// ---- sigrok ----
const inflate = async (part) => new Uint8Array(await new Response(new Blob([part]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());

// a zip file lists its files at its end
function unzip(data) {
  const view = new DataView(data), short = (at) => view.getUint16(at, true), long = (at) => view.getUint32(at, true), files = new Map();
  let end = data.byteLength - 22;
  while (end >= 0 && long(end) !== 0x06054b50) end--;
  if (end < 0) throw new Fault("This file ends too soon. Save it once more, then try again.");
  for (let n = short(end + 10), at = long(end + 16); n > 0; n--) {
    const name = new TextDecoder().decode(new Uint8Array(data, at + 46, short(at + 28))), head = long(at + 42);
    const part = new Uint8Array(data, head + 30 + short(head + 26) + short(head + 28), long(at + 20));
    files.set(name, short(at + 10) === 8 ? () => inflate(part) : async () => part);
    at += 46 + short(at + 28) + short(at + 30) + short(at + 32);
  }
  return files;
}

async function sigrok(data) {
  const files = unzip(data);
  if (files.has("meta.json")) throw new Fault("This is a .sal file. Export raw data as CSV in Logic 2, then open that file.");
  if (!files.has("metadata")) throw new Fault("This zip file holds no recording.");
  const info = Object.fromEntries(new TextDecoder().decode(await files.get("metadata")()).split("\n").map((line) => line.split("=").map((s) => s.trim())));
  const rate = hertz(info.samplerate), unit = Number(info.unitsize ?? 1), names = [];
  for (let i = 0; i < Math.min(WIDE, unit * 8); i++) if (info[`probe${i + 1}`] !== undefined) names[i] = info[`probe${i + 1}`];
  if (!rate) throw new Fault("This file does not say how fast its samples came.");
  const number = (name) => Number(name.slice(info.capturefile.length + 1) || 0);
  const parts = [...files.keys()].filter((name) => info.capturefile && name.startsWith(info.capturefile) && /^(-\d+)?$/.test(name.slice(info.capturefile.length)));
  const out = new Capture(parts.length ? Array.from(names, (name) => name ?? null) : []);
  let n = 0, was = null;
  for (const name of parts.sort((a, b) => number(a) - number(b))) {
    const raw = await files.get(name)();
    for (let i = 0; i + unit <= raw.length; i += unit, n++) {
      let now = raw[i];
      for (let b = 1; b < unit && b < 4; b++) now |= raw[i + b] << 8 * b;
      if (now !== was && !out.add(n / rate, was = now)) return out;
    }
  }
  out.end = n / rate;
  return out;
}

// ---- value change dump ----
function vcd(text) {
  const from = text.indexOf("$enddefinitions"), head = text.slice(0, from), ids = new Map(), names = [];
  const [, count = 1, unit = "ns"] = /\$timescale\s+(\d+)\s*([munpf]?s)\s+\$end/.exec(head) ?? [];
  for (const [, id, name] of head.matchAll(/\$var\s+\w+\s+1\s+(\S+)\s+(.+?)\s+\$end/g)) {
    if (!ids.has(id) && names.length < WIDE) ids.set(id, names.push(name) - 1);
  }
  const out = new Capture(names), words = /\S+/g;
  let time = 0, level = 0, set = false, note = false;
  const put = (value, id) => {
    if (!ids.has(id)) return;
    const bit = 1 << ids.get(id);
    set = true;
    level = value === "0" ? level & ~bit : level | bit; // a wire nobody drives rests high
  };
  words.lastIndex = from + 15;
  for (let m = words.exec(text); m; m = words.exec(text)) {
    const word = m[0], first = word[0];
    if (first === "$") note = word === "$comment";
    else if (note) continue;
    else if (first === "#") {
      if (set && !out.add(time, level)) return out;
      time = word.slice(1) * count * TIMES[unit];
    } else if (/[bBrR]/.test(first)) put(word.slice(1), words.exec(text)?.[0]);
    else put(first, word.slice(1));
  }
  out.add(time, level);
  return out;
}

// ---- rows of a time and levels, or of volts ----
// each line which holds something, with its place
function* lines(text, from = 0) {
  for (let to = 0; from < text.length; from = to + 1) {
    to = text.indexOf("\n", from);
    if (to < 0) to = text.length;
    const line = text.slice(from, to).trim();
    if (line) yield [line, from];
  }
}

function csv(text) {
  let notes = "", from = -1, first, by;
  const heads = [];
  const cells = (line) => line.split(by).map((c) => c.trim().replace(/^"(.*)"$/, "$1"));
  const number = (c) => (c === "" ? NaN : Number(by === "," ? c : c.replace(",", "."))); // some countries write 0,5
  for (const [line, at] of lines(text)) {
    if (/^[;#]/.test(line)) {
      notes += `${line}\n`;
      continue;
    }
    by = ["\t", ";"].find((c) => line.includes(c)) ?? ",";
    first = cells(line).map(number);
    if (first.slice(0, 2).every(isFinite)) {
      from = at;
      break;
    }
    heads.push(cells(line));
  }
  if (from < 0) throw new Fault("Our page reads .sr, .vcd and .csv files. A .csv file needs a time and levels in each row.");
  const [head = [], units = []] = heads, step = Number(units[head.indexOf("Increment")]); // Rigol counts rows and tells a step
  const rate = hertz(/sample ?rate:?\s*([\d.]+\s*[kmg]?(hz)?)/i.exec(notes)?.[1]);
  const timed = !rate || /time|second/i.test(head[0] ?? "") || first[0] !== 0 && first[0] !== 1;
  const scale = step || (TIMES[/[[(]\s*([munpf\u00b5\u03bc]?s)\s*[\])]/i.exec(head[0] ?? "")?.[1]] ?? 1);
  const columns = first.map((_, i) => i).slice(timed ? 1 : 0).filter((i) => first[i] === first[i]).slice(0, WIDE);
  const said = /^; Channels[^:]*:(.*)$/m.exec(notes)?.[1].split(",") ?? []; // sigrok names its channels above its rows
  const out = new Capture(columns.map((i, n) => said[n]?.trim() || head[i] || `Channel ${i - timed}`));
  const quoted = text.slice(from, from + 1000).includes('"'), values = (line) => (quoted ? cells(line) : line.split(by)).map(number);

  // a level is high above 60 percent of all volts and low below 40, and for ones and zeros this fits too
  const low = columns.map(() => Infinity), high = columns.map(() => -Infinity);
  let last = -Infinity, level = 0, n = 0;
  for (const [line] of lines(text, from)) {
    const row = values(line);
    if (timed && !(row[0] >= last)) throw new Fault("Time has to grow from row to row in a .csv file.");
    last = row[0];
    columns.forEach((i, bit) => (low[bit] = Math.min(low[bit], row[i]), high[bit] = Math.max(high[bit], row[i])));
  }
  const marks = low.map((v, bit) => (v >= 0 && high[bit] <= 1 ? [0.5, 0.5] : [v + (high[bit] - v) * 0.4, v + (high[bit] - v) * 0.6]));
  for (const [line] of lines(text, from)) {
    const row = values(line);
    columns.forEach((i, bit) => {
      if (row[i] >= marks[bit][1]) level |= 1 << bit;
      else if (row[i] < marks[bit][0]) level &= ~(1 << bit);
    });
    if (!out.add(timed ? (row[0] - first[0]) * scale : n++ / rate, level)) break;
  }
  return out;
}

// data is an ArrayBuffer
export async function read(data) {
  const zip = data.byteLength > 4 && new DataView(data).getUint16(0) === 0x504b;
  if (!zip && data.byteLength > TEXT) throw new Fault("This file holds more than 50 MB of text. Save a shorter recording, then open this one.");
  const text = zip ? "" : new TextDecoder().decode(data);
  const out = zip ? await sigrok(data) : text.includes("$enddefinitions") ? vcd(text) : csv(text);
  if (out.at.length < 2) throw new Fault("No wire in this file ever changes. Open a file with some traffic.");
  return out;
}

// channels which change, in their order
export const busy = ({ names, levels }) => {
  let moved = 0;
  for (let i = 1; i < levels.length; i++) moved |= levels[i] ^ levels[i - 1];
  return names.map((_, i) => i).filter((i) => moved >> i & 1);
};

// what up to four channels did, with one bit for each wire, picks holds a channel for each wire or null
export function pick({ at, levels }, picks) {
  const see = (v) => picks.reduce((sum, c, i) => sum | (c === null ? 1 : v >> c & 1) << i, 0), out = { at: [], levels: [] };
  for (let i = 0; i < at.length; i++) {
    const now = see(levels[i]);
    if (now !== out.levels.at(-1)) out.at.push(at[i]), out.levels.push(now);
  }
  return out;
}

// shortest pulse on any wire within some changes, in seconds
export function shortest({ at, levels }, from, count) {
  const last = [];
  let least = Infinity;
  for (let i = Math.max(1, from); i < Math.min(at.length, from + count); i++) {
    for (let moved = levels[i] ^ levels[i - 1], bit = 0; moved >> bit; bit++) {
      if (!(moved >> bit & 1)) continue;
      if (last[bit] !== undefined) least = Math.min(least, at[i] - last[bit]);
      last[bit] = at[i];
    }
  }
  return least;
}

// first change after some seconds
export const after = ({ at }, from) => Math.max(1, at.findIndex((t) => t > from));

// a part of a signal in clocks of our chip, of at most some seconds and from a change on, played as many times faster as speed says
export function part({ at, levels }, first, most, speed = 1) {
  const zero = at[first], steps = [0, levels[first - 1]];
  let clock = -BEFORE, last = zero, rest = null, i = first;
  for (; i < at.length && at[i] - zero <= most; i++) {
    const next = Math.round((at[i] - zero) * CLOCK / speed);
    if (at[i] - last >= PAUSE * speed && last - zero > most / 2) rest = [steps.length, last];
    if (next === clock) steps[steps.length - 1] = levels[i]; // two wires moved within one clock
    else steps.push(next - clock, levels[i]);
    [clock, last] = [next, at[i]];
  }
  const more = i < at.length;
  if (more && rest) [steps.length, last] = rest;
  return { steps, wires: [0, 1, 2, 3], until: last, more, speed };
}

// a letter for each word inside a text of at least five letters
export function letters(kind, words) {
  const text = words.map((w) => {
    const byte = kind === "i2c" ? w >> 1 & 255 : w & 255;
    return ["uart", "i2c", "spi"].includes(kind) && w < 0x8000 && byte > 31 && byte < 127 ? String.fromCharCode(byte) : "\n";
  }).join("");
  return [...text.replace(/[^\n]+/g, (m) => (m.length > 4 && /[A-Za-z]{3}/.test(m) ? m : "\n".repeat(m.length)))].map((c) => c.trim());
}
