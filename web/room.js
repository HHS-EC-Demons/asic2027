// our board with its chip, its light, one camera and one clock, each page adds what it shows there and where its camera goes
import * as THREE from "three";
import { Answer } from "./answer.js";
import { SLOTS } from "./asm.js";
import { board } from "./board.js";
import { Budget, measure } from "./budget.js";
import { Chip } from "./chip.js";
import { Die } from "./die.js";
import { CAN, GLASS, SCREEN, TURNED } from "./form.js";
import { Lens } from "./lens.js";
import { Lamps, parts } from "./parts.js";
import { redraw } from "./picture.js";
import { Sender } from "./sender.js";
import { between, clamp, ease, isTall, lens, mix } from "./shots.js";
import { sight } from "./sight.js";
import { Signals } from "./signal.js";

const PAUSE = 100; // milliseconds until our graphics card has drawn all it still had to
export const QUICK = 11, EASY = 28; // least milliseconds from one picture to a next one, and on a weak computer while only lights move
// milliseconds of a first picture with few dots, a card at rest is up to three times slower than one at work, so these are rough
const STRONG = 3, GOOD = 8, FAIR = 14, SLOW = 45;
const DOTS = 6e6; // most dots of one picture, a very large screen gets fewer for each of its own
export const SPREAD = 2; // seconds light spreads from our die over our board, then our whole picture is there
const PAST = 0.95; // seconds until this light is past our row of lamps, then each lamp goes out by itself, one after another
const GLIDE = 0.8; // seconds from our loading picture to what a page shows first, if its camera starts elsewhere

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

// a page fills in dress, fill, plan, goal, act and frame
export class Room {
  #dirty = false;
  follow = 12; // how fast our camera follows its goal, nearly there after 5 / 12 seconds
  back = 6; // and how fast our board turns back after a drag
  power = 1; // light of our lamps before all is lit, test/still.mjs draws a picture without any

  // tell hears which part of us is ready
  constructor(canvas, { gl, calm, tell }) {
    Object.assign(this, { canvas, calm, tell, turn: 0, tilt: 0, spin: 0, held: false, hold: 0, spread: calm ? SPREAD : 0 });
    this.shut = true; // one picture stands still until our whole page is loaded
    const renderer = this.renderer = new THREE.WebGLRenderer({ canvas, context: gl }); // our lens holds all depth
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
    this.next = 0; // our next picture, none while our page rests
    this.lens = new Lens(renderer);
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 120);
    this.seat = new THREE.Vector3();
    this.pose = this.night = null;
  }

  // a page has all its own fields by now
  settle() {
    this.resize();
    new ResizeObserver(() => this.resize()).observe(this.canvas);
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
    this.watch();
    this.tell("chip");
    await Promise.all(this.ready);
    this.tell("shaders");
    await this.warm();
    await this.tune();
    this.frame = this.frame.bind(this);
    this.alive = true;
    this.once();
    this.tell("first");
  }

  // a picture right now, without a clock
  once() {
    this.look(0);
    this.act(0);
    this.draw();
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
    if (cost > SLOW) { // pictures come only when a visitor moves something
      this.calm = true;
      this.spread = SPREAD;
    }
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
    const { group, all } = parts();
    this.things = all;
    scene.add(group);
    await rest();
    this.sender = new Sender(scene);
    this.lamps = new Lamps(scene);
    this.screen = new Answer(scene, { ...SCREEN, wide: GLASS[0] });
    this.dress(scene);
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
    await this.fill(town, layout);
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

  // right before each picture our long lists are cut to what its camera sees, three.js leaves out whole meshes by itself
  watch() {
    const { scene } = this, lists = this.lists = [], shown = (o) => !o || o.visible && shown(o.parent);
    scene.traverse((o) => o.see && lists.push(o));
    scene.onBeforeRender = ({ shadowMap }, _, camera) => {
      const view = sight(camera);
      for (const list of lists) if (shown(list.parent)) list.see(view, shadowMap.needsUpdate);
    };
  }

  // one picture nobody sees holds all shapes, also those out of view and those our film shows later
  unseen() {
    const { scene, camera, lens } = this, { onBeforeRender } = scene, off = [], cut = [];
    scene.onBeforeRender = () => {};
    scene.traverse((o) => {
      if (!o.visible) off.push(o);
      if (o.frustumCulled) cut.push(o);
    });
    for (const o of off) o.visible = true;
    for (const o of cut) o.frustumCulled = false;
    lens.render(scene, camera, { focus: 10, open: 0, shine: 0 });
    for (const o of off) o.visible = false;
    for (const o of cut) o.frustumCulled = true;
    scene.onBeforeRender = onBeforeRender;
  }

  // a wide window looks at our board from its front and a tall one from its left side, so all that carries letters turns
  async face() {
    const { tall, renderer } = this;
    if (!this.screen) return; // still being built
    this.sender.screen.face(CAN, tall);
    this.screen.face(tall ? TURNED : SCREEN, tall);
    this.turned(tall);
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
    this.plan(w, h);
    if (this.alive) this.once(); // a new size leaves our canvas empty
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

  look(dt) {
    // one step after another makes a spring without a bounce, it starts as softly as it lands
    const { night, spread } = this, aim = this.goal(), left = SPREAD - spread, goal = night && left > 0 ? between(aim, night, ease(left / GLIDE)) : aim;
    const f = this.calm || !this.pose ? 1 : 1 - Math.exp(-dt * this.follow);
    this.lead = f < 1 ? between(this.lead, goal, f) : goal;
    this.pose = f < 1 ? between(this.pose, this.lead, f) : goal;
    const { from, to, fov } = this.pose;
    // a flick turns our board on, then a spring brings it back
    if (!this.held) {
      const pull = (this.hold -= dt) > 0 ? 0 : this.back;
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
    camera.updateMatrixWorld();
    this.far = far;
    this.steady = this.spread >= SPREAD && seat.set(px, py, pz).distanceTo(camera.position) < far * 1e-4 && Math.abs(open - camera.fov) < 0.01;
  }

  // a hand moved from one place to another and turns our board as far, a fast one throws it
  swing(from, e, tilts = e.pointerType === "mouse") {
    const turn = -(e.clientX - from[0]) * 0.006;
    this.turn += turn;
    this.spin = mix(this.spin, turn * 1000 / Math.max(4, e.timeStamp - from[2]), 0.5);
    if (tilts) this.tilt = clamp(this.tilt + (e.clientY - from[1]) * 0.003, -0.5, 0.35);
  }

  // what each thread does lights its cells and its lamp, cells follow slowly, so quick rounds never flash,
  // and all of these are lit once our page is loaded, as our loading board shows until then
  glow(dt, thread) {
    const { spread, power, tall } = this, soft = this.calm || !this.alive ? 1 : 1 - Math.exp(-dt * 6);
    for (let i = 0; i < SLOTS; i++) {
      const first = spread < SPREAD ? power * clamp(1 - (spread - PAST - (tall ? SLOTS - 1 - i : i) * 0.012) / 0.14) ** 2 : 0;
      const [light, spark, glory] = first ? [first, 0, first * 0.2] : thread(i);
      this.slots.value[i].set(light, spark, glory);
      this.soft.value[i].lerp(this.slots.value[i], soft);
      this.lamps.set(i, light, spark, glory);
    }
  }

  // our lid is this far off
  cover(lid) {
    if (lid === this.lid) return;
    this.lid = lid;
    this.chip.open(lid);
    this.renderer.shadowMap.needsUpdate = true;
  }

  draw() {
    this.lens.render(this.scene, this.camera, { focus: this.far, open: this.pose.blur, shine: 0.55, spread: this.spread / SPREAD, power: this.power });
  }

  // seconds since our last picture, none if a next one comes too early or nobody looks
  tick(now, least) {
    this.next = requestAnimationFrame(this.frame);
    const gap = now - this.last;
    if (gap >= 0 && gap < least) return null;
    this.last = now;
    return document.hidden ? null : clamp(gap / 1000, 0, 0.1); // a busy computer may hand us a time from before our start
  }

  // all moves on by this many seconds, and one picture gets as many dots as this computer keeps up with
  step(dt) {
    this.clock += dt;
    if (this.mode !== this.moving) this.fit(this.moving);
    this.look(dt);
    const part = this.budget.next(dt) * (this.steady ? 1 : this.hurry);
    if (part !== this.part) this.lens.use(this.part = part);
    this.act(dt);
    this.draw();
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
