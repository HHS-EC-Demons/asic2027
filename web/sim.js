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
    this.send();
  }

  send() {
    this.core._set_pins(this.host | this.levels >> 8, this.levels & 255);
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
}
