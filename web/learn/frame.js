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
