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
export class Sheet {
  constructor(text) {
    const said = this.said = {}, at = this.at = {};
    text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/).forEach((line, i) => {
      const [key, ...words] = line.split("#")[0].split(/\s+/).filter(Boolean), no = i + 1;
      if (key === undefined) return;
      if (!has(KEYS, key)) stop(`line ${no} starts with ${key}, use one of ${Object.keys(KEYS).sort().join(" ")}`);
      if (has(said, key)) stop(`line ${no} says ${key} twice`);
      if (!words.length) stop(`line ${no} says nothing after ${key}`);
      if (words.length > KEYS[key]) stop(`line ${no} says too much after ${key}`);
      said[key] = words;
      at[key] = no;
    });
    for (const key of ["wires", "code", "rate", "send"]) if (!has(said, key)) stop(`a description needs a line ${key}`);
    this.wires = said.wires;
    if (new Set(this.wires).size !== this.wires.length || !this.wires.every((w) => WIRES.includes(w)) || !this.wires.includes("data")) {
      stop("wires take data, and select, clock or back if there are any");
    }
    this.line("code", ([code, ...more]) => {
      this.code = code;
      this.readCode(more);
    });
    if ((this.code === "clock") !== this.wires.includes("clock")) stop("a clock wire goes with code clock and with no other");
    this.error = 0.01;
    this.line("rate", (w) => {
      this.rate = number(w[0], 1);
      if (w.length > 1) this.error = percent(w[1]) / 100;
    });
    this.rest = this.pick("rest", "high", "low") === "high";
    this.lowFirst = this.pick("order", "high", "low") === "low";
    this.parity = said.parity ? Number(this.pick("parity", "even", "odd") === "odd") : null;
    this.stuff = this.select = this.check = null;
    if (said.stuff) this.line("stuff", (w) => {
      this.stuff = [number(w[0], 2, 16), w[1] ?? ""];
      if (!["ones", "zeros", "equal"].includes(this.stuff[1])) stop("stuff needs a run of 2 to 16 and ones, zeros or equal");
    });
    if (!!said.select !== this.wires.includes("select")) stop("a wire select and a line select go together");
    if (said.select) this.line("select", ([level, lead = "1", lag = "1"]) => {
      if (!["high", "low"].includes(level)) stop("select takes high or low first");
      this.select = [level === "high", number(lead, 0, 1000), number(lag, 0, 1000)];
    });
    this.line("gap", (w) => {
      this.gap = w ? number(w[0], 1, 10000) : 8;
    });
    if (said.check) this.line("check", (w) => {
      this.check = new Check(w);
    });
    this.line("lead", (w) => {
      this.lead = this.readLead(w ?? []);
    });
    this.reply = [];
    this.after = [0, 0];
    this.line("send", (w) => {
      this.send = this.fields(w, null);
    });
    if (said.reply) this.line("reply", (w) => {
      if (w[0] !== "after" || w.length < 3) stop("a reply starts with after and a time in bits, such as after 2..6");
      const [a, b] = parts(w[1], "..");
      this.after = [number(a, 0, 10000), number(b || a, 0, 10000)];
      if (this.after[0] > this.after[1]) stop(`${w[1]} runs backwards`);
      this.reply = this.fields(w.slice(2), new Map(this.send.filter((f) => f.name).map((f) => [f.name, f])));
    });
    if (this.wires.includes("back") && !this.reply.length) stop("a wire back needs a line reply");
  }

  // words of one line, a mistake in there tells its number
  line(key, fn) {
    try {
      return fn(this.said[key]);
    } catch (e) {
      if (!(e instanceof Mistake)) throw e;
      throw new Mistake(has(this.at, key) ? `line ${this.at[key]}, ${e.message}` : e.message);
    }
  }

  // a line of one word, a first one if it is left out
  pick(key, ...words) {
    return this.line(key, (w) => {
      if (w && !words.includes(w[0])) stop(`${key} takes ${words.join(" or ")}`);
      return w ? w[0] : words[0];
    });
  }

  readCode(more) {
    const { code } = this;
    this.kind = more[0] ?? "";
    this.char = 0;
    this.stop = 1;
    this.pulse = null;
    if (has(KINDS, code)) {
      if (more.length !== 1 || !KINDS[code].includes(more[0])) stop(`code ${code} needs ${KINDS[code].join(" or ")}`);
    } else if (code === "uart") {
      if (more.length !== 1 && (more.length !== 3 || more[1] !== "stop")) {
        stop("code uart needs bits of a character, then stop and a number if there are more than 1");
      }
      this.char = number(this.kind, 3, 15);
      this.stop = more.length > 1 ? number(more[2], 1, 4) : 1;
    } else if (code === "pulse") {
      if (more.length !== 4 && (more.length !== 6 || more[4] !== "stop")) {
        stop("code pulse needs mark and space of a 0, then of a 1, then stop and a last mark if it has one");
      }
      this.pulse = more.slice(0, 4).map((w) => number(w, 1, 1000));
      this.stop = more.length > 4 ? number(more[5], 1, 1000) : 0;
    } else if (code !== "plain" || more.length) stop(`code ${[code, ...more].join(" ")} is unknown`);
  }

  // bits, or a mark and a space of code pulse
  readLead(words) {
    const { code } = this;
    if (["pulse", "uart", "clock"].includes(code)) {
      if (code !== "pulse" && words.length) stop(`code ${code} takes no lead, use a constant field`);
      if (words.length && words.length !== 2) stop("a lead of code pulse is a mark and a space");
      return words.map((w) => number(w, 1, 1000));
    }
    const text = words.join("");
    if (!text) stop(`code ${code} needs a line lead, so a receiver finds a first bit`);
    if (!/^[01]{1,64}$/.test(text)) stop("a lead takes 1 to 64 bits");
    const bits = [...text].map(Number);
    if (code === "plain" && bits[0] === Number(this.rest)) stop("a lead has to leave level rest with its first bit");
    if (code === "flip" && bits[0] !== Number(this.kind)) stop("a lead has to flip its line with its first bit");
    return bits;
  }

  // fields of one frame, sent holds those of a request if this is its reply
  fields(items, sent) {
    const out = [];
    for (const item of items) {
      if (item === "check") {
        if (!this.check) stop("a frame has a check, so a line check must describe one");
        out.push(new Field("", this.check.bits));
        continue;
      }
      const m = /^([a-z][\p{L}\p{N}_]*):(\d+)(?:\*([\p{L}\p{N}_]+)([+-]\d+)?)?(?:=(\S+))?$/u.exec(item);
      if (!m) stop(`cannot read ${item}, write name:bits, name:bits=5 or name:bits*count`);
      const [, name, size, times, add, value] = m, bits = size.length < 4 ? Number(size) : 0;
      if (bits < 1 || bits > 32) stop(`${name} has ${size} bits, use 1 to 32`);
      const f = new Field(name, bits);
      if (name === "check" || name === "memory" || out.some((g) => g.name === name)) stop(`name ${name} is taken`);
      if (this.char && bits % this.char) stop(`${name} has ${bits} bits, which is no whole number of characters`);
      const names = sent ?? new Map(out.filter((g) => g.name).map((g) => [g.name, g]));
      if (times) {
        if (/^\d/.test(times) && !add) f.times = [null, number(times, 1, 999)];
        else if (names.has(times) && !names.get(times).times) {
          f.times = [times, number(add ?? "0", -999, 999)];
          if (fewest(f, names.get(times)) < 0) stop(`${name} would come fewer than 0 times`);
        } else stop(`${times} is no number and no field before ${name}`);
      }
      if (sent) {
        if (!value) stop(`${name} of a reply needs = and what a device answers`);
        f.expr = terms(value, sent);
        f.value = constant(f, sent);
      } else if (value?.includes("..")) {
        const [a, b] = parts(value, "..");
        f.low = number(a, 0, f.mask);
        f.high = number(b, 0, f.mask);
        if (f.low > f.high) stop(`${value} runs backwards`);
      } else if (value) f.value = number(value, 0, f.mask);
      if (!sent && f.times && value) stop(`${name} comes many times, so no value can follow`);
      out.push(f);
    }
    if (out.filter((f) => f.times).length > 1) stop("a frame can repeat one field only");
    if (this.char && out.some((f) => f.bits % this.char)) stop(`check has ${this.check.bits} bits, which is no whole number of characters`);
    return out;
  }

  // how often a field comes, for one count or as fewest and most
  words(f, count = null) {
    const [name, add] = f.times;
    if (name === null) return count === null ? [add, add] : add;
    if (count !== null) return count + add;
    const c = this.send.find((g) => g.name === name);
    return c.value !== null ? [c.value + add, c.value + add] : [c.low + add, c.high + add];
  }

  // every value a count field can have, or one 0 if there is no such field
  counts() {
    for (const f of [...this.send, ...this.reply]) {
      if (!f.times?.[0]) continue;
      const c = this.send.find((g) => g.name === f.times[0]);
      return c.value !== null ? [c.value] : Array.from({ length: c.high - c.low + 1 }, (_, i) => c.low + i);
    }
    return [0];
  }
}

// text before and after a first mark
function parts(text, mark) {
  const i = text.indexOf(mark);
  return i < 0 ? [text, ""] : [text.slice(0, i), text.slice(i + mark.length)];
}

const fewest = (f, count) => (count.value ?? count.low) + f.times[1];

// what a sum comes to modulo 2 ** 32, a field gives its value by its name
export function sum(expr, value) {
  let v = 0;
  for (const { op, number, field, memory } of expr) {
    const term = field !== undefined || memory ? value(field, memory) : number;
    v = (op === "+" ? v + term : op === "-" ? v - term : v ^ term) >>> 0;
  }
  return v;
}

// value of a reply field which is one for every request
function constant(f, sent) {
  if (f.expr.some((t) => t.memory || t.field !== undefined && sent.get(t.field).value === null)) return null;
  return sum(f.expr, (name) => sent.get(name).value) % 2 ** f.bits;
}
