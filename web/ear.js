// a third chip on wires of two others, it only listens, and its host reads our tape while both talk, as learn/bench.cpp does
import { assemble } from "./asm.js";
import { Sim } from "./sim.js";

const FULL = 512, CHUNK = 64, OFTEN = 64, BEAT = 100000; // words of a tape, words in one read, words between two marks, clocks of silence
const READ = 192, STATUS = 1424, TOKEN = 216; // clocks one word, a look and a token take

// do we get all words we have not read yet, if our tape goes on from here
function kept(unread, fast) {
  const wait = TOKEN + 2 * STATUS, each = READ + STATUS / CHUNK;
  return !unread || ((unread + (Math.min(unread, CHUNK) * each + wait) * fast < FULL - 1) && ((unread * each + wait) * fast < FULL - 1 - CHUNK));
}

export class Ear {
  // source is learn/ear.s
  constructor(core, source) {
    this.sim = new Sim(core);
    this.lines = []; // words without a hole, a new line starts where some got lost
    this.fast = 0; // most changes in a clock so far
    this.over = this.done = false;
    this.sim.start(this.host(assemble(source, "ear.s")));
  }

  // other chips made these levels at this clock
  hear(clock, levels) {
    this.sim.run(clock - this.sim.clock);
    this.sim.levels = this.sim.levels & ~255 | levels;
    this.sim.send();
  }

  // nobody talks any more
  end() {
    for (this.over = true; !this.done;) this.sim.run(1000);
    return this.lines.map((words) => words.map((w) => w.toString(16).padStart(4, "0")).join(" "));
  }

  *host(prog) {
    yield* this.sim.load(prog);
    yield* this.sim.go();
    while (!this.over) {
      const words = [];
      this.lines.push(words); // in view while it grows
      yield* this.line(words);
    }
    this.done = true;
  }

  *look() {
    const state = yield* this.sim.status();
    return { full: state[3] >> 1 & 1, head: state[6] & FULL - 1 }; // full once a mark is 511 changes old
  }

  // a word marks this moment, and a 1 puts a pair of words on tape before it
  *token(pair) {
    yield* this.sim.push(0, [pair]);
  }

  *begin() {
    while ((yield* this.sim.pull(1)) !== null);
    yield* this.token(1);
  }

  // words of a tape, which starts again at its end
  *tape(at, n, to) {
    for (let some; n > 0; at += some, n -= some) {
      const from = at & FULL - 1;
      some = Math.min(n, FULL - from);
      to.push(...yield* this.sim.frame(3, { addr: 0x200 + from, read: some }));
    }
  }

  // one line starts in a pause and ends where a tape was full
  *line(out) {
    const now = () => this.sim.clock;
    yield* this.begin();
    let s = yield* this.look();
    while (!this.over) { // wires have to rest between two looks
      let t = yield* this.look();
      if (t.full) {
        yield* this.begin();
        t = yield* this.look();
      } else if (t.head === s.head) {
        yield* this.token(0);
        s = yield* this.look();
        if (!s.full && s.head === t.head) break;
        continue;
      }
      s = t;
    }
    const fresh = [], zero = s.head; // fresh words may turn out to be written over
    let head = 0, got = 0, mark = 0, seen = now(), quiet = seen; // words from here on
    yield* this.tape(zero + FULL - 1, 1, out);
    while (!this.over) {
      s = yield* this.look();
      let next = s.full ? mark + FULL : head;
      next += s.head - zero - next & FULL - 1;
      this.fast = Math.max(this.fast, (next - head) / (now() - seen));
      head = next;
      seen = now();
      if (got - fresh.length < head - FULL) return;
      out.push(...fresh.splice(0));
      let unread = head - got;
      if (s.full) { // nothing gets lost any more
        for (let n; unread <= FULL && got < head - 1; got += n) yield* this.tape(zero + got, n = Math.min(CHUNK, head - 1 - got), out);
        return;
      }
      if (head - mark > OFTEN) {
        if (head - mark + 3 * TOKEN * this.fast < FULL - 9) {
          if (kept(unread, 1.1 * this.fast)) {
            yield* this.token(0);
            mark = head;
          }
        } else if (!unread) return; // our tape may stop before a mark gets there, so a new line starts in this pause
      }
      if (unread) {
        unread = Math.min(unread, CHUNK);
        yield* this.tape(zero + got, unread, fresh);
        got += unread;
        quiet = now();
      } else if (now() - quiet > BEAT) {
        yield* this.token(1);
        mark = got;
        quiet = now();
      }
    }
    out.push(...fresh);
  }
}
