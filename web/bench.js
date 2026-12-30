// our chip page, it opens on our open chip, and on our whole board a part comes up as a visitor touches it, words there say what this part does
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { D, INPUTS, LAMPS, LED_Z, OUTPUTS, PIN, W, ledX } from "./board.js";
import { DIE, bond, finger } from "./chip.js";
import { TOP } from "./die.js";
import { CAN, SCREEN, TURNED } from "./form.js";
import { Word } from "./letters.js";
import { SHARED } from "./owner.js";
import { carry } from "./parts.js";
import { Ring } from "./ring.js";
import { EASY, QUICK, Room, SPREAD } from "./room.js";
import { HOME, RAD, between, clamp, lens, mix } from "./shots.js";
import { HIDDEN, back, beside, covers, turned, view, wrap } from "./spots.js";
import { COLUMNS } from "./story.js";
import { Tags } from "./tags.js";
import { INSIDE, KINDS, NAMED, THINGS } from "./things.js";
import { ROW, SITE } from "./unpack.js";
import { View } from "./view.js";

// how our camera looks at one part and at our open chip, how near it comes, and how large letters of a name and of its sentence are for a part of SIZE
const WAYS = {
  wide: { part: { turn: -10, up: 42, fov: 30 }, chip: { turn: -8, up: 54, fov: 28 }, near: 8, name: 0.34, line: 0.145 },
  tall: { part: { turn: -96, up: 50, fov: 48 }, chip: { turn: -94, up: 63, fov: 34 }, near: 8.6, name: 0.44, line: 0.21 },
};
const CLOSE = 4; // our camera never comes closer to our open chip than this
const LOW = 600, BIG = 1.5; // a window lower than this many pixels gets larger letters, but at most this much larger
const SIZE = 1.9, MOST = 6; // a small part grows until it is this large, but no more than this many times
const HOP = 0.16; // how far a part comes up below a pointer
const TURN = 0.45, SWAY = 0.3; // a part up there turns this fast by itself, and one with a face only sways this far
const LIFT = 0.45; // seconds our lid takes
const FOLLOW = 8.5; // how fast our camera follows, nearly there after 5 / 8.5 seconds
const RISE = 0.1; // for each unit of board between two parts our camera rises by this part of its distance, so our board never rushes by
const LAP = 2.6, TAIL = 0.3; // seconds light needs around our chip, and how much of its way it covers
const ON = 1.3; // seconds after light left our die our second screen turns on, by then light is past it
const AWAKE = 12, CALM = 1.5; // seconds until all stands still after a visitor's last move, and until our last picture
const TAP = 8; // a hand that moved fewer dots than this meant one place
const NEAR = 0.35, FAR = 1.12, WHOLE = 2.2; // how near a visitor can zoom, and how far, compared with each view, a phone shows all of our board only from so far away
const DEEP = 0.55, TWICE = 400; // so near to our open chip our layout takes over, and so does a second tap within these milliseconds
const DIVE = 0.6; // seconds from our open chip down to its die
const LURE = 7, WAVE = 0.14, RUN = 24; // seconds from one ripple through all parts to a next one, how high it is, and units of board it runs in a second
const BARE = 0.004; // our board itself, a hair higher so a shade never flickers on it
const LEG = [2.5, 3.5]; // from our chip's middle legs lie between these two
const UP = 0.42, GROWN = 1.8; // how far a chosen memory comes up out of our die, and how much larger it gets
const FIRST = 0.9, STAY = 1.15; // seconds until a first part lights up by itself, and how long each one does

// a number that follows its goal like a spring without a bounce
class Soft {
  constructor() {
    this.at = this.lead = this.goal = 0;
  }

  step(f) {
    if (this.at === this.goal) return false;
    this.lead += (this.goal - this.lead) * f;
    this.at += (this.lead - this.at) * f;
    if (Math.abs(this.goal - this.at) + Math.abs(this.goal - this.lead) < 1e-3) this.at = this.lead = this.goal;
    return true;
  }
}

// from a place on our board to a line with corners
const away = ([x, z], points) => Math.min(...points.slice(1).map(([bx, bz], i) => {
  const [ax, az] = points[i], [dx, dz] = [bx - ax, bz - az], f = clamp(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz));
  return Math.hypot(x - ax - f * dx, z - az - f * dz);
}));

// levels of four wires while our pad sends a drawing, a clock, its dots, a low select and one wire at rest, 8 columns for each dot
function sent(bytes) {
  const data = new Uint8Array(COLUMNS * 4).fill(255);
  for (let c = 0; c < COLUMNS; c++) {
    data[c] = c & 4 ? 255 : 0;
    data[COLUMNS + c] = bytes[c >> 6] >> 7 - (c >> 3 & 7) & 1 ? 255 : 0;
  }
  return { data: data.fill(0, COLUMNS * 2, COLUMNS * 3), columns: COLUMNS };
}

const spare = new THREE.Matrix4(), way = new THREE.Matrix4();

export class Bench extends Room {
  // told hears what is chosen, deeper that a visitor wants to see more of our die, drawing lies on our pad and number is what our chip read there
  constructor(canvas, { told, deeper, drawing, number, ...rest }) {
    super(canvas, rest);
    Object.assign(this, { told, deeper, drawing, number, one: null, inner: null, over: null, inside: null, at: null, set: 0, busy: new Set(), angle: 0, lean: 0, speed: 0, zoom: 1, light: 0, flow: 1, run: 1, lure: 0, flight: null, tapped: 0, hasty: false, tour: 0 });
    this.follow = FOLLOW;
    this.back = 0;
    this.caster = new THREE.Raycaster();
    this.settle();
  }

  // our page is loaded, so our camera goes from our whole board to our open chip
  open() {
    this.shut = false;
    this.choose(this.main);
    Object.assign(this, { hasty: false, tour: 0 }); // nobody touched anything yet
  }

  // ---- what lies on our board, each thing has a box around it and pieces that move with it ----
  dress(scene) {
    const { sender, screen, lamps, things } = this;
    this.main = { kind: "chip", box: [0, 0, 6.9, 6.9, 0.65], pieces: [], large: true };
    const pad = { kind: "pad", box: [CAN.x, CAN.z, CAN.w, CAN.d, CAN.high], pieces: [sender.screen.group, ...sender.pins.places.map((_, i) => [sender.pins, i])], large: true };
    this.glass = { kind: "screen", pieces: [screen.group], large: true };
    things.unshift(this.main, pad, this.glass, ...Array.from({ length: SLOTS }, (_, n) => ({ kind: "lamp", n, box: [ledX(n), LED_Z, 0.3, 0.52, 0.26], pieces: [[lamps.base, n], [lamps.glass, n]] })));
    for (const [kind, lines] of Object.entries({ inputs: INPUTS, outputs: OUTPUTS, lines: LAMPS })) {
      const [[x0, x1], [z0, z1]] = [0, 1].map((k) => [Math.min, Math.max].map((most) => most(...lines.flat().map((p) => p[k]))));
      things.push({ kind, lines, area: [(x0 + x1) / 2, (z0 + z1) / 2, x1 - x0, z1 - z0, 0], pieces: [] });
    }
    things.push({ kind: "board", pieces: [] });
    for (const thing of things) Object.assign(thing, { rise: new Soft(), low: new Soft(), hop: new Soft() });
    sender.show(this.drawing);
    this.ring = new Ring(scene);
    this.edge = new Ring(scene, TOP + 0.045, 0.3); // a finer one inside our chip
    const word = () => new Word(scene, "Our chip", { em: 1, deep: 0, flat: true }); // shaders get made for a word with letters
    this.words = [0, 1].map(() => [word(), word()]); // a name with its sentence, new ones wait until old ones are gone
    this.title = [word(), word()];
    for (const { mesh } of [...this.words.flat(), ...this.title]) mesh.receiveShadow = false; // what floats would darken these
  }

  fill(town, { cells, own, blocks }) {
    this.cells = { ...cells, own };
    const kinds = Object.entries({ program: "imem", data: "dmem", tape: "tape" });
    this.blocks = blocks.map(({ name, x, y, size: [w, h] }, i) => ({ kind: kinds.find(([, part]) => name.includes(part))[0], i, x: x / 1000, y: y / 1000, w, h }));
    this.cap = new Word(this.chip.lid, "Open\nour chip", { em: 0.8, deep: 0.08, flat: true });
    this.legs(0); // shaders get made for legs with colours
    this.signals.load(sent(this.drawing.bytes));
    this.rises = this.die.memories.map(({ mesh }) => Object.assign(new Soft(), { mesh, seat: mesh.position.clone() }));
    this.tags = new Tags(town, (tall) => this.ends(tall));
    this.plan();
  }

  // where each named part of our open chip lies, a wire and a leg are near their own names
  ends(tall) {
    const { die, blocks, homes } = this, middle = (kind) => { const { x, y, w, h } = blocks.find((block) => block.kind === kind), at = die.at(x + w / 2, y + h / 2); return [at.x, at.z]; };
    const { tip, pad } = tall ? finger("left", 0.5) : finger("back", -5.5), { x, y, z } = bond(tip, pad).getPoint(0.45);
    return {
      ...Object.fromEntries(["program", "data", "tape"].map((kind) => [kind, middle(kind)])), helpers: ["x", "z"].map((k) => homes.reduce((sum, home) => sum + home[k] / SLOTS, 0)),
      bonds: [x, z, y], legs: tall ? [-LEG[1] + 0.2, -3.5 * PIN, 0.06] : [-2.85, 2.5 * PIN, 0.24],
    };
  }

  turned(tall) {
    const { x, z, w, d } = tall ? TURNED : SCREEN, [left, right] = this.title, bare = () => BARE;
    this.glass.box = [x, z, w, d, SCREEN.high];
    left.write(tall ? "Touch" : "Touch any part");
    right.write(tall ? "any part" : " ");
    for (const word of this.title) word.size(tall ? 0.92 : 1.2, tall ? 0.09 : 0.12);
    // on a phone our wires run between both halves
    left.lay(tall ? this.spot(-1.05, 5.5, 1) : this.spot(0, 8.8, 0.5), bare);
    right.lay(this.spot(1, 5.5), bare);
    this.chip?.face(tall);
    this.cap?.lay(this.spot(-2.1, 1.75), () => 0.323);
  }

  // a runs to a visitor's right and b comes nearer
  spot(a, b, part = 0) {
    const [x, z] = turned(this.tall, a, b);
    return { x, z, part, turn: this.tall ? Math.PI / 2 : 0 };
  }

  plan() {
    this.home = this.wide = HOME[this.tall ? "tall" : "wide"];
    this.night = HOME[this.tall ? "night" : "wide"];
    const { tall, canvas: { clientWidth: w, clientHeight: h } } = this;
    this.stage = this.tags?.fit(tall, [w, h], WAYS[tall ? "tall" : "wide"].chip, CLOSE);
    if (this.one && this.alive) this.lay();
  }

  // ---- what a visitor chose, inner is a part of our open chip ----
  choose(thing, inner = null) {
    this.stir();
    this.hasty = true;
    this.tour = null;
    if (thing === this.one && inner === this.inner) return;
    if (thing !== this.one) {
      this.settleDown();
      Object.assign(this, { one: thing, zoom: 1, back: 6, hold: 0 });
    }
    this.inner = inner;
    this.set = 1 - this.set;
    for (const word of this.words[this.set]) word.show(false, Infinity);
    this.lay();
    this.point(null);
    this.told(this.says());
  }

  leave() {
    if (!this.one) return;
    this.settleDown();
    Object.assign(this, { one: null, inner: null, zoom: 1, hold: 0 });
    this.stir();
    this.told(null);
  }

  // one step out, from a part inside to our open chip, and from there or from any other part to our whole board
  backward() {
    if (!this.inner) return this.leave();
    this.zoom = 1;
    this.choose(this.main);
  }

  // one part of each kind after another, our chip and all it holds come first
  onward() {
    this.pick(KINDS[(KINDS.indexOf(this.inner?.kind ?? this.one?.kind) + 1) % KINDS.length]);
  }

  // one of a kind from its middle, since most have some room there
  pick(kind) {
    if (INSIDE[kind]) return this.choose(this.main, this.piece(kind));
    this.at = [2.6, 8.4];
    this.choose(this.some(kind));
  }

  // a part of our open chip
  piece(kind) {
    return this.blocks.find((block) => block.kind === kind) ?? { kind, n: 0 };
  }

  some(kind) {
    const all = this.things.filter((thing) => thing.kind === kind);
    return all[all.length >> 1];
  }

  // a key came to this kind in our list
  mark(kind) {
    this.point(kind ? INSIDE[kind] ? { thing: this.main, inner: this.piece(kind) } : { thing: this.some(kind) } : null);
  }

  says() {
    const { one, inner } = this, [name, text] = inner ? INSIDE[inner.kind] : THINGS[one.kind];
    return { name: inner?.kind === "helper" ? `${name} ${inner.n + 1}` : name, text, chip: one === this.main, inner: Boolean(inner) };
  }

  // what was up goes home, and what made room comes back
  settleDown() {
    const { one, angle, lean, busy } = this;
    if (one) {
      one.last = { angle: Math.atan2(Math.sin(angle), Math.cos(angle)), lean };
      this.move(one, "rise", 0);
    }
    Object.assign(this, { angle: 0, lean: 0, speed: TURN });
    for (const thing of this.things) if (thing.low.goal) this.move(thing, "low", 0);
    if (one) busy.add(one);
  }

  move(thing, how, goal) {
    thing[how].goal = goal;
    this.busy.add(thing);
  }

  // our open chip has its words on a plate in front of it, and our camera sees all names at once
  sign() {
    const { tall, words: { [this.set]: [name, line] }, tags: { how }, things, main } = this, { name: title, text } = this.says(), { a, b, step, ground } = how.text, { plate: { w, d, b: mid } } = how, high = () => ground;
    name.write(title);
    line.write(tall ? wrap(text) : text);
    name.size(how.name, how.name * 0.1);
    line.size(how.line, how.line * 0.1);
    name.lay(this.spot(a, b), high);
    line.lay(this.spot(a, b + step + line.fall), high);
    const below = tall ? covers(things, main, [-w / 2, mid - d / 2, w, d], 0, tall) : [];
    for (const thing of things) {
      const low = Number(below.includes(thing) && !thing.large && thing.pieces.length > 0);
      if (thing.low.goal !== low) this.move(thing, "low", low);
    }
    this.close = this.stage;
  }

  // a chosen part floats above its place with words beside it, small parts below these words make room, and our camera sees all of it
  lay() {
    if (this.one === this.main) return this.sign();
    const { one, tall, things, canvas, words: { [this.set]: [name, line] } } = this, ways = WAYS[tall ? "tall" : "wide"], { name: title, text } = this.says(), bare = () => BARE;
    const [x, z, w, d, high] = one.box ?? one.area ?? [...this.at, 1, 1, 0], [wide, deep] = tall ? [d, w] : [w, d];
    const lifts = one.pieces.length > 0, size = Math.max(w, d, high), grow = lifts ? clamp(SIZE / size, 1, MOST) : 1, r = Math.hypot(w, d) * grow / 2;
    const reach = (across, down) => (one.large ? across * Math.cos(SWAY) + down * Math.sin(SWAY) : Math.hypot(across, down)) * grow / 2; // half of what a turning part needs
    const u = clamp(size * grow / SIZE / 1.5, 1, 2);
    name.write(title);
    line.write(wrap(text));
    // what floats covers more of our board behind it than in front of it, and it turns
    const low = lifts ? 0.6 * u : 0, gap = 0.3 * u, flat = 1 / Math.tan(ways.part.up * RAD), room = {
      side: Math.max(wide / 2, lifts ? reach(wide, deep) * 1.12 : 0) + gap, behind: Math.max(deep / 2, lifts ? reach(deep, wide) + (low + high * grow) * flat : 0) + gap, front: Math.max(deep / 2 + 0.1, lifts ? reach(deep, wide) - low * flat : 0) + gap / 2,
    };
    // letters get smaller again if words have no free place beside this part
    let big = tall ? 1 : clamp(LOW / canvas.clientHeight, 1, BIG), long, top, step, deepest, left, far, price;
    for (;; big = Math.max(1, big - 0.2)) {
      name.size(ways.name * u * big, ways.name * u * big * 0.1);
      line.size(ways.line * u * big, ways.line * u * big * 0.1);
      long = Math.max(name.long, line.long);
      [top, step] = [name.em * 0.78, line.em * 1.6];
      deepest = top + step + line.fall + line.em * 0.25;
      [left, far, price] = beside(things, one, back(tall, x, z), room, [long, deepest], flat, tall);
      if (big === 1 || price < HIDDEN) break;
    }
    name.lay(this.spot(left, far + top), bare);
    line.lay(this.spot(left, far + top + step + line.fall), bare);
    const below = covers(things, one, [left, far, long, deepest], flat, tall);
    for (const thing of things) {
      const low_ = Number(below.includes(thing) && !thing.large && thing !== one && thing.pieces.length > 0);
      if (thing.low.goal !== low_) this.move(thing, "low", low_);
    }
    const lift = lifts ? high * grow / 2 + low : 0;
    Object.assign(one, { seat: new THREE.Vector3(x, lift, z), middle: new THREE.Vector3(x, high / 2, z), grow });
    if (lifts) this.move(one, "rise", 1);
    const points = (lifts ? [[-r, 0], [r, 0], [0, -r], [0, r]] : [[-w / 2, -d / 2], [w / 2, -d / 2], [-w / 2, d / 2], [w / 2, d / 2]]).flatMap(([p, q]) => [-1, 1].map((s) => [x + p, lift + s * high * grow / 2, z + q]));
    for (const [p, q] of [[left, far], [left + long, far], [left, far + deepest], [left + long, far + deepest]]) {
      const [px, pz] = turned(tall, p, q);
      points.push([px, 0, pz]);
    }
    this.close = view(points, ways.part, ways.near * u, [canvas.clientWidth, canvas.clientHeight], 1.8, 0);
  }

  // ---- what lies below a pointer ----
  hit({ clientX, clientY, pointerType }) {
    const { canvas, camera, caster, one, main } = this, { clientWidth: w, clientHeight: h } = canvas;
    caster.setFromCamera({ x: clientX / w * 2 - 1, y: 1 - clientY / h * 2 }, camera);
    const { ray } = caster, { origin: o, direction: v } = ray, down = (y) => { const t = (y - o.y) / v.y; return [o.x + v.x * t, o.z + v.z * t]; };
    if (one?.rise.at > 0.5 && ray.distanceToPoint(one.seat) < Math.hypot(...one.box.slice(2)) * one.grow / 2) return { thing: one };
    // first what a pointer really touches, then what a finger may have meant
    const box = new THREE.Box3(), at = new THREE.Vector3(), [gx, gz] = down(0), unit = h / 2 / Math.tan(camera.fov * RAD / 2), rim = pointerType === "mouse" ? 3 : 22;
    if (one === main) {
      const { how: { plate }, group } = this.tags, up = down(0.37), more = o.distanceTo(at.set(up[0], 0.37, up[1])) / unit, [a, b] = back(this.tall, ...up);
      const name = this.tags.hit(up, 0) ?? (this.risen(ray) ? this.inner.kind : null) ?? this.tags.hit(up, more * (rim === 3 ? 3 : 18)), inner = name ? this.piece(name) : this.within(down(TOP), down(0.2));
      if (group.visible && !name && Math.abs(a - plate.a) < plate.w / 2 && Math.abs(b - plate.b) < plate.d / 2) return { thing: main };
      if (inner) return { thing: main, inner };
    }
    for (const wide of [0, rim]) {
      let best = null, least = Infinity;
      for (const thing of this.things) {
        if (!thing.box || thing.low.goal) continue;
        const [x, z, bw, bd, high] = thing.box, more = wide * o.distanceTo(at.set(x, 0, z)) / unit;
        box.min.set(x - bw / 2 - more, 0, z - bd / 2 - more);
        box.max.set(x + bw / 2 + more, high + 0.01, z + bd / 2 + more);
        if (!ray.intersectBox(box, at)) continue;
        const far = wide ? Math.hypot(gx - x, gz - z) : at.distanceTo(o);
        if (far < least) [least, best] = [far, thing];
      }
      if (best) return { thing: best };
    }
    if (Math.abs(gx) > W / 2 || Math.abs(gz) > D / 2) return null;
    const near = 0.12 + rim * o.distanceTo(at.set(gx, 0, gz)) / unit / 2, wire = this.things.find((thing) => thing.lines && Math.min(...thing.lines.map((line) => away([gx, gz], line))) < near);
    return { thing: wire ?? this.things.at(-1), at: [gx, gz] };
  }

  // a memory which came up lies in front of all else
  risen(ray) {
    const soft = this.rises[this.inner?.i];
    if (!soft || soft.at < 0.5) return false;
    soft.mesh.geometry.boundingBox ?? soft.mesh.geometry.computeBoundingBox();
    return ray.intersectsBox(soft.mesh.geometry.boundingBox.clone().applyMatrix4(soft.mesh.matrixWorld));
  }

  // parts of our open chip, one place at its die's height and one a little lower
  within([x, z], low) {
    if (Math.abs(x) < DIE.w / 2 && Math.abs(z) < DIE.d / 2) {
      const [ux, uy] = this.die.under({ x, z }), n = this.whose(ux, uy);
      return this.blocks.find((b) => ux > b.x && ux < b.x + b.w && uy > b.y && uy < b.y + b.h) ?? (n === SHARED ? { kind: "die" } : { kind: "helper", n });
    }
    if (Math.abs(x) < 2.15 && Math.abs(z) < 1.25) return { kind: "bonds" };
    const [near, far] = low.map(Math.abs).sort((p, q) => p - q);
    return far > LEG[0] && far < LEG[1] && near < 2.3 ? { kind: "legs" } : null;
  }

  // which thread most cells around one place work for
  whose(x, y) {
    const { n, site, row, own } = this.cells, votes = new Float32Array(SHARED + 1);
    for (let c = 0; c < n; c++) {
      const far = ((site[c] * SITE - x) ** 2 + (row[c] * ROW - y) ** 2) / 900;
      if (far < 1) votes[own[c]] += (1 - far) * (own[c] === SHARED ? 0.25 : 1);
    }
    return votes.indexOf(Math.max(...votes));
  }

  // ---- hands ----
  drag() {
    const { canvas } = this, hands = new Map();
    let from = null, pinch = null;
    const pair = () => { const [[ax, ay], [bx, by]] = [...hands.values()]; return { x: (ax + bx) / 2, y: (ay + by) / 2, far: Math.max(20, Math.hypot(ax - bx, ay - by)) }; };
    canvas.addEventListener("pointerdown", (e) => {
      if (this.shut || this.flight || hands.size > 1) return;
      canvas.setPointerCapture(e.pointerId);
      hands.set(e.pointerId, [e.clientX, e.clientY, e.timeStamp]);
      from = hands.size === 1 ? [e.clientX, e.clientY] : null;
      pinch = hands.size === 2 ? pair() : null;
      Object.assign(this, { held: true, spin: 0, speed: 0 });
      this.stir();
    });
    canvas.addEventListener("pointermove", (e) => {
      const last = hands.get(e.pointerId);
      if (this.shut || !last) return e.pointerType === "mouse" && !this.shut && !this.flight && this.hover(e);
      if (from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) < TAP) return;
      from = null;
      hands.set(e.pointerId, [e.clientX, e.clientY, e.timeStamp]);
      if (pinch) {
        const two = pair();
        this.nearer(pinch.far / two.far, two.x, two.y);
        pinch = two;
      } else if (this.one?.pieces.length) {
        const turn = (e.clientX - last[0]) * 0.011;
        this.angle += turn;
        this.speed = mix(this.speed, turn * 1000 / Math.max(4, e.timeStamp - last[2]), 0.5);
        this.lean = clamp(this.lean + (e.clientY - last[1]) * 0.008, -0.9, 1.3);
      } else this.swing(last, e, true);
      this.stir();
    });
    for (const name of ["pointerup", "pointercancel"]) canvas.addEventListener(name, (e) => {
      const last = hands.get(e.pointerId);
      if (!hands.delete(e.pointerId)) return;
      this.stir();
      pinch = null;
      if (hands.size) return;
      this.held = false;
      if (e.timeStamp - last[2] > 60) this.spin = this.speed = 0; // a hand that stopped first throws nothing
      if (from && name === "pointerup") this.tap(e);
    });
    canvas.addEventListener("pointerleave", (e) => e.pointerType === "mouse" && !this.held && this.point(null));
    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (!this.shut && !this.flight) this.nearer(Math.exp(e.deltaY * (e.deltaMode ? 30 : 1) * (e.ctrlKey ? 0.01 : 0.0016)), e.clientX, e.clientY);
    }, { passive: false });
  }

  tap(e) {
    const got = this.hit(e), { one, main } = this, twice = e.timeStamp - this.tapped < TWICE;
    this.tapped = e.timeStamp;
    if (twice && one === main && got?.inner) return this.deeper();
    if (!got || one && got.thing.kind === "board") return this.backward();
    if (got.thing === one && !got.inner) return;
    if (got.thing === main && one === main && got.inner.kind === this.inner?.kind && got.inner.n === this.inner.n) return this.backward(); // once more lets go
    this.at = got.at;
    this.choose(got.thing, got.inner);
  }

  hover(e) {
    const got = this.hit(e), on = got && got.thing.kind !== "board" && (got.thing !== this.one || got.inner);
    this.canvas.style.cursor = on ? "pointer" : "";
    this.point(got);
  }

  // a part below a pointer comes up a little
  point(got) {
    const over = got && got.thing !== this.one && got.thing.kind !== "board" ? got.thing : null, inside = got?.thing === this.one && got?.inner || null;
    if (over === this.over && inside?.kind === this.inside?.kind && inside?.n === this.inside?.n) return;
    if (inside) this.tour = null; // our visitor knows by now
    if (over !== this.over) {
      if (this.over) this.move(this.over, "hop", 0);
      if (over) this.move(over, "hop", 1);
    }
    Object.assign(this, { over, inside });
    this.stir();
  }

  // our camera goes nearer to what lies below these dots or further away, and past its end it goes home
  nearer(by, px, py) {
    this.stir();
    if (this.one) {
      this.zoom = clamp(this.zoom * by, NEAR, FAR + 0.01);
      if (this.zoom > FAR) this.backward();
      else if (this.zoom < DEEP && by < 1 && this.one === this.main) this.deeper();
      return;
    }
    const { canvas, camera, caster, home, wide: { from, to } } = this;
    caster.setFromCamera({ x: px / canvas.clientWidth * 2 - 1, y: 1 - py / canvas.clientHeight * 2 }, camera);
    const { origin: o, direction: v } = caster.ray, t = Math.min(60, -o.y / Math.min(v.y, -1e-3)), was = this.zoom, zoom = this.zoom = clamp(was * by, NEAR, this.tall ? WHOLE : 1), f = zoom / was;
    const mid = [o.x + v.x * t, 0, o.z + v.z * t].map((g, i) => g + (to[i] - g) * f), room = [W / 2, 0, D / 2].map((r) => r * Math.max(0, 1 - zoom)), next = mid.map((g, i) => clamp(g, home.to[i] - room[i], home.to[i] + room[i]));
    this.wide = { ...home, to: next, from: next.map((g, i) => g + (home.from[i] - home.to[i]) * zoom) };
  }

  // ---- down to our real layout and up again, its own camera has a place where our die fills a whole window, and there one picture takes over from another ----
  // where our camera stands if it sees what this view of our layout sees
  meet({ eye, x, y, w, h, focal }) {
    const { die } = this, plain = Math.tan(lens(30, w / h) * RAD / 2) / Math.tan(15 * RAD); // our lens opens this much more for a narrow window
    return { from: die.at(...eye).toArray(), to: die.at(x, y).toArray(), fov: 2 / RAD * Math.atan(h / 2 / focal / plain), blur: 0, lid: 1 };
  }

  // what a visitor touched last on our die, in micrometres
  spotted() {
    const { die: { die, homes, k }, inner } = this, block = this.blocks[inner?.i];
    // a memory has no wires on it, so we land where wires begin beside it
    if (block) return [block.x + block.w / 2, block.y + (block.y < die.height / 2 ? block.h + 12 : -12)];
    const home = inner?.kind === "helper" && homes[inner.n]?.[0];
    return home ? this.die.under(home) : [die.width / 2, die.height / 2];
  }

  // comes back once we are there, with that place
  dive() {
    const { pose, camera, canvas: { clientWidth: w, clientHeight: h }, die: { die: { width, height } } } = this, view = new View(width, height, false), at = this.spotted();
    view.size(w, h);
    this.stir();
    this.point(null);
    return new Promise((done) => {
      this.flight = { from: { ...pose, from: camera.position.toArray() }, to: this.meet(view.gate(...at)), t: 0, done: () => done(at) };
      Object.assign(this, { turn: 0, tilt: 0, spin: 0, follow: 1e9 });
    });
  }

  // nobody sees us now
  sleep() {
    this.shut = true;
    clearTimeout(this.later);
    cancelAnimationFrame(this.next);
    this.next = 0;
  }

  // our camera comes up from where a visitor left our layout
  up(view) {
    if (view) this.pose = this.lead = this.meet(view);
    Object.assign(this, { flight: null, follow: FOLLOW, zoom: 1, shut: false });
    this.stir();
  }

  // ---- pictures ----
  goal() {
    const { one, zoom, close, wide, flight, pose } = this;
    if (flight) return between(flight.from, flight.to, flight.t ** 2);
    if (!one) return wide;
    const left = this.calm || !pose ? 0 : Math.hypot(pose.to[0] - close.to[0], pose.to[2] - close.to[2]), far = zoom * (1 + Math.min(1, left * RISE));
    return { ...close, from: close.from.map((v, i) => close.to[i] + (v - close.to[i]) * far) };
  }

  act(dt) {
    const { one, inner, inside, main, over, edge, chip, die, lens: { main: { height: dots } }, camera, busy, renderer, words, title, cap, set, signals, flight, screen } = this;
    const pace = this.calm ? Infinity : dt, f = this.calm ? 1 : 1 - Math.exp(-dt * 11), height = dots * this.part;
    this.light += dt * this.flow;
    screen.show(...this.spread < ON ? [null, 0, null] : [this.drawing.bytes, Infinity, this.number]);
    // our lid stays off until all of our board is lit, opens a crack below a pointer and goes away once our chip is chosen
    const wave = this.ripple(dt, !this.shut && this.spread >= SPREAD && !one && !over);
    const off = this.spread < SPREAD || one === main ? 1 : over === main ? 0.42 : wave * 0.3, was = this.lid ?? off;
    this.cover(clamp(off, was - pace / LIFT, was + pace / LIFT));
    if (this.lid) die.act(dt, height, camera);
    chip.wires.act(pace, camera, this.far);
    const named = !this.shut && this.spread >= SPREAD && one === main && !flight, lit = one === main ? inside ?? inner ?? this.guide(dt, named) : null, known = (part) => (part?.kind === "helper" ? "helpers" : part?.kind);
    this.shine(dt, lit);
    this.tags.act(pace, named, known(inner), known(lit));
    this.lift(f);
    if (one && !this.held && !this.calm) {
      if (one.large && Math.abs(this.angle) < SWAY * 1.2 && Math.abs(this.speed) <= TURN) this.angle = mix(this.angle, SWAY * Math.sin(this.light * 0.9), 1 - Math.exp(-dt * 3));
      else {
        this.speed = mix(this.speed, this.flow * TURN * Math.sign(this.speed || 1), 1 - Math.exp(-dt * 2));
        this.angle += this.speed * dt;
      }
    }
    for (const thing of [...busy]) {
      const more = [thing.rise, thing.low, thing.hop].map((soft) => soft.step(f)).some(Boolean);
      if (thing.pieces.length) {
        this.stand(thing);
        renderer.shadowMap.needsUpdate = true;
      }
      if (!more && thing !== one) busy.delete(thing);
    }
    // new words come once old ones are gone, so two sentences never cross
    const start = !this.shut && this.spread >= SPREAD, now = one ? words[set] : title, old = [...words.flat(), ...title].filter((word) => !now.includes(word));
    for (const word of old) word.show(false, pace);
    const free = start && !flight && !old.some((word) => word.mesh.visible) && (one !== main || this.tags.up > 0.3);
    for (const word of now) word.show(free, pace);
    cap.show(start && one !== main && this.lid < 0.6, pace);
    for (const word of [...words.flat(), ...title, cap]) if (word.mesh.visible) word.fit(camera, height);
    const marked = over ?? (one ? one !== main && one : start && main);
    this.ring.act(pace, marked && marked.box, marked === main ? 0.15 : 0.1);
    edge.act(pace, this.around(lit), 0.03);
    // on touched wires runs what our pad really sends
    for (const [side, kind, from, to] of [[signals.in, "inputs", 0, 5.8], [signals.out, "outputs", signals.out.far - 6, signals.out.far + 1.2]]) {
      const on = (over ?? one)?.kind === kind;
      if (on && !side.power.value) side.front.value = from;
      side.power.value = clamp(side.power.value + (on ? pace : -pace) * 10);
      if (on) side.front.value = Math.min(to, side.front.value + pace * 6);
    }
    signals.shared.head.value = this.light * 32;
    signals.act();
  }

  // until a first touch one named part after another lights up, so everybody sees what is in there
  guide(dt, on) {
    if (this.tour === null || this.calm || !on) return null;
    this.tour += dt * this.flow;
    const kind = NAMED[Math.floor((this.tour - FIRST) / STAY)];
    return kind ? this.piece(kind) : null;
  }

  // a chosen memory comes up out of our die and grows, so its bits are easy to see
  lift(f) {
    const { rises, inner, one, main, die: { k } } = this;
    for (const [i, soft] of rises.entries()) {
      soft.goal = Number(one === main && inner?.i === i);
      if (!soft.step(f)) continue;
      const { mesh, seat, at } = soft, size = mix(1, GROWN, at);
      mesh.position.set(seat.x, seat.y, seat.z + at * UP / k);
      mesh.scale.set(size, size, size * (1 + at));
      this.dirty = true;
    }
  }

  // what a pointer or a visitor has chosen in our open chip gets light, and all helpers get some of it while a stronger one goes around
  shine(dt, lit) {
    const { one, over, chip, die, light } = this, kind = lit?.kind;
    this.glow(dt, (i) => kind === "helpers" ? [0.8 + 1.8 * Math.max(0, 1 - ((light * 0.9 - i / SLOTS) % 1 + 1) % 1 * 5), 0, 0.2] : kind === "helper" && lit.n === i ? [2.4, 0, 0.6] : [one?.n === i ? 1 : (over ?? one)?.kind === "lines" ? Number(Math.floor(light * 6) % SLOTS === i) : 0, 0, 0]);
    if (lit?.i >= 0) die.memories[lit.i].look(Math.floor(light * 90) % 512);
    // light runs around our closed chip only
    this.run = mix(this.run, Number(one !== this.main), 1 - Math.exp(-dt * 10));
    this.legs(kind === "legs" ? 0.2 : 0);
    chip.wires.gold.emissiveIntensity = kind === "bonds" ? 1.2 : 0;
  }

  // where a part in our chip with a clear edge lies on our board
  around(part) {
    const { die, blocks } = this, block = blocks[part?.i];
    if (part?.kind === "die") return [0, 0, DIE.w, DIE.d];
    if (!block) return null;
    const { x, z } = die.at(block.x + block.w / 2, block.y + block.h / 2);
    return [x, z, block.w * die.k, block.h * die.k];
  }

  // light runs around our chip, first along its front from left to right
  legs(all) {
    const { chip: { legs }, tint = this.tint = new THREE.Color() } = this, n = legs.all / 4;
    for (let i = 0; i < legs.all; i++) {
      const k = i >> 2, lap = [k, 3 * n - 1 - k, 2 * n - 1 - k, 3 * n + k][i & 3] / legs.all; // front, back, right and left
      const light = all || (this.calm ? 0 : this.flow * this.run * Math.max(0, 1 - ((this.light / LAP - lap + 1) % 1) / TAIL) ** 2);
      legs.setColorAt(i, tint.setRGB(1 + light * 9, 1 + light * 4, 1 - light * 0.6));
    }
    legs.instanceColor.needsUpdate = true;
  }

  // until a first touch a ripple runs from our chip through all parts now and then, so everybody sees each one is loose, tells how high it is at our chip
  ripple(dt, on) {
    if (this.lure === null || this.calm) return 0;
    if (this.over || this.one && this.one !== this.main) this.lure = this.tour = null; // our visitor knows by now
    else if (on) this.lure += dt * this.flow;
    const t = this.lure === null ? -1 : (this.lure % LURE) - 0.5, wave = (far) => Math.max(0, Math.sin(Math.PI * clamp((t - far / RUN) / 0.45)));
    for (const thing of this.things) {
      if (!thing.pieces.length || !thing.box) continue;
      const high = wave(Math.hypot(thing.box[0], thing.box[1]));
      if (!high && !thing.wave) continue;
      thing.wave = high;
      this.busy.add(thing);
    }
    return wave(0);
  }

  // moves one part to where it is by now
  stand(thing) {
    const { rise: { at: up }, low: { at: low }, hop: { at: hop }, wave = 0, box, pieces, seat, middle, grow } = thing;
    if (!up && !low && !hop && !wave) return carry(pieces, null);
    way.makeTranslation(0, (hop * HOP + wave * WAVE) * (1 - up) - low * (box[4] + 0.08), 0);
    if (up) {
      const { angle, lean } = thing === this.one ? this : thing.last, at = middle.clone().lerp(seat, up), size = mix(1, grow, up);
      way.multiply(spare.makeTranslation(at)).multiply(this.tall ? spare.makeRotationZ(lean * up) : spare.makeRotationX(lean * up)).multiply(spare.makeRotationY(angle * up));
      way.multiply(spare.makeScale(size, size, size)).multiply(spare.makeTranslation(-middle.x, -middle.y, -middle.z));
    }
    carry(pieces, way);
  }

  frame(now) {
    const dt = this.tick(now, this.weak && this.steady && !this.busy.size ? EASY : QUICK);
    if (dt === null) return;
    const fresh = this.dirty;
    this.idle = this.held ? 0 : this.idle + dt;
    this.dirty = false;
    if (this.calm && !fresh) {
      if (this.idle > 0.4) this.rest();
      return;
    }
    if (this.spread < SPREAD) {
      this.spread += dt * (this.held || this.hasty ? 4 : 1);
      this.idle = 0;
    }
    if (this.flight) {
      this.idle = 0;
      this.flight.t = this.calm ? 1 : Math.min(1, this.flight.t + dt / DIVE);
    }
    const tired = this.idle > AWAKE;
    this.flow = mix(this.flow, Number(!tired), 1 - Math.exp(-dt * 3));
    this.quiet = tired ? this.quiet + dt : 0;
    this.step(dt);
    if (this.flight?.t === 1) this.flight.done();
    if (this.quiet > CALM) this.rest();
  }
}
