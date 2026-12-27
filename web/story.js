// turns one finished run into a short film, order and survivors are true and only time is stretched
import { decode, guess } from "./names.js";
import { spare } from "./trace.js";

export const TYPE = 0.7; // seconds until every letter is typed
export const LISTEN = 2; // and until a first round starts
const EARLY = 0.4; // gates start this long before a first round
export const COLUMNS = 2048; // samples of each wire
const LOSING = 2.25; // seconds shared by all rounds without a winner
const MOST = 5; // of those are shown, since light that flashes over 3 times a second can hurt people
const LAST = 1.5; // seconds of a round with a winner
const ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };

export class Story {
  constructor({ trace, result, typed }) {
    this.wave = sample(trace);
    this.typed = new TextDecoder().decode(new Uint8Array(typed));
    const kind = result.verdict?.kind;
    // which words of a winner hold letters, and where in a word their bits are
    this.words = places(result, typed.length);
    this.bits = { first: kind === "i2c" ? 1 : 0, up: kind === "uart", single: kind === "spi" };
    this.bytes = this.words.map((i) => result.got[i] >> this.bits.first & 255);
    this.text = new TextDecoder().decode(new Uint8Array(this.bytes));
    this.found = Boolean(result.verdict);
    this.right = this.found && this.text === this.typed;
    this.keys = [[TYPE, result.began]]; // moments of this film with their chip clocks
    this.play(trace);
    this.typing = this.won + 0.9;
    this.cut = this.typing - 0.1; // from our die to our screen
    this.each = Math.min(0.05, 0.8 / Math.max(1, this.text.length));
    this.done = this.typing + this.each * this.text.length;
    this.end = this.done + 3;
    this.first = LISTEN - EARLY;
    const last = result.at[Math.min(result.at.length, result.got.length) - 1] ?? result.ended;
    this.keys.push([this.won, trace.settled ?? last], [this.typing, result.at[0] ?? last], [this.done, last], [this.end, result.ended]);
    this.keys.reduce((a, b) => (b[1] = Math.max(a[1], b[1]), b)); // time never runs back
  }

  // chip clock at one moment
  clock(t) {
    const { keys } = this, i = Math.min(keys.length - 2, Math.max(0, keys.findLastIndex((k) => k[0] <= t)));
    const [[a, p], [b, q]] = [keys[i], keys[i + 1]];
    return Math.round(p + (q - p) * Math.min(1, Math.max(0, (t - a) / (b - a || 1))));
  }

  // chip clocks for a whole film
  frames(rate) {
    return Uint32Array.from({ length: Math.ceil((this.end - this.first) * rate) }, (_, i) => this.clock(this.first + i / rate));
  }

  play(trace) {
    const { rounds, lanes, winner } = trace;
    const last = winner?.round ?? rounds.at(-1);
    const shown = rounds.slice(0, rounds.indexOf(last) + 1);
    shown.splice(2, Math.max(0, shown.length - 1 - MOST));
    const brief = Math.min(0.6, LOSING / Math.max(1, shown.length - 1));
    let from = LISTEN;
    this.rounds = shown.map((round) => {
      const span = round === last ? LAST : brief;
      const lives = lanes.flat().filter((l) => l.round === round && !spare(l));
      const lost = lives.filter((l) => l !== winner && l.how !== "cut").sort((a, b) => a.end - b.end);
      const ends = new Map(lives.map((l) => [l.slot, from + span]));
      // early ones fall fast, last ones hold on
      this.keys.push([from, round.start]);
      lost.forEach((l, i) => {
        ends.set(l.slot, from + span * (0.28 + 0.6 * ((i + 1) / (lost.length + 1)) ** 1.4));
        this.keys.push([ends.get(l.slot), l.end]);
      });
      if (winner && round === last) ends.set(winner.slot, Infinity);
      const reads = new Map(lives.map((l) => [l.slot, decode(trace, guess(round.y, l.copy), l.heard)]));
      const out = { from, to: from + span, ends, reads };
      from += span;
      return out;
    });
    this.won = from;
    this.slot = winner?.slot ?? -1;
  }

  round(t) {
    return this.rounds.findLast((r) => r.from <= t);
  }

  // light, spark and glory of one slot, each from 0 to 1
  slotAt(slot, t) {
    const round = this.round(t);
    const end = round?.ends.get(slot);
    if (end === undefined) return [0, 0, 0];
    const born = ease((t - round.from - slot * 0.003) / 0.05);
    if (t < end) return [born, 0, slot === this.slot && t >= this.won ? ease((t - this.won) / 0.35) : 0];
    return [0, Math.exp((end - t) * 14), 0];
  }

  // newest letters of one guess, a winner has room for more
  signAt(slot, t) {
    const newest = (list, n, most) => list.slice(Math.max(0, n - most), n);
    if (slot === this.slot && t >= this.won) {
      const n = this.letters(t) || Math.min(this.text.length, 10);
      return newest([...this.text].map((c) => c.charCodeAt(0)), n, 10);
    }
    const round = this.round(t), read = round?.reads.get(slot);
    if (!read) return [];
    const until = Math.min(round.ends.get(slot), round.to);
    const n = Math.ceil(read.length * Math.min(1, (t - round.from) / (until - round.from) * 1.1));
    return n ? newest(read, n, 5) : [63]; // a question mark while it has read nothing
  }

  // how many letters our chip has given back
  letters(t) {
    return Math.min(this.text.length, Math.floor(Math.max(0, t - this.typing) / this.each));
  }

  // how many letters are typed, then how many are on their way
  sent(t) {
    const n = this.typed.length;
    return [Math.min(n, Math.ceil(n * t / TYPE)), Math.min(n, Math.ceil(n * (t - TYPE) / 0.5))].map((v) => Math.max(0, v));
  }
}

// where bytes a visitor typed are among words our chip gave back
function places({ verdict, got }, n) {
  const some = (from, most) => got.slice(from, from + most).map((_, i) => from + i);
  if (!verdict) return [];
  if (verdict.kind === "uart") return some(0, n);
  if (verdict.kind === "i2c") return some(2, n);
  const out = []; // pages of 8 bytes, each behind an enable, a command and an address
  for (let at = 4; out.length < n && at < got.length; at += 2) {
    at += 5;
    const page = some(at, Math.min(8, n - out.length));
    out.push(...page);
    at += page.length;
  }
  return out;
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
