// line codes of describe.js, how bits of each go out and come in on our chip, a port of tools/lines.py

const CLK = 60e6;
const LONGEST = 65000; // clocks one delay may last, longer waits are cut in parts
export const WINDOW = 60000; // and in parts of this where our chip counts bits

// a protocol our program cannot run, with a reason
export class Limit extends Error {
  limit = true;
}
const stop = (text) => {
  throw new Limit(text);
};

const { ceil, floor, max, min } = Math;
const half = (n) => floor(n / 2);
const twice = (v) => [v, v];

// python rounds a half to its even neighbour
export function round(x) {
  const low = floor(x), off = x - low;
  return off < 0.5 || (off === 0.5 && low % 2 === 0) ? low : low + 1;
}

// x with so many digits, and python takes an even one if two are as near
export function fixed(x, digits = 0) {
  const text = x.toFixed(digits), long = x.toFixed(60), at = long.indexOf(".") + (digits ? 1 + digits : 0);
  const rest = long.slice(at).replace(".", "");
  return /^50*$/.test(rest) && Number(long[at - 1]) % 2 === 0 ? long.slice(0, at) : text;
}

function delay(clocks, what) {
  if (clocks > LONGEST) stop(`too slow, ${what} lasts ${fixed(clocks)} clocks and one delay of our chip ends at ${LONGEST}`);
  return max(2, round(clocks));
}

export function chunks(n, most = 16) {
  const out = [];
  for (; n > 0; n -= most) out.push(min(n, most));
  return out;
}

// bits in order of time as a number
const pack = (bits, lowFirst) => bits.reduce((v, b, i) => v + (b << (lowFirst ? i : bits.length - 1 - i)), 0);

const times = (list, n) => Array.from({ length: n }, () => list).flat();

// a line code, b collects lines of a program
class Line {
  constructor(b, s, hear, talk) {
    Object.assign(this, { b, s, hearOn: hear, talkOn: talk });
    this.t = CLK / s.rate;
    this.T = delay(this.t, "a bit");
    this.low = !s.rest;
    [this.rest, this.mark] = this.low ? ["d0", "d1"] : ["d1", "d0"];
    this.lsb = s.lowFirst ? "lsb" : "";
    this.watch = hear; // shows whether a line rests
    this.setup();
  }

  // times of a code
  setup() {}

  // our chip counts whole clocks, a receiver stands a tenth of a unit and its clock error
  whole(ours, wanted, unit) {
    const off = Math.abs(ours - wanted), most = 0.1 * unit + this.s.error * wanted;
    if (off > most) {
      stop(`too fast, a level of ${fixed(wanted, 2)} clocks lasts ${ours} on our chip, `
        + `which counts whole ones, and may be off by ${fixed(most, 2)}`);
    }
  }

  // how far a sample moves in bits without a level change
  drift(bits, whole) {
    const off = bits * this.t * this.s.error + whole * Math.abs(this.T - this.t);
    if (off > 0.3 * this.t) {
      stop(`a clock error of ${fixed(this.s.error * 100, 2)} percent moves a sample `
        + `${fixed(off / this.t, 2)} bits in ${fixed(bits + 0.5)} bits without a level change`);
    }
    return 0.3 * this.t - off;
  }

  // bits a frame may stay at rest, within and at its end, 0 if nobody knows
  still() {
    return [1, 1];
  }

  // ---- hearing ----
  // mode while hearing, a line at rest looks high on ck
  rx(more = [], want = this.want) {
    return [this.lsb, want ? "inv_in" : "", this.low ? "inv_ck" : "", ...more, "tape"];
  }

  nrz() {
    return [];
  }

  // line stays at rest so long, else this starts over at h, live looks at pads and not at tape
  quiet(bits, live = false) {
    const { b } = this, clocks = bits * this.t, watch = live ? this.watch.replace("tape", "uio") : this.watch;
    b.wire({ in: watch, ck: watch });
    b.mode(...this.rx(this.nrz(), this.low).filter((m) => m !== "tape" || !live));
    const once = min(round(clocks), WINDOW);
    b.set("p", once);
    b.hear("do 1 { now: ; high: }", once, true);
    const left = clocks - once;
    if (left <= 1) return;
    const n = ceil(left / min(0.4 * this.level * this.t, WINDOW));
    b.set("p", round(left / n));
    for (const k of chunks(n)) b.hear(`do ${k} { p: is1 }`, left * k / n, true);
  }

  // a differential code counts from level rest
  settle() {
    if (!this.nrz().length) return;
    this.b.hear("do 1 { now: get }", 1);
    this.b.op("mov y, io");
  }

  // clocks of a line our chip may play per clock while it catches up
  speed() {
    const room = this.room();
    for (const s of [8, 4, 2, 1]) if (s + 1 <= room) return s;
    return stop(`too fast, a sample stands ${fixed(max(room, 0), 1)} clocks from a level change and our program needs 2`);
  }

  // a constant as io holds it
  number(value, n) {
    return value ^ (this.turned ? (1 << n) - 1 : 0);
  }

  // moves n bits from io to y
  heard(n) {
    this.b.op("mov y, io");
    if (this.turned) this.b.op(`xor y, ${(1 << n) - 1}`);
  }

  // an edge which has to come within a window, and one delay may be too short for that
  edge(kind, window, act, clocks) {
    const { b } = this, n = window ? this.parts(window) : 1;
    if (window) b.set("q", ceil(window / n));
    const got = n > 1 ? b.name("got") : "";
    for (let i = 1; i < n; i++) {
      const more = b.name("more");
      b.op(`mov h, ${more}`);
      b.hear(`do 1 { ${kind}: ${act}}`, 1);
      b.op(`jmp ${got}`);
      b.lines.push(`${more}:`);
    }
    if (n > 1) b.op(`mov h, ${b.handler}`);
    b.hear(`do 1 { ${kind}: ${act}}`, clocks);
    if (n > 1) {
      b.lines.push(`${got}:`);
      b.op(`mov h, ${b.handler}`);
    }
  }

  // clocks after a last event when a next edge should come
  due() {
    return [];
  }

  // a window falls into delays, and no edge should come as one delay follows another
  parts(window) {
    const n = ceil(window / LONGEST);
    const room = (n) => {
      const all = [];
      for (let k = 1; k < n; k++) for (const at of this.due()) all.push(Math.abs(k * window / n - at));
      return all.length ? min(...all) : this.t;
    };
    for (let k = n; k < n + 8; k++) if (room(k) > 0.2 * this.t) return k;
    return n;
  }

  // y gets n bits one by one, its highest bit in use counts
  slowly(n, kind, window, sample, clocks) {
    const { b } = this;
    const one = () => {
      this.edge(kind, window, sample ? "" : "get ", clocks);
      if (sample) {
        const k = ceil(sample / LONGEST);
        b.set("p", round(sample / k));
        for (const c of chunks(k - 1)) b.hear(`do ${c} { p: }`, sample * c / k);
        b.hear("do 1 { p: get }", sample / k);
      }
      b.op("shl y, 1", "or y, io");
    };
    b.op("mov y, 1");
    const top = b.name("bit"), outer = b.path;
    b.path = [];
    b.lose("p", "q");
    b.lines.push(`${top}:`);
    one();
    b.op(`bclr y, ${min(n, 15)}, ${top}`);
    b.path = [...outer, ...times(b.path, min(n, 15))];
    if (n === 16) one();
    else b.op(`and y, ${(1 << n) - 1}`);
    if (this.s.lowFirst) b.op(`rev y, y, ${n}`);
  }

  // delays while bits come in
  ready() {}

  hear(n) {
    this.ready();
    this.b.hear(`do ${n} { ${this.each} }`, n * this.t);
    this.heard(n);
  }

  // bits of a lead, first one first
  expect(bits) {
    for (let at = 0; at < bits.length; at += 16) {
      const part = bits.slice(at, at + 16);
      this.hear(part.length);
      this.b.must("y", pack(part, this.s.lowFirst));
    }
  }

  // what stands before a first field, window is null or most clocks until a first bit
  lead() {}

  // after a lead
  body() {}

  // after a first field
  settled() {}

  // after a last bit, no edge moves a later event
  finish() {
    this.b.mode(...this.rx());
  }

  // ---- talking ----
  tx() {
    return [this.lsb];
  }

  // first bit starts so many clocks after last event
  begin(clocks, drive = true) {
    const { b } = this;
    b.wire({ out: this.talkOn });
    b.mode(...this.tx());
    b.path.push({ kind: "leave" });
    b.pause(clocks - this.leadIn(), drive ? this.rest : "");
    this.delays();
    if (this.leadIn() > this.ahead) b.drive("do 1 { p: }", this.ahead);
  }

  // clocks from an end of a pause to a first bit, delays and bits may need a step each
  leadIn() {
    return this.ahead * (this.ahead > 0 && this.ahead < 17 ? 2 : 1);
  }

  delays() {
    this.b.set("p", this.T);
    this.b.set("q", max(2, half(this.T)));
  }

  say(n, load) {
    load("io");
    this.b.drive(`do ${n} { ${this.out} }`, this.ahead, { clocks: n * this.t });
  }

  sayLead() {
    const bits = this.s.lead;
    for (let at = 0; at < bits.length; at += 16) {
      const part = bits.slice(at, at + 16), v = this.number(pack(part, this.s.lowFirst), part.length);
      this.say(part.length, (reg) => this.b.op(`mov ${reg}, ${v}`));
    }
  }

  // after a lead
  sayBody() {}

  // back to rest, returns clocks from end of a last bit to last event, below 0 if that comes first
  end(release) {
    this.delays();
    if (release) {
      this.b.drive(`do 1 { p: ${this.rest} ; q: dz }`, this.ahead);
      return max(2, half(this.T));
    }
    this.b.drive(`do 1 { p: ${this.rest} }`, this.ahead);
    return 0;
  }
}
Object.assign(Line.prototype, {
  first: "edge", // event which starts a frame, or null if a first bit catches it
  level: 1, // shortest level in bits
  late: 0, // clocks from start of a frame to its first edge
  soon: 0, // fewest clocks from a last event to where a next bit starts, for codes which look for its edge
  uneven: false, // a last bit may be longer or shorter
  want: false, // inv_in while bits come in
  turned: false, // io holds inverted bits, both ways
  ends: false, // a pause ends a broken frame
});

// level of a line is a bit, or whether it flips is
class Plain extends Line {
  setup() {
    this.flips = this.s.code === "flip";
    this.turned = this.flips && this.s.kind === "1";
    this.want = this.flips && this.low;
    this.ahead = this.T;
    this.tail = this.t / 2;
    this.density = 1 / this.t;
    const run = this.longest();
    this.whole(run * this.T, run * this.t, this.t);
  }

  nrz() {
    return this.flips ? ["nrzi"] : [];
  }

  still() {
    const { s } = this;
    if (s.stuff && (s.stuff[1] === "equal" || this.flips)) return twice(s.stuff[0] + this.flips);
    return [0, max(this.b.length(s.send), this.b.length(s.reply))];
  }

  // bits each level of a lead lasts
  runs() {
    const out = [];
    let level = 0, last = null;
    for (const b of this.s.lead) {
      level = this.flips ? level ^ (b === Number(this.s.kind)) : b;
      if (level === last) out[out.length - 1] += 1;
      else out.push(1);
      last = level;
    }
    return out;
  }

  // bits a level may last, and one at end of a lead goes on, since stuffing counts from a next bit
  longest() {
    const runs = this.runs(), [within, most] = this.still();
    return max(...runs, runs.at(-1) + (within ? this.s.stuff[0] : most));
  }

  room() {
    const run = this.longest();
    return this.drift(run - 0.5, run - 1);
  }

  stuffing() {
    const [n, kind] = this.s.stuff;
    if (n > 7) stop(`our chip stuffs after 1 to 7 bits, not after ${n}`);
    if (kind !== "equal" && (kind === "zeros") !== this.turned) {
      stop(`our program stuffs after ones, or after zeros in code flip 1, not after ${kind} here`);
    }
    return [`stuff=${n}`, kind === "equal" ? "same" : ""];
  }

  ready() {
    this.b.set("p", this.T);
    this.b.set("q", max(2, round(this.t / 2)));
  }

  lead() {
    const { b } = this;
    b.mode(...this.rx([...this.nrz(), "sync"]));
    this.ready();
    b.hear("do 1 { q: get }", this.t / 2);
    b.op("mov y, io");
    this.expect(this.s.lead.slice(1));
  }

  body() {
    if (this.s.stuff) this.b.mode(...this.rx([...this.nrz(), "sync", ...this.stuffing()]));
  }

  tx() {
    return [this.lsb, ...this.nrz()];
  }

  sayBody() {
    if (this.s.stuff) this.b.mode(...this.tx(), ...this.stuffing());
  }
}
Object.assign(Plain.prototype, { each: "p: get", out: "p: put" });

// a bit may flip in its middle
class Halves extends Line {
  setup() {
    this.ahead = this.T - half(this.T); // from a middle to next bit
    this.density = 2 / this.t;
    this.whole(this.T, this.t, this.t / 2);
    this.whole(this.ahead, this.t / 2, this.t / 2);
  }

  room() {
    return this.t * (0.15 - 0.75 * this.s.error) - 0.5;
  }

  ready() {
    this.b.set("p", round(this.t * 0.75));
    this.b.set("q", round(this.t / 2));
  }

  delays() {
    this.b.set("p", this.ahead);
    this.b.set("q", half(this.T));
  }
}
Object.assign(Halves.prototype, { level: 0.5, ends: true });

class Manchester extends Halves {
  setup() {
    super.setup();
    const rise = this.s.kind === "rise";
    this.out = rise ? "p: putn ; q: put" : "p: put ; q: putn";
    this.tail = this.t / 2;
    this.want = rise;
    // a first bit which starts at level rest shows no edge before its middle
    if ((this.s.lead[0] === 1) === (this.s.rest !== rise)) this.late = this.t / 2;
  }

  lead() {
    const { b } = this, bits = this.s.lead;
    b.mode(...this.rx(["limit"]));
    b.set("q", round(this.t / 2));
    if (!this.late) {
      b.set("p", round(this.t / 4));
      b.hear("do 1 { p: ; edge: get }", this.t / 2);
      this.heard(1);
      b.must("y", bits[0]);
    }
    this.expect(bits.slice(1));
  }
}
Object.assign(Manchester.prototype, { each: "p: ; edge: get" });

class Biphase extends Halves {
  setup() {
    super.setup();
    this.turned = this.s.kind === "0";
    this.out = "p: dflip ; q: putn";
    this.tail = this.t / 4;
    this.want = this.low;
  }

  nrz() {
    return ["nrzi"];
  }

  tx() {
    return [this.lsb, "nrzi"];
  }

  lead() {
    const { b } = this, bits = this.s.lead;
    b.mode(...this.rx(["nrzi", "limit"]));
    this.ready();
    b.hear("do 1 { p: get }", 0.75 * this.t);
    this.heard(1);
    b.must("y", bits[0]);
    this.expect(bits.slice(1));
  }
}
Object.assign(Biphase.prototype, { each: "edge: ; p: get" });

class Uart extends Line {
  setup() {
    const { s, t } = this;
    this.ahead = this.T;
    this.want = this.low;
    const n = s.char + (s.parity !== null) + 1; // samples after a first one, in whole clocks
    this.tail = (n + s.stop) * t - max(2, round(t / 2)) - n * this.T;
    this.density = 1 / t;
    this.out = this.low ? "p: putn" : "p: put";
    this.pause = (s.stop + 1) * t;
    const run = this.still()[1];
    this.whole(run * this.T, run * t, t);
  }

  still() {
    return twice(this.s.char + (this.s.parity !== null) + this.s.stop);
  }

  room() {
    const n = this.s.char + (this.s.parity !== null);
    return this.drift(n + 1.5, n + 1);
  }

  due() {
    return [(this.s.stop - 0.5) * this.t];
  }

  lead(window) {
    this.window = window ? max(window, this.pause) : null;
    this.soon = 0;
    this.b.mode(...this.rx([window ? "limit" : ""]));
  }

  settled() {
    this.b.mode(...this.rx(["limit"]));
    this.window = this.pause;
  }

  hear(n) {
    const { b, t } = this;
    b.set("p", this.T);
    this.edge("fall", this.window, "", this.soon);
    this.soon = (this.s.stop - 0.5) * t;
    b.set("q", max(2, round(t / 2)));
    b.hear("do 1 { q: is0 }", t / 2);
    b.hear(`do ${n} { p: get }`, n * t);
    b.hear("do 1 { p: is1 }", t);
    this.heard(n);
  }

  say(n, load) {
    const { b } = this;
    b.drive(`do 1 { p: ${this.mark} }`, this.T);
    load("io");
    b.drive(`do ${n} { ${this.out} }`, this.T, { clocks: n * this.t });
    b.drive(`do ${this.s.stop} { p: ${this.rest} }`, this.T);
  }

  end(release) {
    if (!release) return -this.T;
    this.b.drive("do 1 { p: dz }", this.T);
    return 0;
  }
}
Object.assign(Uart.prototype, { first: null, ends: true });

// a mark and a space for each bit, one of which tells it
class Pulse extends Line {
  setup() {
    const { s, t } = this, [m0, s0, m1, s1] = s.pulse;
    if (m0 === m1 && s0 === s1) stop("a 0 and a 1 look alike");
    this.first = s.lead.length ? "fall" : null;
    this.level = min(m0, s0, m1, s1, s.stop || m0, ...s.lead);
    this.byMark = m0 !== m1;
    if (!this.byMark && !s.stop) stop("a last space has no end, so code pulse needs stop and a mark");
    // a sample stands between both lengths, and before what follows a shorter one ends
    const [a, c] = (this.byMark ? [m0, m1] : [s0, s1]).sort((x, y) => x - y);
    const after = this.byMark ? (m0 < m1 ? s0 : s1) : min(m0, s.stop);
    this.near = min(c - a, after) / 2;
    this.sample = round((a + this.near) * t);
    const longer = this.byMark ? m1 > m0 : s1 > s0;
    this.want = (this.byMark ? this.low : s.rest) !== longer;
    this.edgeOn = this.byMark ? "fall" : "rise";
    this.each = `${this.edgeOn}: ; p: get`;
    this.sends = s.pulse.map((k) => round(k * t));
    const most = this.byMark ? max(m0 + s0, m1 + s1) : max(s0, s1) + max(m0, s.stop);
    this.pause = max(most * (1 + s.error) * t - this.sample + this.level * t / 2, (s.stop + 0.5) * t);
    this.density = 2 / (min(m0 + s0, m1 + s1) * t);
    this.span = min(m0 + s0, m1 + s1) * t; // every bit may be a short one
    this.uneven = !s.stop;
    this.tail = this.ahead = 0;
  }

  still() {
    const { s } = this;
    return [max(s.pulse[1], s.pulse[3], ...s.lead.slice(1)), s.stop ? 0 : max(s.pulse[1], s.pulse[3])];
  }

  room() {
    return (this.near - 0.2) * this.t - this.sample * this.s.error - 0.5;
  }

  due() {
    const [m0, s0, m1, s1] = this.s.pulse;
    return [...[m0 + s0, m1 + s1].map((n) => n * this.t - this.sample), ...this.s.lead.slice(1).map((n) => 0.25 * n * this.t)];
  }

  // a level of a lead lasts so many units, last is an edge which ends it, gives clocks left if nothing looks for this edge
  hold(units, level, last) {
    const { b } = this, clocks = units * this.t, slack = min(0.25 * clocks, WINDOW / 2), n = ceil((clocks - slack) / WINDOW);
    b.set("p", round((clocks - slack) / n));
    for (const k of chunks(n)) b.hear(`do ${k} { p: ${level} }`, (clocks - slack) * k / n);
    if (last) {
      b.set("q", round(2 * slack));
      b.hear(`do 1 { ${last}: }`, slack);
    }
    return slack;
  }

  lead(window) {
    const bits = this.s.lead;
    this.b.mode(...this.rx([bits.length || window ? "limit" : ""]));
    this.window = window ? max(window, this.pause) : null;
    this.soon = this.byMark ? 0 : this.s.pulse[0] * this.t;
    if (!bits.length) return;
    const rest = this.want === this.s.rest ? "is0" : "is1";
    this.hold(bits[0], rest === "is0" ? "is1" : "is0", "rise");
    this.soon += this.hold(bits[1], rest, "");
    // a first mark comes a quarter of this space later
    this.window = this.pause + 0.5 * bits[1] * this.t;
  }

  settled() {
    this.b.mode(...this.rx(["limit"]));
    this.window = this.pause;
  }

  hear(n) {
    const { soon } = this;
    this.soon = this.span - this.sample; // a short bit may stand before a next one
    if (max(this.sample, this.window || 0) > LONGEST) {
      this.slowly(n, this.edgeOn, this.window, this.sample, min(soon, this.soon));
      this.keep(n);
      return;
    }
    this.b.set("p", this.sample);
    if (this.window) this.b.set("q", ceil(this.window));
    this.b.hear(`do ${n} { ${this.each} }`, soon + (n - 1) * this.span + this.sample);
    this.heard(n);
    this.keep(n);
  }

  // a last bit tells when a frame ends if no mark does
  keep(n) {
    if (!this.uneven) return;
    const { b, s } = this, f = (b.role === "device" ? s.send : s.reply).at(-1);
    this.last = s.lowFirst ? n - 1 : 0;
    if (s.lowFirst && f.times && !min(...s.words(f))) { // a field before this one may end a frame, so both use one bit
      this.last = 15;
      if (n < 16) {
        b.op(`shl q, y, ${16 - n}`, `st q, [${b.cell("last")}]`);
        b.lose("q");
        return;
      }
    }
    b.op(`st y, [${b.cell("last")}]`);
  }

  // time goes on to end of a last bit
  restOf() {
    const { b } = this, [m0, s0, m1, s1] = this.s.pulse, one = b.name("one"), on = b.name("on");
    b.op(`ld y, [${b.cell("last")}]`, `bset y, ${this.last}, ${one}`);
    const { path } = b, ways = [];
    [m0 + s0, m1 + s1].forEach((units, k) => {
      b.path = [];
      ways.push(b.path);
      if (k) b.lines.push(`${one}:`);
      const left = units * this.t - this.sample, n = ceil(left / LONGEST);
      b.lose("p");
      b.set("p", max(2, round(left / n)));
      for (const c of chunks(n)) b.hear(`do ${c} { p: }`, left * c / n, true);
      if (!k) b.op(`jmp ${on}`);
    });
    b.lines.push(`${on}:`);
    b.lose("p", "y");
    b.path = [...path, ...ways[m1 + s1 < m0 + s0 ? 1 : 0]]; // a shorter last bit leaves less time
  }

  finish() {
    if (this.uneven) this.restOf();
    if (this.s.stop && this.byMark && this.window > LONGEST) {
      this.edge("fall", this.window, "", this.soon);
      super.finish();
      this.b.hear("do 1 { rise: }", this.s.stop * this.t);
    } else if (this.s.stop && this.byMark) {
      this.b.set("q", ceil(this.window));
      this.b.hear("do 1 { fall: ; rise: }", this.soon + this.s.stop * this.t);
    } else if (this.s.stop) this.edge("rise", this.window, "", this.soon + (this.s.stop - this.s.pulse[0]) * this.t); // a stop mark follows a last space
    super.finish();
  }

  // ---- talking ----
  begin(clocks, drive = true) {
    const { b, s: { lead } } = this;
    b.wire({ out: this.talkOn });
    b.mode(this.lsb);
    b.path.push({ kind: "leave" });
    this.space = clocks <= 30000 ? clocks : min(clocks - 100, 30000); // what p holds, and a pause before has time to end
    if (clocks > this.space) b.pause(clocks - this.space, drive ? this.rest : "");
    b.set("p", this.space);
    if (lead.length) b.set("q", round(lead[0] * this.t / ceil(lead[0] * this.t / WINDOW)));
  }

  sayLead() {
    const { b, s: { lead } } = this;
    if (!lead.length) return;
    let clocks = lead[0] * this.t, n = ceil(clocks / WINDOW);
    b.set("q", round(clocks / n));
    b.drive(`do 1 { p: ${this.mark} }`, this.space);
    for (const k of chunks(n - 1)) b.drive(`do ${k} { q: }`, b.have.q);
    b.drive(`do 1 { q: ${this.rest} }`, b.have.q);
    clocks = lead[1] * this.t;
    n = ceil(clocks / WINDOW);
    this.space = round(clocks / n);
    b.set("p", this.space);
    for (const k of chunks(n - 1)) b.drive(`do ${k} { p: }`, this.space);
  }

  // a loop over bits, y holds them and x counts
  say(n, load) {
    const { b, s: { lowFirst } } = this, [m0, s0, m1, s1] = this.sends, marks = Number(m0 !== m1 || m0 > LONGEST);
    load("y");
    if (n > 1) b.op(`mov x, ${n}`);
    if (!marks) b.set("q", m0);
    const top = b.name("bit"), one = b.name("one"), on = b.name("on");
    b.wait(1 + marks, this.space);
    for (let i = 1; i < n; i++) b.wait(5 + marks, min(s0, s1, half(LONGEST)));
    b.wait(n > 1 ? 4 : 2, null);
    if (n > 1) b.lines.push(`${top}:`);
    b.line(`bset y, ${lowFirst ? 0 : n - 1}, ${one}`);
    const left = [];
    [[m0, s0], [m1, s1]].forEach(([m, s], k) => {
      if (k) b.lines.push(`${one}:`);
      this.markOut(m, marks);
      const parts = ceil(s / LONGEST);
      left.push(round(s / parts));
      b.line(`mov p, ${left.at(-1)}`);
      for (const c of chunks(parts - 1)) b.line(`do ${c} { p: }`);
      if (!k) b.line(`jmp ${on}`);
    });
    b.lines.push(`${on}:`);
    if (n > 1) {
      b.line(lowFirst ? "shr y, 1" : "shl y, 1");
      b.line(`dec x, ${top}`);
    }
    b.lose("p", "x", "y", ...(marks ? ["q"] : []));
    this.space = min(...left);
    this.left = max(...left);
  }

  // p clocks after last event a mark starts and lasts so long
  markOut(clocks, load = true) {
    const { b } = this, parts = ceil(clocks / LONGEST);
    if (load) b.line(`mov q, ${round(clocks / parts)}`);
    if (parts === 1) {
      b.line(`do 1 { p: ${this.mark} ; q: ${this.rest} }`);
      return;
    }
    b.line(`do 1 { p: ${this.mark} }`);
    for (const c of chunks(parts - 1)) b.line(`do ${c} { q: }`);
    b.line(`do 1 { q: ${this.rest} }`);
  }

  end(release) {
    const { b, s } = this;
    if (s.stop) {
      b.wait(1, this.space);
      this.markOut(round(s.stop * this.t));
      b.lose("q");
      if (!release) return 0;
      b.set("p", max(11, half(this.T)));
      b.drive("do 1 { p: dz }", b.have.p);
      return b.have.p;
    }
    if (!release) return -this.left;
    b.drive("do 1 { p: dz }", this.space);
    return 0;
  }
}
Object.assign(Pulse.prototype, { ends: true });

// bits follow a clock wire, rest looks high on ck, so a first edge falls
class Clocked extends Line {
  setup() {
    [this.take, this.shift] = this.s.kind === "first" ? ["fall", "rise"] : ["rise", "fall"];
    this.each = `${this.take}: get`;
    this.out = `${this.shift}: put`;
    this.ahead = this.T;
    this.whole(this.T - half(this.T), this.t / 2, this.t / 2);
    this.density = 3 / this.t;
    this.tail = 0;
    this.watch = this.b.wired("tape", "clock");
  }

  // fewest clocks so many halves of a clock take, a clock of another side strays a tenth at both ends
  soonest(halves) {
    if (this.b.role === "controller") return half(halves * this.T);
    return (halves * (1 - this.s.error) - 0.2) * this.t / 2 - 1;
  }

  room() {
    return 100;
  }

  lead() {
    this.b.mode(...this.rx());
  }

  // a frame without a select ends once its clock stops
  settled() {
    if (!this.s.select) this.b.mode(...this.rx(["limit"]));
  }

  hear(n) {
    const pause = this.s.select ? 0 : 1.5 * this.t;
    if (pause > LONGEST) {
      this.slowly(n, this.take, pause, 0, this.t);
      return;
    }
    if (pause) this.b.set("q", ceil(pause));
    super.hear(n);
  }

  tx() {
    return [this.lsb, this.low ? "inv_ck" : ""];
  }

  // a first bit of a frame stands on its wire before a first edge if that edge takes it
  say(n, load, due = 0) {
    load("io");
    const now = due === null && this.s.kind === "first" ? " now" : "";
    this.b.drive(`do ${n}${now} { ${this.out} }`, due === 0 ? this.soonest(2) : due, { clocks: this.soonest(2 * n - 1) });
  }
}
Object.assign(Clocked.prototype, { first: null, level: 0.5, ends: true });

export const KINDS = { plain: Plain, flip: Plain, manchester: Manchester, biphase: Biphase, uart: Uart, pulse: Pulse, clock: Clocked };
