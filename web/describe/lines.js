// line codes of describe.js, how bits of each go out and come in on our chip, a port of tools/lines.py

const CLK = 60e6;
const LONGEST = 65000; // clocks one delay may last, longer waits are cut in parts
export const WINDOW = 60000; // and in parts of this where our chip counts bits
// clocks our chip needs from a sample to a next level change, at each speed of its tape, and before a sample 1 will do
// invented/margin.py measures these on our Verilog
const AFTER = new Map([[8, 9], [4, 5], [2, 3], [1, 1]]);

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
const range = (from, to) => Array.from({ length: max(0, to - from) }, (_, i) => from + i);

// where to cut n bits in up to three bursts, fewest first
const cutsOf = (n) => {
  const one = range(1, n);
  return [[], ...one.map((i) => [i]), ...one.flatMap((i) => range(i + 1, n).map((k) => [i, k]))];
};

// highest speed for a sample between two level changes, and where it stands
function between(soon, last) {
  for (const [speed, after] of AFTER) if (soon + 1 <= last - after) return [speed, half(soon + 1 + last - after)];
  return [0, half(soon + last)];
}

// a line code, b collects lines of a program
class Line {
  constructor(b, s, hear, talk) {
    Object.assign(this, { b, s, hearOn: hear, talkOn: talk });
    this.t = CLK / s.rate;
    this.T = delay(this.t, "a bit");
    this.p = this.T; // between two samples
    this.q = max(2, round(this.t / 2)); // from an edge to a first one
    this.low = !s.rest;
    [this.rest, this.mark] = this.low ? ["d0", "d1"] : ["d1", "d0"];
    this.lsb = s.lowFirst ? "lsb" : "";
    this.watch = hear; // shows whether a line rests
    this.spare = b.tight ? 0 : 9; // clocks a level may still begin late if a host takes turns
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
    this.spare = min(this.spare, most - off);
  }

  // clocks by which any level of up to so many bits is further off than a receiver stands, if bits last so long on our chip
  even(steps, most) {
    const { t } = this;
    let worst = -t;
    for (let i = 0; i < steps.length; i++) {
      let off = 0;
      steps.slice(i, i + most).forEach((step, k) => {
        off += step - t;
        worst = max(worst, Math.abs(off) - 0.1 * t - this.s.error * (k + 1) * t);
      });
    }
    return worst;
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

  // whole clocks from an edge to a first sample, more than one and fewer than another, if each next one comes p later
  // a level lasts up to most bits, and with more a next sample belongs to another level
  bounds(p, most, more) {
    const { t, s: { error: e } } = this;
    return [max(...range(1, most + Number(more)).map((k) => ceil(k * t * (1 + e) + 0.2 * t) - k * p)),
      min(...range(0, most).map((k) => floor((k + 1) * t * (1 - e) - 0.2 * t) - k * p))];
  }

  // picks p and q so that our tape may play fast
  aim(most, more) {
    let best = null;
    for (const p of [floor(this.t), floor(this.t) + 1]) {
      const [soon, last] = this.bounds(p, most, more), [pace, q] = between(soon, last), room = last - soon;
      if (!best || pace > best.pace || (pace === best.pace && room > best.room)) best = { pace, room, p, q };
    }
    Object.assign(this, { pace: best.pace, p: best.p, q: best.q });
  }

  // a sample of a simple program, or sooner if a next level change would come too close to it on our tape
  away(at, last) {
    return min(at, last - AFTER.get(this.speed()));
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
    if (this.pace) return this.pace;
    const room = this.pace === null ? this.room() : 0;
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

  // whether bits come in one by one, since one delay is too short
  slow() {
    return false;
  }

  // n bits have to come in as held has these, a first other one goes on at h
  same(n) {
    const { each } = this;
    this.each = each.replace("get", "get ismatch");
    this.heard = () => {};
    this.hear(n);
    this.each = each;
    delete this.heard;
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
    if (b.tight && this.flows) b.set("q", half(this.T)); // half a bit is too short for both delays
    b.pause(clocks - this.leadIn(), drive ? this.rest : "");
    this.delays();
    if (this.leadIn() > this.ahead) b.drive("do 1 { p: }", this.ahead);
  }

  // clocks from an end of a pause to a first bit, delays and bits may need a step each
  leadIn() {
    return this.ahead * (this.ahead > 0 && this.ahead < 17 ? 2 : 1);
  }

  // clocks until a stream has to start, due is 0 right behind another bit
  starts(due) {
    return due === 0 ? this.ahead : due;
  }

  // fewest clocks n bits of a stream take
  lasts(n) {
    return n * this.t;
  }

  // clocks each bit of a frame lasts, one after another, or null if all last equally long
  spans() {
    return null;
  }

  delays() {
    this.b.set("p", this.T);
    this.b.set("q", max(2, half(this.T)));
  }

  say(n, load) {
    load("io");
    this.b.drive(`do ${n} { ${this.out} }`, this.ahead, { clocks: n * this.t });
  }

  // bits go out in bursts of so many, each with a delay of its own
  sayParts(load, parts) {
    const { b } = this, n = parts.reduce((sum, [k]) => sum + k, 0);
    if (parts.length > 1) load("y");
    let done = 0;
    for (const [k, reg, clocks] of parts) {
      const shift = this.s.lowFirst ? done : n - done - k;
      if (parts.length === 1) load("io");
      else b.op(shift ? `shr io, y, ${shift}` : "mov io, y");
      b.drive(`do ${k} { ${this.out.replaceAll("p:", `${reg}:`)} }`, clocks, { clocks: k * this.t });
      done += k;
    }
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
  // an answer may come soon, so with mark our tape starts before this wire is free, and counts from there
  end(release, mark = false) {
    this.delays();
    if (release && mark) {
      this.b.drive(`do 1 { p: ${this.rest} }`, this.ahead);
      this.b.op("mark uio0");
      this.b.line("do 1 { q: dz }");
      this.marked = true;
      return 0;
    }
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
  flows: false, // words may go out as one stream
  off: {},
  held: "io", // where bits wait which have to come in
  marked: false, // our tape starts at an end of a frame, before a wire is free
  mixedIn: false, // bits alternate between two delays
  mixedOut: false,
  chains: false, // a next number is loaded before a last bit has ended
  pace: null, // highest speed of our tape, if a program counts each clock, or 0 if no sample fits
});

// level of a line is a bit, or whether it flips is
class Plain extends Line {
  setup() {
    this.flips = this.s.code === "flip";
    this.turned = this.flips && this.s.kind === "1";
    this.want = this.flips && this.low;
    this.ahead = this.T;
    this.density = 1 / this.t;
    this.tail = this.t / 2;
    this.off = { in: 0, out: 0 }; // clocks bits of a frame have taken too many so far
    const run = this.longest();
    if (!this.b.tight) {
      this.whole(this.T, this.t, this.t);
      this.whole(run * this.T, run * this.t, this.t);
      this.q = this.away(this.q, this.bounds(this.T, run, true)[1]);
      return;
    }
    this.aim(run, true);
    this.mixedIn = !this.pace;
    this.mixedOut = this.even(times([this.T], run), run) > 0;
    this.band = { in: 0, out: 0.0475 * this.t }; // a level stands twice as much, and a receiver a tenth of a bit
    if (!this.mixedIn) return;
    for (this.pace of [2, 1]) {
      const after = AFTER.get(this.pace), { t, s: { error: e } } = this;
      this.q = round((t * (1 - e) - after + 1) / 2);
      this.band.in = (t * (0.6 - (2 * run - 1) * e) - after - 3) / 4;
      if (this.band.in > 0.75) break;
    }
  }

  // n bits as bursts of one delay each, all of which end within a band around where these should, and a last one next to it
  mix(n, way) {
    const { t } = this, low = floor(t), parts = [];
    let long = min(n, max(0, round(n * (t - low) - this.off[way]))); // so many bits take one clock more
    for (let left = n; left > 0; left--) {
      let clocks = parts.length ? parts.at(-1)[1] : 0;
      if (Math.abs(this.off[way] + clocks - t) > this.band[way]) clocks = low + Number(this.off[way] < 0);
      if (long === 0 || long === left) clocks = low + Number(long > 0);
      if (!parts.length || parts.at(-1)[1] !== clocks) parts.push([0, clocks]);
      parts.at(-1)[0] += 1;
      long -= Number(clocks > low);
      this.off[way] += clocks - t;
    }
    this.b.path.push({ kind: "bits", way, steps: parts.flatMap(([k, clocks]) => times([clocks], k)) });
    return parts;
  }

  // each level of a frame with these delays is right, and no sample comes close to a level change
  check(heard, said) {
    const { t, s: { error: e } } = this, run = this.longest(), after = AFTER.get(this.pace);
    if (this.mixedOut && this.even(said.slice(1), run) > 0) stop("too fast, a level lasts too many clocks or too few with any delays");
    for (let i = 0; i < (this.mixedIn ? heard.length + 1 : 0); i++) {
      let at = this.q;
      [0, ...heard.slice(i, i + run)].forEach((step, k) => {
        at += step;
        const late = k < run && at + after > floor((k + 1) * t * (1 - e) - 0.2 * t);
        if (late || (k && at - 1 < ceil(k * t * (1 + e) + 0.2 * t))) stop("too fast, a sample stands too close to a level change with any delays");
      });
    }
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
    this.b.set("p", this.p);
    this.b.set("q", this.q);
  }

  hear(n) {
    if (!this.mixedIn) {
      super.hear(n);
      return;
    }
    const { b, s: { lowFirst } } = this;
    let done = 0;
    b.set("q", this.q);
    for (const [k, clocks] of this.mix(n, "in")) {
      if (done && !lowFirst) b.op(`shl io, y, ${k}`); // bits so far stand above new ones
      b.set("p", clocks);
      b.hear(`do ${k} { ${this.each} }`, k * this.t);
      if (done && lowFirst) {
        b.op(`shl p, io, ${done}`, "or y, p");
        b.lose("p");
      } else b.op("mov y, io");
      done += k;
    }
    if (this.turned) b.op(`xor y, ${(1 << n) - 1}`);
  }

  say(n, load) {
    if (this.mixedOut) this.sayParts(load, this.mix(n, "out").map(([k, clocks]) => [k, clocks > this.t ? "q" : "p", clocks]));
    else super.say(n, load);
  }

  delays() {
    if (!this.mixedOut) {
      super.delays();
      return;
    }
    this.b.set("p", floor(this.t));
    this.b.set("q", floor(this.t) + 1);
  }

  end(release, mark = false) {
    if (!this.mixedOut) return super.end(release, mark);
    const { b } = this, [[, clocks]] = this.mix(1, "out"), [reg, other] = clocks < this.t ? "pq" : "qp";
    if (release) b.set(other, half(this.T));
    if (release && !mark) {
      b.drive(`do 1 { ${reg}: ${this.rest} ; ${other}: dz }`, clocks);
      return half(this.T);
    }
    b.drive(`do 1 { ${reg}: ${this.rest} }`, clocks);
    if (release) {
      b.op("mark uio0");
      b.line(`do 1 { ${other}: dz }`);
      this.marked = true;
    }
    return 0;
  }

  spans(steps) {
    return this.mixedOut ? steps.slice(1) : null; // a bit ends where a next one begins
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
    for (const clocks of [this.ahead, half(this.T)]) this.whole(clocks, this.t / 2, this.t / 2);
    this.p = round(this.t * 0.75);
    this.q = round(this.t / 2);
    const { t, s: { error: e } } = this, last = floor(t * (1 - e) - 0.1 * t);
    if (!this.b.tight) {
      this.p = this.away(this.p, last);
      return;
    }
    [this.pace, this.p] = between(ceil(t / 2 * (1 + e) + 0.1 * t), last); // a sample stands between two edges half a bit apart
    this.q = round(1.25 * t) - this.p; // an edge is missing if it is so late, wherever a sample stands
  }

  room() {
    return this.t * (0.15 - 0.75 * this.s.error) - 0.5;
  }

  ready() {
    this.b.set("p", this.p);
    this.b.set("q", this.q);
  }

  delays() {
    this.b.set("p", this.ahead);
    this.b.set("q", half(this.T));
  }
}
Object.assign(Halves.prototype, { level: 0.5, ends: true, flows: true });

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
    let first = round(this.t / 4), last = round(this.t / 2);
    if (b.tight && !this.late) { // so soon that our tape may play on to a middle at this speed
      const ends = first + last;
      first = min(first, floor((this.t / 2) * (1 - this.s.error) - 0.1 * this.t) - AFTER.get(this.pace));
      last = ends - first;
      if (first < 2) stop("too fast, a middle of a first bit comes too soon after its start");
    }
    b.set("q", last);
    if (!this.late) {
      b.set("p", first);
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
    this.density = 1 / t;
    this.out = this.low ? "p: putn" : "p: put";
    this.pause = (s.stop + 1) * t;
    const run = this.still()[1];
    if (this.b.tight) {
      this.aim(n + 1, false);
      this.ways();
    } else {
      this.whole(this.T, t, t);
      this.whole(run * this.T, run * t, t);
      // a last sample is for a stop bit, and a next character begins behind all of these
      const last = floor((n + s.stop) * t * (1 - s.error) - 0.2 * t) - n * this.p;
      this.q = this.away(this.q, min(this.bounds(this.p, n, true)[1], last));
    }
    this.tail = (n + s.stop) * t - this.q - n * this.p;
  }

  // delays for a start bit, for parts of a character and for stop bits, so that no level is too long or too short
  ways() {
    const { stop: stops } = this.s, n = this.still()[1] - stops, low = floor(this.t);
    let best = null;
    for (const cuts of cutsOf(n)) { // as few bursts as will do
      const ends = [0, ...cuts, n], sizes = ends.slice(1).map((end, i) => end - ends[i]);
      for (const p of [low, low + 1]) {
        for (const start of "pq") {
          for (const rest of "pq") {
            const at = { p, q: 2 * low + 1 - p };
            const steps = [...sizes.flatMap((k, i) => times([at["pq"[i % 2]]], k)), ...times([at[rest]], stops), at[start]];
            const off = this.even(steps, n + 1 + stops);
            if (!best || off < best.off) best = { off, at, sizes, start, rest, steps };
          }
        }
      }
      if (best.off <= 0) break;
    }
    if (best.off > 0) stop(`too fast, a level of a character is ${fixed(best.off, 2)} clocks off with any delays`);
    Object.assign(this, { at: best.at, start: best.start, stops: best.rest, steps: best.steps });
    this.partsOf = best.sizes.map((k, i) => [k, "pq"[i % 2], best.at["pq"[i % 2]]]);
  }

  spans() {
    return this.b.tight ? this.steps : null; // of each character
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
    b.set("p", this.p);
    this.edge("fall", this.window, "", this.soon);
    this.soon = (this.s.stop - 0.5) * t;
    b.set("q", this.q);
    b.hear("do 1 { q: is0 }", t / 2);
    if (this.each.includes("ismatch")) b.op("mov io, x");
    b.hear(`do ${n} { ${this.each} }`, n * t);
    b.hear("do 1 { p: is1 }", t);
    this.heard(n);
  }

  say(n, load) {
    const { b } = this;
    if (b.tight) {
      b.drive(`do 1 { ${this.start}: ${this.mark} }`, this.at[this.start]);
      this.sayParts(load, this.partsOf);
      b.drive(`do ${this.s.stop} { ${this.stops}: ${this.rest} }`, this.at[this.stops]);
      return;
    }
    b.drive(`do 1 { p: ${this.mark} }`, this.T);
    load("io");
    b.drive(`do ${n} { ${this.out} }`, this.T, { clocks: n * this.t });
    b.drive(`do ${this.s.stop} { p: ${this.rest} }`, this.T);
  }

  delays() {
    if (!this.b.tight) super.delays();
    else for (const reg in this.at) this.b.set(reg, this.at[reg]);
  }

  end(release) {
    const last = this.b.tight ? this.at[this.start] : this.T;
    if (!release) return -last;
    this.b.drive(`do 1 { ${this.start}: dz }`, last);
    return 0;
  }
}
Object.assign(Uart.prototype, {
  first: null,
  ends: true,
  each: "p: get",
  start: "p", // delay before a start bit
  held: "x", // each burst takes a word out of io, also one for a start bit
});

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
    for (const k of [...s.pulse, ...s.lead]) this.whole(round(k * t), k * t, t);
    this.sample = this.away(this.sample, floor((a + 2 * this.near) * t * (1 - s.error) - 0.2 * t));
    const most = this.byMark ? max(m0 + s0, m1 + s1) : max(s0, s1) + max(m0, s.stop);
    this.pause = max(most * (1 + s.error) * t - this.sample + this.level * t / 2, (s.stop + 0.5) * t);
    this.density = 2 / (min(m0 + s0, m1 + s1) * t);
    this.span = min(m0 + s0, m1 + s1) * t; // every bit may be a short one
    this.uneven = !s.stop;
    this.tail = this.ahead = 0;
    this.chains = max(...this.sends) <= LONGEST;
  }

  still() {
    const { s } = this;
    return [max(s.pulse[1], s.pulse[3], ...s.lead.slice(1)), s.stop ? 0 : max(s.pulse[1], s.pulse[3])];
  }

  room() {
    const { t, s: { error: e, lead } } = this;
    return min((this.near - 0.2) * t - this.sample * e - 0.5, ...lead.map((n) => (n * (0.25 - e) - 0.2) * t - 0.5)); // see hold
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

  slow() {
    return max(this.sample, this.window || 0) > LONGEST;
  }

  hear(n) {
    const { soon } = this;
    this.soon = this.span - this.sample; // a short bit may stand before a next one
    if (this.slow()) {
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

  marks() {
    const [m0, , m1] = this.sends;
    if (m0 === m1) this.b.set("q", m0); // all marks last equally long
  }

  // n bits of y go out, x counts all but a last one, and load gets a next number while a last mark stands
  bits(n, load) {
    const { b, s: { lowFirst } } = this, [m0, s0, m1, s1] = this.sends, near = s1 < s0; // a shorter space comes last, so it needs no jump
    const ways = near ? [[m0, s0], [m1, s1]] : [[m1, s1], [m0, s0]];
    const each = (then, on, top = "") => {
      const way = b.name("bit");
      b.op(`${near ? "bset" : "bclr"} y, ${lowFirst ? 0 : n - 1}, ${way}`);
      const { path } = b;
      ways.forEach(([mark, space], k) => {
        b.path = [...path]; // both ways take equal steps
        if (k) b.lines.push(`${way}:`);
        if (m0 !== m1) b.op(`mov q, ${mark}`);
        b.line(`do 1 { p: ${this.mark} }`);
        b.path.push({ kind: "drive", first: "left", clocks: min(s0, s1) });
        b.op(`mov p, ${space}`);
        then();
        b.drive(`do 1 { q: ${this.rest} }`, min(m0, m1));
        if (top) b.op(`dec x, ${top}`);
        if (!k) b.line(`jmp ${on}`);
      });
      this.space = min(ways[0][1] - 3, ways[1][1]); // this jump counts here
      b.path.push({ kind: "left", clocks: this.space });
      b.lines.push(`${on}:`);
    };
    this.marks();
    if (n > 1) {
      const top = b.name("bit"), { path } = b;
      b.lines.push(`${top}:`);
      b.path = [];
      each(() => b.op(lowFirst ? "shr y, 1" : "shl y, 1"), b.name("on"), top);
      b.path = [...path, ...times(b.path, n - 1)];
    }
    each(load, b.name("on"));
    this.left = max(s0, s1);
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

  end(release, mark = false) {
    const { b, s } = this;
    if (s.stop) {
      b.wait(1, this.space);
      this.markOut(round(s.stop * this.t));
      b.lose("q");
      if (!release) return 0;
      if (mark) b.op("mark uio0");
      b.set("p", max(11, half(this.T)));
      if (mark) {
        b.line("do 1 { p: dz }");
        this.marked = true;
        return 0;
      }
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
    this.spare = 0; // an edge of this clock waits for nobody
    this.density = 3 / this.t;
    this.tail = 0;
    this.hold = max(2, round(0.92 * this.T) - 3); // a last bit lasts so long, and 3 clocks go by on both ways
    this.watch = this.b.wired("tape", "clock");
    this.flows = this.b.role === "device"; // a controller gives this clock, so its own words are never late
  }

  starts(due) {
    return due === 0 ? this.soonest(2) : due;
  }

  lasts(n) {
    return this.soonest(2 * n);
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

  slow() {
    return !this.s.select && 1.5 * this.t > LONGEST;
  }

  hear(n) {
    const pause = this.s.select ? 0 : 1.5 * this.t;
    if (this.slow()) {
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
