// reads words of our recorder into level changes of four wires, a new line starts where it lost some, a port of learn/tape.py
//
// bits 15 to 12 of a word are levels, bits 10 to 0 are clocks since a word before, times 64 if bit 11 is set
import { bisect, range, sorted } from "./python.js";

const AWAY = 15; // levels of ui0 to ui3, a pair of words for a look there and back marks a place
const BACK = 5; // clocks such a look takes at most
const APART = 1 << 20; // clocks between two lines, nobody knows how many
export const WIRES = 4;
export const FULL = 511; // changes a tape holds
const READ = 214; // clocks a host takes for a word, with a look now and then
const LATE = 3000; // clocks until a host sets a mark and looks again

const clock = (edge) => edge[0];

// how many edges come before a clock, or also those right at it
export const before = (edges, at, equal = false) => bisect(edges, at, equal, clock);

// a time without a hole, each wire is a list of clocks and levels, first of these is how it was at start
class Window {
  constructor(start, levels) {
    this.start = this.end = start;
    this.clocks = []; // of each word
    this.wires = range(0, WIRES).map((i) => [[start, levels >> i & 1]]);
  }

  put(clock, levels) {
    this.clocks.push(clock);
    this.wires.forEach((wire, i) => {
      if ((levels >> i & 1) !== wire.at(-1)[1]) wire.push([clock, levels >> i & 1]);
    });
  }

  // how often a wire moves in this time
  changes(wire, start, end) {
    return before(this.wires[wire], end) - before(this.wires[wire], start);
  }
}

// levels and clocks, a long time is known to 64 clocks only
function split(word) {
  const clocks = word & 0x7ff;
  return [word >> 12, word & 0x800 ? clocks * 64 + 32 : clocks];
}

export function windows(lines) {
  const out = [];
  let now = 0;
  for (const line of lines) {
    const words = line.split(/\s+/).filter(Boolean).map((w) => split(parseInt(w, 16)));
    if (words.length < 3) continue;
    now += APART;
    const w = new Window(now, words[0][0]);
    for (let i = 1; i < words.length - 1; i++) { // a last word may belong to such a look
      let [levels, clocks] = words[i];
      now += clocks;
      if (levels === AWAY && words[i + 1][1] < BACK && words[i + 1][0] === words[i - 1][0]) {
        [levels, clocks] = words[++i];
        now += clocks;
      }
      w.put(now, levels);
    }
    w.end = now;
    out.push(w);
  }
  return out;
}

// how many changes in a row we hear at this pace, or null if there is no limit
//
// a host reads while our tape goes on, and lets it stop once too many words wait
export function whole(windows) {
  const paces = sorted(windows.flatMap((w) => range(64, w.clocks.length, 64).map((i) => w.clocks[i] - w.clocks[i - 64])));
  if (windows.length < 2 || !paces.length) return null;
  const pace = paces[Math.floor(paces.length / 4)] / 64;
  if (pace >= READ) return null;
  const wait = Math.max(0, ((FULL - 64) * pace / 1.1 - LATE) / READ);
  return FULL + wait / (1 - pace / READ);
}
