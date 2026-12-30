// writes a description of a protocol from a recording of two sides which talk, a port of learn/learn.py
//
// learn takes lines of hex words from our recorder, returns lines of docs/describe.md, or throws Unknown which tells what stays open
import { Mistake, Sheet } from "../describe/describe.js";
import * as wire from "./bits.js";
import { Clocked, splits } from "./clocked.js";
import { Item } from "./cut.js";
import { Loose, lengths } from "./ends.js";
import { ALL, ALWAYS, CRCS, explain, oneAnswer, SUMS, TURNED } from "./frame.js";
import * as levels from "./levels.js";
import { answers, inside, limits, rests, ROLES } from "./ours.js";
import { copy, count as ones, first, full, least as lowest, mod, most as highestOf, order, range, round, same as equal, sorted, sum } from "./python.js";
import * as rule from "./rule.js";
import { before as ahead, whole, windows } from "./tape.js";
import { characters, halves, pulses, Timed } from "./timed.js";
import { SEEN } from "./turned.js";
import { again, chains, framed, Numbers, shares } from "./turns.js";
import { Roles } from "./wires.js";

const { columns, counted, number, stills, Unknown, WIDE } = rule;
export { Unknown };

const MOST = 7; // bits our chip counts in front of a stuffed one
const ENOUGH = 400; // exchanges which tell all rules
const CHANCE = 45; // no check fits so many bits by chance

const { abs, floor, max, min, sqrt } = Math;
const flipped = (bits) => bits.replace(/./g, (b) => 1 - b);
const leading = (bits, b) => bits.length - (b ? bits.replace(new RegExp(`^${b}+`), "") : bits).length; // how many of these start it
const longs = (rows) => rows.map((r) => r.length);
const distinct = (rows) => new Set(rows).size;
const kindOf = (way) => way.code[0].split(" ", 1)[0];

function withClock(roles) {
  const talk = new Clocked(roles), best = new Map(), unsure = new Map(); // one with an answer and one without, and such without a check for longer requests
  let why = null, tries = [], one = null, room = whole(roles.windows);
  room &&= room / 2.5; // two edges of a clock, and data moves at every other bit
  for (const low of [false, true]) {
    try {
      tries.push(...[...splits(talk, low)].map((x) => [low, ...x]));
    } catch (e) {
      if (!(e instanceof Unknown)) throw e;
      why ??= e;
    }
  }
  const sure = new Map(tries.map((t) => [t, t[2] && talk.late.length ? talk.driven(t[1], t[3]) : 0])), most = max(0, ...sure.values());
  let gone = [];
  if (most > 20) { // another side moves this wire for sure, and nearly tells from where on
    gone = tries.filter((t) => sure.get(t) <= most - 15);
    tries = tries.filter((t) => sure.get(t) > most - 15);
  }
  const longer = []; // last bits of a request may look like a line which waits
  for (const [low, asks, says, after, ones] of tries) {
    for (let n = 1; n <= min(ones, 16); n++) longer.push([low, asks.map((q) => q + (roles.data.length === 2 ? q.at(-1) : "1").repeat(n)), says, after - n, ones - n]);
  }
  longer.forEach((t, i) => sure.set(t, gone[i] ? sure.get(gone[i]) : 0)); // python puts these where tries it dropped were in memory, so odds of those count for these
  for (const [level, some, words] of [[CRCS, tries, ALWAYS], [SUMS, tries, ALWAYS], [SUMS, longer, [null]], [SUMS, longer, [0, 1]],
    [TURNED, tries, ALWAYS], [TURNED, longer, ALWAYS]]) { // a crc is quick to find, a parity takes long
    for (const t of some) {
      const [low, asks, says, after, ones] = t;
      if ((level === TURNED || some === longer) && asks.length < 12) continue;
      if (level === TURNED && some === longer && distinct(asks) > 16) break; // last bits of a crc would move
      let found;
      try {
        found = explain(asks, says, low, { ones, words, level, room, budget: some === longer ? floor(ALL / 4) : ALL });
      } catch (e) {
        if (!(e instanceof Unknown)) throw e;
        why ??= e;
        continue;
      }
      const keep = some === longer && !(found.sure || found.send.includes("check") && found.proof > CHANCE) ? unsure : best, late = sure.get(t), good = Boolean(says);
      let rank = [...found.rank, 0];
      if (says) { // a rest tells two frames, but a last word of a check may look like one
        const lone = distinct(asks) === 1 || found.send.includes("check") && !found.reply.includes("check");
        rank = [...found.rank, equal(says, asks) ? -999 : (lone ? 3.1 : 1) - 0.7 * after - late + 9 * found.oddSum];
      }
      if (!keep.has(good) || order(rank, keep.get(good)[0]) < 0) {
        const behind = says && min(...says.map((r) => r.length - leading(r, "1"))), quiet = says ? after + min(...says.map((r) => leading(r, "1"))) : 0;
        keep.set(good, [rank, found, after - found.moved, late, quiet, behind, new Set(asks.map((q) => q.at(-1)))]);
      }
      if (some === longer && keep === best && !found.half) break; // no other length has a check too
    }
    if (!best.size) continue;
    const two = best.has(true) && (!best.has(false) || likelier(...best.get(true), ...best.get(false)));
    one = best.get(two);
    const [, found, , late, quiet] = one;
    if (found.weak || level === CRCS && found.turns || some === tries && found.half) continue; // a sum may explain more, and its last bits may look like a line which waits
    if (found.sure || found.proven || found.done && !(two && late + 0.7 * max(quiet - 3, 0) < -2)) break;
  }
  one ??= unsure.get(true) ?? unsure.get(false);
  if (!one) throw why ?? new Unknown("no request and answer fit");
  const [, found, after, , , , ends] = one, two = roles.data.length === 2, ask = first(roles.data, (d) => !two || d !== talk.back);
  const out = [names(roles, ask), `code    clock ${talk.early ? "first" : "second"}`, `rest    ${talk.rest ? "high" : "low"}`, ...talk.numbers()];

  function* texts() {
    for (const one of found.forms(1)) {
      for (const [more, early] of still(one, after, two, ends)) {
        yield fitted((high) => written([...out, ...held(one.lines(), more, early, after, two ? sorted(ends).at(-1) : "1")], high), found.heard);
      }
      yield fitted((high) => written([...out, ...one.lines().map((x) => x.replace("{after}", after))], high), found.heard);
    }
  }
  return firstTaken(texts(), highest(found.lines().join("\n")))[0];
}

// how many bits of a wait may be last ones of a request and first ones of an answer, as a wire which holds or rests looks alike
//
// a wire for both directions rests for a bit at least
function still(one, after, two, ends) {
  const { send, reply } = one;
  if (!reply.length) return [];
  const constant = (x) => x !== "check" && x.value !== null, fixed = [send.at(-1), reply[0]].map(constant), free = !reply.includes("check");
  if (one.odd !== null) { // a field with two more ones has this same parity, and one more field needs a parity like its bits
    const early = free && fixed[1] ? floor(min(after - !two, 4, WIDE - reply[0].bits) / 2) * 2 : 0, level = Number(sorted(ends).at(-1));
    const n = two && ends.size === 1 ? [3, 2, 1].find((n) => (n * level + one.odd) % 2 === level) : undefined;
    const more = n !== undefined && n + 1 <= after ? n + 1 : 0;
    return [[more, min(early, floor((after - more) / 2) * 2)], [0, early]].filter((w) => w[0] || w[1]);
  }
  let room, more;
  if (two) [room, more] = [after, ends.size === 1 ? min(after, 4) : 0];
  else {
    room = after - 1;
    more = send.includes("check") ? 0 : min(fixed[0] && !fixed[1] ? room : floor((fixed[1] && !fixed[0] ? room : room + 1) / 2), 4);
  }
  const most = reply.every(constant) ? WIDE : 4; // a check of an answer which never changes may be full of ones
  return [...new Set([most, 4, 0].map((n) => (free ? min(room - more, n) : 0)))].filter((early) => more || early).map((early) => [more, early]);
}

// so many ones as a number, python stops if these are fewer than none
function filled(n) {
  if (n < 0) throw new Error("fewer bits than none");
  return 2 ** n - 1;
}

// a request with its last level more bits longer and an answer with ones early bits before, as some of these may belong to a frame
function held(lines, more, early, after, level) {
  const odd = lines.some((x) => x.startsWith("parity"));
  return lines.map((x) => {
    x = x.replace("{after}", after - more - early);
    if (x.startsWith("send") && more) x += ` fix0:${more - odd}=${Number(level) * filled(more - odd)}`;
    if (!x.startsWith("reply") || !early) return x;
    if (odd) return x.replace(/(fix\d+):(\d+)=(\d+)/, (_, name, bits, value) => wider(name, Number(bits), Number(value), early, lines.includes("order   low")));
    return x.replace(/after \d+/g, (was) => `${was} ones:${early}=${filled(early)}`);
  });
}

// a constant field with ones in front
const wider = (name, bits, value, ones, low) => `${name}:${bits + ones}=${low ? value * 2 ** ones + filled(ones) : value + filled(ones) * 2 ** bits}`;

// is a line with an answer likelier than one without, where bits nobody explains and times of a shared wire count alike
//
// many ones in a row are a rest and no constant, quiet tells how many, unless a check explains these with bits behind
function likelier(rank, found, _moved, late, quiet, behind, _ends, other, alone) {
  const told = alone.send.includes("check") && behind < Number(alone.check.split(" ")[1]);
  const bits = alone.free - found.free + 1.44 * late + (told ? 0 : max(quiet - 3, 0));
  return abs(bits) > 3 ? bits > 0 : order(told ? rank.slice(0, 2) : rank, told ? other.slice(0, 2) : other) < 0;
}

// a description which our compiler takes for both roles, or else for one, and what it cannot do
function fitted(write, heard, times = null) {
  const start = { ...times };
  let limit = "";
  for (const roles of [ROLES, ...ROLES.map((role) => [role])]) {
    if (times) Object.assign(times, start);
    const [text, stop] = suited(write, heard, times, roles);
    limit ||= stop;
    if (!stop) return [text, limit];
  }
  return [write(null), limit];
}

// a description which our compiler takes, with fewer words, a later answer or a better clock if it has to be, and what it cannot do
//
// write gives lines for a highest count, heard is a lowest and a highest one
function suited(write, heard, times, roles) {
  const count = /count:\d+=(\d+)\.\.(\d+)/.exec(write(null)), start = { ...times };
  let top = null, least = null, best = null;

  const said = () => (least === null ? write(top) : write(top).replace(/(count:\d+=)\d+/g, (_, name) => name + least));

  const why = () => {
    const text = said(), stop = limits(text).find(([role]) => roles.includes(role))?.[1] ?? "";
    return !stop && times?.late && roles.includes("device") && answers(text) > times.last ? "a device answers too late" : stop;
  };

  // goes back to what was heard step by step, until our compiler takes these times, returns what it still cannot do
  const tuned = () => {
    for (;;) {
      const stop = why();
      if (!stop || !times || stop.startsWith("too long")) return stop;
      if (/is \d{3,} clocks behind/.test(stop)) { // only a better clock may help so much
        if (times.error === times.least) return stop;
        times.error = times.least;
      } else if (stop.includes("answers too late")) times.late--;
      else if (stop.includes("an answer may come") && times.error > times.least) times.error = times.least;
      else if (stop.includes("an answer may come") && times.soon < times.first) times.soon++;
      else if (times.error > times.least) times.error = max(times.least, times.error - 0.2);
      else if (times.late && times.late > times.last) times.late--;
      else return stop;
    }
  };

  const fair = () => {
    const text = said();
    return times.fair(rests(text, "controller") || times.gap, rests(text) || 0);
  };

  for (const few of count && Number(count[1]) < heard[0] ? [null, heard[0]] : [null]) { // our compiler may take more words if a frame without any never comes
    if (times) Object.assign(times, start);
    [top, least] = [null, few];
    let stop = tuned();
    if (stop && count) {
      let low = heard[1], high = Number(count[2]);
      top = low;
      stop = tuned();
      while (!stop && high - low > max(1, floor(low / 8))) { // long frames take our compiler long
        const before = { ...times };
        top = floor((low + high) / 2);
        if (tuned()) {
          high = top;
          if (times) Object.assign(times, before);
        } else low = top;
      }
      top = low;
    }
    while (!stop && times && roles.length === 2 && times.gap - 1 > inside(said())) { // a shorter gap as long as this suits both better
      const now = fair();
      times.gap--;
      if (now > 0.9999 || why() || fair() <= now || times.late && answers(said()) > times.safe) {
        times.gap++;
        break;
      }
    }
    const rank = [Boolean(stop), -highest(said())];
    if (!best || order(rank, best[0]) < 0) best = [rank, said(), stop, { ...times }];
    if (!stop && top === null) break;
  }
  if (times) Object.assign(times, best[3]);
  return best.slice(1, 3);
}

// a first text which our compiler takes, up to a highest count of wish if one goes so far, and what it cannot do
function firstTaken(tries, wish = 0) {
  let best = null;
  for (const [text, stop] of tries) {
    const rank = [Boolean(stop), wish - highest(text)];
    if (!best || order(rank, best[0]) < 0) best = [rank, [text, stop]];
    if (!stop && highest(text) >= wish) break;
  }
  return best && best[1];
}

// last value of a count, 0 if there is none
const highest = (text) => Number(/count:\d+=\d+\.\.(\d+)/.exec(text)?.[1] ?? 0);

// text with another range of a count, or with one which holds its old one too
function ranged(text, low, high, keep = false) {
  return text.replace(/(count:(\d+)=)(\d+)\.\.(\d+)/g, (_, name, bits, from, to) => {
    const [a, b] = keep ? [min(low, Number(from)), max(high, Number(to))] : [low, min(high, 2 ** Number(bits) - 1)];
    return `${name}${max(a, Number(/\*count-(\d+)/.exec(text)?.[1] ?? 0))}..${b}`;
  });
}

// text of a description, with another highest count if one is given
function written(lines, high) {
  const text = `${lines.join("\n")}\n`;
  return high === null ? text : text.replace(/(count:\d+=\d+\.\.)\d+/g, (_, name) => name + high);
}

function names(roles, ask) {
  const out = Array(roles.count).fill("data");
  if (roles.clock !== null) out[roles.clock] = "clock";
  if (roles.select !== null) out[roles.select] = "select";
  if (roles.data.length === 2) out[roles.data[Number(ask === roles.data[0])]] = "back";
  return `wires   ${out.join(" ")}`;
}

// codes which suit all times, a text for each and one for its opposite, and frames
function readings(talk) {
  let got = [pulses, halves].flatMap((way) => [...way(talk)].filter(([, , frames]) => sum(longs(frames.map((f) => f.bits))) > 5 * frames.length));
  if (!got.length) got = [...characters(talk)];
  const most = max(0, ...got.map((g) => moves(g[2])));
  return got.filter((g) => moves(g[2]) > 0.8 * most);
}

// level changes which some frames explain
const moves = (frames) => sum(Array.from(frames).filter(Boolean).map((f) => f.changes));

// one way to read all frames, read turns one into bits behind a lead
class Try {
  constructor(code, step, frames, pairs, lead, read, { fill = "0", stuff = null, order = 0 } = {}) {
    Object.assign(this, { code, step, frames, lead });
    this.order = order; // likely ways have a small one
    Object.assign(this, { read, fill });
    this.pairs = pairs.filter(([q, a]) => read(q) && (a === null || read(a)));
    this.stuff = stuff; // how many bits, of both kinds, and which count
    [this.asks, this.says] = sides(this.pairs.slice(0, ENOUGH)).map((s) => s.map(read)); // frames as Loose
  }

  *rows(low) {
    if (!this.asks.length) return;
    for (const [got, keep] of lengths(this.asks, this.says, low, this.fill)) {
      const pairs = keep.map((i) => this.pairs[i]);
      if (this.says.length && !got[1].some(Boolean) && this.spare(got, pairs)[3]) got[1].fill(this.fill); // an answer has one bit at least
      yield [got[0], this.says.length ? got[1] : null, pairs];
    }
  }

  // a bit which looks like rest, and how many of these may follow all frames, for requests and for answers
  spare(rows, pairs) {
    const some = sides(pairs);
    return rows.flatMap((side, i) => {
      const left = side.slice(0, some[i].length).map((r, e) => this.read(some[i][e]).spare(r.length));
      return [this.fill, left.length ? min(...left) : 0];
    });
  }

  // data bits which come in front if a lead ends n bits earlier, null if this reads all others in another way, or if it may read never heard ones so
  before(n, never = false) {
    if (n >= this.lead.length) return null;
    const bits = this.lead.slice(this.lead.length - n);
    if (!this.stuff) return bits;
    const [most, same, zero] = this.stuff, turn = (b) => (zero === "1" ? flipped(b) : b), got = levels.taken(turn(bits), 0, most, same);
    if (!got) return null;
    const [data, run, last] = got;
    if ((same || last === "0") && (never || run + max(...[...this.asks, ...this.says].map((f) => leading(f.text, turn(last)))) >= most)) return null;
    return turn(data);
  }

  // how long a frame is, now all its bits are known
  units(frame, bits, lead) {
    const kind = kindOf(this);
    if (kind === "manchester" || kind === "biphase") return 2 * (lead + bits.length);
    if (kind === "plain" || kind === "flip") return lead + (this.stuff ? levels.length(bits, ...this.stuff) : bits.length);
    return frame.units;
  }
}
