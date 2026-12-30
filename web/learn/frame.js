// turns bits of many frames into lines send, reply, check and parity of our language, a port of learn/frame.py
import { Crc, crcOf, crcOfFew, divisor, lefts, rest, starts, Sums, sumsOf, whole as big } from "./checks.js";
import { cutAnew, grouped, Item, packed, Plan, Range, settle } from "./cut.js";
import { copy, full as filled, least, order, range, size as wide, sorted, sum } from "./python.js";
import { added, columns, counted, even, hopeless, links, number, ORPHAN, PLACES, recalled, Side, stills, tails, Unknown, unparity, WIDE, Words } from "./rule.js";
import * as turned from "./turned.js";

const { ceil, floor, log2, max, min } = Math;
const hex = (v) => `0x${v.toString(16)}`;
const items = (side) => side.filter((i) => i !== "check");

// what was found, and how many bits nothing explains, fewer are better
class Found {
  constructor(send, reply, check, odd, low, moved, free, checks, loose) {
    Object.assign(this, { send, reply, check, odd, low, moved, free });
    this.checks = checks; // how many of both directions have a check
    [this.loose, this.sure] = [loose, false]; // columns a rule is missing for, and if checks cover all which moves
    this.done = false; // is there nothing left which a check could explain
    this.back = 0; // how many bits a lead has to give back
    this.over = [0, 0]; // how many bits which look like rest follow a request and an answer
    this.heard = [0, null]; // a lowest and a highest count heard
    this.new = 0; // bits of memory which were heard once
    this.proof = 0; // bits which would fit by chance if its check was wrong
    this.bare = false; // requests hold no check for sure, so answers will hardly have one
    this.price = 0; // how odd its words are, if these have a parity bit
    this.crc = null; // a crc and how many bits of data all requests have, null if these are of more than one length
    this.apart = false; // would a check of both directions need two numbers to start with
    this.half = false; // have only requests a sum, whose last bits may have looked like rest
    this.lone = false; // is only one bit of a check in answers alone ever new, as a last edge may look like this
  }

  // kind and bits of a check, and what else its line says
  parts(none) {
    const [kind, k, ...more] = (this.check || none).split(" ");
    return [kind, Number(k), more];
  }

  // may a crc fit by chance, as so few frames differ
  get chance() {
    return this.check.startsWith("crc") && this.proof < 10;
  }

  // does a check of all requests fit too many frames for chance
  get proven() {
    return this.send.includes("check") && this.proof > 60 && !this.loose && !this.turns;
  }

  // is this check a factor of many crcs, one of which may explain more
  get weak() {
    return this.check.startsWith("xor 4");
  }

  // is this check only an xor of whole pieces, as a copy of one word looks like this too
  get turns() {
    const [kind, k, more] = this.parts("none 0");
    return kind === "crc" && folds(1 << k | parseInt(more[1], 16));
  }

  // has it a sum of a rare size, whose last bits may have looked like rest
  get oddSum() {
    const [kind, k] = this.parts("none 8");
    return (kind === "sum" || kind === "xor") && !USUAL.includes(k);
  }

  get rank() {
    return [this.free, this.lone ? 0.1 : -this.checks * (this.turns ? 0.1 : 1)];
  }

  // checks which say no other for any request
  get alike() {
    return [this.check, ...(this.crc ? this.crc[0].alike(this.crc[1]).map((c) => line(c, c.init, this.low)) : [])];
  }

  // does a crc read bits of its fields from their other end, so all depends on where these end
  against(kind, more) {
    return this.check !== "" && kind === "crc" && more.includes("refin") !== this.low;
  }

  // a copy with fewer fields, null if there is none, as parity bits and some checks tell where fields end
  shorter(step) {
    const send = items(this.send), [kind, k, more] = this.parts("crc 0");
    if ((this.odd !== null || this.against(kind, more)) && !send.some((i) => i.times)) return null; // one more repeated word keeps all these ends
    const got = packed(send, items(this.reply), this.low, step, kind === "crc" ? 0 : k);
    if (!got) return null;
    const out = copy(this);
    [out.send, out.reply] = got.map((now, i) => (([this.send, this.reply][i]).includes("check") ? [...now, "check"] : now));
    return out;
  }

  // a copy whose place ends in front of bits which tell nothing, so our chip has more time to answer, null if there is none
  sooner(step) {
    const { send } = this, n = send.findIndex((i) => i !== "check" && i.name === "place"), [kind, , more] = this.parts("crc 0");
    if (step > 1 || n < 0 || !this.low || send[n].bits <= PLACES || this.odd !== null) return null;
    if (kind !== "crc" || this.check && !more.includes("refin")) return null;
    if (this.reply.some((i) => i !== "check" && /^place\b/.test(i.src))) return null;
    const out = copy(this);
    out.send = [...send.slice(0, n), new Item("place", PLACES), new Item("any", send[n].bits - PLACES), ...send.slice(n + 1)];
    return out;
  }

  // a copy with free bits in words of 16 bits, as a host then moves few words, null if few bits are free or cuts matter
  wide(step) {
    const { send } = this, [kind, , more] = this.parts("crc 0");
    if (this.odd !== null || kind !== "crc" || this.against(kind, more)) return null;
    const used = items(this.reply).map((i) => i.src).join(" "), fixed = (i) => i === "check" || i.value !== null || i.times.includes("count")
      || !(i.name.startsWith("any") || i.times) || new RegExp(`\\b${i.name}\\b`).test(used);
    let best = [0, 0, 0], from = 0;
    [...send, "check"].forEach((i, b) => {
      if (!fixed(i)) return;
      const now = [sum(send.slice(from, b).map((x) => x.bits * Number(x.times.slice(1) || 1))), from, b];
      [best, from] = [order(now, best) > 0 ? now : best, b + 1];
    });
    const [bits, a, b] = best, w = floor(16 / step) * step, n = w ? floor(bits / w) : 0, left = w ? bits % w : 0;
    if (n < 2 || items([...send.slice(0, a), ...send.slice(b)]).some((i) => i.times)) return null;
    const out = copy(this);
    out.send = [...send.slice(0, a), ...(left ? [new Item("any", left)] : []), new Item("word", w, `*${n}`), ...send.slice(b)];
    return out;
  }

  // a copy with several repeated words in one, so a host moves fewer tokens, null if a rule tells where words end
  broad() {
    const [kind, k, more] = this.parts("crc 0"), word = this.send.find((i) => i !== "check" && /^\*\d+$/.test(i.times));
    if (!word || this.odd !== null || this.against(kind, more)) return null;
    const times = Number(word.times.slice(1)), back = items(this.reply).filter((i) => new RegExp(`^${word.name}\\b`).test(i.src));
    if (kind !== "crc" && word.bits % k || back.some((i) => i.src.includes("+") || i.times !== word.times)) return null;
    const ways = range(1, floor(WIDE / word.bits) + 1).filter((m) => times % m === 0).map((m) => [floor(ceil(word.bits * m / 16) * times / m), m]);
    const [, m] = least(ways);
    if (m === 1) return null;

    const wider = (i) => {
      const [head, one] = i.src.split("^"), x = sum(range(0, m).map((t) => Number(one || 0) * 2 ** (word.bits * t)));
      return new Item(i.name, i.bits * m, `*${times / m}`, { src: x ? `${head}^${x}` : head });
    };

    const out = copy(this);
    out.send = this.send.map((i) => (i === word ? wider(i) : i));
    out.reply = this.reply.map((i) => (back.includes(i) ? wider(i) : i));
    return out;
  }

  // a copy with a word of an answer said as repeated once, as our compiler gives such words a thread, null if there is none
  once() {
    const fields = items(this.reply), word = fields.find((i) => i.name === "got");
    if (!word || fields.some((i) => i.times)) return null;
    const out = copy(this);
    out.reply = this.reply.map((i) => (i === word ? new Item(i.name, i.bits, "*1", { src: i.src }) : i));
    return out;
  }

  // ways to write all this, shortest first
  forms(step) {
    return [this, this.shorter(step), this.wide(step), this.broad(), this.sooner(step), this.once()].filter(Boolean);
  }

  lines() {
    const out = [`order   ${this.low ? "low" : "high"}`];
    if (this.odd !== null) out.push(`parity  ${this.odd ? "odd" : "even"}`);
    out.push(`send    ${this.send.join(" ")}`);
    if (this.reply.length) out.push(`reply   ${["after {after}", ...this.reply].join(" ")}`);
    if (this.check) out.push(`check   ${this.check}`);
    return out;
  }
}

const APART = "requests and answers start their check with different numbers";
export const CRCS = 0, SUMS = 1, TURNED = 2; // a crc in order of a line, a sum or an xor, a crc which takes each field from its other end
export const ALWAYS = [null, 0, 1]; // parities worth a try, none, even and odd
const EARLY = 12; // so many ones may stand in front of an answer
const USUAL = [4, 8, 16]; // bits of a sum in most protocols
const MOST = 60; // sums of few frames fit in many ways, so many get a try, for one way to cut frames and for all ways
export const ALL = 600;

// is a crc with this polynomial an xor of pieces, or held by one, as a power of x + 1 is by pieces of 4, 8 or 16 bits
function folds(g) {
  const k = wide(g) - 1;
  return g === (1 << k | 1) || g === range(0, k + 1).reduce((out, i) => ((i & k) === i ? out | 1 << i : out), 0);
}

const varied = (rows) => rows.some((r) => r !== rows[0]);

// does a last bit never change while many others do, no crc ends like this
function shifted(rows) {
  if (rows.some((r) => r.slice(-1) !== rows[0].slice(-1))) return false;
  const basis = [], first = BigInt(`0b${rows[0] || 0}`);
  for (const r of rows) {
    let v = BigInt(`0b${r || 0}`) ^ first;
    for (const b of basis) if ((v ^ b) < v) v ^= b;
    if (v) basis.push(v);
  }
  return basis.length > 6;
}

// a crc of requests, of answers or of both, returns it, which have it, and how many ones an answer starts earlier
function crcFor(ask, say, step, ones, sizes) {
  ones = min(ones, EARLY);
  const both = [ask, say].filter((s) => s && varied(s.rows) && !shifted(s.rows));
  let found = both.map((s) => crcOf(s.rows, sizes)).filter(Boolean);
  if (found.length === 2 && found[0].g !== found[1].g && found[0].turned === found[1].turned) {
    const g = divisor(found[0].g, found[1].g);
    if (g >= 8 && g < 1 << 17 && g & 1) found.unshift(new Crc(g, found[0].turned));
  }
  if (!found.length) found = [...(both.length > 1 ? [both] : []), ...both.map((s) => [s])].map((some) => crcOfFew(some.map((s) => s.rows), sizes)).filter(Boolean);
  for (const c of found) {
    if (c.bits % step) continue;
    let sides = both.filter((s) => min(...s.rows.map((r) => r.length)) >= c.bits && (!s.may || s.may.has(s.base - c.bits)) && lefts(c, s.rows));
    for (; sides.length; sides = sides.slice(0, -1)) {
      const known = sides.map((s) => [s === say, lefts(c, s.rows)]);
      let plain = null;
      for (let more = 0; more < (sides.includes(say) ? ones + 1 : 1); more++) {
        const left = new Map();
        let fits = true;
        for (const [late, some] of known) {
          for (let [n, v] of some) {
            if (late && more) [n, v] = [n + more, v ^ rest(big("1".repeat(more) + "0".repeat(n + c.bits)), c.g)]; // ones in front of a frame add one number to all of one length
            if (!left.has(n)) left.set(n, v);
            fits &&= left.get(n) === v;
          }
        }
        const got = fits ? starts(c, left) : 0;
        if (got === 2) return [c, sides, more];
        if (got && !plain) plain = [more, left];
      }
      if (plain) { // no place where an answer may start gives a simple first value
        starts(c, plain[1]);
        return [c, sides, plain[0]];
      }
    }
  }
  return null;
}

const total = (rows) => sum(rows.map((r) => r.length));
const none = (asks) => asks.map(() => ""); // answers of no bits

// columns of a count
const moving = (count, asks) => new Set(count ? columns(asks.map((q) => q.slice(count.at, count.at + count.bits)), count.bits) : []);

// bits for each word and without words of one direction, and how many words each frame has
const shape = (count, rows, i) => (count?.each[i] ? [count.each[i], count.base[i], count.values] : [0, rows[0].length, count ? count.values : rows.map(() => 0)]);

// both directions without parity bits, and a count if frames differ in length, yields up to most ways for each
function* sidesOf(asks, says, low, odd, tail, most = 1, level = 0) {
  const count = counted(asks, says?.length ? says : none(asks), low);
  let ways = [asks, says].map((rows, i) => {
    if (!rows?.length) return [null];
    const [each, base, values] = shape(count, rows, i);
    if (odd === null) return [new Side(rows, each, base, values)];
    const sizes = tail && tails(rows, odd).includes(tail) ? [tail, 0] : [0], out = []; // one direction may have no check
    for (const size of sizes) {
      const solid = count && !i ? [count.at, count.at + count.bits] : null;
      for (const side of unparity(rows, each, base, values, odd, size, low, most, solid, moving(count, asks))) out.push(Object.assign(side, { ends: size }));
    }
    return out;
  });
  const paired = () => sorted(range(0, ways[0].length).flatMap((a) => range(0, ways[1].length).map((b) => [a, b])), ([a, b]) => a + b);
  let pairs = paired();
  if (most > 1) { // keep cuts which suit a check
    const good = ways.map((way) => way.filter((s) => s?.ends).map((s) => [s, checked(s, low, tail - 1, level)]).filter(([, fits]) => fits.size));
    if (!good.some((g) => g.length)) return;
    ways = good.map((g, i) => (g.length ? g.map(([s]) => s) : ways[i]));
    pairs = paired();
    if (good.every((g) => g.length)) { // a sum starts with one number in both directions
      const some = pairs.filter(([a, b]) => [...good[0][a][1]].some((x) => good[1][b][1].has(x)));
      if (some.length) pairs = some;
    }
  }
  for (const [a, b] of pairs) {
    const ask = ways[0][a], say = ways[1][b];
    yield [ask, say, count && odd !== null ? counted(ask.rows, say ? say.rows : none(asks), low) : count];
  }
}

// which checks of so many bits suit these cuts, a set of names for what both directions have to agree on
function checked(side, low, size, level) {
  const c = crcOf(side.rows, [size]) ?? crcOfFew([side.rows], [size]);
  if (c && lefts(c, side.rows)) return new Set(["crc"]);
  if (level === CRCS) return new Set();
  if (level === SUMS) return new Set([...sumsOf(side, low, 1, [], [], [size])].map((one) => `${one.kind} ${one.minus} ${one.init}`));
  return new Set(turned.knownCuts([side], 1) ? ["crc"] : []);
}

// how many zeros of a lead belong to a count behind it
function zeros(asks, count, before) {
  if (!count || asks.some((q) => q.slice(0, count.at).includes("1"))) return 0;
  let least = 0;
  for (let n = 1; n < 13 - count.at; n++) { // some bits of a lead may be stuffed ones
    const bits = before(n) || "1";
    if (!bits.includes("1") && bits.length <= 8 - count.at) least = n;
  }
  return least;
}

// how many bits of a lead belong to a first word, so all words have a right parity bit, null if this cannot be
//
// also how many bits follow frames whose last word never changes, as these may look like rest, and a price of all words
// but a last one, which may be a check if tailed
function front(asks, says, count, odd, low, before, least, spare, tailed, most = WIDE) {
  const words = (i, rows, k) => {
    const long = rows.map((r) => r + spare[2 * i].repeat(k));
    if (rows.length === 1) return new Words(long, 0, long[0].length, [0], odd, [0], low);
    return new Words(long, ...shape(count, long, i), odd, [0, ...(tailed ? tails(long, odd) : [])], low, moving(count, asks));
  };

  const sides = [asks, says].map((rows, i) => [i, rows, min(spare[2 * i + 1], WIDE)]).filter(([, rows]) => rows?.length);
  const still = sides.map(([i, rows, room]) => !varied(rows) && room > 0 && !count?.each[i]);
  const some = sides.map(([i, rows, room], j) => (still[j] ? range(0, room + 1).map((k) => words(i, rows.slice(0, 1), k)) : [words(i, rows, 0)]));

  const fits = () => {
    let best = null;
    for (let n = least; n <= most; n++) {
      const bits = n ? before(n) : "";
      if (bits === null) continue;
      const got = some.map((ways) => {
        for (let k = 0; k < ways.length; k++) {
          const c = ways[k].first(bits);
          if (c !== null) return [k, c];
        }
        return null;
      });
      if (got.includes(null)) continue;
      const cost = sum(got.map((g) => g[1]));
      if (!best || cost < best[2]) best = [n, [got[0][0], got[1]?.[0] ?? 0], cost];
    }
    return best;
  };

  const got = fits();
  if (got) return got;
  sides.forEach(([i, rows, room], j) => { // words with parity bits add up to nothing, so what may be hidden is a constant end
    if (still[j] || !room || count?.each[i] || !stills([even(columns(rows, rows[0].length)).at(-1)], rows.length)[0]) return;
    for (let k = 1; k <= min(room, 12); k++) some[j].push(words(i, rows, k));
  });
  return some.some((ways, j) => ways.length > 1 && !still[j]) ? fits() : null;
}

// how many ones an answer may start earlier, so all its words have a right parity bit, up to most ways, likely ones first
function early(asks, says, count, odd, low, ones, most) {
  if (!says?.length || !ones) return [0];
  const words = new Words(says, ...shape(count, says, 1), odd, [0, ...tails(says, odd)], low), same = asSent(asks, says);
  const got = range(0, min(ones, EARLY) + 1).map((k) => [k !== same, words.first("1".repeat(k), true), k]).filter(([, cost]) => cost !== null);
  return sorted(got).slice(0, most).map((g) => g[2]);
}

// how many ones stand in front of all bits with which an answer starts, if a request holds these bits as well
function asSent(asks, says) {
  const [qs, cs] = [asks, says].map((rows) => columns(rows, min(...rows.map((r) => r.length)))), every = filled(asks.length);
  const i = cs.findIndex((c) => c !== 0n && c !== every), j = i < 0 ? -1 : qs.indexOf(cs[i]);
  if (i < 0 || j < i || cs.slice(0, i).some((c, n) => qs[j - i + n] !== c)) return null;
  let at = j - i;
  while (at && qs[at - 1] === every) at--;
  return j - i - at;
}

// does one request always get one answer
export function oneAnswer(asks, says) {
  const first = new Map();
  return !says?.length || asks.every((q, e) => (first.has(q) ? first.get(q) === says[e] : first.set(q, says[e])));
}

// explained without exchanges heard again and again, as these tell nothing new
export function explain(asks, says, low, how) {
  const seen = new Map(), keep = [];
  if (!oneAnswer(asks, says)) throw new Unknown("one request gets more than one answer");
  asks.forEach((q, i) => { // one request has one answer here
    seen.set(q, (seen.get(q) ?? 0) + 1);
    if (seen.get(q) < 4) keep.push(i);
  });
  const found = explained(keep.map((i) => asks[i]), says?.length ? keep.map((i) => says[i]) : says, low, how);
  found.free = found.free * asks.length / keep.length;
  return found;
}

// tries frames with and without a parity bit behind each word, returns what leaves fewest bits unexplained
//
// words holds which parities get a try, null is a word without such a bit, level tells which checks to look for, room how many bits of an exchange fit a tape,
// before gives bits all frames have in front if a lead ends n bits earlier,
// spare a bit which looks like rest and how many of these may follow, for requests and for answers, budget how many sums get a try
function explained(asks, says, low, { step = 1, ones = 0, words = ALWAYS, level = 0, room = null, before = () => null, spare = ["", 0, "", 0], budget = ALL } = {}) {
  let best = null, why = null;
  const count = counted(asks, says?.length ? says : none(asks), low), least = low ? 0 : zeros(asks, count, before);
  const short = least && before(least, true) && Math.floor(new Range(new Side(asks, count.each[0], count.base[0], count.values), count, low, step, 0, room).wish
    / 2 ** (count.at + count.bits));

  const longer = (n, over = [0, 0]) => {
    const bits = n ? before(n) : "";
    if (bits === null) throw new Error("no such bits in front");
    return [asks, says].map((rows, i) => rows && rows.map((r) => bits + r + spare[2 * i].repeat(over[i])));
  };
  const plain = (n) => [null, 0, 0, n, 0, ...longer(n)];

  const backs = [...new Set(short ? [least, 0] : [0, least])]; // zeros go to a count if its field is too short for what may come
  if (level === TURNED) backs.push(...range(1, least)); // a check which turns a count around tells how many
  const tries = words.includes(null) ? backs.map(plain) : [], heard = ones ? null : says;
  for (const odd of words.filter((x) => x !== null)) {
    for (const tailed of [false, true]) {
      const some = [...backs.map((n) => front(asks, heard, count, odd, low, before, n, spare, tailed)),
        ...range(0, level === TURNED ? least : 0).map((n) => front(asks, heard, count, odd, low, before, n, spare, tailed, n))];
      for (const [n, over, cost] of new Map(some.filter(Boolean).map((x) => [x.join(), x])).values()) {
        for (const k of early(asks, says, count, odd, low, ones, level ? 3 : 99)) {
          const rows = longer(n, over);
          if (k) rows[1] = rows[1].map((a) => "1".repeat(k) + a);
          const ends = tailed ? sorted(new Set(rows.filter((r) => r?.length && varied(r)).flatMap((r) => tails(r, odd))), (x) => -x) : [0];
          for (const x of ends) tries.push([odd, x, cost, n, k, ...rows]);
        }
      }
    }
  }
  const need = sum([asks, says].map((rows) => Boolean(rows?.length) && varied(rows))), left = { sums: budget };
  const split = new Map(), near = []; // parities whose sums, and crcs, which start with one number in requests and another in answers
  const rounds = [[1, tries], [40, tries.filter((t) => t[1])]]; // constant bits may be cut into words in more than one way
  const wider = () => range(1, WIDE / 2 + 1).filter((n) => !backs.includes(n) && before(n)).map(plain);
  const enough = (one) => one.checks === need && !one.loose;
  for (const [most, some] of rounds) {
    for (const [odd, tail, , back, more, ...rows] of some) {
      try {
        let n = 0;
        for (const sides of sidesOf(...rows, low, odd, tail, most, level)) {
          if (n++ === 60) break;
          let found;
          try {
            const fits = room && room * sum(sides.slice(0, 2).filter(Boolean).map((s) => total(s.rows))) / sum(rows.filter((r) => r?.length).map(total));
            found = whole(...sides, low, step, odd === null ? ones : 0, odd, odd === null ? null : tail - 1, level, fits, left, spare, near);
          } catch (e) {
            if (!(e instanceof Unknown)) throw e;
            why ??= e;
            if (odd !== null && e.message === APART) split.set(`${odd} ${tail}`, [odd, tail]);
            continue;
          }
          found.moved += more;
          if (odd !== null && found.apart) split.set(`${odd} ${tail}`, [odd, tail]);
          const frames = [found.send, found.reply], odds = sum(sides.slice(0, 2).map((s, i) => (s ? s.price + (frames[i].includes("check") ? 0 : s.last) : 0)));
          if (!best || order([...found.rank, odds], [...best.rank, best.price]) < 0) {
            best = found;
            [best.back, best.price] = [back, odds];
            best.over = rows.map((r, i) => (r?.length ? r[0].length - [asks, says][i][0].length - back - (i ? more : 0) + found.over[i] : 0));
          }
          if (enough(found)) break;
        }
      } catch (e) {
        if (!(e instanceof Unknown)) throw e;
        why ??= e;
      }
    }
    if (best && enough(best)) break;
    if (some !== tries) continue;
    if (level === SUMS && best?.odd === null && best.reply.includes("check") && !best.send.includes("check")) rounds.splice(1, 0, [1, wider()]); // a lead may cut a first field
    if (near.length && asks[0][0] !== says[0][0] && [asks, says].every((side) => side.every((r) => r[0] === side[0][0]))) rounds.splice(1, 0, [1, wider()]);
    if (level === SUMS && split.size && !ones) {
      rounds.push([40, [...split.values()].flatMap(([odd, tail]) => {
        const got = range(1, WIDE / 2 + 1).map((n) => front(asks, says, count, odd, low, before, n, spare, true, n)).filter(Boolean);
        return got.map(([n, over, cost]) => [odd, tail, cost, n, 0, ...longer(n, over)]);
      })]);
    }
  }
  if (!best) throw why ?? new Unknown("no rule fits");
  best.done = best.bare || !(count || best.loose || best.new || best.chance || alone(best)) && best.free <= asks.length * (asks.length - 8);
  const full = best.send.includes("check") && !best.reply.some((i) => i.src === "memory[place]"); // an answer may have no check
  best.sure = (best.checks === need && need > 0 || full) && !(best.loose || best.turns || best.chance);
  best.half = level === SUMS && best.send.includes("check") && best.reply.length > 0 && !best.reply.includes("check");
  return best;
}

// does a request end in a check and its answer in a number which may be one too
const alone = ({ send, reply }) => send.includes("check") && reply.length > 0 && reply.at(-1) !== "check" && reply.at(-1).value === null;

const firstOf = (source) => source.next().value ?? null;

// one description of all frames, with a check of size bits if parity bits tell how long it is, near takes crcs which almost fit
function whole(ask, say, count, low, step, ones, odd, size, level, room, left, spare, near) {
  const both = [ask, say], fills = [[ask, spare[0], spare[1]], [say, spare[2], spare[3]]];
  if (both.some((s) => s && s.each > WIDE)) throw new Unknown(`a repeated word has more than ${WIDE} bits`);
  if (say && size === null && hopeless(ask, say, low)) throw new Unknown(ORPHAN);
  const tries = [];
  let why = null, apart = false;

  // a description with this check, or null
  const attempt = (check, sides, more = 0) => {
    for (const side of both) if (side) side.check = sides.includes(side) ? check.bits : 0;
    const before = say && [say.rows, say.base], must = both.map((s) => s && s.must);
    let found = null, span = null;
    if (more) forward(say, more);
    for (const [sharp, tight] of check instanceof Sums ? [[false, false], [true, false], [false, true]] : [[false, false]]) {
      if (tight && !(count && span?.grown)) break;
      if (sharp) { // fields may end where a sum says so
        for (const s of sides) {
          const one = firstOf(sumsOf(s, low, step, [], [], [check.bits], [check.kind]));
          if (one) s.must = new Set([...s.must, ...one.cuts.filter((p) => p < s.head)]);
        }
      }
      if (tight) both.forEach((s, i) => s && (s.must = must[i]));
      try {
        span = count ? new Range(ask, count, low, step, 0, room, tight) : null;
        found = build(ask, say, span, low, step, odd, check, more);
        tries.push(found);
        break;
      } catch (e) {
        if (!(e instanceof Unknown)) throw e;
        why ??= e;
        apart ||= e.message === APART;
      }
    }
    both.forEach((s, i) => s && (s.must = must[i]));
    if (more) [say.rows, say.base] = before;
    return found;
  };

  // highest bits of a sum may never move and look like rest, so frames of another direction end later than they seem to
  const later = (check, side) => {
    for (const [other, fill, room] of fills) {
      if (other === side || !varying.includes(other) || size !== null) continue;
      const before = [other.rows, other.base];
      for (let n = 1; n <= min(room, check.bits - 2); n++) {
        [other.rows, other.base] = [before[0].map((r) => r + fill.repeat(n)), before[1] + n];
        const found = firstOf(sumsOf(other, low, step, [], [], [check.bits], [check.kind])) && attempt(check, varying);
        [other.rows, other.base] = before;
        if (found) {
          found.over = other === ask ? [n, 0] : [0, n];
          return found;
        }
      }
    }
    return null;
  };

  // highest bits of a sum may look like rest, so one of odd size was cut short if it fits a common size as well
  const usual = (check, side) => {
    const goal = USUAL.find((n) => n >= check.bits) ?? 0;
    if (goal === check.bits || !goal || size !== null || step > 1) return null;
    const before = both.map((s) => s && [s.rows, s.base]), over = [0, 0];
    let one = null;
    for (const [i, [s, fill, room]] of fills.entries()) {
      if (!varying.includes(s)) continue;
      const first = s === side ? goal - check.bits : 0;
      for (let n = first; n <= min(room, s === side ? first : 8); n++) {
        [s.rows, s.base] = [before[i][0].map((r) => r + fill.repeat(n)), before[i][1] + n];
        one = firstOf(sumsOf(s, low, step, [], [], [goal], [check.kind]));
        if (one) {
          over[i] = n;
          break;
        }
      }
      if (!one) break;
    }
    const found = one && attempt(one, varying);
    both.forEach((s, i) => s && ([s.rows, s.base] = before[i]));
    if (found) found.over = over;
    return found;
  };

  const varying = both.filter((s) => s && varied(s.rows));
  if (size === null || size > 0) {
    const sizes = size === null ? range(16, 2, -1) : [size], got = crcFor(ask, say, step, ones, sizes);
    let found = got && attempt(...got);
    if (found && got[1].length === varying.length && !folds(got[0].g) && (level === CRCS || !found.loose)) return found; // an xor of whole pieces looks like a crc as well
    const some = level === TURNED ? varying.filter((s) => turned.hopeful(s)) : [];
    if (some.length && (!found || found.loose || folds(got[0].g) || got[1].length < varying.length)) {
      // a factor of a check always fits too, so this one has to be another or to hold for more directions
      const fresh = (one) => one && (!got || rest(got[0].g, one[0].g) || one[1].length > got[1].length);

      const usual = turned.known(some, step);
      found = fresh(usual) && attempt(...usual);
      if (found && usual[1].length === varying.length && !found.loose) return found;
      if (count) ask.lowest = low ? count.at : count.at + count.bits;
      const other = turned.find(some, step, { say, ones: min(ones, EARLY), near, low });
      if (fresh(other)) {
        const [crc, sides, cuts] = other;
        crc.swapped = true;
        let more = 0;
        sides.forEach((side, i) => {
          let ends, word;
          [ends, word, more] = cuts[i];
          side.must = new Set([...ends, ...range(ends.at(-1) ?? 0, side.base + more - crc.bits + 1, word || WIDE * 99)]);
          side.may = new Set([0, ...side.must]);
        });
        found = attempt(crc, sides, more); // a last one of these is an answer if there are two
        if (found) return found;
      }
    }
    for (const side of level === SUMS ? varying : []) {
      const source = sumsOf(side, low, step, [], [], sizes);
      for (let i = 0; i < MOST; i++) {
        const got = firstOf(source);
        if (!got || !left.sums) break;
        left.sums--;
        found = usual(got, side);
        for (let more = 0; !found && varying.length === 2 && more <= min(ones, EARLY); more++) found = attempt(got, varying, more);
        found ||= later(got, side);
        if (found) return found;
        found = attempt(got, [side]);
        if (found && varying.length === 1) return found;
      }
    }
  }
  if (!tries.length || min(...tries.map((t) => t.free)) > 0) attempt(null, []);
  if (!tries.length) throw why;
  const found = least(tries, (t) => t.free);
  found.apart = apart;
  return found;
}

// an answer starts earlier, with bits which look like rest
function forward(side, more) {
  side.rows = side.rows.map((r) => "1".repeat(more) + r);
  side.base += more;
}

function build(ask, say, span, low, step, odd, check, more, apart = false) {
  const [look, reads, echo] = say ? answered(ask, say, low, step, span, apart) : [[], null, null];
  const made = () => built(ask, say, span, low, step, odd, check, more, look, reads, echo);
  if (apart || !look.some((x) => x.two)) return made();
  try {
    return made();
  } catch (e) {
    if (!(e instanceof Unknown)) throw e;
    return build(ask, say, span, low, step, odd, check, more, true);
  }
}

function built(ask, say, span, low, step, odd, check, more, look, reads, echo) {
  const weights = [null, null], sums = check && !(check instanceof Crc) ? check : null, k = sums ? sums.bits : 1;
  if (sums) {
    let minus = null, ends = look.flatMap((x) => [[x.at, x.to], [x.at + x.bits, x.to + x.bits]]);
    for (const x of look) { // nobody knows how many zeros stand at a low end of what is added
      if (x.kind !== "sum") continue;
      const [at, to] = low ? [x.at, x.to] : [x.at + x.bits, x.to + x.bits];
      ends = ends.filter((e) => e[0] !== at || e[1] !== to);
    }
    const stops = new Set([...ends.map((e) => e[0]), ...(span ? [span.a, span.b] : []), ...(reads ? [low ? reads.at : reads.at + reads.size] : [])]);
    for (const [i, side] of [ask, say].entries()) {
      if (!side?.check) continue;
      const stop = i ? new Set(ends.map((e) => e[1])) : stops;
      const known = reads && i ? range(reads.to, reads.to + reads.times * reads.bits, reads.bits).map((a) => [a, a + reads.bits]) : [];
      const one = firstOf(sumsOf(side, low, step, stop, known, [k], [sums.kind]));
      if (!one) throw new Unknown("a check follows from no fields we can tell");
      minus ??= sums.minus = one.minus;
      if (one.minus !== minus) throw new Unknown("requests and answers have different checks");
      if (!side.may) weights[i] = one.weights(low, side.head);
    }
  }
  const plan = new Plan(ask, say, low, step, span, look, reads, echo, weights, k);
  let [send, reply] = plan.items(), init = 0, cuts;
  if (sums) {
    const sides = [[send, ask], [reply, say]].filter(([, s]) => s?.check), got = settle(sums, sides, low, step);
    if (!got) throw new Unknown(APART);
    [init, cuts] = got;
    const fresh = sides.map(([items, s], i) => (cuts[i].length ? cutAnew(items, cuts[i], s, low) : items));
    if (ask.check) send = fresh[0];
    if (say?.check) reply = fresh.at(-1);
  }
  [send, reply] = grouped(send, reply);
  if (check && ask.check) send = [...send, "check"];
  if (check && say?.check) reply = [...reply, "check"];
  const { still } = plan.q, frames = ask.rows.length, unknown = still.filter((s) => !s).length;
  let free = still.filter((s, j) => !s && !(span && span.a <= j && j < span.b)).length + (span ? log2(new Set(ask.values).size) : 0);
  free = free * frames + ask.each * sum(ask.values);
  const same = twins(ask, span);
  free += 2 * frames * same;
  // a word nobody heard before is as good as unexplained
  const fresh = reads ? reads.bits * sum(say.values.map((v) => reads.times + (say.each && !echo ? v : 0))) - reads.hits : 0;
  const out = new Found(send, reply, check ? line(check, init, low) : "", odd, low, more, free + fresh, Boolean(ask.check) + Boolean(say?.check), same);
  [out.heard, out.new] = [span ? span.heard : [0, null], fresh];
  if (check) {
    if (check instanceof Crc && ask.check && ask.rows.every((r) => r.length === ask.rows[0].length)) out.crc = [copy(check), ask.rows[0].length - check.bits];
    const have = [ask, say].filter((s) => s?.check);
    out.proof = sums ? k * (sum(have.map((s) => new Set(s.rows).size)) - 2 * check.cuts.length - 1) : turned.proof(check, have);
    out.lone = sums !== null && have.length === 1 && have[0] === say && range(0, k).filter((j) => say.rows.some((r) => r.at(j - k) !== say.rows[0].at(j - k))).length === 1;
  }
  out.bare = !span && !ask.check && !same && 3 < unknown && unknown <= frames - 8;
  return out;
}

// columns which others tell, so a rule is missing
function twins(ask, span) {
  const { rows, head } = ask, seen = new Set(), every = filled(rows.length), cols = columns(rows, head), still = stills(cols, rows.length);
  const free = cols.filter((_, j) => !still[j] && !(span && span.a <= j && j < span.b)), few = free.length ** 2 * 16 > every; // so few frames make some columns alike by chance
  let n = 0;
  for (const c of few ? [] : free) {
    n += seen.has(c);
    seen.add(c).add(c ^ every);
  }
  if (span) {
    n += cols.slice(span.a, span.b).some((c) => seen.has(c));
    if (few && rows.length > 7) { // a bit next to a count which goes with one of its bits belongs to it
      const near = [span.a - 1, span.b].filter((j) => j >= 0 && j < head).map((j) => cols[j]);
      n += near.some((x) => cols.slice(span.a, span.b).some((c, i) => !still[span.a + i] && (x === c || x === (c ^ every))));
    }
  }
  if (ask.each && rows.length > 9) {
    const full = range(0, rows.length).filter((e) => ask.values[e]);
    for (const t of [0, -1]) n += full.length > 9 && new Set(full.map((e) => ask.words(e).at(t))).size === 1; // a word which never changes is none
  }
  if (free.length + 8 > rows.length) return n;
  const basis = [every]; // more frames than columns, so sums of others tell a rule as well
  for (let c of free) {
    for (const x of basis) if ((c ^ x) < c) c ^= x;
    if (c) basis.push(c);
  }
  return max(n, free.length + 1 - basis.length);
}

function line(check, init, low) {
  if (check instanceof Crc) {
    const { bits: k, xor } = check, last = low === check.turned ? xor : parseInt([...xor.toString(2).padStart(k, "0")].reverse().join(""), 2);
    return `crc ${k} poly ${hex(check.g & (1 << k) - 1)}${check.init ? ` init ${hex(check.init)}` : ""}${xor ? ` xor ${hex(last)}` : ""}`
      + (low === check.swapped ? "" : " refin") + (low === check.turned ? "" : " refout");
  }
  let end = check.minus ? " negate" : "";
  if (check.minus && init) [init, end] = [init - 1, ` xor ${hex((1 << check.bits) - 1)}`]; // one less with each bit turned is equal, and quicker on our chip
  return `${check.kind} ${check.bits}${init ? ` init ${hex(init)}` : ""}${end}`;
}

// how an answer follows from its request
function answered(ask, say, low, step, span, apart = false) {
  let [look, dark] = links(ask, say);
  if (dark.length) dark = added(ask, say, low, look, dark, new Set(span ? range(span.a, span.b) : []), apart, step);
  const echo = say.each ? echoed(ask, say, low) : null, more = say.each > 0 && !echo;
  if (!dark.length && !more) return [look, null, echo];
  let reads = recalled(ask, say, low, dark, more, step);
  const inside = (i) => i >= reads.at && i < reads.at + reads.size;
  const copies = look.filter((x) => x.kind === "xor" && inside(x.at) && inside(x.at + x.bits - 1)).flatMap((x) => range(x.to, x.to + x.bits));
  if (copies.length && dark.length) { // few places, so a bit of a word goes with a bit of its place by chance
    for (let ends; (ends = [min(...dark) - 1, max(...dark) + 1].filter((i) => copies.includes(i))).length;) dark = sorted(new Set([...dark, ...ends]));
    reads = recalled(ask, say, low, dark, more, step);
  }
  const end = reads.to + reads.times * reads.bits, keep = [];
  for (const x of look) { // a copy inside words of memory is chance
    for (const [a, b] of [[x.to, min(x.to + x.bits, reads.to)], [max(x.to, end), x.to + x.bits]]) {
      if (a < b) keep.push(new x.constructor(a, x.at + a - x.to, b - a, x.kind, x.kind === "xor" ? x.add.slice(a - x.to, b - x.to) : x.add));
    }
  }
  if (dark.some((i) => i < reads.to || i >= end)) throw new Unknown(ORPHAN);
  return [keep, reads, echo];
}

// repeated words of a request come back, returns xor or sum and a number
function echoed(ask, say, low) {
  const w = say.each;
  if (ask.each !== w) return null;
  const pairs = range(0, ask.rows.length).flatMap((e) => {
    const said = say.words(e);
    return ask.words(e).map((x, i) => [number(x, low), number(said[i], low)]);
  });
  if (!pairs.length) return null;
  const turned = ([x, y]) => (x ^ y) >>> 0, more = ([x, y]) => y - x & (1 << w) - 1;
  if (pairs.every((p) => turned(p) === turned(pairs[0]))) return ["xor", turned(pairs[0])];
  return w <= 16 && pairs.every((p) => more(p) === more(pairs[0])) ? ["sum", more(pairs[0])] : null;
}
