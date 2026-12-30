// reads what a logic analyzer or an oscilloscope saved, .sr of sigrok, .vcd and .csv, and nothing leaves a visitor's browser
const TIMES = { s: 1, ms: 1e-3, us: 1e-6, "\u00b5s": 1e-6, "\u03bcs": 1e-6, ns: 1e-9, ps: 1e-12, fs: 1e-15 };
const TENS = { "": 1, k: 1e3, m: 1e6, g: 1e9 };
const CLOCK = 60e6; // of our chip
const MOST = 4e6; // changes we keep of one file
const PAUSE = 60e-6; // a part ends in a pause at least this long, so no message is cut in two
const BEFORE = 12000; // clocks of rest before a first change
const WIDE = 32; // channels of one file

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
