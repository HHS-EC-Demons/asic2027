// turns one finished run into a short film, order and survivors are true and only time is stretched
import { NONE } from "./number.js";

export const DRAWN = 1.2; // seconds until a hand has drawn a number
export const SENT = DRAWN + 0.9; // until all of it is dots, then row after row leaves
export const LANDS = SENT + 4.8; // and until a first dot lands on our open chip
const READING = 3; // seconds from there until all dots are in
const EARLY = 1.2; // gates start this long before a first dot
export const COLUMNS = 2048; // samples of each wire
const RACE = 32; // round in which ten threads compare a drawing with one number each, and one more stays if none fits
export const FLIGHT = 0.65, LANDED = 1.25; // seconds a copy of our drawing flies, and until ten of these lie on ten numbers
const FIRST = 2, HOLD = 0.45; // then a first wrong number falls, and this long after a last one we know our answer
export const TRIP = 1.5, WAIT = 0.14; // seconds our camera takes from our die to our second screen, and light of our answer follows so much later
export const LEAVES = 0.25; // from a first dot of a picture that leaves until its last one has left, or landed
const NEXT = 0.15; // our number lands so much later than our drawing
const ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };
export const part = (t, from, to) => Math.min(1, Math.max(0, (t - from) / (to - from)));
// dots of a picture with 16 on each side move row after row, each row from left to right
export const late = (i) => ((i >> 4) * 0.8 + i % 16 * 0.2) / 15 * LEAVES;

// moments at which n wrong numbers fall, slowly first so everybody sees why each is out, then faster, and a last one keeps us in suspense
function falls(n, all) {
  const out = [FIRST];
  while (out.length < n) out.push(out.at(-1) + (out.length === n - 1 && !all ? 0.65 : Math.max(0.2, 0.5 * 0.84 ** (out.length - 1))));
  return out;
}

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
    this.none = digit === NONE;
    this.found = Boolean(verdict) && digit !== null && this.bytes.length === drawing.bytes.length;
    this.right = this.found && this.bytes.every((byte, i) => byte === drawing.bytes[i]);
    this.looks = looks(this.bytes);
    // light dots in order of their way over one wire, and whoever reads these
    this.lit = this.bytes.flatMap((byte, i) => [0, 1, 2, 3, 4, 5, 6, 7].filter((k) => byte >> 7 - k & 1).map((k) => i * 8 + k));
    this.wire = verdict?.wire ?? verdict?.sda ?? verdict?.data;
    this.slot = trace.winner?.slot ?? -1;
    this.whole = LANDS + READING;
    this.name = this.whole + 0.9;
    this.keys = [[SENT, began]]; // moments of this film with their chip clocks
    this.compare(trace);
    this.leave = this.named + 1.1; // light of both pictures leaves our die
    this.land = this.leave + WAIT + TRIP - 0.1; // and lands on our second screen
    this.done = this.land + NEXT + LEAVES;
    this.end = this.done + 6;
    this.first = LANDS - EARLY;
    const last = at[Math.min(at.length, got.length) - 1] ?? ended;
    this.keys.push([LANDS, at[first] ?? last], [this.whole, last], [this.done, named ?? last], [this.end, ended]);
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

  // when one of our light dots lands
  lands(k) {
    return LANDS + READING * k / Math.max(1, this.lit.length - 1);
  }

  // ten numbers for our drawing, a worse match drops out sooner, and a drawing which is no digit leaves none
  compare({ rounds, lanes }) {
    const round = rounds.find((r) => r.y === RACE), lives = lanes.flat().filter((l) => l.round === round && round).sort((a, b) => a.end - b.end);
    const best = lives.at(-1), digits = lives.filter((l) => l.copy < NONE), wrong = digits.filter((l) => l !== best), at = falls(wrong.length, best?.copy === NONE);
    this.named = this.name + at.at(-1) + HOLD;
    if (round) this.keys.push([this.name, round.start], [this.named + 0.1, best.end]);
    this.race = new Map(digits.map((l) => [l.slot, { digit: l.copy, end: l === best ? Infinity : this.name + at[wrong.indexOf(l)] }]));
    for (const l of wrong) this.keys.push([this.race.get(l.slot).end, l.end]);
    this.slams = new Map([...this.race.values()].map(({ digit, end }) => [digit, end])); // when each number hits our floor
  }

  // what our second screen shows, first our drawing and then its number, with seconds since each began to land
  answer(t) {
    return [this.bytes, t - this.land, this.digit, t - this.land - NEXT];
  }

  // when a dot leaves our die, and when it lands, our number comes next
  trip(i, next) {
    return [this.leave + late(i), this.land + late(i) + (next ? NEXT : 0)];
  }

  // light, spark and glory of one slot, each from 0 to 1, whoever reads our drawing has all light until ten numbers come
  slotAt(slot, t) {
    if (t < this.name) {
      const on = Number(slot === this.slot);
      return [on * ease(part(t, LANDS - 0.2, LANDS)), 0, on * (ease(part(t, LANDS, LANDS + 0.6)) - ease(part(t, this.name - 0.6, this.name)))];
    }
    const end = this.race.get(slot)?.end;
    if (end === undefined) return [0, 0, 0];
    return t < end ? [ease((t - this.name - slot * 0.03) / 0.15), 0, 0] : [0, Math.exp((end - t) * 7), 0];
  }
}

// bytes worth a close look, each has light and dark dots and all come from different rows
function looks(bytes) {
  const ones = (byte) => byte.toString(2).replaceAll("0", "").length;
  const mixed = [...bytes.keys()].filter((i) => ones(bytes[i]) > 1 && ones(bytes[i]) < 7), step = Math.max(1, mixed.length / 6);
  const some = Array.from({ length: Math.min(6, mixed.length) }, (_, k) => mixed[Math.floor((k + 0.5) * step)]);
  return some.length ? some : [...bytes.keys()].slice(0, 6);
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
