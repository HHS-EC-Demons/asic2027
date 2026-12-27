// one scene, one camera and one clock
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { SCREEN, TURNED, board } from "./board.js";
import { Budget, measure } from "./budget.js";
import { Chip } from "./chip.js";
import { Close } from "./close.js";
import { Die } from "./die.js";
import { CAN } from "./form.js";
import { Lens } from "./lens.js";
import { Lamps, parts } from "./parts.js";
import { redraw } from "./picture.js";
import { Screen } from "./screen.js";
import { Sender } from "./sender.js";
import { Signals } from "./signal.js";
import { Signs } from "./signs.js";
import { aside, between, clamp, ease, isTall, lens, mix, near, shots, swift } from "./shots.js";
import { LISTEN, TYPE } from "./story.js";
import { Words } from "./words.js";

const FOLLOW = 12; // how fast our camera follows a scroll, nearly there after 5 / 12 seconds
const BACK = 6; // and how fast our board turns back after a drag
const BLINK = 0.53; // seconds our caret is on, then off
const NEAR = 0.85; // our lid comes off after this part of our way to our die, so its bright frame never sweeps by
const LIFT = 0.35; // seconds our lid takes
const AWAKE = 12; // seconds our scenes repeat after a visitor's last move, then each runs on to its best moment and stays there
const CALM = 2; // seconds until light has left our wires by then
const PAUSE = 100; // milliseconds until our graphics card has drawn all it still had to
const QUICK = 11, EASY = 28; // least milliseconds from one picture to a next one, and on a weak computer while only lights move
// milliseconds of a first picture with few dots, a card at rest is up to three times slower than one at work, so these are rough
const STRONG = 3, GOOD = 8, FAIR = 14, SLOW = 45;
const DOTS = 6e6; // most dots of one picture, a very large screen gets fewer for each of its own
const WAY = [0, 1, 2, 3, 4, 4, 5, 0]; // which scene each stop of our page shows, our whole board starts and ends it
const ANSWER = 6; // stop where our chip's answer comes

// soft lamps around our table, seen only as reflections
function sky(renderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#07130d");
  const lamp = (x, y, z, w, h, power, tint) => {
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h).toNonIndexed(), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(power), side: THREE.DoubleSide }));
    mesh.position.set(x, y, z);
    mesh.lookAt(0, 0, 0);
    scene.add(mesh);
  };
  lamp(-6, 7, -9, 10, 4, 5, "#fff4e0");
  lamp(9, 6, -6, 3, 9, 3.4, "#dff1ff");
  lamp(2, 11, 3, 9, 3, 1.8, "#ffffff");
  lamp(-11, 3, 5, 2, 7, 2.5, "#ffdca8");
  lamp(5, 3, 11, 12, 2, 1.2, "#e6fff0");
  const maker = new THREE.PMREMGenerator(renderer);
  const map = maker.fromScene(scene, 0.02).texture;
  maker.dispose();
  return map;
}

const LONG = 50000; // corners of a shape worth a list

// a Mac stops for about 30 ms at each new list of corners, so a small shape repeats its corners in place of one
function unlist({ geometry, count = 1 }) {
  const { index, attributes, drawRange, instanceCount = count } = geometry ?? {};
  // words share one list, and a shape without copies gets many later
  if (!index || drawRange.count < Infinity || !instanceCount || index.count * instanceCount > LONG) return;
  for (const [name, { array, itemSize, normalized, isInstancedBufferAttribute }] of Object.entries(attributes)) {
    if (isInstancedBufferAttribute) continue;
    const next = new array.constructor(index.count * itemSize);
    for (let i = 0, k = 0; i < index.count; i++) {
      for (let j = 0, at = index.array[i] * itemSize; j < itemSize; j++) next[k++] = array[at + j];
    }
    geometry.setAttribute(name, new THREE.BufferAttribute(next, itemSize, normalized));
  }
  geometry.setIndex(null);
}

// one shape for each kind that throws a shadow, else a first drawing would stop for their shaders
function shades(sun) {
  const scene = new THREE.Scene(), shape = new THREE.PlaneGeometry(), material = new THREE.MeshDepthMaterial({ side: THREE.BackSide });
  const [many, tinted] = [0, 1].map(() => new THREE.InstancedMesh(shape, material, 1));
  tinted.setColorAt(0, new THREE.Color());
  scene.add(sun.clone(), new THREE.Mesh(shape, material), many, tinted);
  return scene;
}

const rest = () => new Promise((go) => setTimeout(go));

export class Stage {
  #dirty = false;
  // told hears which scene our film shows, typed gets keys of our 3D sender, desk says what a visitor does in our form, pin lays this form over our sender and tell hears which part of us is ready
  constructor(canvas, { calm, told, typed, desk, pin, tell }) {
    Object.assign(this, { canvas, calm, told, typed, desk, pin, tell, story: null, text: "", film: false, t: 0, scroll: 0, turn: 0, tilt: 0, spin: 0, held: false, hold: 0 });
    this.shut = true; // one picture stands still until our whole page is loaded
    this.full = false; // and shapes of our closest look are the last part of it
    // our lens holds all depth, and an opaque canvas without any costs a weak chip a fifth less
    const context = canvas.getContext("webgl2", { alpha: false, depth: false, stencil: false, antialias: false });
    const renderer = new THREE.WebGLRenderer({ canvas, context });
    this.renderer = renderer;
    renderer.capabilities.getMaxAnisotropy(); // costs nothing now, and later up to 60 ms once a card is at work
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.shadowMap.autoUpdate = false;
    this.small = Math.min(innerWidth, innerHeight) < 600;
    // most dots for each pixel of our window, then a part of these and samples for each, a weak computer moves with fewer of both and still rests with all
    this.most = Math.min(devicePixelRatio, this.small ? 2 : 1.5);
    this.still = { sharp: 1, samples: 4 };
    this.moving = this.mode = { sharp: Math.max(Math.min(1, 1 / this.most), 2 / 3), samples: 0 };
    this.budget = new Budget();
    this.hurry = 1; // part of these dots while our camera flies, when nobody sees fine details
    this.part = 1; // how much of our picture gets drawn
    this.idle = this.quiet = this.clock = 0;
    this.light = 150; // how far light has come, so our wires show how a message starts
    this.flow = 1;
    this.next = 0; // our next picture, none while our page rests
    this.lens = new Lens(renderer);
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 120);
    this.pose = null;
    this.resize();
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.drag();
  }

  // something changed, so a picture has to come
  set dirty(on) {
    this.#dirty = on;
    if (on) this.wake();
  }

  get dirty() {
    return this.#dirty;
  }

  wake() {
    clearTimeout(this.later);
    if (this.next || !this.alive || this.shut) return;
    this.last = performance.now() - QUICK;
    this.next = requestAnimationFrame(this.frame);
  }

  // a visitor moved something, so our scenes go on
  stir() {
    this.idle = this.quiet = 0;
    this.dirty = true;
  }

  async start(layout) {
    await this.table();
    this.tell("board");
    await this.town(await layout);
    this.tell("chip");
    await Promise.all(this.ready);
    this.tell("shaders");
    await this.warm();
    await this.tune();
    this.frame = this.frame.bind(this);
    this.alive = true;
    this.look(0);
    this.act(0);
    this.draw();
    this.tell("first");
  }

  // all is loaded, so our first scene starts
  open(text) {
    Object.assign(this, { shut: false, text, t: this.calm && this.story ? this.best(0) : 0 });
    this.stir();
  }

  // a few pictures nobody sees tell how fast this computer draws
  async tune() {
    const { renderer, still, moving } = this;
    this.look(0);
    this.act(0);
    const cost = this.cost = await measure(renderer.getContext(), () => this.draw());
    this.weak = cost > STRONG;
    if (!this.weak) this.moving = still;
    else if (cost < GOOD) this.moving = { ...still, samples: 0 };
    else this.hurry = 0.75;
    if (cost > FAIR) moving.sharp *= clamp(Math.sqrt(FAIR / cost), 0.7, 1);
    if (cost > SLOW) this.calm = this.close.calm = true; // pictures come only when a visitor moves something
    if (cost > 3 * SLOW) { // no real graphics card at all
      this.most *= moving.sharp;
      this.still = this.moving = { sharp: 1, samples: 0 };
    }
    this.mode = this.moving; // what comes first is a flight or our film
    this.resize();
  }

  // our board with all its parts needs no layout, small steps keep our page free meanwhile
  async table() {
    const { renderer } = this;
    const scene = this.scene = new THREE.Scene();
    scene.background = new THREE.Color("#04120b");
    scene.fog = new THREE.Fog("#04120b", 24, 62);
    scene.environment = sky(renderer);
    scene.environmentIntensity = 0.62;
    const sun = new THREE.DirectionalLight("#fff0d8", 2.5);
    sun.position.set(-11, 17, -9);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -18, right: 18, top: 14, bottom: -14, near: 4, far: 42 });
    sun.shadow.bias = -0.0004;
    sun.shadow.normalBias = 0.02;
    scene.add(sun);
    await rest();
    scene.add(parts());
    await rest();
    this.sender = new Sender(scene);
    this.lamps = new Lamps(scene);
    this.screen = new Screen(scene, { ...SCREEN, low: 0.35, high: 1.15, wide: SCREEN.w - 0.4 });
    await rest();
    await this.face();
    this.ready = [this.lens.ready(), this.compile(scene), this.compile(shades(sun))];
  }

  // our chip with everything in there
  async town(layout) {
    const { canvas, renderer, scene, ready } = this, town = new THREE.Group();
    scene.add(town);
    const [slots, soft] = [this.slots, this.soft] = [0, 1].map(() => ({ value: Array.from({ length: SLOTS }, () => new THREE.Vector3()) }));
    const die = this.die = new Die(renderer, layout, { small: this.small, slots: soft });
    ready.push(this.compile(die.photo.scene, die.photo.target), this.compile(die.group));
    this.homes = die.homes.map((h) => h?.[0] ?? die.at(layout.width / 2, layout.height / 2));
    await rest();
    this.chip = new Chip(town, die);
    this.signals = new Signals(town, die);
    this.signs = new Signs(town, slots, this.homes);
    this.close = new Close(die, layout, { small: this.small, calm: this.calm });
    this.seat = new THREE.Vector3();
    await rest();
    this.words = new Words(town, die, this.close.word);
    await this.face();
    ready.push(this.compile(town));
    // a phone may take our graphics memory while a page rests, and these pictures live only there
    canvas.addEventListener("webglcontextrestored", () => {
      this.lens.renew();
      this.fit(this.mode);
      redraw();
      scene.environment = sky(renderer);
      die.photo.renew();
      die.photo.draw();
      renderer.shadowMap.needsUpdate = this.dirty = true;
    });
  }

  // shaders get made side by side while we build on, each for its own target and not for a screen, so nothing compiles twice
  compile(part, target = this.lens.main) {
    const { renderer, scene, camera } = this;
    part.traverse(unlist);
    renderer.setRenderTarget(target);
    const ready = renderer.compileAsync(part, camera, part.isScene ? part : scene);
    renderer.setRenderTarget(null);
    return ready;
  }

  // each first use of a shader is slow, so all of these come before our first picture
  async warm() {
    const { renderer } = this;
    for (const program of renderer.info.programs) {
      program.getUniforms();
      program.getAttributes();
    }
    await this.die.photo.draw(true);
    this.unseen();
    renderer.shadowMap.needsUpdate = this.dirty = true;
  }

  // one picture nobody sees holds all shapes, also those our film shows later
  unseen() {
    const { scene, camera, lens } = this, off = [];
    scene.traverse((o) => o.visible || off.push(o));
    for (const o of off) o.visible = true;
    lens.render(scene, camera, { focus: 10, open: 0, shine: 0 });
    for (const o of off) o.visible = false;
  }

  // a wide window looks at our board from its front and a tall one from its left side, so all that carries letters turns
  async face() {
    const { tall, renderer } = this;
    if (!this.screen) return; // still being built
    this.sender.screen.face(CAN, tall);
    this.screen.face(tall ? TURNED : SCREEN, tall);
    for (const part of [this.chip, this.signs, this.words]) part?.face(tall);
    if (this.ground?.tall !== tall) await this.paint(tall);
    renderer.shadowMap.needsUpdate = this.dirty = true;
  }

  // pads and soft shades on our board belong to one place of our screen, so another needs new pictures
  async paint(tall) {
    const { scene, small, ground } = this, made = this.ground = Object.assign([], { tall });
    for (const part of board(small ? 110 : 200, tall)) {
      made.push(part);
      await rest();
    }
    if (this.ground !== made) return; // turned back meanwhile
    scene.add(...made);
    for (const { geometry, material } of ground ?? []) {
      geometry.dispose();
      for (const name of ["map", "roughnessMap"]) material[name]?.dispose();
      material.dispose();
    }
    scene.remove(...ground ?? []);
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    this.fit(this.mode);
    this.camera.aspect = w / h;
    const tall = isTall(w / h), turned = tall !== this.tall;
    this.tall = tall;
    this.shots = shots(tall);
    // our shots stand at even steps on our way down, one window each
    const way = document.querySelector("section").offsetHeight * WAY.length - h;
    this.stops = WAY.map((_, i) => way * i / (WAY.length - 1));
    if (this.alive) { // a new size leaves our canvas empty
      this.look(0);
      this.act(0);
      this.draw();
    }
    this.dirty = true;
    if (turned) this.face();
  }

  // gives our canvas its dots, all of these or only as many as a moving picture may have,
  // a new size stops a busy graphics card for up to 90 ms and an idle one for 12, so this comes only while our page rests
  fit(mode) {
    const { canvas, renderer, lens, most } = this, { clientWidth: w, clientHeight: h } = canvas;
    this.mode = mode;
    this.part = mode === this.moving ? this.budget.part : 1;
    renderer.setPixelRatio(Math.max(1 / Math.min(w, h), Math.min(most, Math.sqrt(DOTS / (w * h))) * mode.sharp));
    renderer.setSize(w, h, false);
    lens.resize(canvas.width, canvas.height, this.part, mode.samples);
  }

  // sideways drags turn our board, a finger still scrolls up and down
  drag() {
    let from = null, down = null;
    const area = document.documentElement, ray = new THREE.Raycaster(), at = new THREE.Vector2();
    const key = (e) => {
      if (!this.sender || this.film || e.target.closest("a, button, input")) return undefined;
      ray.setFromCamera(at.set(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / this.canvas.clientHeight * 2), this.camera);
      return this.sender.under(ray.ray);
    };
    area.addEventListener("pointerdown", (e) => {
      if (this.shut || e.target.closest("a, button, input")) return;
      this.stir();
      const letter = key(e);
      if (letter) {
        e.preventDefault();
        return this.typed(letter);
      }
      from = down = [e.clientX, e.clientY, e.timeStamp];
      this.held = true;
      this.spin = 0;
    });
    area.addEventListener("pointermove", (e) => {
      if (this.shut) return;
      if (!this.calm || from) this.stir();
      if (!from) {
        if (e.pointerType === "mouse") this.canvas.classList.toggle("key", Boolean(key(e)));
        return;
      }
      const turn = -(e.clientX - from[0]) * 0.006;
      this.turn += turn;
      this.spin = mix(this.spin, turn * 1000 / Math.max(4, e.timeStamp - from[2]), 0.5);
      if (e.pointerType === "mouse") this.tilt = clamp(this.tilt + (e.clientY - from[1]) * 0.003, -0.5, 0.35);
      from = [e.clientX, e.clientY, e.timeStamp];
    });
    // a tap ends our film, but not a second one on Send
    area.addEventListener("pointerup", (e) => {
      const still = down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 8 && e.timeStamp - down[2] < 300;
      if (still && this.film && this.t > TYPE + 0.8) this.stop();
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

  // letters a visitor typed, nothing is sent yet
  type(text, letter) {
    Object.assign(this, { text, story: null, reel: null, heard: false, t: TYPE });
    this.close?.aim(null, null);
    this.press(letter);
  }

  press(letter) {
    if (letter) this.sender.press(letter);
    this.stir();
  }

  // follows letters from our sender to our screen, a story may come a little later
  play(text) {
    if (this.story?.typed !== text) this.type(text);
    if (!this.calm) Object.assign(this, { film: true, t: TYPE, begin: this.pose, hold: 0 }); // else an answer stays in view
    this.stir();
  }

  // first part of a recording, enough to light our wires
  hear(wave) {
    this.heard = true;
    this.signals.load(wave);
    this.stir();
  }

  show(story, reel) {
    if (this.text && this.text !== story.typed) return;
    this.story = story;
    this.reel = reel;
    this.picture = -1;
    this.text = story.typed;
    this.signals.load(story.wave);
    this.close.aim(story, reel);
    this.words.aim(this.homes[story.slot]);
    reel.news = () => this.prepare();
    if (this.calm) this.t = this.best(0);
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
    const { story, t, shots, tall } = this, winner = story?.slot >= 0 ? near(shots, this.homes[story.slot]) : shots.low;
    if (!this.film) {
      const { stops, scroll } = this, last = stops.length - 2;
      const i = clamp(stops.findLastIndex((y) => y <= scroll + 1), 0, last);
      const all = [...shots.scroll, winner, ...this.close.shots(tall) ?? [winner, winner], shots.screen, shots.scroll[0]];
      return between(all[i], all[i + 1], ease((scroll - stops[i]) / (stops[i + 1] - stops[i])));
    }
    // each shot holds still for a moment, and a move to its next one takes half a second or so
    const [first, wires, above] = shots.scroll, keys = [[TYPE, this.begin ?? first], [TYPE + 0.7, wires]];
    if (story) {
      const last = story.rounds.at(-1).from, sign = this.signs.at[story.slot];
      keys.push([LISTEN - 0.4, wires], [LISTEN + 0.3, above]);
      // letters of a winner stay in view, and a film with few rounds has no time for this shot
      if (last > LISTEN + 1) keys.push([last, above], [last + 0.7, sign ? aside(shots.low, sign, 0.6) : shots.low]);
      if (sign) keys.push([story.won - 0.4, keys.at(-1)[1]], [story.won + 0.1, winner], [story.cut, winner], [story.cut, shots.screen]);
    }
    const i = keys.findLastIndex(([at]) => at <= t);
    if (i === keys.length - 1) return keys[i][1];
    return between(keys[i][1], keys[i + 1][1], swift((t - keys[i][0]) / (keys[i + 1][0] - keys[i][0])));
  }

  look(dt) {
    // one step after another makes a spring without a bounce, it starts as softly as it lands
    const goal = this.goal(), f = this.calm || !this.pose ? 1 : 1 - Math.exp(-dt * FOLLOW);
    this.lead = f < 1 ? between(this.lead, goal, f) : goal;
    this.pose = f < 1 ? between(this.pose, this.lead, f) : goal;
    const { from, to, fov } = this.pose;
    // a flick turns our board on, then a spring brings it back
    if (!this.held) {
      const pull = (this.hold -= dt) > 0 ? 0 : BACK;
      this.turn = Math.atan2(Math.sin(this.turn), Math.cos(this.turn));
      this.spin -= (pull * pull * this.turn + 2 * Math.max(pull, 2) * this.spin) * dt;
      this.turn += this.spin * dt;
      if (pull) this.tilt *= Math.exp(-dt * pull);
    }
    const x = from[0] - to[0], y = from[1] - to[1], z = from[2] - to[2];
    const flat = Math.hypot(x, z), far = Math.hypot(flat, y);
    const a = Math.atan2(x, z) + this.turn, b = clamp(Math.atan2(y, flat) + this.tilt, 0.08, 1.5);
    const { camera, seat } = this, { x: px, y: py, z: pz } = camera.position, open = camera.fov;
    camera.position.set(to[0] + Math.sin(a) * Math.cos(b) * far, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * Math.cos(b) * far);
    camera.lookAt(seat.set(...to));
    camera.fov = lens(fov, camera.aspect);
    camera.near = Math.min(1, far * 0.06);
    camera.far = Math.max(70, far * 4);
    camera.updateProjectionMatrix();
    this.far = far;
    this.steady = seat.set(px, py, pz).distanceTo(camera.position) < far * 1e-4 && Math.abs(open - camera.fov) < 0.01;
    if (!this.film && (this.scroll < this.stops[1] || this.scroll > this.stops[ANSWER])) this.pin({ from: camera.position.toArray(), to, fov: camera.fov });
  }

  // which stop a visitor is at
  spot() {
    const far = this.stops.map((y) => Math.abs(y - this.scroll));
    return far.indexOf(Math.min(...far));
  }

  act(dt) {
    const { story, t, chip, die, signals, lamps, signs, screen, lens, camera } = this, pace = this.calm ? Infinity : dt, height = lens.main.height * this.part;
    const soft = this.calm ? 1 : 1 - Math.exp(-dt * 6); // cells follow slowly, so quick rounds never flash
    for (let i = 0; i < SLOTS; i++) {
      const [light, spark, glory] = story ? story.slotAt(i, t) : [0, 0, 0];
      this.slots.value[i].set(light, spark, glory);
      this.soft.value[i].lerp(this.slots.value[i], soft);
      lamps.set(i, light, spark, glory);
      if (light) signs.write(i, story.signAt(i, t));
    }
    const off = Number(this.pose.lid > NEAR), was = this.lid ?? off, lid = clamp(off, was - pace / LIFT, was + pace / LIFT);
    if (lid) {
      this.gates();
      die.act(dt, height, camera);
    } else this.picture = -1; // nobody sees our gates below a shut lid
    this.close.act(dt, { far: this.far / die.k, here: !this.film && this.scroll > this.stops[2], camera, height, tired: this.tired });
    chip.wires.act(pace, camera, this.far);
    // light walks over our board, then rushes into our chip
    const quiet = story && !this.film ? clamp((story.end - t) / 0.2) : 1; // a loop ends in a short fade
    signals.shared.head.value = this.light += dt * this.flow * 44;
    signals.in.front.value = 5.8 * clamp((t - TYPE - 0.15) / 0.6) + signals.in.far * clamp((t - TYPE - 0.75) / 0.4);
    signals.in.power.value = (story || this.heard) && t > TYPE ? quiet : 0;
    signals.out.front.value = story?.found ? Math.max(0, t - story.won) / 0.9 * signals.out.far : 0;
    signals.out.power.value = quiet;
    this.write(dt);
    screen.show(story?.text ?? "", { shown: story ? story.letters(t) : 0 });
    const scene = !this.film ? null : t < LISTEN || !story ? 1 : t < story.won ? 2 : t < story.cut ? 3 : 5;
    this.told(scene);
    signs.open.value = ease((lid - 0.7) / 0.3) * clamp(1 - this.close.shared.show.value * 4); // our lid would cut through these
    // words lie on our lid while this is shut, on our die once this is far away, on real wires and on our board
    const which = scene ?? WAY[this.spot()], free = which < 2 ? lid < 0.02 : which < 4 ? lid > 0.9 : which > 4 || this.close.tile && this.close.deep < 0.1;
    this.words.act(pace, free && !this.shut ? which : -1, camera, height);
    if (lid !== this.lid) {
      this.lid = lid;
      chip.open(lid);
      this.renderer.shadowMap.needsUpdate = true;
    }
  }

  // our sender shows what a visitor types, or letters come one by one and keys go down with them
  write(dt) {
    const { story, t, sender, clock, shut } = this, text = shut ? "" : this.text, desk = this.desk(), shown = story && !desk.on ? story.keyed(t) : text.length;
    if (story && t < TYPE && shown !== this.shown) sender.press(text[shown - 1] ?? "");
    this.shown = shown;
    const { from, to } = desk, key = `${desk.text}|${from}|${to}|${desk.on}`;
    if (key !== this.hand) Object.assign(this, { hand: key, moved: clock }); // a caret stays on while a hand is busy
    const caret = !this.calm && !this.quiet && (clock - this.moved) % (2 * BLINK) > BLINK ? -1 : from;
    if (desk.on) sender.screen.show(desk.text, from < to ? { from, to } : { caret });
    else sender.screen.show(text, { shown, caret: !shut && (shown < text.length || !text) ? shown : -1 });
    sender.rim.emissiveIntensity = desk.on ? 1.6 : 0;
    sender.warm.value = Number(desk.warm);
    if (sender.act(dt)) this.dirty = true;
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

  // where a scene stays once nobody moves anything, each at its most telling moment
  best(scene) {
    const { story } = this;
    return scene === 1 ? story.end - 0.4 : scene === 2 ? story.won + 1.2 : story.done + 1;
  }

  // story time, each scene repeats its own part
  pass(dt) {
    const { story } = this;
    if (!story) {
      if (this.heard) this.t = Math.min(LISTEN - 0.45, this.t + dt); // stays with our wires until an answer comes
      return;
    }
    if (this.film) {
      if (this.t < story.cut && this.t + dt >= story.cut) this.pose = null; // no flight, since both shots show one message
      this.t += dt;
      if (this.t > story.done + 1.4) this.film = false;
      return;
    }
    const spot = this.spot(), scene = Math.min(3, WAY[spot]);
    if (spot === ANSWER && this.at !== ANSWER) this.t = Math.min(this.t, story.won + 0.4); // whoever comes here sees light arrive and each letter come
    this.at = spot;
    const hurry = scene === 3 ? this.t < story.won : scene === 0 && this.t > TYPE && this.t < story.typing;
    const best = this.best(scene), before = this.t;
    this.t += dt * (hurry ? Math.max(2, scene === 3 ? (story.won - this.t) * 4 : 0) : 1);
    if ((scene === 1 || this.tired && before <= best) && this.t > best) this.t = best;
    else if (scene === 2 && this.t > story.won + 1.2) this.t = LISTEN - 0.05;
    else if (this.t > story.end) this.t = scene === 3 ? story.won + 0.4 : 0; // wrong guesses are gone by then
  }

  draw() {
    this.lens.render(this.scene, this.camera, { focus: this.far, open: this.pose.blur, shine: 0.55 });
  }

  // one picture, and a next one only while something moves
  frame(now) {
    this.next = requestAnimationFrame(this.frame);
    const gap = now - this.last, moved = this.scroll !== scrollY;
    if (gap >= 0 && gap < (this.weak && this.steady && !moved ? EASY : QUICK)) return;
    const dt = clamp(gap / 1000, 0, 0.1); // a busy computer may hand us a time from before our start
    this.last = now;
    if (document.hidden) return;
    this.scroll = scrollY;
    this.idle = moved || this.held || this.film ? 0 : this.idle + dt;
    this.tired = this.calm || this.idle > AWAKE;
    const { t } = this, fresh = moved || this.#dirty;
    this.#dirty = false;
    if (this.calm && !fresh) {
      if (this.idle > 0.2) this.rest();
      return;
    }
    if (!this.calm) this.pass(dt);
    const over = this.tired && t === this.t && this.close.over;
    this.quiet = over ? this.quiet + dt : 0;
    this.flow = this.calm ? 0 : mix(this.flow, Number(!over), 1 - Math.exp(-dt * 3)); // light slows down, then stands
    this.clock += dt;
    if (this.mode !== this.moving) this.fit(this.moving);
    this.look(dt);
    const part = this.budget.next(dt) * (this.steady ? 1 : this.hurry);
    if (part !== this.part) this.lens.use(this.part = part);
    this.act(dt);
    this.draw();
    if (this.steady && !moved) this.close.ready();
    if (this.quiet > CALM && !this.calm) this.rest();
  }

  // until something changes nothing is drawn, and one picture with all dots stays
  rest() {
    cancelAnimationFrame(this.next);
    this.next = 0;
    if (this.mode !== this.still) this.later = setTimeout(() => {
      this.fit(this.still);
      this.act(0);
      this.draw();
    }, PAUSE);
  }
}
