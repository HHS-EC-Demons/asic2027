// two strangers talk in a language, and our chip only listens
import { Ear } from "./ear.js";
import { about } from "./pair.js";
import { Strangers } from "./strangers.js";

const MESSAGES = 40, FEWEST = 12;
const MOST = 8e6; // clocks somebody can wait for, 40 s on a laptop
const FIRST = 30000; // clocks until these strangers begin, since our chip has to load its program
const PART = 60000; // clocks between two looks of our page

// all levels and who drives each wire, as trace.js wants these
function* moves(side, changes) {
  const holds = side.holds.map(([at, who, wires]) => [Math.floor(at) + 1, who, wires]).sort((a, b) => a[0] - b[0]), drive = [0, 0];
  let level = side.idle, next = 0;
  for (const [clock, levels] of [...changes, [Infinity]]) {
    for (; next < holds.length && holds[next][0] < clock; next++) {
      const [at, who, wires] = holds[next];
      drive[who] = wires;
      yield [at, level | drive[0] << 8 | drive[1] << 16];
    }
    if (levels !== undefined) yield [clock, (level = levels) | drive[0] << 8 | drive[1] << 16];
  }
}

// source is learn/ear.s, and gives back words of our chip's tape, all a learner gets, and how slow a first stranger's clock runs
export async function listen(core, { text, seed = 1, source }, tell, pause) {
  let side = new Strangers(text, seed), changes = side.talk(MESSAGES, FIRST);
  const long = side.turns.at(-1).end / MOST;
  if (MESSAGES / long < FEWEST) throw new Error(`Listening would take too long here. Take a rate of ${Math.ceil(side.s.rate * long * FEWEST / MESSAGES / 1000) * 1000} or more, then press Run`);
  if (long > 1) {
    side = new Strangers(text, seed);
    changes = side.talk(Math.floor(MESSAGES / long), FIRST);
  }
  const ear = new Ear(core, source), last = Math.ceil(side.turns.at(-1).end) + PART;
  tell({ sheet: about(side.s), messages: side.turns.length });
  const all = moves(side, changes), wires = [0, side.idle];
  let move = all.next().value, change = 0, turn = 0;
  for (let clock = 0; clock < last;) {
    clock = Math.min(clock + PART, last);
    for (; change < changes.length && changes[change][0] <= clock; change++) ear.hear(...changes[change]);
    ear.hear(clock, changes[change - 1]?.[1] ?? side.idle);
    for (; move && move[0] <= clock; move = all.next().value) wires.push(...move);
    for (; turn < side.turns.length && side.turns[turn].end <= clock; turn++) tell({ turn: side.turns[turn] });
    tell({ trace: { wires: Uint32Array.from(wires.splice(0)) }, clock, from: FIRST });
    await pause?.();
  }
  return { lines: ear.end(), of: changes.length, scale: 1 + side.slow };
}
