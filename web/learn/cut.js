// cuts frames into fields of our language, once it is known what their bits do, a port of learn/cut.py
import { pieces } from "./checks.js";
import { first, least, most, order, range, same, size as wide, sorted, sum } from "./python.js";
import { columns, moving, number, PIECE, PLACES, stills, Unknown, WIDE } from "./rule.js";

const { ceil, floor, max, min } = Math;
const signed = (n) => (n < 0 ? "" : "+") + n;

// a field of a frame, src tells where an answer gets it from
export class Item {
  constructor(name, bits, times = "", { value = null, src = "", span = null } = {}) {
    Object.assign(this, { name, bits, times, value, src, span });
  }

  toString() {
    return `${this.name}:${this.bits}${this.times}${this.src ? `=${this.src}` : this.value !== null ? `=${this.value}` : ""}`;
  }
}

// a count with more values than were heard, since a longest frame may not have come yet
//
// room tells how many bits of an exchange fit a tape, as longer ones never come as a whole, tight takes no zeros above it
export class Range {
  constructor(ask, count, low, step, least, room = null, tight = false) {
    const still = quiet(ask);
    let [a, b] = [count.at, count.at + count.bits];
    if (step > 1) [a, b] = [floor(a / step) * step, ceil(b / step) * step];
    else if (ask.may) {
      if (b > max(...ask.may)) throw new Unknown("a count stands behind all fields");
      [a, b] = [max(...[...ask.may].filter((p) => p <= a)), min(...[...ask.may].filter((p) => p >= b))];
    }
    const values = ask.rows.map((r) => number(r.slice(a, b), low)), few = min(...values), top = max(...values), more = count.values[0] - values[0];
    this.heard = [few, top];
    if (values.some((v, e) => v + more !== count.values[e])) throw new Unknown("a count shares its field with other bits");

    // share of frames with this count which fit
    const [base, each] = [sum(count.base), sum(count.each)], heard = (v) => (room ? max(0, 1 - (base + each * (v + more)) / room) : 1);

    const rate = values.length / max(sum(range(few, top + 1).map(heard)), 0.5);
    this.high = top;
    for (let left = 8; left > 0 && this.high < 255;) { // 1 of 3,000 times a longest one lies above this
      const share = heard(++this.high);
      left -= rate * share;
      if (!share) this.high = 255;
    }
    this.low = max(0, least - more); // a shortest one may not have come either, and no frame gets another reading by this
    this.grown = false;
    while (b - a < wide(this.high) && step === 1 && !ask.may && !tight) {
      const at = low ? b : a - 1; // zeros above a count belong to it
      if (at < 0 || at >= ask.head || !still[at] || ask.rows[0][at] === "1" || ask.must.has(low ? b : a)) break;
      [a, b] = low ? [a, b + 1] : [a - 1, b];
      this.grown = true;
    }
    [this.wish, this.high] = [this.high, min(this.high, 2 ** (b - a) - 1)]; // a field may be too short for what we expect
    [this.a, this.b, this.add] = [a, b, more];
  }
}

const quiet = (side) => stills(columns(side.rows, side.head), side.rows.length);

// places where fields of a head end
class Cuts {
  constructor(side, low, step, weights, k, still) {
    if (!weights?.length) weights = null;
    Object.assign(this, { side, low, step, still, weights, unit: weights ? k : step });
    this.at = new Set([0, side.head, ...[...side.must].filter((p) => p < side.head)]);
    this.solid = []; // numbers nobody may cut
    for (let j = 1; j < side.head; j++) {
      if (still[j] !== still[j - 1]) {
        if (!side.may || side.may.has(j)) this.at.add(j);
      } else if (weights && !still[j]) {
        const x = weights[j - 1], y = weights[j];
        if (low ? y !== (x + 1) % k : x !== (y + 1) % k) this.at.add(j);
      }
    }
  }

  // one number from a to b
  keep(a, b) {
    this.solid.push([a, b]);
    this.at = new Set([...[...this.at].filter((p) => p <= a || p >= b || this.side.must.has(p)), a, b]);
  }

  // may a field have its lowest bit at this end
  allows(p) {
    if (this.side.may) return this.side.may.has(p);
    if (!this.weights) return p % this.step === 0;
    const i = this.low ? p : p - 1;
    return i < 0 || i >= this.side.head || this.still[i] || this.weights[i] === 0;
  }

  broken() {
    const at = [...this.at], { may } = this.side;
    if (this.solid.some(([a, b]) => at.some((p) => a < p && p < b))) return true;
    return may ? at.some((p) => !may.has(p)) : at.some((p) => p % this.step);
  }

  whole(a, b) {
    return this.solid.some(([x, y]) => x === a && y === b);
  }

  spans() {
    const ends = sorted(this.at);
    return ends.slice(1).map((b, i) => [ends[i], b]);
  }
}

// a cut in a copy is a cut in what was copied
function join(ask, say, links) {
  for (let size = 0; size !== ask.at.size + say.at.size;) {
    size = ask.at.size + say.at.size;
    for (const k of links) {
      for (let t = 0; t <= k.bits; t++) {
        if (!say.at.has(k.to + t) && !ask.at.has(k.at + t)) continue;
        say.at.add(k.to + t);
        ask.at.add(k.at + t);
      }
    }
  }
}

// cuts a long piece, into parts of one size if all of it repeats
function shorten(cuts, a, b, flips = "") {
  const n = b - a, { unit } = cuts, best = max(floor(PIECE / unit) * unit, unit);
  let size = best;
  if (n > 2 * PIECE) { // many tiny words keep a host busy
    const repeats = (w) => n % w === 0 && w % unit === 0 && flips.slice(0, max(flips.length - w, 0)) === flips.slice(w);
    size = [...range(best, 5, -1), ...range(best + 1, WIDE + 1), 5, 4, 3].find(repeats) ?? best;
  }
  for (const p of cuts.low ? range(a + size, b, size) : range(b - size, a, -size)) cuts.at.add(p);
}

// fields of both frames, echo tells how repeated words of an answer follow these of a request
export class Plan {
  constructor(ask, say, low, step, count, links, reads, echo, weights, k) {
    Object.assign(this, { ask, say, low, links, reads, echo, count });
    const still = moving(ask).map((x) => !x), same = say && quiet(say);
    for (const link of links) { // what may change in a request may change in its copy
      if (link.kind === "xor") for (let t = 0; t < link.bits; t++) same[link.to + t] &&= still[link.at + t];
    }
    const q = this.q = new Cuts(ask, low, step, weights[0], k, still), a = this.a = say && new Cuts(say, low, step, weights[1], k, same);
    if (count) q.keep(count.a, count.b);
    if (reads) { // a place is low bits of a number, what stands above does not count
      q.at.add(low ? reads.at : reads.at + reads.size);
      q.solid.push([reads.at, reads.at + reads.size]);
      if (reads.size < PLACES) q.at.add(low ? reads.at + reads.size : reads.at);
      this.remembered();
      a.at.add(reads.to).add(reads.to + reads.times * reads.bits);
    }
    for (const link of links) if (link.kind === "sum") this.lower(link);
    for (const link of links) {
      if (link.kind === "sum") {
        q.keep(link.at, link.at + link.bits);
        a.keep(link.to, link.to + link.bits);
      } else a.at.add(link.to).add(link.to + link.bits);
    }
    if (say) this.join();
    this.fit();
  }

  // nothing cuts words of memory
  remembered() {
    const { to, times, bits } = this.reads;
    this.a.at = new Set([...this.a.at].filter((p) => p <= to || p >= to + times * bits));
  }

  // zeros at a low end of what is added leave lowest bits as these were, but all belong to one number
  lower(link) {
    const { low } = this;
    for (;;) {
      let [at, to] = low ? [link.at, link.to] : [link.at + link.bits, link.to + link.bits];
      if (this.q.allows(at) && this.a.allows(to)) return;
      if (low) [at, to] = [at - 1, to - 1];
      const other = this.links.find((x) => x.to <= to && to < x.to + x.bits && x.at - x.to === at - to && (x.kind === "xor" ? x.add[to - x.to] === "0" : x.spare));
      if (!other || link.bits === PIECE) throw new Unknown("a number of an answer starts at a place where no field starts");
      other.bits--;
      if (other.kind === "sum") other.spare--; // its highest bit, as no carry got there
      else other.add = low ? other.add.slice(0, -1) : other.add.slice(1);
      if (low) [link.at, link.to] = [at, to];
      else [other.at, other.to] = [other.at + 1, other.to + 1];
      link.bits++;
      link.add *= 2;
    }
  }

  join() {
    join(this.q, this.a, this.links);
    if (this.reads) this.remembered();
    if (this.q.broken() || this.a.broken()) throw new Unknown("two rules cut one number at two places");
  }

  // no field is longer than our language allows, and long ones fall into parts of one size
  fit() {
    const { q, a: says, reads } = this, source = new Map();
    for (const link of this.links) if (link.kind === "xor") for (let t = 0; t < link.bits; t++) source.set(link.at + t, link.add[t]);
    for (const [a, b] of q.spans()) {
      if (b - a <= PIECE || q.whole(a, b) || q.side.may) continue;
      const flips = range(a, b).map((p) => source.get(p) ?? "").join("");
      shorten(q, a, b, flips.length === b - a ? flips : "");
    }
    if (!this.say) return;
    this.join();
    for (const [a, b] of says.spans()) {
      const memory = reads && reads.to <= a && a < reads.to + reads.times * reads.bits;
      const solid = q.side.may && this.links.some((k) => k.to < b && a < k.to + k.bits); // a copy of a field nobody may cut
      if (b - a > PIECE && !memory && !solid && !says.whole(a, b) && !says.side.may) shorten(says, a, b);
    }
    this.join();
  }

  // ---- names ----
  // both frames as lists of fields
  items() {
    const { q, count, reads, low } = this, { rows, each } = this.ask, ask = [], names = new Map();
    let n = 0, fixed = 0;
    for (const [a, b] of q.spans()) {
      let item;
      if (count && a === count.a) item = new Item("count", b - a, "", { value: `${count.low}..${count.high}` });
      else if (q.still.slice(a, b).every(Boolean)) item = new Item(`fix${++fixed}`, b - a, "", { value: number(rows[0].slice(a, b), low) });
      else if (reads && a <= reads.at && reads.at < b) item = new Item("place", b - a);
      else item = new Item(`any${++n}`, b - a);
      item.span = [a, b];
      names.set(`${a} ${b}`, item.name);
      ask.push(item);
    }
    if (each) ask.push(new Item("word", each, this.times()));
    return this.say ? [ask, this.answers(names, fixed)] : [ask, []];
  }

  times(more = 0) {
    if (!this.count) return `*${more}`;
    const add = more + this.count.add;
    return add ? `*count${signed(add)}` : "*count";
  }

  answers(names, fixed) {
    const say = [], { rows, each } = this.say, { low, reads: r } = this, whole = r && each > 0;
    for (const [a, b] of this.a.spans()) {
      if (r && a === r.to) {
        if (!whole) say.push(new Item("got", r.bits, r.times > 1 ? `*${r.times}` : "", { src: "memory[place]", span: [a, b] }));
        continue;
      }
      if (this.a.still.slice(a, b).every(Boolean)) {
        say.push(new Item(`fix${++fixed}`, b - a, "", { value: number(rows[0].slice(a, b), low), span: [a, b] }));
        continue;
      }
      const link = first(this.links, (k) => k.to <= a && b <= k.to + k.bits), at = link.at + a - link.to, key = `${at} ${at + b - a}`;
      if (!names.has(key)) throw new Error("a copy of no field");
      const name = names.get(key), used = new Set(say.map((i) => i.name));
      const x = link.kind === "sum" ? link.add : number(link.add.slice(a - link.to, b - link.to), low);
      let one = name;
      for (let n = 2; used.has(one); n++) one = `${name}x${n}`;
      say.push(new Item(one, b - a, "", { src: x ? name + (link.kind === "sum" ? "+" : "^") + x : name, span: [a, b] }));
    }
    if (whole) say.push(new Item("got", r.bits, this.times(r.times), { src: "memory[place]" }));
    else if (each) {
      const [kind, x] = this.echo;
      say.push(new Item("word", each, this.times(), { src: "word" + (x ? (kind === "xor" ? "^" : "+") + x : "") }));
    }
    return say;
  }
}

const free = (name) => name.startsWith("any");

// fields of one size which follow each other are a repeated word, also in an answer which holds all of these
export function grouped(send, reply) {
  if (send.some((i) => i.times)) return [send, reply];
  const runs = [[]];
  let run = [];
  for (const i of send) {
    if (free(i.name) && run.length && run.at(-1).bits === i.bits) run.push(i);
    else {
      run = free(i.name) ? [i] : [];
      runs.push(run);
    }
  }
  run = most(runs, (r) => r.length);
  if (run.length < 3) return [send, reply];
  const at = send.indexOf(run[0]), n = run.length, names = new Map(run.map((i, k) => [i.name, k]));

  // which of these an answer holds, and what it adds to each
  const asked = (i) => {
    const [name] = i.src.split(/[+^]/);
    return names.has(name) ? [names.get(name), i.src.slice(name.length), i.bits] : null;
  };

  const said = reply.map(asked), word = new Item("word", run[0].bits, `*${n}`), from = said.findIndex(Boolean);
  if (from >= 0) {
    const add = said[from][1];
    if (!same(said.slice(from, from + n), range(0, n).map((k) => [k, add, word.bits])) || said.slice(from + n).some(Boolean) || reply.some((i) => i.times)) return [send, reply];
    reply = [...reply.slice(0, from), new Item("word", word.bits, word.times, { src: "word" + add }), ...reply.slice(from + n)];
  }
  return [[...send.slice(0, at), word, ...send.slice(at + n)], reply];
}

// which field of a request comes back in an answer, and what is done with it
function asked(item) {
  const m = /^(\w+?)(?:([+^])(\d+))?$/.exec(item.src);
  return m ? [m[1], m[2] || "^", Number(m[3] || 0)] : ["", "^", 0];
}

// what is done with all bits from x to y as one number, null if no single xor or sum does this
function done(parts, x, y, low) {
  let add = null, turned = "";
  for (let [a, b, kind, value] of parts) {
    if (b <= x || a >= y) continue;
    if (kind === "+") {
      if (add !== null || a < x || b > y || (low ? b < y : a > x)) return null; // what it carries has to end here
      [add, value] = [value * 2 ** (low ? a - x : y - b), 0];
    }
    const bits = value.toString(2).padStart(b - a, "0");
    turned += (low ? [...bits].reverse().join("") : bits).slice(max(x - a, 0), y - a);
  }
  if (add === null) return ["^", number(turned, low)];
  return turned.includes("1") ? null : ["+", add];
}

// same frames with many of these bits in one repeated word, as short programs need few fields, null if nothing repeats
//
// a sum cuts each field into pieces of k bits, 0 if no check depends on this
export function packed(send, reply, low, step, k) {
  const names = send.map((i) => i.name), said = reply.map(asked);
  if (send.some((i) => i.times)) return joined(send, reply, said);
  const ends = [0], runs = [];
  send.forEach((i, n) => {
    ends.push(ends.at(-1) + i.bits);
    if (free(i.name)) for (let m = n - 1; m >= 0 && free(names[m]); m--) runs.push([m, n + 1]);
  });
  let best = null;
  for (const [first, last] of runs) {
    const x = ends[first], y = ends[last], some = names.slice(first, last), at = range(0, said.length).filter((j) => some.includes(said[j][0]));
    if (at.length && (!same(at.map((j) => said[j][0]), some) || at.at(-1) - at[0] + 1 !== at.length || reply.some((i) => i.times))) continue;
    const parts = at.map((j, n) => [ends[first + n], ends[first + n + 1], ...said[j].slice(1)]);
    const lowest = (fields) => new Set(fields.flatMap(([a, b]) => range(0, b - a, k).map((j) => (low ? a + j : b - 1 - j))));
    const all = k ? lowest(some.map((_, n) => [ends[first + n], ends[first + n + 1]])) : null;
    for (let w = max(step, 3); w <= min(WIDE, floor((y - x) / 2)); w++) {
      if ((y - x) % w || w % step) continue;
      const words = range(x, y, w).map((a) => [a, a + w]);
      if (k) {
        const now = lowest(words);
        if (now.size !== all.size || [...now].some((p) => !all.has(p))) continue;
      }
      const how = words.map(([a, b]) => done(parts, a, b, low));
      if (how.some((h) => !h || !same(h, how[0]))) continue;
      const rank = [send.length - (last - first), w > PIECE, -w];
      if (!best || order(rank, best[0]) < 0) best = [rank, first, last, at, w, `*${(y - x) / w}`, how[0]];
    }
  }
  if (!best) return null;
  const [, first, last, at, w, times, [kind, value]] = best, word = new Item("word", w, times, { src: "word" + (value ? kind + value : "") });
  return [[...send.slice(0, first), new Item("word", w, times), ...send.slice(last)], at.length ? [...reply.slice(0, at[0]), word, ...reply.slice(at.at(-1) + 1)] : reply];
}

// a field in front of repeated words which is one of these
function joined(send, reply, said) {
