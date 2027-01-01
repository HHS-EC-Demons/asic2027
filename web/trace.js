// change lists of a run, as chip.cpp records them
import { SLOTS } from "./asm.js";
import { WHY } from "./names.js";

export const FOREVER = 0xffffffff;
export const BIT = { uio: 0, uo: 8, tape: 14, live: 18, oe: 19, irq: 27 };
const BITS = 28;
const KIND = { FORKED: 1, STARTED: 2, REFUTED: 3, FELL: 4, CUT: 5, STOPPED: 6, ALONE: 7, MARKED: 8, REWOUND: 9 };

// clocks on which one wire toggled
class Toggles {
  constructor(level) {
    this.first = level;
    this.at = new Uint32Array(64);
    this.n = 0;
  }

  add(clock) {
    if (this.n === this.at.length) {
      const more = new Uint32Array(this.n * 2);
      more.set(this.at);
      this.at = more;
    }
    this.at[this.n++] = clock;
  }

  // how many toggles came at or before this clock
  before(clock) {
    let a = 0, b = this.n;
    while (a < b) {
      const mid = (a + b) >> 1;
      if (this.at[mid] <= clock) a = mid + 1;
      else b = mid;
    }
    return a;
  }

  level(clock) {
    return this.first ^ (this.before(clock) & 1);
  }
}

// levels of some wires over a run
export class Levels {
  constructor(bits) {
    Object.assign(this, { bits, wires: null, last: 0, clock: 0 }); // clock says how far this run got
  }

  addLevels(clock, levels) {
    if (this.wires) {
      for (let diff = this.last ^ levels, b = 0; diff; diff >>>= 1, b++) {
        if (diff & 1) this.wires[b].add(clock);
      }
    } else this.wires = Array.from({ length: this.bits }, (_, b) => new Toggles(levels >> b & 1));
    this.last = levels;
  }
}

export class Trace extends Levels {
  // a plan says what each fork of nine.s is for
  constructor(plan = null) {
    super(BITS);
    this.plan = plan;
    this.pairs = []; // copies of a fork whose parent comes last
    this.marked = 0; // clock of our newest mark
    this.era = 0; // goes up each time a run begins anew
    this.lanes = Array.from({ length: SLOTS }, () => []); // lives of each slot in order
    this.rounds = []; // one per fork
    this.ends = []; // lives a claim ended, in order
    this.mark = null; // clock on which recording began
    this.winner = null;
    this.settled = null; // clock on which a winner was sure of its answer
    this.replay = 0; // tape time at last mark or rewind
  }

  add({ clock, wires, events }) {
    for (let i = 0; i < wires.length; i += 2) this.addLevels(wires[i], wires[i + 1]);
    for (let i = 0; i < events.length; i += 6) this.addEvent(events.subarray(i, i + 6));
    this.clock = clock;
  }

  addEvent([clock, tape, what, pc, a, more]) {
    const b = more & 15, q = more >>> 16; // a copy's number, and q of its parent
    const kind = what & 255, slot = what >> 8 & 255, why = what >> 16;
    const life = this.lanes[slot].at(-1);
    const open = life && life.end === FOREVER ? life : null;
    switch (kind) {
      case KIND.FORKED: {
        if (!this.plan && (a & 65535) === 65535) break; // copies which wait for a first edge have no guess yet
        const how = this.plan?.forks[pc];
        if (how === "twin" || how === "turned") {
          this.pairs.push({ slot, second: b > 0 });
          if (!b) this.split(open, clock, how);
          break;
        }
        let round = this.rounds.at(-1);
        if (round?.start !== clock) {
          round = { n: this.rounds.length, y: a & 65535, z: a >>> 16, start: clock, end: FOREVER };
          if (this.plan && how === "round") round.z = this.plan.round(round.z, q);
          if (this.plan) round.title = how === "edge" ? "ethernet" : this.plan.title(round.z);
          this.rounds.push(round);
        }
        this.close(open, clock, "forked");
        this.open(slot, round, b, clock, this.plan && (how === "edge" ? { kind: "ethernet", wire: b } : this.plan.guess(round.z, b)));
        break;
      }
      case KIND.STARTED:
        this.open(slot, null, 0, clock);
        break;
      case KIND.REFUTED:
      case KIND.FELL:
        // a lone thread may fail as often as it likes once it has won
        if (!open?.round || open === this.winner || this.plan?.steps(pc)) break;
        this.close(open, clock, "failed");
        Object.assign(open, { why, pc, pins: a & 65535, guard: a >>> 16, cur: b & 4095, q: b >>> 16, heard: tape - this.replay });
        this.ends.push(open);
        if (kind === KIND.FELL) open.round.end = clock;
        break;
      case KIND.CUT:
        this.close(open, clock, "cut");
        break;
      case KIND.STOPPED:
        this.close(open, clock, "stopped");
        break;
      case KIND.ALONE:
        if (!open?.round || this.plan && pc !== this.plan.won) break;
        this.settled = clock;
        if (open === this.winner) break; // a uart winner cuts again after trying slower rates
        this.winner = open;
        open.won = clock;
        open.round.end = clock;
        break;
      case KIND.MARKED:
        if (this.plan && this.quiet(clock)) this.forget();
        this.mark ??= clock;
        this.marked = clock;
        this.replay = tape;
        break;
      case KIND.REWOUND:
        this.replay = tape;
    }
  }

  open(slot, round, copy, clock, guess) {
    this.lanes[slot].push({ slot, round, copy, guess, start: clock, end: FOREVER, how: "" });
  }

  // one guess goes on in two copies, and a uart also tries its wire upside down
  split(life, clock, how) {
    const pairs = this.pairs.splice(0);
    if (!life?.round) return;
    const guess = how === "turned" ? { ...life.guess, inverted: !life.guess.inverted } : life.guess;
    for (const { slot, second } of pairs) if (second) this.open(slot, life.round, life.copy, clock, guess);
  }

  // nothing moved on our four wires since recording began
  quiet(clock) {
    return this.mark === null || !this.wires || this.wires.slice(BIT.uio, BIT.uio + 4).every((w) => w.before(clock) === w.before(this.mark));
  }

  // so nothing before counts
  forget() {
    this.era++;
    this.mark = null;
    this.rounds = [];
    this.ends = [];
    this.lanes = this.lanes.map(() => []);
  }

  close(life, clock, how) {
    if (life) Object.assign(life, { end: clock, how });
  }

  // life of a slot at this clock, or its last one before
  life(slot, clock) {
    let found = null;
    for (const life of this.lanes[slot]) {
      if (life.start > clock) break;
      found = life;
    }
    return found;
  }

  levels(clock) {
    return this.wires?.map((w) => w.level(clock)) ?? [];
  }
}

// copies without a guess, in other programs these end on their first claim
export const spare = (life) => life.guess === null || life.why === WHY.CLAIM && life.copy > 7 && (life.round.y === 7 || life.round.y === 10);
