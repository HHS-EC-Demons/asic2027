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
    if (gone.at(-1) === tries.at(-1)) gone.unshift(gone.pop()); // python lets go of its last one last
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
    const early = free && fixed[1] ? floor(max(0, min(after - !two, 4, WIDE - reply[0].bits)) / 2) * 2 : 0, level = Number(sorted(ends).at(-1));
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

const sides = (pairs) => [pairs.map(([q]) => q), pairs.map(([, a]) => a).filter(Boolean)];

// level changes which a reading explains, some frames are a request and its answer with no clear pause
function told(way, pairs) {
  const [asks, says] = sides(pairs), known = new Set([...asks, ...says]);
  if (!says.length) return moves(known);
  const longest = max(...pairs.map(([q, a]) => a.start - q.end)), qs = asks.map((f) => f.units), cs = says.map((f) => f.units);
  const few = min(...qs) + min(...cs), most = max(...qs) + max(...cs) + 16, glued = max(...qs) - min(...qs) < 9 && max(...cs) - min(...cs) < 9;
  let ends = [...new Set(says.map((f) => f.bits))]; // answers which hardly change tell where a pause was
  if (ends.length >= 5 || min(...longs(ends)) <= 5) ends = [];
  const windows = new Map(), more = [];
  for (const f of sorted(way.frames, (f) => f.start)) {
    if (!windows.has(f.window)) windows.set(f.window, []);
    windows.get(f.window).push(f);
    if (glued && few <= f.units && f.units <= most || f.units > few && ends.some((e) => f.bits.endsWith(e))) more.push(f);
  }
  for (const some of windows.values()) { // a first or last frame of a window may lack its other half
    const lone = [some[0], some.at(-1)].filter((f) => !known.has(f));
    if (some.length !== 2 || lone.length < 2 || some[1].start - some[0].end > longest) more.push(...lone);
  }
  return moves(new Set([...known, ...more]));
}

// keeps exchanges which start like most others do, rows holds bits of each frame, returns these bits too
function headed(pairs, rows) {
  const head = levels.common(rows);
  let at = 0;
  return [pairs.filter((pair) => pair.filter(Boolean).map(() => rows[at++].startsWith(head)).every(Boolean)), head];
}

const framesOf = (pairs) => pairs.flat().filter(Boolean);

// readings of codes with a level for each half, mark, space or character
function* byTime(roles, talk) {
  for (const [text, opposite, frames] of readings(talk)) {
    const [kind, size] = text[0].split(" "), step = kind === "uart" ? Number(size) : 1;
    for (let [nth, pairs] of shares(roles, frames).entries()) {
      let sizes = [0], head;
      if (kind === "manchester" || kind === "biphase") {
        [pairs, head] = headed(pairs, framesOf(pairs).map((f) => f.bits));
        if (!pairs.length || !head) continue; // these codes need a lead
        const short = min(...framesOf(pairs).map((f) => f.bits.length)), most = max(min(head.length, 64, short - 4), 1);
        sizes = [most, ...range(most + 1, min(head.length, short - 1) + 1)]; // few bits of a short answer may be left
      }
      for (const [n, size] of sizes.entries()) {
        const lead = pairs.length ? pairs[0][0].bits.slice(0, size) : "";
        for (const [code, turned] of opposite ? [[text, false], [opposite, true]] : [[text, false]]) {
          const read = (f) => {
            const out = f.bits.startsWith(lead) ? new Loose([[f.bits.slice(lead.length), f.more]]) : null;
            return out && turned ? out.turned() : out;
          };
          yield new Try(code, step, frames, pairs, turned ? flipped(lead) : lead, read, { fill: turned ? "1" : "0", order: nth + turned / 2 + n / 8 });
        }
      }
    }
  }
}

// readings of codes plain and flip
function* byLevel(roles, talk) {
  for (const [nth, frames] of levels.cuts(talk).entries()) {
    let every;
    try {
      every = shares(roles, frames);
    } catch (e) {
      if (!(e instanceof Unknown)) throw e;
      continue; // too few of these
    }
    for (const [n, pairs] of every.entries()) yield* byStuffing(talk, frames, pairs, 2 * nth + n);
  }
}

function* byStuffing(talk, frames, every, order) {
  for (const same of [true, false]) {
    const bits = (f, n = 0) => (same ? levels.filled(f.bits, n) : levels.flips(levels.filled(f.bits, n))); // bits of a frame, at least n of these
    const [pairs, head] = headed(every, framesOf(every).map((f) => bits(f, 64))), rows = framesOf(pairs).map((f) => bits(f));
    for (const [nth, [start, most]] of levels.stuffings(head, rows, same).entries()) {
      if (rows.filter((b) => b.length > start && !levels.loose(b, start, most, same)).length > floor(rows.length / 25)) continue;
      for (const turned of same ? [talk.rest === 1] : [false, true]) {
        const lead = head.slice(0, start), kind = same ? "equal" : turned ? "ones" : "zeros", zero = turned ? "1" : "0";
        const read = (f) => {
          const row = bits(f, start), out = row.startsWith(lead) ? levels.loose(row, start, most, same) : null;
          return out && turned ? out.turned() : out;
        };
        const code = [same ? "plain" : `flip ${turned ? 0 : 1}`, ...(most ? [`stuff   ${most} ${kind}`] : [])];
        const last = order + nth + (turned && !same ? 0.5 : 0) + (most > MOST ? 20 : 0);
        yield new Try(code, 1, frames, pairs, turned ? flipped(lead) : lead, read, { fill: zero, stuff: most ? [most, same, zero] : null, order: last });
      }
    }
  }
}

// rows with zeros behind, so all are as long
const padded = (rows, n) => (rows.every((r) => r.length >= n) ? rows : rows.map((r) => r.padEnd(n, "0")));

// how many bits of an exchange are new, sums of others tell all else if enough frames were heard
function news(asks, says) {
  const both = says?.length ? [asks, says] : [asks], least = both.map((rows) => min(...longs(rows)));
  let more = 0;
  both.forEach((rows, i) => {
    if (rows === asks || !returned(asks, rows, least[i])) more += sum(longs(rows)) / rows.length - least[i];
  });
  const now = rank(both, least) + more;
  return more ? min(now, rank(both, both.map((rows) => max(...longs(rows))))) : now; // a crc suits frames with zeros behind as well
}

// how many first bits of requests and answers follow from no others, a copy never counts if so many frames have no equal bits by chance
function rank(both, sizes) {
  const n = both[0].length, every = full(n), free = both.flatMap((rows, i) => columns(padded(rows, sizes[i]), sizes[i]).filter((c) => c !== 0n && c !== every)), basis = [every];
  for (let c of free) {
    for (const x of basis) if ((c ^ x) < c) c ^= x;
    if (c) basis.push(c);
  }
  const now = basis.length - 1, unsure = min(max(now + 8 - n, 0) / 7, 1); // as many as frames, so there may be more
  const many = free.length ** 2 < every ? new Set(free.map((c) => ((c ^ every) < c ? c ^ every : c))).size : free.length;
  return now + unsure * (many - now);
}

// do words of a request come back in an answer behind its first n bits, as some bits then differ in one way at each place
function returned(asks, says, n) {
  const most = max(...longs(says)), long = max(...longs(asks));
  if (most === n) return false;
  const qs = columns(padded(asks, long), long), cs = columns(padded(says, most), most), here = [];
  for (let i = n; i < most; i++) { // exchanges with a bit at this place, if there are some and not all of these are alike
    if (says.filter((a) => a.length > i).length <= 11) continue;
    const some = BigInt(`0b${says.map((a) => Number(a.length > i)).reverse().join("")}`), now = cs[i] & some;
    if (now && now !== some) here.push([i, some]);
  }
  for (let shift = -24; shift < 41; shift++) {
    let same = 0;
    for (const [i, some] of here) {
      if (i + shift < 0 || i + shift >= long) continue;
      const off = (cs[i] ^ qs[i + shift]) & some;
      same += off === 0n || off === some;
    }
    if (same > 2) return true;
  }
  return false;
}

// do answers look like more requests, with as many bits which never change and none which follow a request, or even all alike
function alike(asks, says) {
  if (!says?.length || [min, max].some((f) => abs(f(...longs(asks)) - f(...longs(says))) > 1)) return 0;
  if (distinct([...asks, ...says]) === 1) return 3;
  const n = min(...longs(asks), ...longs(says)), every = full(asks.length), qs = columns(asks, n), cs = columns(says, n);
  const still = stills(qs, asks.length), quiet = stills(cs, asks.length);
  if (still.some((s, i) => s !== quiet[i] || s && qs[i] !== cs[i])) return 0;
  const known = new Set(qs.filter((_, i) => !still[i]).flatMap((c) => [c, c ^ every]));
  return Number(!cs.some((c) => known.has(c)));
}

// are these bits of two frames far more alike than chance allows
const near = (a, b, places) => places.filter((i) => a[i] !== b[i]).length < places.length / 2 - 1.5 * sqrt(places.length);

// do frames often repeat much of what one before said, as answers do and requests hardly
function echoes(rows) {
  const n = min(...longs(rows)), still = stills(columns(rows, n), rows.length), places = range(0, n).filter((i) => !still[i]);
  return places.length > 23 && rows.slice(1).filter((b, i) => near(rows[i], b, places)).length > rows.length / 4;
}

// is another way worth a try after one with a check for all which moves, both hold a way, an order of bits and bits of an exchange
//
// a first one has no such bits if all of these were seen, and tells if only its requests have a sum
function twice([a, low, long, half], [b, turned, bits], level) {
  if (bits < long && a.pairs.length === b.pairs.length) return true; // what always looks like rest may be none of its bits
  if (half && low === turned && !equal(a.code, b.code)) return true; // with each bit inverted a sum of answers starts with another number
  if (a === b) return level === SUMS && low !== turned; // half of a sum may suit an order which is wrong
  return a.stuff && equal(a.code, b.code) && low === turned && a.lead.length !== b.lead.length; // a stuffed bit looks like data behind a wrong lead
}

// does it need more equal bits for a stuffed one than most codes do, as other frames may look like this
const rare = (way) => way.stuff !== null && way.stuff[0] > MOST;

// constant fields of two bits behind others, which few frames have, but zeros next to a count are part of this, and a single bit is a parity in most of these
function lonely(found) {
  const free = (x) => x.value === null && x.name !== "count";
  let n = 0;
  for (const side of [found.send, found.reply].map((side) => side.filter((x) => x !== "check"))) {
    for (let i = 1; i < side.length; i++) if (side[i].value !== null && side[i].bits < 3 && free(side[i - 1]) && (!side[i + 1] || free(side[i + 1]))) n += 5 - 2 * side[i].bits;
  }
  return n;
}

// does its check start or end with a number of no common use, as with each bit inverted most do
function strange(found) {
  const usual = (check) => {
    const [, k, ...more] = check.split(" ");
    return more.every((name, i) => name !== "init" && name !== "xor" || [0, 2 ** Number(k) - 1].includes(parseInt(more[i + 1], 16)));
  };
  return found.check !== "" && !found.alike.some(usual);
}

// all ways with what each of them explains, best first, and a reason if there is none
function ranked(roles, ways) {
  const got = [];
  let why = null, tries = [];
  for (const way of ways) {
    for (const low of [false, true]) {
      let nth = way.order;
      for (const [asks, says, pairs] of way.rows(low)) {
        tries.push({ way, low, asks, says, pairs, moved: told(way, [...pairs, ...way.pairs.slice(ENOUGH)]), nth });
        nth += 0.25;
      }
    }
  }
  const most = max(0, ...tries.map((t) => t.moved)), size = (t) => sum(longs(t.asks)) + (t.says ? sum(longs(t.says)) : 0);
  if (tries.length) {
    tries = tries.filter((t) => oneAnswer(t.asks, t.says));
    if (!tries.length) why = new Unknown("one request gets more than one answer");
  }
  if (tries.some((t) => t.says?.length)) tries = tries.filter((t) => t.says?.length || !echoes(t.asks));
  if (tries.length && !most) throw new Error("no frame explains a change");
  for (const t of tries) t.few = (news(t.asks, t.says) + 200 * (1 - t.moved / most)) / (1 + Boolean(t.says?.length)) + 3 * alike(t.asks, t.says);
  tries = sorted(tries, (t) => [round(3 * t.few), t.nth]); // a right reading needs few bits, since checks and parity follow from others
  const least = tries.length ? min(...tries.map((t) => t.few)) : 0;
  tries = tries.filter((t) => t.few < 1.15 * least + 5);
  const two = tries.some((t) => t.says?.length), slow = new Map(); // a last level takes long, so only likely ways of each code get there
  for (let [level, bits] of [[CRCS, 1 << 20], [SUMS, 1 << 19], [TURNED, 1 << 19]]) { // a crc is quick to find
    const good = new Map(), firsts = [], before = [], failed = new Set(); // codes with a check for all which moves, news of these, and all with a result or none
    if (level === SUMS) { // a parity suits one of two ways only, as each bit of another is inverted
      const odd = new Set(got.filter((g) => g.found.odd !== null).map((g) => g.way));
      tries = sorted(tries, (t) => !odd.has(t.way));
    }
    if (level === TURNED) { // what explained most so far comes first, and in turns with these what nothing fits yet
      const seen = new Map();
      for (const g of sorted(got, (g) => g.rank[1])) if (!seen.has(g.asks)) seen.set(g.asks, seen.size);
      tries = sorted(tries, (t) => rare(t.way));
      const some = sorted(tries.filter((t) => seen.has(t.asks)), (t) => [rare(t.way), seen.get(t.asks)]), others = tries.filter((t) => !seen.has(t.asks));
      tries = range(0, max(some.length, others.length)).flatMap((i) => [some[i], others[i]]).filter(Boolean);
    }
    for (const t of tries) {
      const { few, way, low, asks, says, pairs, moved } = t, both = Boolean(says?.length);
      bits -= size(t);
      if (bits < 0) break; // all of these took long enough
      const lost = 1 - moved / most, kind = kindOf(way), long = asks[0].length + (both ? says[0].length : 0);
      let late = few > least + (few * (1 + both) + 8 < asks.length ? 0.6 : 2.1); // sums tell news only if many frames were heard
      if (good.has(kind) ? !twice(good.get(kind), [way, low, long], level) : good.size && few > min(...firsts) + 1) continue;
      const same = [way.code[0], way.lead, way.stuff, low].join("|"), frames = new Set(asks.map((q, i) => `${q} ${both ? says[i] : q}`));
      const key = `${same}|${sorted(frames).join()}`;
      if (failed.has(key)) continue;
      if (level === TURNED) {
        const one = `${kind} ${both}`, other = low ? way : way.read, all = slow.get(one) ?? 0, some = slow.get(other) ?? 0;
        if (asks.length < 12 || lost > 0.5 || all === (both ? 16 : 10) || some === 4) continue;
        slow.set(one, all + 1).set(other, some + 1);
      }
      if (before.some(([k, f]) => k === same && [...frames].every((x) => f.has(x)))) continue; // fewer frames tell no more
      let room = whole(roles.windows), found;
      if (room) room *= size(t) / (moved + 2 * asks.length * (roles.select !== null));
      try {
        found = explain(asks, says, low, { step: way.step, words: kind === "uart" ? [null] : ALWAYS, level, room, before: (n, never) => way.before(n, never),
          spare: way.spare([asks, says ?? []], pairs) });
      } catch (e) {
        if (!(e instanceof Unknown)) throw e;
        why ??= e;
        failed.add(key);
        continue;
      }
      before.push([same, frames]);
      const proven = found.sure && found.proof > CHANCE, some = sides(pairs);
      if (proven && few < least + 5 && (both || !two)) late = false;
      const unseen = [asks, says ?? []].map((rows, i) => rows.map((r, e) => r.length - way.read(some[i][e]).least));
      const still = round(2 * sum(framesOf(pairs).map(silent)) / pairs.length);
      const alike = both && distinct([...asks, ...says]) === 1;
      const rank = [!proven || lost > 0.1, (found.free / asks.length + 200 * lost) / (1 + both) + 9 * alike,
        found.rank[1], both, found.price + 2 * lonely(found) + strange(found), rare(way), sum(unseen.flat()), still];
      got.push({ rank, late, nth: got.length, found, way, asks, says, pairs, few });
      if (found.sure && !late && found.price < 8 && !strange(found)) { // with each bit inverted words may look better
        if (!good.has(kind)) good.set(kind, [way, low, unseen.some((x) => x.length && min(...x)) ? long : 0, found.half]);
        firsts.push(few);
      }
    }
    if (got.length) {
      const { late, found, says, few } = lowest(got, place);
      if (!late && !found.weak && (found.sure || found.done && few < least + 0.1 && (says?.length || !two))) break;
    }
  }
  return [sorted(got, place), why];
}

const place = (g) => [g.rank, g.late, g.nth];

function withoutClock(roles) {
  const talk = new Timed(roles), every = sum(roles.windows.flatMap((w) => roles.data.map((d) => w.changes(d, w.start, w.end + 1))));
  let why = null, best = null, least = null, part = 0;
  for (const ways of [byTime, byLevel]) { // times of a code tell more than levels, which any line has
    const [got, reason] = ranked(roles, ways(roles, talk)), before = part;
    why ??= reason;
    part = got.length ? told(got[0].way, got[0].pairs) / every : 0;
    if (best && !(got.length && (order(got[0].rank, least) < 0 || part > before + 0.1))) break;

    const texts = function* () {
      const tried = new Map(); // frames cut at a wrong place read in many ways, and none of these suits all
      for (const { found, way, asks, says, pairs } of got) {
        tried.set(way.frames, (tried.get(way.frames) ?? 0) + 1);
        if (tried.get(way.frames) > 6) continue;
        try {
          yield checked(roles, talk, found, way, asks, says, pairs);
        } catch (e) { // a next one may suit all frames
          if (!(e instanceof Unknown || e instanceof Mistake || e instanceof wire.Wrong)) throw e;
          why ??= e;
        }
      }
    };
    best = firstTaken(texts()) ?? best;
    if (best && !(got.length && byChance(part, got[0]))) break;
    least = got[0]?.rank ?? null;
  }
  if (best) return best[0];
  throw why instanceof Unknown ? why : new Unknown(why ? `no code fits, ${why.message}` : "no code fits");
}

// do characters leave more bits unexplained than are new, or many level changes, as a short frame of another code looks like one character
//
// frames which are all alike may be anything, and one which ends too late would keep a shared wire
function byChance(part, { rank, found, way, asks, says, few }) {
  const same = says?.length && distinct(asks) === 1 && distinct(says) === 1;
  return kindOf(way) === "uart" && !found.sure && (part < 0.9 || asks.length > 15 && rank[1] > few + 1 || same);
}

// units a frame is at rest before its first edge and behind its last one
function silent(f) {
  const edges = f.window.wires[f.wire], i = ahead(edges, f.start - 0.4 * f.unit, true), j = ahead(edges, f.end + 0.4 * f.unit, true);
  return (edges[i][0] - f.start + f.end - edges.at(j - 1)[0]) / f.unit;
}

// puts a check of all requests behind an answer which never changes if its last bits looked like rest, returns this answer too
//
// longer gives an answer with so many bits, parsed reads a description, and a check fits by chance now and then, so only a few get a try
function ended(found, answer, longer, parsed) {
  if (!found.send.includes("check") || found.reply.includes("check") || found.reply.some((i) => i.value === null)) return [found, answer];
  const k = Number(found.check.split(" ")[1]), odd = Number(found.odd !== null), checks = [...new Set(found.alike)];
  const plain = found.check.includes("crc") && found.check.includes("refin") === found.low && !odd; // nobody has to know where fields end
  let left = 1 << k >> 2;
  for (const cuts of plain ? [1] : [1, 2]) {
    for (let more = 0; more < k; more++) {
      const row = more ? longer(answer.length + more) : answer, end = (row ?? "").length - k - odd;
      for (const cut of cuts === 1 ? [0] : range(end - 1 - odd, odd, -1)) {
        const ends = cut ? [cut, end] : plain ? [...range(mod(end, 16) || 16, end, 16), end] : [end];
        const fields = ends.map((b, i) => [i ? ends[i - 1] : 0, b]).filter(([, b]) => b); // a lead may hold all in front of a check
        if (fields.some(([a, b]) => b - a <= odd || b - a > WIDE || odd && ones(row.slice(a, b)) % 2 !== found.odd)) continue;
        for (const check of checks) {
          if (left <= 0) return [found, answer];
          left -= more > 0;
          const reply = [...fields.map(([a, b], n) => new Item(`end${n}`, b - a - odd, "", { value: number(row.slice(a, b - odd), found.low) })), "check"];
          const one = Object.assign(copy(found), { check, reply }), sheet = parsed(one);
          if (wire.encode(sheet, sheet.reply, Object.fromEntries(sheet.reply.map((f) => [f.name, [f.value]]))) === row) return more ? [one, row] : [found, answer];
        }
      }
    }
  }
  return [found, answer];
}

// all lines, numbers of times come from each frame which suits all others
function checked(roles, talk, found, way, asks, says, pairs) {
  const more = found.back ? way.before(found.back) : "", lead = way.lead.slice(0, way.lead.length - found.back);
  if (more === null) throw new Error("no such bits in front");
  const wires = names(roles, pairs[0][0].wire), kind = kindOf(way);

  // lines without numbers of times, pulses may count in finer units
  const toldBy = (one, finer = 1) => {
    const code = finer === 1 ? way.code : way.code.map((x) => x.replace(/\d+/g, (n) => n * finer));
    return [wires, `code    ${code[0]}`, `rest    ${talk.rest ? "high" : "low"}`, ...code.slice(1), ...(lead ? [`lead    ${lead}`] : []), ...one.lines()];
  };

  const parsed = (one) => {
    const timing = [...(roles.select === null ? [] : ["select  low 0 0"]), "rate 1000", "gap 1"];
    return new Sheet(ranged([...toldBy(one), ...timing].join("\n").replace("{after}", "0..1000"), 0, 255));
  };

  const longer = (n) => {
    const got = new Set(pairs.map(([, a]) => way.read(a).of(n - more.length, way.fill))), [row] = got;
    return got.size === 1 && row !== null ? more + row : null;
  };

  [asks, says] = [asks, says].map((side, i) => side && side.map((r) => more + r + way.fill.repeat(max(found.over[i], 0))));
  if (says?.length && way.step === 1 && distinct(says) === 1) {
    let answer;
    [found, answer] = ended(found, says[0], longer, parsed);
    says = says.map(() => answer);
  }
  const sheet = parsed(found);
  if (sheet.code === "uart") sheet.parity = null; // our reader took these bits away
  const count = counted(asks, says?.length ? says : asks.map(() => ""), found.low), heard = new Map();
  let memory = new Map(), shift = 0;

  // data bits of a frame
  const row = (f, side, countOf) => {
    const got = way.read(f);
    if (!got) return null;
    const n = count ? count.base[side] + count.each[side] * countOf(more + got.text + way.fill.repeat(16)) : [asks, says][side][0].length;
    const known = got.of(n - more.length, way.fill);
    if (known === null) return null;
    f.units = way.units(f, more + known, lead.length);
    return more + known;
  };
  const told = (b) => number(b.slice(count.at, count.at + count.bits), found.low);

  const ask = (f) => {
    const text = row(f, 0, told);
    try {
      heard.set(f, text && wire.decode(sheet, sheet.send, text));
    } catch (e) {
      if (!(e instanceof wire.Wrong)) throw e;
      return null;
    }
    return heard.get(f);
  };

  const say = (f, v) => {
    const text = row(f, 1, () => v[sheetCount(sheet)][0] + shift), trial = new Map(memory);
    if (!text) return false;
    try {
      wire.follows(sheet, v, wire.decode(sheet, sheet.reply, text, v), trial);
    } catch (e) {
      if (!(e instanceof wire.Wrong)) throw e;
      return false;
    }
    memory = trial;
    return true;
  };

  if (count) shift = told(asks[0]) - wire.decode(sheet, sheet.send, asks[0])[sheetCount(sheet)][0];
  const rows = roles.select === null ? chains(way.frames) : framed(roles, way.frames).map(([inside]) => inside);
  const known = new Map(pairs.flatMap((p) => p.map((f, k) => [f, k])));
  known.delete(null);
  [pairs] = again(rows, Boolean(says?.length), ask, say, known);
  if (pairs.length < 4 || moves(framesOf(pairs)) < 0.1 * moves(way.frames)) throw new Unknown("a description does not suit what was heard");
  const some = count ? pairs.map(([q]) => heard.get(q)[sheetCount(sheet)][0]) : [];
  if (count) found.heard = [min(found.heard[0], ...some), max(found.heard[1], ...some)]; // more exchanges suit now, so a count may have more values

  // a text which our compiler takes if there is one, and what it cannot do
  const fit = (stuff = []) => {
    let best = null;
    for (const finer of kind === "pulse" ? [1, 2, 3, 4] : [1]) {
      let stop, times;
      for (const one of found.forms(way.step)) {
        const out = [...toldBy(one, finer), ...stuff].map((x) => (x.includes("count:") ? ranged(x, min(...some), max(...some), true) : x));
        let text;
        times = new Numbers(roles, pairs, (kind === "manchester" || kind === "biphase" ? 2 : 1) / finer);
        [text, stop] = fitted((high) => written([...out.map((x) => x.replace("{after}", `${times.soon}..${times.late}`)), ...times.lines()], high), found.heard, times);
        if (!stop && times.missed) stop = "an answer may come before our chip listens"; // another reading may end a request earlier
        const rank = [Boolean(stop), highest(out.join("\n")) - highest(text), (times.soon ?? 0) / finer];
        if (!best || order(rank, best[2]) < 0) best = [text, stop, rank];
        if (!stop && !times.tight && !rank[1]) break; // another form cannot listen earlier or send more words
      }
      if (!times.tight && !stop.includes("an answer may come") && !stop.includes("too slow")) break; // finer units change nothing else
    }
    return best.slice(0, 2);
  };

  const best = fit();
  if (best[1] && (kind === "plain" || kind === "flip") && !way.stuff) { // clocks so far apart need stuffed bits, also if none came so far
    const runs = framesOf(pairs).flatMap((f) => way.read(f).text.match(kind === "plain" ? /0+|1+/g : new RegExp(`${way.fill}+`, "g")) ?? []);
    const run = highestOf(runs, (r) => r.length).length;
    for (let n = MOST; n > run; n--) {
      const other = fit([`stuff   ${n} ${kind === "plain" ? "equal" : way.fill === "1" ? "ones" : "zeros"}`]);
      if (!other[1]) return other;
    }
  }
  return best;
}

// name of a field which tells how many words follow
const sheetCount = (sheet) => {
  const field = [...sheet.send, ...sheet.reply].find((f) => f.times?.[0]);
  if (!field) throw new Unknown("no field tells how long a frame is");
  return field.times[0];
};

export function learn(lines) {
  SEEN.clear();
  rule.KNOWN.clear();
  levels.forget();
  const roles = new Roles(windows(lines));
  return roles.clock === null ? withoutClock(roles) : withClock(roles);
}
