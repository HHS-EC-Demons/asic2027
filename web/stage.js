// our front page, a drawing runs over four wires into our chip, which names it
import { Close } from "./close.js";
import { CHIP, PROOF } from "./form.js";
import { Links } from "./links.js";
import { Real } from "./real.js";
import { Ring } from "./ring.js";
import { EASY, QUICK, Room, SPREAD } from "./room.js";
import { back, between, clamp, ease, mix, shots } from "./shots.js";
import { FLY, Signs } from "./signs.js";
import { DRAWN, LANDS, LEAVES, SENT, TRIP, WAIT, part } from "./story.js";
import { Words } from "./words.js";

export { Bench } from "./bench.js"; // our chip page, both share one file with three.js

const NEAR = 0.85; // our lid comes off after this part of our way to our die, so its bright frame never sweeps by
const LIFT = 0.35; // seconds our lid takes
const RAISE = 0.4; // and our large screen until it stands on our die
const CLEAR = 3.5; // a camera nearer than this dives past our large screen, so this sinks first
const GLIDE = 0.6; // and it takes this long to its place behind ten numbers
const AWAKE = 12; // seconds our scenes repeat after a visitor's last move, then each runs on to its best moment and stays there
const CALM = 2; // seconds until light has left our wires by then
const WAY = [0, 1, 2, 3, 3, 4, 5, 6, 7]; // which scene each stop of our page shows
// scenes with a drawing that comes in, a close look at some of its dots, ten numbers for this drawing, our chip's answer, a real board and links to go on
const ARRIVING = 2, CLOSE = 3, NAMING = 4, ANSWER = 5, REAL = 6, END = 7;
const [OUT, SEE, TRUE] = [NAMING, ANSWER, REAL].map((scene) => WAY.indexOf(scene)); // stops where our camera has left our chip's inside, where it sees an answer, and a real board
const STAY = 2.4; // seconds our film shows an answer
const ON = 0.1; // light of our answer goes along with whoever has scrolled more than this part of its way
const RUNS = 0.45, EDGE = 0.25; // seconds light of a next drawing runs over our wires before its first dot leaves these, and until it is at our chip's edge
const BACK = 1; // a phone sees little to each side, so halfway to and from a second board our camera is this much further away
const BOARD = 8.2; // last part of an answer's way over its wires, from our chip's edge on

export class Stage extends Room {
  // told hears which scene our film shows, desk says what a visitor does with our form and links, and pin lays these over our 3D things
  constructor(canvas, { told, desk, links, pin, ...rest }) {
    super(canvas, rest);
    Object.assign(this, { told, desk, links, pin, story: null, drawing: null, waits: false, film: false, flies: false, t: 0, scroll: 0, raised: 0, aside: 0 });
    this.full = false; // shapes of our closest look are the last part of us
    this.light = 150; // how far light has come, so our wires show how a message starts
    this.flow = 1;
    this.settle();
  }

  // all is loaded, so our first scene starts
  open(drawing) {
    Object.assign(this, { shut: false, drawing, t: this.calm ? DRAWN : 0 });
    this.stir();
  }

  async tune() {
    await super.tune();
    this.close.calm = this.calm;
  }

  dress(scene) {
    this.keys = new Links(scene, this.links.slice(0, -1));
    this.proof = new Links(scene, this.links.slice(-1), PROOF);
    this.real = new Real(scene, this.small);
    this.ring = new Ring(scene); // around our chip once a visitor points at it
  }

  async fill(town, layout) {
    const { die, small, calm, camera } = this;
    this.signs = new Signs(town, die, this.screen);
    this.close = new Close(die, layout, { small, calm, camera });
    await new Promise((go) => setTimeout(go));
    this.words = new Words(town, die, this.close.word);
  }

  turned(tall) {
    for (const one of [this.keys, this.proof, this.real, this.signs, this.words]) one?.face(tall);
    this.front = undefined; // print on our lid turns as well
  }

  // our shots stand at even steps on our way down, one window each
  plan(w, h) {
    this.shots = shots(this.tall);
    this.night = this.shots.night ?? null;
    const way = document.querySelector("section").offsetHeight * WAY.length - h;
    this.stops = WAY.map((_, i) => way * i / (WAY.length - 1));
  }

  // sideways drags turn our board, a finger still scrolls up and down
  drag() {
    let from = null, down = null;
    const area = document.documentElement;
    area.addEventListener("pointerdown", (e) => {
      if (this.shut || e.target.closest("a:not(#lid), button, #pad")) return;
      this.stir();
      from = down = [e.clientX, e.clientY, e.timeStamp];
      this.swept = false;
      this.held = true;
      this.spin = 0;
    });
    area.addEventListener("pointermove", (e) => {
      if (this.shut) return;
      if (!this.calm || from) this.stir();
      if (!from) return;
      this.swept ||= Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 8;
      this.swing(from, e);
      from = [e.clientX, e.clientY, e.timeStamp];
    });
    // a tap ends our film, but not a second one on Send
    area.addEventListener("pointerup", (e) => {
      const still = down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 8 && e.timeStamp - down[2] < 300;
      if (still && this.film && this.t > DRAWN + 0.8) this.stop();
      down = null;
    });
    for (const name of ["pointerup", "pointercancel"]) {
      area.addEventListener(name, (e) => {
        if (from && e.timeStamp - from[2] > 60) this.spin = 0; // a hand that stopped first throws nothing
        from = null;
        this.held = false;
        this.hold = 0.6;
        this.stir();
      });
    }
  }

  // what a visitor drew, nothing is sent yet
  ink(drawing) {
    Object.assign(this, { drawing, waits: true, story: null, reel: null, heard: false, known: false, t: DRAWN });
    this.close.aim(null, null);
    this.stir();
  }

  press(name) {
    this.sender.press(name);
    this.stir();
  }

  // follows a drawing from our pad to our second screen, a story may come a little later
  play(drawing) {
    if (this.story?.drawing.n !== drawing.n) this.ink(drawing);
    this.waits = this.known = false;
    if (!this.calm) Object.assign(this, { film: true, t: DRAWN, begin: this.pose, hold: 0 }); // else an answer stays in view
    this.stir();
  }

  // first part of a recording, enough to light our wires
  hear(wave) {
    this.heard = true;
    this.signals.load(wave);
    this.stir();
  }

  show(story, reel) {
    if (this.drawing && this.drawing.n !== story.drawing.n) return;
    this.story = story;
    this.reel = reel;
    this.picture = -1;
    this.signals.load(story.wave);
    this.close.aim(story, reel);
    this.words.left(story.none);
    reel.news = () => this.prepare();
    this.stir();
  }

  // shapes of our closest look come last, our graphics card gets these before a first dive needs them
  prepare() {
    this.dirty = true;
    if (!this.shut || this.full || !this.close.ready()) return;
    this.full = true;
    this.close.fill();
    this.unseen();
    this.act(0);
    this.draw();
    this.tell("close");
  }

  stop() {
    this.film = false;
    this.stir();
  }

  goal() {
    const { story, t, shots, tall } = this, [first, wires, arrive, above] = shots.scroll;
    if (!this.film) {
      const { stops, scroll } = this, last = stops.length - 2;
      const i = clamp(stops.findLastIndex((y) => y <= scroll + 1), 0, last);
      const all = [first, wires, arrive, ...this.close.shots(tall) ?? [arrive, arrive], above, shots.screen, shots.real, shots.end];
      const f = ease((scroll - stops[i]) / (stops[i + 1] - stops[i])), way = between(all[i], all[i + 1], f);
      return i < SEE || !tall ? way : back(way, BACK * Math.sin(Math.PI * f));
    }
    // each shot holds still for a while, and a move to its next one takes about a second
    const keys = [[DRAWN, this.begin ?? first], [DRAWN + 0.7, shots.pad], [SENT + 0.2, shots.pad], [SENT + 2.1, wires]];
    if (story) {
      keys.push([LANDS - 2, wires], [LANDS - 0.7, arrive], [story.name - 0.5, between(arrive, above, 0.2)], [story.name + 0.4, above]);
      keys.push([story.named, above], [story.named + 1, shots.both]);
      keys.push([story.leave, shots.both], [story.leave + TRIP, shots.screen]); // light of our answer flies along
    }
    const i = keys.findLastIndex(([at]) => at <= t);
    if (i === keys.length - 1) return keys[i][1];
    return between(keys[i][1], keys[i + 1][1], ease((t - keys[i][0]) / (keys[i + 1][0] - keys[i][0])));
  }

  look(dt) {
    super.look(dt);
    const { camera, pose: { to }, film } = this, scene = WAY[this.spot()];
    if (!film && (scene < 2 || scene > ANSWER)) this.pin({ from: camera.position.toArray(), to, fov: camera.fov }, scene);
  }

  // which stop a visitor is at
  spot() {
    const far = this.stops.map((y) => Math.abs(y - this.scroll));
    return far.indexOf(Math.min(...far));
  }

  act(dt) {
    const { story, t, chip, die, signals, signs, screen, lens, camera, stops } = this, pace = this.calm ? Infinity : dt, height = lens.main.height * this.part;
    this.glow(dt, (i) => (story ? story.slotAt(i, t) : [0, 0, 0]));
    const off = Number(this.spread < SPREAD || this.pose.lid > NEAR), was = this.lid ?? off, lid = clamp(off, was - pace / LIFT, was + pace / LIFT);
    if (lid) {
      this.gates();
      die.act(dt, height, camera);
    } else this.picture = -1; // nobody sees our gates below a shut lid
    this.close.act(dt, { far: this.far / die.k, here: !this.film && this.scroll > stops[2] && this.scroll < stops[OUT], camera, height, tired: this.tired });
    chip.wires.act(pace, camera, this.far);
    // light walks over our board, then rushes into our chip, and an answer walks on to our second screen
    const quiet = story && !this.film ? clamp((story.end - t) / 0.2) : 1; // a loop ends in a short fade
    signals.shared.head.value = this.light += dt * this.flow * 32;
    const run = (s) => 5.8 * part(s, 0, 1.3) + signals.in.far * part(s, 1.3, 1.9);
    const [again] = story && !this.film && WAY[this.spot()] === ARRIVING ? this.span(ARRIVING) : [-Infinity]; // light runs in anew for each round
    signals.in.front.value = run(Math.min(t - SENT - 0.1, 0.55 + (t - again) * 3));
    signals.in.back.value = lid && t < story?.done ? run(t - story.whole + FLY + 1.4) : 0; // on our open chip light leaves its wires with our last dot
    signals.in.power.value = (story || this.heard) && t > SENT ? quiet : 0;
    signals.out.front.value = story?.found ? (signals.out.far - BOARD) * part(t, story.leave, story.leave + 0.65) + (BOARD + 1.2) * part(t, story.leave + 0.65, story.land - 0.15) : 0;
    signals.out.power.value = quiet;
    signals.act();
    this.write(dt);
    const scene = !this.film ? null : t < LANDS - 1.6 || !story ? 1 : t < story.name - 0.4 ? ARRIVING : t < story.leave ? NAMING : ANSWER;
    this.told(scene);
    const open = ease((lid - 0.7) / 0.3) * clamp(1 - this.close.shared.show.value * 4); // our lid would cut through ten numbers
    // words lie on our lid while this is shut, on our die once this is far away, on real wires and on our board
    const which = scene ?? WAY[this.spot()];
    this.known ||= t >= story?.done; // a number stays on our second screen once our chip has told it
    screen.show(...story ? story.answer(this.known && which !== NAMING && which !== ANSWER ? story.end : t) : [null, 0, null]);
    const free = which < ARRIVING || which === END ? lid < 0.02 : which === CLOSE ? this.close.tile && this.close.deep < 0.1 : which === REAL || lid > 0.9;
    this.words.act(pace, free && !this.shut ? which : -1, camera, height);
    const { leave, done } = story ?? {}, goes = t > leave && t < done && this.flies;
    const out = story && free && (which === ANSWER ? t < leave + LEAVES + 0.3 : [ARRIVING, NAMING].includes(which)) && (this.film || this.far > CLEAR);
    this.raised = clamp(this.raised + (out ? pace : -pace) / RAISE);
    this.aside = clamp(this.aside + ([NAMING, ANSWER].includes(which) ? pace : -pace) / GLIDE);
    signs.act({ up: ease(this.raised), side: ease(this.aside), open, goes, ends: story && !this.film && which === ARRIVING ? this.span(which)[1] : Infinity }, story, t);
    // no window shows our second board while our camera is inside our chip, so it comes and goes there
    this.real.act(pace, which === REAL && !this.shut, which >= NAMING || this.real.group.visible && camera.position.x > 8, this.calm);
    const front = !this.film && this.scroll > stops[TRUE] + 1; // our last view is from our board's front in any window
    if (front !== this.front) {
      this.front = front;
      chip.face(this.tall && !front);
    }
    this.cover(lid);
  }

  // our pad shows what a visitor draws, or a hand draws it once more, then ink turns into dots and these leave row after row
  write(dt) {
    const { story, t, sender, keys, proof, drawing, stops, film, scroll } = this, desk = this.desk(), mine = desk.on && !film;
    if (drawing && !this.shut) {
      const { bytes } = drawing, over = mine || !bytes || story && t > story.done;
      sender.show(drawing, over ? {} : { drawn: t < DRAWN ? part(t, 0.15, DRAWN - 0.15) : 1, line: part(t, DRAWN + 0.1, SENT - 0.1), sent: part(t, SENT, SENT + 1.4) });
    }
    sender.rim.emissiveIntensity = desk.on ? 1.6 : 0;
    desk.warm.forEach((on, i) => (sender.warm.value[i] = Number(on || Boolean(i && this.waits && drawing?.bytes))));
    // large keys come up as somebody gets to our second board, and to our page's end
    const [more, up] = [SEE, TRUE].map((i) => (film ? 0 : clamp((scroll - stops[i]) / (stops[i + 1] - stops[i]) * 2 - 1)));
    if (up !== this.up) this.renderer.shadowMap.needsUpdate = true;
    this.up = up;
    const { hot, held } = desk, n = keys.names.length, lit = this.ring.power.value;
    this.ring.act(dt, Math.max(hot, held) > n && this.spread >= SPREAD ? [0, 0, CHIP, CHIP] : null, 0.15);
    if ([sender.act(dt), keys.act(dt, up, desk), proof.act(dt, more, { hot: hot - n, held: held - n }), lit !== this.ring.power.value].some(Boolean)) this.dirty = true;
  }

  // our die shows what our gates did since last picture
  gates() {
    const { reel, die, t } = this;
    if (!(reel?.n > 0)) return;
    const f = Math.max(0, reel.picture(t));
    if (f < this.picture || this.picture < 0) {
      this.picture = -1;
      reel.stored.forEach((words, m) => die.memories[m].fill(words)); // time went back
    }
    reel.writes(this.picture, f, (m, at, word) => die.memories[m].write(at, word));
    for (let i = Math.max(this.picture + 1, f - 12); i <= f; i++) reel.nets(i, (nets, a, b) => die.switched(nets, a, b));
    if (f > this.picture) reel.rows(f, (m, at) => die.memories[m].look(at));
    this.picture = f;
  }

  // part of our story each scene repeats, from where to where, and a moment at which it stays once nobody moves anything
  span(scene) {
    const { whole, name, named, leave, done, end } = this.story, still = done + 1;
    return [[0, end, still], [0, LANDS, LANDS], [LANDS - FLY - RUNS, whole + 1.4, LANDS + 2], [whole, name - 0.2, whole + 0.5],
      [name - 0.1, leave + 1.2, named + 0.9], [0, still, still], [0, still, still], [0, end, still]][scene];
  }

  // story time, each scene repeats its own part
  pass(dt) {
    const { story, film, stops } = this;
    if (this.calm) { // visitors who want no motion get that moment at once
      if (story) this.t = this.waits && !WAY[this.spot()] ? DRAWN : this.span(WAY[this.spot()])[2];
      return;
    }
    if (!story) { // stays with our wires until an answer comes
      this.t = Math.max(this.t, Math.min(this.heard && !this.waits ? LANDS - 2.1 : film ? SENT : 0, this.t + dt));
      return;
    }
    if (film) {
      this.flies = true;
      this.t += dt;
      if (this.t > story.done + STAY) this.film = false;
      return;
    }
    const spot = this.spot(), scene = WAY[spot], [from, to, best] = this.span(scene), before = this.t, { leave, done } = story, soon = leave - 0.1;
    // light of our answer goes where a visitor scrolls, there and back
    const way = (this.scroll - stops[OUT]) / (stops[SEE] - stops[OUT]), along = way > ON && way < 1 - ON, off = before > leave && before < done;
    if (!off) this.flies = along || scene === ANSWER;
    if (along || off && scene === NAMING && this.flies) {
      this.at = spot;
      if (before < soon) this.t += dt * Math.max(2, (soon - before) * 6);
      else if (along && this.flies) this.t = mix(before, leave + WAIT + TRIP * way, 1 - Math.exp(-dt * 12));
      else this.t = Math.max(leave, before - dt * 2);
      return;
    }
    if (scene === ARRIVING && !this.raised) this.t = from + EDGE; // a drawing starts to come in once our chip is open, light of its wires is there already
    if (scene === ANSWER && this.at > spot && this.known) this.t = best; // whoever comes back up finds our answer still there
    this.at = spot;
    if (!scene && this.waits && before <= DRAWN) { // a visitor may go on with a drawing
      this.t = Math.min(DRAWN, before + dt);
      return;
    }
    const hurry = scene === ANSWER ? soon : from;
    this.t += dt * (this.t < hurry ? Math.max(2, (hurry - this.t) * 4) : 1);
    if ((to === best || this.tired && before <= best) && this.t > best) this.t = best;
    else if (this.t > to) this.t = from;
  }

  // one picture, and a next one only while something moves
  frame(now) {
    const moved = this.scroll !== scrollY, dt = this.tick(now, this.weak && this.steady && !moved ? EASY : QUICK);
    if (dt === null) return;
    this.scroll = scrollY;
    this.idle = moved || this.held || this.film ? 0 : this.idle + dt;
    this.tired = this.calm || this.idle > AWAKE;
    const { t } = this, fresh = moved || this.dirty;
    this.dirty = false;
    if (this.calm && !fresh) {
      if (this.idle > 0.2) this.rest();
      return;
    }
    if (this.spread < SPREAD) { // light spreads faster for whoever starts with something
      this.spread += dt * (moved || this.held || this.waits || this.film ? 4 : 1);
      this.idle = 0;
    } else this.pass(dt);
    const over = this.tired && t === this.t && this.close.over;
    this.quiet = over ? this.quiet + dt : 0;
    this.flow = this.calm ? 0 : mix(this.flow, Number(!over), 1 - Math.exp(-dt * 3)); // light slows down, then stands
    this.step(dt);
    if (this.steady && !moved) this.close.ready();
    if (this.quiet > CALM && !this.calm) this.rest();
  }
}
