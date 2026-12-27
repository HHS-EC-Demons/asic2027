// runs chip clocks and outside devices on one timeline, every time is in clocks

const MHZ = 60;
export const ns = (n) => n * MHZ / 1000;

const HALF = 4; // clocks per half bit of host spi
const SCK = 1 << 7, MOSI = 1 << 6, SELECT = 1 << 5;

// uio0 to uio7 are wires 0 to 7, ui0 to ui4 are wires 8 to 12
export class Sim {
  constructor(core) {
    this.core = core;
    this.reset();
  }

  reset() {
    this.core._reset();
    this.clock = this.core._clocks();
    this.jobs = [];
    this.pulled = new Map(); // who pulls which wires low
    this.watchers = [];
    this.host = SELECT;
    this.live = false; // whether outside devices listen to chip outputs
    this.levels = 0x1fff;
    this.pins = []; // clock and pin levels of every change, for a second chip
    this.send();
  }

  send() {
    this.core._set_pins(this.host | this.levels >> 8, this.levels & 255);
    this.pins.push(this.clock, this.host | this.levels >> 8 | (this.levels & 255) << 8);
  }

  // ---- wires, low if anybody pulls low ----
  drive(who, wire, v) {
    const low = this.pulled.get(who) ?? 0;
    this.pulled.set(who, v ? low & ~(1 << wire) : low | 1 << wire);
    let all = 0;
    for (const bits of this.pulled.values()) all |= bits;
    this.levels = ~all & 0x1fff;
    this.send();
  }

  level(wire) {
    return this.seen() >> wire & 1;
  }

  seen() {
    if (!this.live) return this.levels;
    const out = this.core._pins();
    return this.levels & ~(out >> 16 & ~(out >> 8) & 255);
  }

  outputs() {
    return this.core._pins() & 63;
  }

  // calls fn with new and old levels after every change
  watch(fn) {
    this.watchers.push(fn);
    this.last = this.seen();
  }

  settle() {
    while (this.watchers.length && this.seen() !== this.last) {
      const before = this.last;
      this.last = this.seen();
      for (const fn of this.watchers) fn(this.last, before);
    }
  }

  // ---- jobs ----
  after(wait, fn) {
    this.jobs.push({ at: this.clock + wait, fn });
  }

  // a generator yields how long to wait
  start(gen) {
    this.after(0, () => {
      const { done, value } = gen.next();
      return done ? undefined : value;
    });
  }

  run(clocks) {
    const end = this.clock + clocks;
    for (;;) {
      let job = null;
      for (const j of this.jobs) if (!job || j.at < job.at) job = j;
      if (job && job.at <= this.clock) {
        const wait = job.fn();
        if (wait === undefined) this.jobs.splice(this.jobs.indexOf(job), 1);
        else job.at += wait;
        this.settle();
      } else if (this.clock >= end) return;
      else {
        const to = job ? Math.min(end, Math.ceil(job.at)) : end;
        this.clock += this.core._step(to - this.clock, this.live);
        this.settle();
      }
    }
  }

  // ---- host spi port, mode 0, high bit first ----
  hostPin(mask, v) {
    this.host = v ? this.host | mask : this.host & ~mask;
    this.send();
  }

  *bits(value, n) {
    let got = 0;
    for (let i = n - 1; i >= 0; i--) {
      this.hostPin(MOSI, value >> i & 1);
      yield HALF;
      got = got << 1 | this.core._pins() >> 7 & 1;
      this.hostPin(SCK, 1);
      yield HALF;
      this.hostPin(SCK, 0);
    }
    return got;
  }

  *frame(cmd, { arg = 0, addr = null, words = [], read = 0 }) {
    this.hostPin(SELECT, 0);
    yield HALF;
    yield* this.bits(cmd << 4 | arg, 8);
    if (addr !== null) yield* this.bits(addr, 16);
    for (const w of words) yield* this.bits(w, 16);
    const out = [];
    for (let i = 0; i < read; i++) {
      const ok = (yield* this.bits(0, 8)) & 1;
      const v = yield* this.bits(0, 16);
      out.push(ok ? v : null);
    }
    yield HALF;
    this.hostPin(SELECT, 1);
    yield HALF * 2;
    return out;
  }

  *load(prog) {
    yield* this.frame(1, { addr: 0, words: prog.code.flatMap((w) => [w & 0xffff, w >>> 16]) });
    // words that follow each other share a frame
    const data = [...prog.data].sort((a, b) => a[0] - b[0]);
    for (let i = 0, end; i < data.length; i = end) {
      for (end = i + 1; data[end]?.[0] === data[end - 1][0] + 1;) end++;
      yield* this.frame(2, { addr: data[i][0], words: data.slice(i, end).map((d) => d[1]) });
    }
  }

  *go(pc = 0) {
    yield* this.frame(6, { words: [pc] });
    yield 200;
  }

  *push(q, words) {
    yield* this.frame(4, { arg: q, words });
  }

  *pull(q) {
    return (yield* this.frame(5, { arg: q, read: 1 }))[0];
  }

  // alive, alone, late, queues, irq, version, tape
  *status() {
    return yield* this.frame(8, { read: 7 });
  }

  // ---- traces, copied out and dropped ----
  take() {
    const { core } = this;
    const part = (at, n) => core.HEAPU32.slice(at >> 2, (at >> 2) + n);
    const out = {
      clock: this.clock,
      wires: part(core._wires_at(), core._wires_len()),
      events: part(core._events_at(), core._events_len()),
    };
    core._drop();
    return out;
  }
}
