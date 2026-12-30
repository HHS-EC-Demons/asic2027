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
