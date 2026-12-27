// one scene, one camera and one clock
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { SCREEN, board } from "./board.js";
import { Chip } from "./chip.js";
import { Close } from "./close.js";
import { Die } from "./die.js";
import { Lens } from "./lens.js";
import { Lamps, parts } from "./parts.js";
import { Screen } from "./screen.js";
import { Sender } from "./sender.js";
import { Signals } from "./signal.js";
import { Signs } from "./signs.js";
import { LISTEN, TYPE } from "./story.js";

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = (x) => { const v = clamp(x); return v * v * v * (v * (v * 6 - 15) + 10); };
// a cut between two shots of our film, quick in its middle and soft at both ends
const swift = (x) => { const v = clamp(x); return v < 0.5 ? 8 * v ** 4 : 1 - 8 * (1 - v) ** 4; };
const mix = (a, b, f) => a + (b - a) * f;
const RAD = Math.PI / 180;
const FOLLOW = 12; // how fast our camera follows a scroll, nearly there after 5 / 12 seconds
const BACK = 6; // and how fast our board turns back after a drag

// where a camera stands, looks and how open its lens is, plus how far our lid is off
const shot = (from, to, fov, blur, lid) => ({ from, to, fov, blur, lid });
const WIDE = {
  scroll: [
    shot([-8.2, 14.6, 21.6], [-0.35, 0, 2.45], 39, 1, 0),
    shot([-10.6, 3.4, 6.6], [-5.2, 0.2, 0], 30, 2.4, 0),
    shot([-1.5, 2.9, 3.3], [-0.12, 0.4, 0.12], 30, 0.7, 1),
  ],
  wires: shot([-7.4, 1.5, 3.7], [-3.6, 0.2, 0], 34, 2.6, 0.2),
  above: shot([-0.6, 3.1, 3.1], [-0.06, 0.4, 0.04], 31, 0.8, 1),
  low: shot([-1.6, 1.62, 1.75], [-0.14, 0.42, -0.16], 32, 1, 1),
  screen: shot([10.2, 5.8, 5.9], [10.2, 0.2, 0.1], 34, 1, 1),
};
const TALL = {
  scroll: [
    shot([-24, 21, 18], [1, 0, 1.3], 39, 0.8, 0),
    shot([-13, 5.2, 8.2], [-6, 0.2, 0.2], 44, 2.2, 0),
    shot([-4.6, 4.9, 1.3], [-0.05, 0.1, -0.1], 42, 0.8, 1),
  ],
  wires: shot([-9.5, 2.6, 4.4], [-4.4, 0.2, 0], 48, 2.4, 0.2),
  above: shot([-4.6, 4.9, 1.3], [-0.05, 0.1, -0.1], 42, 0.8, 1),
  low: shot([-3.4, 2.9, 1.6], [-0.35, 0.2, -0.14], 41, 1, 1),
  screen: shot([10.2, 13, 9.4], [10.2, 0.2, 1.2], 42, 0.8, 1),
};

// on its way from one shot to another a distance shrinks or grows by even shares, so a dive never rushes
function between(a, b, f) {
  const ways = [a, b].map(({ from, to }) => from.map((v, i) => v - to[i])), [p, q] = ways.map((w) => Math.hypot(...w));
  const far = p * (q / p) ** f, left = Math.abs(q / p - 1) < 1e-3 ? 1 - f : (far - q) / (p - q);
  const way = ways[0].map((v, i) => mix(v / p, ways[1][i] / q, f)), long = Math.hypot(...way);
  const to = b.to.map((v, i) => v + (a.to[i] - v) * left);
  return shot(to.map((v, i) => v + way[i] / long * far), to, mix(a.fov, b.fov, f), mix(a.blur, b.blur, f), mix(a.lid, b.lid, f));
}

// one guess and its sign, seen from nearer
function near({ low: { from, to, fov, blur, lid } }, { x, y, z }) {
  const mid = [x, y + 0.24, z];
  return shot(mid.map((v, i) => v + (from[i] - to[i]) * 0.72), mid, fov, blur, lid);
}

// same shot moved sideways, part of its way toward one place
function aside({ from, to, fov, blur, lid }, { x, z }, part) {
  const move = [(x - to[0]) * part, 0, (z - to[2]) * part];
  return shot(from.map((v, i) => v + move[i]), to.map((v, i) => v + move[i]), fov, blur, lid);
}

// soft lamps around our table, seen only as reflections
function sky(renderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#07130d");
  const lamp = (x, y, z, w, h, power, tint) => {
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(power), side: THREE.DoubleSide }));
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

export class Stage {
  constructor(canvas, { calm, told, typed }) {
    Object.assign(this, { canvas, calm, told, typed, story: null, text: "", film: false, t: 0, scroll: 0, turn: 0, tilt: 0, spin: 0, held: false, hold: 0 });
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" });
    this.renderer = renderer;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.shadowMap.autoUpdate = false;
    this.small = Math.min(innerWidth, innerHeight) < 600;
    this.sharp = Math.min(devicePixelRatio, this.small ? 2 : 1.5);
    this.lens = new Lens(renderer, 4);
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 120);
    this.pose = null;
    this.resize();
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.drag();
  }

  async start(layout) {
    await this.build(await layout);
    this.born = this.last = performance.now();
    this.frame = this.frame.bind(this);
    this.frame(this.last);
  }

  // in small steps, so a page still answers while our board is painted
  async build(layout) {
    const rest = () => new Promise((go) => setTimeout(go));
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
    for (const part of board(this.small ? 110 : 200, Math.min(8, renderer.capabilities.getMaxAnisotropy()))) {
      scene.add(part);
      await rest();
    }
    scene.add(parts());
    await rest();
    this.sender = new Sender(scene);
    this.lamps = new Lamps(scene);
    this.screen = new Screen(scene, { ...SCREEN, low: 0.35, high: 1.15, wide: SCREEN.w - 0.4 });
    await rest();
    const [slots, soft] = [this.slots, this.soft] = [0, 1].map(() => ({ value: Array.from({ length: SLOTS }, () => new THREE.Vector3()) }));
    const die = this.die = new Die(renderer, layout, { small: this.small, slots: soft });
    this.homes = die.homes.map((h) => h?.[0] ?? die.at(layout.width / 2, layout.height / 2));
    await rest();
    this.chip = new Chip(scene, die);
    this.signals = new Signals(scene, die);
    this.signs = new Signs(scene, slots, this.homes);
    this.close = new Close(die, layout, { small: this.small, calm: this.calm });
    this.seat = new THREE.Vector3();
    await rest();
    // for our lens, not for a screen, so nothing compiles twice
    renderer.setRenderTarget(this.lens.main);
    const ready = renderer.compileAsync(scene, this.camera);
    renderer.setRenderTarget(null);
    await ready;
    renderer.shadowMap.needsUpdate = true;
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    this.renderer.setPixelRatio(this.sharp);
    this.renderer.setSize(w, h, false);
    const { width, height } = this.canvas;
    this.lens.resize(width, height);
    this.camera.aspect = w / h;
    this.shots = w / h < 0.85 ? TALL : WIDE;
    // six shots stand at even steps on our way down
    const way = document.querySelector("main").offsetHeight - h;
    this.stops = [0, 1, 2, 3, 4, 5].map((i) => way * i / 5);
    this.dirty = true;
  }

  // sideways drags turn our board, a finger still scrolls up and down
  drag() {
    let from = null;
    const area = document.documentElement, ray = new THREE.Raycaster(), at = new THREE.Vector2();
    const key = (e) => {
      if (!this.sender || this.film || e.target.closest("a, button, input, form, label")) return undefined;
      ray.setFromCamera(at.set(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / this.canvas.clientHeight * 2), this.camera);
      return this.sender.under(ray.ray);
    };
    area.addEventListener("pointerdown", (e) => {
      if (e.target.closest("a, button, input, form, label")) return;
      const letter = key(e);
      if (letter) {
        e.preventDefault();
        return this.typed(letter);
      }
      from = [e.clientX, e.clientY, e.timeStamp];
      this.held = true;
      this.spin = 0;
    });
    area.addEventListener("pointermove", (e) => {
      if (!from) {
        if (e.pointerType === "mouse") this.canvas.classList.toggle("key", Boolean(key(e)));
        return;
      }
      const turn = -(e.clientX - from[0]) * 0.006;
      this.turn += turn;
      this.spin = mix(this.spin, turn * 1000 / Math.max(4, e.timeStamp - from[2]), 0.5);
      if (e.pointerType === "mouse") this.tilt = clamp(this.tilt + (e.clientY - from[1]) * 0.003, -0.5, 0.35);
      from = [e.clientX, e.clientY, e.timeStamp];
      this.dirty = true;
    });
    for (const name of ["pointerup", "pointercancel"]) {
      area.addEventListener(name, (e) => {
        if (from && e.timeStamp - from[2] > 60) this.spin = 0; // a hand that stopped first throws nothing
        from = null;
        this.held = false;
        this.hold = 0.6;
      });
    }
  }

  // letters a visitor typed, nothing is sent yet
  type(text, letter) {
    Object.assign(this, { text, story: null, reel: null, heard: false, t: TYPE, dirty: true });
    this.close?.aim(null, null);
    if (letter) this.sender.press(letter);
  }

  // follows letters from our sender to our screen, a story may come a little later
  play(text) {
    if (this.story?.typed !== text) this.type(text);
    this.t = TYPE;
    this.begin = this.pose;
    this.film = !this.calm;
    this.hold = 0;
    this.dirty = true;
  }

  // first part of a recording, enough to light our wires
  hear(wave) {
    this.heard = true;
    this.signals.load(wave);
  }

  show(story, reel) {
    if (this.text && this.text !== story.typed) return;
    this.story = story;
    this.reel = reel;
    this.picture = -1;
    this.text = story.typed;
    this.signals.load(story.wave);
    this.close.aim(story, reel);
    reel.news = () => (this.dirty = true);
    if (this.calm) this.t = story.done + 1;
    this.dirty = true;
  }

  stop() {
    this.film = false;
    this.dirty = true;
  }

  goal() {
    const { story, t, shots } = this, winner = story?.slot >= 0 ? near(shots, this.homes[story.slot]) : shots.low;
    if (!this.film) {
      const { stops, scroll } = this, last = stops.length - 2;
      const i = clamp(stops.findLastIndex((y) => y <= scroll + 1), 0, last);
      const all = [...shots.scroll, winner, ...this.close.shots(shot, shots === TALL)], at = (j) => all[Math.min(j, all.length - 1)];
      return between(at(i), at(i + 1), ease((scroll - stops[i]) / (stops[i + 1] - stops[i])));
    }
    // each shot holds still for a moment, and a move to its next one takes half a second or so
    const keys = [[TYPE, this.begin ?? shots.scroll[0]], [TYPE + 0.7, shots.wires]];
    if (story) {
      const last = story.rounds.at(-1).from, sign = this.signs.at[story.slot];
      keys.push([LISTEN - 0.25, shots.wires], [LISTEN + 0.45, shots.above]);
      // letters of a winner stay in view, and a film with few rounds has no time for this shot
      if (last > LISTEN + 1) keys.push([last, shots.above], [last + 0.7, sign ? aside(shots.low, sign, 0.6) : shots.low]);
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
    const sway = this.calm ? 0 : Math.sin(this.clock * 0.23) * 0.05;
    const x = from[0] - to[0], y = from[1] - to[1], z = from[2] - to[2];
    const flat = Math.hypot(x, z), far = Math.hypot(flat, y);
    const a = Math.atan2(x, z) + this.turn + sway, b = clamp(Math.atan2(y, flat) + this.tilt, 0.08, 1.5);
    const { camera } = this;
    camera.position.set(to[0] + Math.sin(a) * Math.cos(b) * far, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * Math.cos(b) * far);
    camera.lookAt(this.seat.set(...to));
    // a narrow window keeps its sides, so it sees more above and below
    const wide = this.shots === WIDE ? Math.max(1, 1.6 / camera.aspect) : 1;
    camera.fov = 2 / RAD * Math.atan(Math.tan(fov * RAD / 2) * wide);
    camera.near = Math.min(1, far * 0.06);
    camera.far = Math.max(70, far * 4);
    camera.updateProjectionMatrix();
    this.far = far;
  }

  act(dt) {
    const { story, t, chip, die, signals, lamps, signs, sender, screen, clock } = this;
    const soft = this.calm ? 1 : 1 - Math.exp(-dt * 6); // cells follow slowly, so quick rounds never flash
    for (let i = 0; i < SLOTS; i++) {
      const [light, spark, glory] = story ? story.slotAt(i, t) : [0, 0, 0];
      this.slots.value[i].set(light, spark, glory);
      this.soft.value[i].lerp(this.slots.value[i], soft);
      lamps.set(i, light, spark, glory);
      if (light) signs.write(i, story.signAt(i, t));
    }
    this.gates(dt);
    this.close.act(dt, { far: this.far / die.k, here: !this.film && this.scroll > this.stops[2], camera: this.camera, height: this.canvas.height });
    // light walks over our board, then rushes into our chip
    const quiet = story && !this.film ? clamp((story.end - t) / 0.2) : 1; // a loop ends in a short fade
    signals.shared.head.value = clock * 44;
    signals.in.front.value = 5.8 * clamp((t - TYPE - 0.15) / 0.6) + signals.in.far * clamp((t - TYPE - 0.75) / 0.4);
    signals.in.power.value = (story || this.heard) && t > TYPE ? quiet : 0;
    signals.out.front.value = story?.found ? Math.max(0, t - story.won) / 0.9 * signals.out.far : 0;
    signals.out.power.value = quiet;
    // letters come one by one, and keys go down with them
    const [shown, gone] = story ? story.sent(t) : [this.text.length, 0];
    if (story && t < TYPE && shown !== this.shown) sender.press(this.text[shown - 1] ?? "");
    this.shown = shown;
    sender.act(dt);
    sender.screen.show(this.text, shown, gone, clock);
    screen.show(story?.text ?? "", story ? story.letters(t) : 0, Infinity, clock);
    this.told(!this.film ? null : t < LISTEN || !story ? 1 : t < story.won ? 2 : 3);
    const lid = clamp(this.pose.lid);
    signs.open.value = ease((lid - 0.7) / 0.3) * (1 - this.close.shared.show.value); // our lid would cut through them
    if (lid !== this.lid) {
      this.lid = lid;
      chip.open(lid);
      this.renderer.shadowMap.needsUpdate = true;
    }
  }

  // our die shows what our gates did since last picture
  gates(dt) {
    const { reel, die, t } = this;
    if (reel?.n > 0) {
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
    die.act(dt, this.canvas.height, this.camera.fov);
  }

  // story time, each scene repeats its own part
  pass(dt) {
    const { story, stops, scroll } = this;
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
    const near = stops.map((y) => Math.abs(y - scroll)), scene = Math.min(3, near.indexOf(Math.min(...near)));
    const hurry = scene === 3 ? this.t < story.won : scene === 0 && this.t > TYPE && this.t < story.typing;
    this.t += dt * (hurry ? Math.max(2, scene === 3 ? (story.won - this.t) * 4 : 0) : 1);
    if (scene === 1) this.t = Math.min(this.t, story.end - 0.4);
    else if (scene === 2 && this.t > story.won + 1.2) this.t = LISTEN - 0.05;
    else if (this.t > story.end) this.t = scene === 3 ? story.won : 0;
  }

  frame(now) {
    requestAnimationFrame(this.frame);
    const dt = Math.min(0.05, (now - this.last) / 1000);
    this.last = now;
    if (document.hidden) return;
    this.clock = Math.max(0, now - this.born) / 1000;
    this.scroll = scrollY;
    if (this.calm) {
      if (!this.dirty && this.scroll === this.seen) return;
      this.seen = this.scroll;
      this.dirty = false;
    } else this.pass(dt);
    this.look(dt);
    this.act(dt);
    this.lens.render(this.scene, this.camera, { focus: this.far, open: this.pose.blur, shine: 0.55 });
    this.pace(dt);
  }

  // slow computers draw fewer dots
  pace(dt) {
    this.slow = (this.slow ?? 0) * 0.97 + (dt > 0.036 ? 0.03 : 0);
    if (this.slow < 0.6 || this.sharp <= 0.6) return;
    this.sharp *= 0.8;
    this.slow = 0;
    this.resize();
  }
}
