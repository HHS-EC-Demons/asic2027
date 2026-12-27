// turns one finished run into a short film, order and survivors are true and only time is stretched
import { guess, view } from "./names.js";
import { spare } from "./trace.js";

export const DRAWN = 1.2; // seconds until a hand has drawn a number
export const SENT = DRAWN + 0.9; // until all of it is dots, then row after row leaves
export const LISTEN = SENT + 2.6; // and until a first round starts
const EARLY = 0.4; // gates start this long before a first round
export const COLUMNS = 2048; // samples of each wire
const LOSING = 3; // seconds shared by all rounds without a winner
const BRIEF = 0.8; // most of these for one round
const MOST = 5; // rounds of those are shown, since light that flashes over 3 times a second can hurt people
const LAST = 2.4; // least seconds of a round with a winner
const GUESSING = 3.8; // and of all rounds
const RACE = 32; // round in which ten threads compare a drawing with one number each
const NAMING = 3.2; // seconds of this race
const ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };
export const part = (t, from, to) => Math.min(1, Math.max(0, (t - from) / (to - from)));

export class Story {
  constructor({ trace, result, drawing }) {
    const { verdict, got, first, digit, named, at, began, ended } = result, kind = verdict?.kind;
    this.drawing = drawing;
    this.wave = sample(trace);
    // which words of a winner hold our dots, and where in a word their bits are
    this.words = drawing.bytes.length ? Array.from(drawing.bytes, (_, i) => first + i).filter((i) => i < got.length) : [];
    this.bits = { first: kind === "i2c" ? 1 : 0, up: kind === "uart", single: kind === "spi" };
    this.bytes = this.words.map((i) => got[i] >> this.bits.first & 255);
    this.digit = digit;
    this.found = Boolean(verdict) && digit !== null && this.bytes.length === drawing.bytes.length;
    this.right = this.found && this.bytes.every((byte, i) => byte === drawing.bytes[i]);
    this.looks = looks(this.bytes);
    this.keys = [[SENT, began]]; // moments of this film with their chip clocks
    this.play(trace);
    Object.assign(this, { reads: this.won + 0.6, whole: this.won + 2.6 }); // our winner reads all dots once more
    this.name = this.whole + 1.1;
    this.compare(trace);
    this.cut = this.named + 1.1; // from our die to our second screen
    this.done = this.cut + 0.9; // its number is there
    this.end = this.done + 6;
    this.first = LISTEN - EARLY;
    const last = at[Math.min(at.length, got.length) - 1] ?? ended;
    this.keys.push([this.won, trace.settled ?? last], [this.reads, at[first] ?? last], [this.whole, last], [this.done, named ?? last], [this.end, ended]);
    this.keys.sort((a, b) => a[0] - b[0]).reduce((a, b) => (b[1] = Math.max(a[1], b[1]), b)); // time never runs back
  }

  // chip clock at one moment
  clock(t) {
    const { keys } = this, i = Math.min(keys.length - 2, Math.max(0, keys.findLastIndex((k) => k[0] <= t)));
    const [[a, p], [b, q]] = [keys[i], keys[i + 1]];
    return Math.round(p + (q - p) * part(t, a, b === a ? a + 1 : b));
  }

  // chip clocks for a whole film
  frames(rate) {
    return Uint32Array.from({ length: Math.ceil((this.end - this.first) * rate) }, (_, i) => this.clock(this.first + i / rate));
  }

  // twelve guesses for each round, wrong ones drop out
  play(trace) {
    const { lanes, winner } = trace, rounds = trace.rounds.filter((r) => r.y < RACE), last = winner?.round ?? rounds.at(-1);
    const shown = rounds.slice(0, rounds.indexOf(last) + 1), from = busy(trace);
    shown.splice(2, Math.max(0, shown.length - 1 - MOST));
    const brief = Math.min(BRIEF, LOSING / Math.max(1, shown.length - 1)), long = Math.max(LAST, GUESSING - brief * (shown.length - 1));
    let start = LISTEN;
    this.rounds = shown.map((round) => {
      const span = round === last ? long : brief;
      const lives = lanes.flat().filter((l) => l.round === round && !spare(l));
      const lost = lives.filter((l) => l !== winner && l.how !== "cut").sort((a, b) => a.end - b.end);
      const ends = new Map(lives.map((l) => [l.slot, start + span]));
      // early ones fall fast, last ones hold on
      this.keys.push([start, round.start]);
      lost.forEach((l, i) => {
        ends.set(l.slot, start + span * (0.36 + 0.56 * ((i + 1) / (lost.length + 1)) ** 1.3));
        this.keys.push([ends.get(l.slot), l.end]);
      });
      if (winner && round === last) ends.set(winner.slot, Infinity);
      const views = new Map(lives.map((l) => [l.slot, l === winner ? this.bytes : view(trace, guess(round.y, l.copy), from)]));
      const out = { from: start, full: start + span * 0.32, to: start + span, ends, views };
      start += span;
      return out;
    });
    this.won = start;
    this.slot = winner?.slot ?? -1;
  }

  // ten numbers for our drawing, a worse match drops out sooner
  compare({ rounds, lanes }) {
    const round = rounds.find((r) => r.y === RACE), lives = lanes.flat().filter((l) => l.round === round && round).sort((a, b) => a.end - b.end);
    this.named = this.name + NAMING;
    if (round) this.keys.push([this.name, round.start]);
    this.last = lives.at(-1)?.slot ?? -1; // slot of whoever names our drawing
    this.race = new Map(lives.map((l, i) => {
      const last = i === lives.length - 1, end = this.name + NAMING * (0.3 + 0.7 * (i + 1) / Math.max(1, lives.length - 1));
      this.keys.push([last ? this.named + 0.1 : end, l.end]);
      return [l.slot, { digit: l.copy, end: last ? Infinity : end }];
    }));
  }

  round(t) {
    return this.rounds.findLast((r) => r.from <= t);
  }

  // what our second screen shows, first our drawing and then its number
  answer(t) {
    return [this.bytes, Math.floor(32 * part(t, this.cut - 0.2, this.cut + 0.5)), t >= this.done ? this.digit : null];
  }

  // light, spark and glory of one slot, each from 0 to 1
  slotAt(slot, t) {
    const race = t >= this.name, round = race ? null : this.round(t), end = race ? this.race.get(slot)?.end : round?.ends.get(slot);
    if (end === undefined) return [0, 0, 0];
    const born = race ? slot === this.slot ? 1 : ease((t - this.name - slot * 0.03) / 0.15) : ease((t - round.from - slot * 0.003) / 0.05);
    if (t >= end) return [0, Math.exp((end - t) * 7), 0];
    return [born, 0, slot === this.slot && !race ? ease(part(t, this.won, this.won + 0.6)) - ease(part(t, this.name - 0.6, this.name)) : 0];
  }

  // what a sign of one guess shows, a number or some rows of a drawing
  signAt(slot, t) {
    if (t >= this.name) return { digit: this.race.get(slot)?.digit };
    if (slot === this.slot && t >= this.won) return { bytes: this.bytes, rows: t < this.won + 0.4 ? 16 : Math.floor(16 * part(t, this.reads, this.whole)) };
    const round = this.round(t);
    return { bytes: round?.views.get(slot), rows: round ? Math.ceil(16 * part(t, round.from, round.full)) : 0 };
  }
}

// bytes worth a close look, each has light and dark dots and all come from different rows
function looks(bytes) {
  const ones = (byte) => byte.toString(2).replaceAll("0", "").length;
  const mixed = [...bytes.keys()].filter((i) => ones(bytes[i]) > 1 && ones(bytes[i]) < 7), step = Math.max(1, mixed.length / 6);
  const some = Array.from({ length: Math.min(6, mixed.length) }, (_, k) => mixed[Math.floor((k + 0.5) * step)]);
  return some.length ? some : [...bytes.keys()].slice(0, 6);
}

// clock from which wires carry our drawing, words before it take less than a third
function busy(trace) {
  const four = trace.wires.slice(0, 4), { at, n } = four.reduce((a, b) => (b.n > a.n ? b : a)), from = four.length ? trace.mark ?? 0 : 0;
  const i = [...at.subarray(0, n)].findIndex((clock) => clock >= from);
  return at[i + Math.round((n - i) * 0.28)] ?? from;
}

// levels of four wires, 4 columns for each shortest pulse
export function sample(trace) {
  const from = trace.mark ?? 0;
  let unit = Infinity, first = Infinity, last = 0;
  for (const { at, n } of trace.wires.slice(0, 4)) {
    for (let i = 0; i < n; i++) {
      if (at[i] < from) continue;
      first = Math.min(first, at[i]);
      last = Math.max(last, at[i]);
      if (i && at[i - 1] >= from && at[i] - at[i - 1] > 6) unit = Math.min(unit, at[i] - at[i - 1]);
    }
  }
  if (!Number.isFinite(unit)) return { data: new Uint8Array(COLUMNS * 4).fill(255), columns: 64 };
  const step = unit / 4;
  const columns = Math.round(Math.min(COLUMNS, Math.max(96, (last - first) / step + 48)));
  const data = new Uint8Array(COLUMNS * 4);
  for (let w = 0; w < 4; w++) {
    for (let i = 0; i < columns; i++) data[w * COLUMNS + i] = trace.wires[w].level(first + (i - 24) * step) * 255;
  }
  return { data, columns };
}
