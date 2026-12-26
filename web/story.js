// turns one finished run into a short film, order and survivors are true and only time is stretched
import { spare } from "./trace.js";

export const LISTEN = 2.6; // seconds of recording before a first round
export const COLUMNS = 2048; // samples of each wire
const LOSING = 5; // seconds shared by all rounds without a winner
const WORDS = { i2c: "I2C", spi: "SPI", uart: "UART" };
const kind = (y) => (y === 0 ? "i2c" : y < 5 ? "spi" : "uart");
const ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };

export class Story {
  constructor({ trace, result, typed }) {
    this.wave = sample(trace);
    this.verdict = result.verdict && WORDS[result.verdict.kind];
    const got = message(result, typed);
    this.text = this.verdict ? new TextDecoder().decode(new Uint8Array(got)) : "";
    this.right = Boolean(this.verdict) && got.length === typed.length && got.every((b, i) => b === typed[i]);
    this.play(trace);
    this.typing = this.won + 2.2;
    this.each = Math.min(0.09, 2 / Math.max(1, this.text.length));
    this.done = this.typing + this.each * this.text.length;
    this.end = this.done + 4;
  }

  play({ rounds, lanes, winner }) {
    const last = winner?.round ?? rounds.at(-1);
    const shown = rounds.slice(0, rounds.indexOf(last) + 1);
    const brief = Math.min(1.2, LOSING / Math.max(1, shown.length - 1));
    let from = LISTEN;
    this.rounds = shown.map((round) => {
      const span = round === last ? 3 : brief;
      const lives = lanes.flat().filter((l) => l.round === round && !spare(l));
      const lost = lives.filter((l) => l !== winner && l.how !== "cut").sort((a, b) => a.end - b.end);
      const ends = new Map(lives.map((l) => [l.slot, from + span]));
      // early ones fall fast, last ones hold on
      lost.forEach((l, i) => ends.set(l.slot, from + 0.25 + (span - 0.4) * ((i + 1) / (lost.length + 1)) ** 1.5));
      if (winner && round === last) ends.set(winner.slot, Infinity);
      const out = { word: WORDS[kind(round.y)], from, to: from + span, ends };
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
    const born = ease((t - round.from - slot * 0.008) / 0.16);
    if (t < end) return [born, 0, slot === this.slot && t >= this.won ? ease((t - this.won) / 0.8) : 0];
    return [0, Math.exp((end - t) * 5), 0];
  }

  // what a visitor reads now
  words(t) {
    if (t < LISTEN) return { word: "", text: "", sure: false };
    if (t < this.won) return { word: `${this.round(t).word}?`, text: "", sure: false };
    if (!this.verdict) return { word: "No match", text: "", sure: true };
    const n = Math.floor(Math.max(0, t - this.typing) / this.each);
    return { word: this.verdict, text: this.text.slice(0, n), sure: true };
  }
}

// bytes a visitor typed, taken from words our chip gave back
function message({ verdict, got }, typed) {
  if (!verdict) return [];
  const n = typed.length;
  if (verdict.kind === "uart") return got.slice(0, n).map((w) => w & 255);
  if (verdict.kind === "i2c") return got.slice(2, 2 + n).map((w) => w >> 1 & 255);
  const out = []; // pages of 8 bytes, each behind an enable, a command and an address
  for (let at = 4; out.length < n && at < got.length; at += 2) {
    at += 5;
    const page = got.slice(at, at + Math.min(8, n - out.length));
    out.push(...page.map((w) => w & 255));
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
