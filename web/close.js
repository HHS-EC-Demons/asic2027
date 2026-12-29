// a close look at eight dots of a drawing in our chip, real shapes of every cell and wire around eight flip-flops that hold these
import * as THREE from "three";
import { Blocks } from "./blocks.js";
import { CORNER, boxes } from "./box.js";
import { Word, drape } from "./letters.js";
import { clamp, isTall, lens, seen, shot } from "./shots.js";
import { INSIDE, Switches, wiring } from "./switches.js";
import { Layer } from "./sight.js";
import { SQUARES, STEP, VIA, seat, spot } from "./tile.js";
import { BLOCK, NONE, ROW } from "./unpack.js";

const PER = 256; // nets in one line of a table
const EDGE = 12; // micrometres on which our city sinks and these shapes rise
const RIM = 0.03; // words stay this far inside our window, in parts of its height
const GOLD = "vec3(1.0, 0.56, 0.13)", EMBER = "vec3(1.0, 0.3, 0.05)";
const FOUR = [[0.93, 0.4], [1.88, 0.45], [2.88, 0.45], [3.88, 0.45]]; // low end and thickness of each metal, in micrometres
// how each sort of shape looks, colour, then how rough and how metallic
const LOOKS = [
  [0.03, 0.2, 0.12, 0.6, 0], [0.5, 0.46, 0.34, 0.5, 0], [0.62, 0.42, 0.2, 0.4, 1], [0.95, 0.56, 0.22, 0.35, 1], [0.3, 0.2, 0.1, 0.6, 0], [0.3, 0.2, 0.1, 0.6, 0],
  [0.62, 0.42, 0.2, 0.4, 1], [0.98, 0.62, 0.26, 0.3, 1], [0.62, 0.42, 0.2, 0.4, 1], [1, 0.68, 0.32, 0.25, 1], [0.62, 0.42, 0.2, 0.4, 1], [1, 0.74, 0.4, 0.2, 1],
];

// low and high end of each sort of shape, floors move apart as spread grows
function floors(spread) {
  const [a, b, c, d] = FOUR.map(([low, thick]) => [low * spread, low * spread + thick]);
  return [[-0.3, 0.02], [0.02, 0.18], [0.02, a[0]], a, [0.01, 0.2], [0.01, 0.2], [a[1], b[0]], b, [b[1], c[0]], c, [c[1], d[0]], d];
}

const WAVE = `uniform highp sampler2D waves; uniform float now, slow;
  // light needs time to come along a wire, a long way takes little more than a short one
  float late(float far) { return 0.12 * (1.0 - exp(-far / (slow * 0.12))); }`;

// values stay equal on one side of a box anyway, and `flat` ones make a Mac rewrite each list of corners
const SHAPES = {
  vertexShader: `attribute vec4 box; attribute uvec4 what;
    uniform vec2 floors[12]; uniform vec3 tints[12]; uniform vec2 skins[12]; uniform vec3 eye; uniform float cut, reach, wide, power, soft, best; ${WAVE} ${CORNER}
    varying vec4 vWave; varying vec3 vTint, vSide, vSize; varying vec3 vSkin; varying vec3 vPlace, vUm; varying float vFar;
    void main() {
      int sort = int(what.x & 255u), way = int(what.x >> 8);
      vec4 b = box;
      if (sort == 4 || sort == 5) b += vec4(-0.006, 0.0, 0.006, 0.0);
      b.y = max(b.y, cut); // our view into this chip is cut open
      vec2 deep = floors[sort];
      vec3 part = corner((b.xy + b.zw) * 0.5, eye.xy, vSide);
      vec2 um = mix(b.xy, b.zw, part.xy);
      float up = clamp(min(reach - length(um), wide - length(max(max(b.xy, -b.zw), 0.0))) / ${EDGE.toFixed(1)}, 0.0, 1.0); // a far shape sinks as a whole, so none leans
      vUm = vec3(um, mix(deep.x, deep.y, part.z) * up - (1.0 - up) * 0.4);
      if (b.w <= b.y) vUm = vec3(0.0, 0.0, -99.0);
      vFar = float(what.z) * ${STEP} + (way == 1 ? um.x - box.x : way == 2 ? box.z - um.x : way == 3 ? um.y - box.y : way == 4 ? box.w - um.y : 0.0);
      vec4 wave = texelFetch(waves, ivec2(int(what.y) & ${PER - 1}, int(what.y) >> ${Math.log2(PER)}), 0);
      float supply = step(power, float(what.y)) * step(float(what.y), power + 1.0);
      vWave = vec4(wave.xy, sort == 5 ? -1.0 : sort == 4 ? 1.0 : 0.0, supply > 0.0 ? -1.0 : float(sort));
      // whatever holds our dots is gold, all else is dark green metal
      float whose = float(what.w), ours = mix(step(0.5, whose), step(abs(whose - best), 0.5), soft) * (1.0 - supply * 0.6);
      vTint = mix(vec3(0.07, 0.26, 0.17), tints[sort], sort == 0 || sort == 1 ? 1.0 : mix(0.16, 1.0, ours));
      vSkin = vec3(skins[sort], mix(0.46, 1.0, ours) * (1.0 - supply * 0.55));
      vSize = vec3(b.zw - b.xy, deep.y - deep.x);
      vPlace = (part - 0.5) * vSize;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(vUm, 1.0);
    }`,
  fragmentShader: `varying vec4 vWave; varying vec3 vTint, vSide, vSize; varying vec3 vSkin; varying vec3 vPlace, vUm; varying float vFar;
    uniform vec3 eye; uniform float haze, top; ${WAVE}
    vec3 lamp(vec3 r, vec3 way, float wide, float soft, vec3 tint) { return tint * smoothstep(wide - soft, wide + soft, dot(r, normalize(way))); }
    // lamps around our table, as metal sees them
    vec3 sky(vec3 r, float rough) {
      vec3 c = mix(vec3(0.03, 0.035, 0.025), vec3(0.13, 0.12, 0.085), r.z * 0.5 + 0.5);
      float wide = 1.0 - rough * 0.75; // a rough skin spreads each lamp thin
      c += lamp(r, vec3(-0.5, 0.62, 0.62), 0.88, 0.04 + rough * 0.3, vec3(2.6, 2.0, 1.25)) * wide;
      c += lamp(r, vec3(0.75, 0.5, 0.5), 0.93, 0.04 + rough * 0.25, vec3(1.0, 1.1, 0.9)) * wide;
      c += lamp(r, vec3(0.2, -0.9, 0.35), 0.85, 0.1 + rough * 0.3, vec3(0.7, 0.5, 0.28)) * wide;
      return c;
    }
    void main() {
      vec3 to = eye - vUm;
      float away = length(to);
      vec3 v = to / away;
      // worn edges and round backs catch light, as long as a screen can show these
      vec3 edge = vSize * 0.5 - abs(vPlace);
      float thin = min(vSize.x, vSize.y), rim = min(0.045, 0.22 * thin), px = length(fwidth(vPlace));
      vec3 bend = (1.0 - smoothstep(vec3(0.0), vec3(rim), edge)) * sign(vPlace) * 0.9 * clamp(rim / px - 0.6, 0.0, 1.0);
      bend.xy += vPlace.xy / max(vSize.xy, 0.5) * 0.9 * clamp(thin / px * 0.4 - 0.4, 0.0, 1.0);
      vec3 n = normalize(vSide + bend * (1.0 - abs(vSide)));
      float facing = max(dot(n, v), 0.0), shade = mix(0.3, 1.0, clamp(vUm.z / top, 0.0, 1.0));
      bool metal = vSkin.y > 0.5;
      vec3 c = sky(reflect(-v, n), metal ? vSkin.x : 0.5);
      if (metal) c *= mix(vTint, vec3(1.0), pow(1.0 - facing, 5.0) * 0.8);
      else c = vTint * (0.16 + 0.9 * max(dot(n, normalize(vec3(-0.5, 0.3, 0.8))), 0.0)) + c * 0.05;
      c *= shade;
      // what its net does
      float age = now - vWave.x - late(vFar), on = smoothstep(0.0, 0.05, age);
      float high = mix(1.0 - vWave.y, vWave.y, on), flash = on * exp(-max(age, 0.0) * 5.0) * step(-500.0, vWave.x);
      if (vWave.z != 0.0) { // a transistor that lets current through
        float open_ = vWave.z > 0.0 ? high : 1.0 - high;
        c += ${GOLD} * open_ * (0.9 + flash * 2.6);
      } else if (vWave.w > 1.5) c = c * (0.3 + high * 0.7) + ${GOLD} * high * (0.16 + flash * 2.4) + ${EMBER} * (1.0 - high) * flash * 0.7;
      else if (vWave.w > -0.5 && vWave.w < 0.5) c += vec3(0.1, 0.42, 0.16) * high * (0.04 + flash * 0.4);
      c *= mix(vSkin.z, 1.0, flash * 0.5);
      gl_FragColor = vec4(mix(vec3(0.004, 0.02, 0.013), c, exp(-max(away * haze - 1.3, 0.0))), 1.0);
    }`,
};

// ---- a soft light over each of our flip-flops ----
function marks(shared) {
  const shape = boxes(8);
  const mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
    uniforms: shared, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `uniform vec4 places[8]; uniform vec2 kept[8]; uniform vec3 eye; uniform float top; varying vec2 vAt; varying vec2 vKept; varying float vRoof; ${CORNER}
      void main() {
        vec4 b = places[gl_InstanceID];
        vec3 way, part = corner(b.xy + b.zw * 0.5, eye.xy, way);
        vAt = position.xy;
        vRoof = step(position.z, 0.5);
        vKept = kept[gl_InstanceID];
        gl_Position = projectionMatrix * modelViewMatrix * vec4(b.xy + part.xy * b.zw, part.z * (top + 1.5), 1.0);
      }`,
    fragmentShader: `varying vec2 vAt; varying vec2 vKept; varying float vRoof; uniform float now, show, soft;
      void main() {
        float age = now - vKept.x, one = max(vKept.y, 0.0) * smoothstep(0.0, 0.04, age), here = step(0.0, vKept.y);
        vec2 rim = min(vAt, 1.0 - vAt) / fwidth(vAt);
        float line = 1.0 - smoothstep(0.8, 2.2, min(rim.x, rim.y));
        float a = line * (0.22 + one * 1.4) + one * (0.12 + vRoof * 0.12) + here * exp(-max(age, 0.0) * 9.0) * 0.6;
        gl_FragColor = vec4(${GOLD} * a * show * (1.0 - soft), 1.0);
      }`,
  }));
  mesh.renderOrder = 6;
  return mesh;
}

// ---- strings of light from each dot down to its flip-flop ----
function strings(shared) {
  const shape = new THREE.InstancedBufferGeometry().copy(new THREE.PlaneGeometry(1, 1, 48, 1).translate(0.5, 0, 0));
  shape.instanceCount = 8;
  const mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
    uniforms: shared, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `uniform vec3 tops[8], feet[8]; uniform vec2 kept[8]; uniform float pixel, soft; varying vec2 vAt; varying vec2 vKept; varying float vStay;
      void main() {
        vStay = 1.0 - soft;
        vec3 a = feet[gl_InstanceID], d = tops[gl_InstanceID], up = vec3(0.0, 0.0, (d.z - a.z) * 0.5);
        float t = position.x, u = 1.0 - t;
        vec3 p = a * u * u * u + (a + up) * 3.0 * u * u * t + (d - up) * 3.0 * u * t * t + d * t * t * t;
        vec3 along = (up * (u * u + t * t) + (d - a - up * 2.0) * 2.0 * u * t);
        vec4 at = modelViewMatrix * vec4(p, 1.0);
        vec2 way = normalize((modelViewMatrix * vec4(along, 0.0)).xy + vec2(1e-6, 0.0));
        at.xy += vec2(-way.y, way.x) * position.y * max(-at.z, 1e-4) * pixel * 9.0;
        vAt = vec2(t, position.y * 2.0);
        vKept = kept[gl_InstanceID];
        gl_Position = projectionMatrix * at;
      }`,
    fragmentShader: `varying vec2 vAt; varying vec2 vKept; varying float vStay; uniform float now, show;
      void main() {
        float age = now - vKept.x, front = age * 7.0, one = max(vKept.y, 0.0), here = step(0.0, vKept.y);
        float core = exp(-vAt.y * vAt.y * 14.0) + exp(-vAt.y * vAt.y * 2.5) * 0.16;
        float pulse = exp(-abs(vAt.x - front) * 16.0) * here * (0.5 + one);
        float on = smoothstep(vAt.x, vAt.x + 0.05, front) * here;
        gl_FragColor = vec4(${GOLD} * core * (0.07 + on * one * 0.6 + pulse * 2.2) * show * (1.0 - vAt.y * vAt.y) * vStay, 1.0);
      }`,
  }));
  mesh.renderOrder = 7;
  return mesh;
}

const CLOCK = 1667; // one clock of our chip in 10 ps
const BEAT = 0.16; // seconds for one clock here
const SKIP = 0.08; // and to rush on to its next bit
const REST = 1; // all eight dots stay this long
const EYE = 0.4; // a wire shows its next change this many seconds later at best, faster ones would flicker
const RUNS = SQUARES + 2; // draw calls for each hall, one for each row of squares and two for long wires
const room = new THREE.Box3(), end = new THREE.Vector3();

export class Close {
  constructor(die, layout, { small, calm, camera }) {
    Object.assign(this, { die, layout, calm, camera, most: small ? 62 : 96, kinds: wiring(layout), now: 0, t: 0, turn: 0, seat: null, tile: null, reel: null });
    this.group = new THREE.Group();
    this.group.visible = false;
    const list = (n, make) => ({ value: Array.from({ length: n }, make) });
    this.shared = {
      waves: { value: null }, now: { value: 0 }, slow: { value: 200 }, floors: list(12, () => new THREE.Vector2()), cut: { value: -999 },
      tints: { value: LOOKS.map((l) => new THREE.Vector3(...l)) }, skins: { value: LOOKS.map((l) => new THREE.Vector2(l[3], l[4])) },
      eye: { value: new THREE.Vector3() }, top: { value: 4 }, haze: { value: 0 }, power: { value: 0 }, soft: { value: 0 }, best: { value: 0 },
      places: list(8, () => new THREE.Vector4()),
      tops: list(8, () => new THREE.Vector3()), feet: list(8, () => new THREE.Vector3()), kept: list(8, () => new THREE.Vector2(0, -1)), show: { value: 0 }, pixel: { value: 0.001 }, reach: { value: 0 },
    };
    this.layer = new Layer();
    this.wide = [0, 1, 2].map(() => ({ value: 0 })); // how far out shapes of each hall stand
    this.halls = this.wide.map((wide, i) => {
      const hall = new THREE.Group(), material = new THREE.ShaderMaterial({ ...SHAPES, uniforms: { ...this.shared, wide }, side: THREE.DoubleSide });
      for (let k = 0; k < RUNS; k++) {
        const mesh = new THREE.Mesh(boxes(), material);
        mesh.geometry.boundingSphere = new THREE.Sphere();
        mesh.renderOrder = k / 100 - i - 1; // upper halls first, then always in order of our list, so shapes at one height never flicker
        hall.add(mesh);
      }
      hall.see = (view) => this.see(i, view);
      return hall;
    });
    this.lights = [marks(this.shared), strings(this.shared)];
    this.group.add(...this.halls, ...this.lights);
    this.sign = new Blocks(this.group, 256); // our drawing over eight flip-flops
    this.dot = new Blocks(this.group, 1); // a dot of its own, once we are down at one of these
    // a word lies on wires, in a world where y goes up
    const flat = new THREE.Group();
    flat.rotation.x = Math.PI / 2;
    this.word = new Word(flat, "Tiny switches hold\neach dot of your drawing", { em: 1, deep: 1 });
    this.group.add(flat);
    die.group.add(this.group);
  }

  // goes to flip-flops of one winner, or to none
  aim(story, reel) {
    const some = story?.found ? story.looks.map((i) => story.bytes[i]) : [];
    Object.assign(this, { story, reel, tile: null, seat: some.length ? seat(this.layout, { slot: story.slot, bits: story.bits, bytes: some }) : null });
    this.group.visible = false;
    if (!this.seat) return;
    this.turn = Math.max(0, some.findIndex((byte) => byte >> this.seat.star & 1)); // starts with light
    const { x, y, wide, mid } = this.seat, room = this.most * 0.35;
    this.origin = [x + wide / 2, y + ROW / 2].map((v, i) => v + clamp(mid[i] - v, -room, room));
    reel.near(this.origin, this.most);
    reel.look(this.letter);
  }

  // which byte of our drawing we look at
  get letter() {
    return this.story.looks[this.turn];
  }

  // where a camera stands for all eight bits, then for one of them
  shots(tall) {
    if (!this.seat) return null;
    const { die, seat: { x, y, wide, mid, span } } = this;
    this.tall = tall;
    const letter = die.at(mid[0], mid[1], span * (tall ? 0.26 : 0.16)), one = die.at(x + wide / 2, y + ROW * 0.5, 2.3);
    return [
      shot(letter.toArray(), [span * (tall ? 3.6 : 2.4) * die.k, -24, 40], tall ? 42 : 32, 0.9, 1),
      shot(one.toArray(), [(tall ? 40 : 21) * die.k, 16, 25], tall ? 42 : 34, 0.7, 1),
    ];
  }

  // our word lies in front of a letter's flip-flops, or as near as it fits in our window, and bends over all below
  say() {
    const { word, most, layout, die, origin, seat, tile: { halls }, camera: { aspect } } = this, { mid, span } = seat, tall = isTall(aspect), all = floors(1);
    const [view] = this.shots(tall), at = seen({ ...view, fov: lens(view.fov, aspect) }, [aspect, 1]);
    const inside = (x, y) => at(die.at(x, y).toArray()).every((v, i) => v > RIM && v < [aspect, 1][i] - RIM);
    this.said = aspect;
    let place, wish;
    for (const part of [1, 0.9, 0.8, 0.7]) { // letters shrink only where no place fits
      const em = span * (tall ? 0.068 : 0.06) * part;
      word.size(em, em * 0.12);
      wish = [mid[0] - (tall ? word.long / 2 : span * 0.5), mid[1] - span * (tall ? 0.56 : 0.43) - word.fall];
      place = spot(layout, seat, origin, most, word, wish, tall ? 3 : 1, inside);
      if (place) break;
    }
    place ??= wish;
    const { em, fall } = word;
    const x = place[0] - origin[0], z = origin[1] - place[1];
    const boxes = layout.blocks.map(({ x: bx, y: by, size: [w, h] }) => [bx / 1000 + w / 2 - origin[0], origin[1] - by / 1000 - h / 2, w, h, BLOCK]);
    const [left, right, low, high] = [x - em, x + word.long + em, -z - em, em * 1.4 + fall - z];
    for (const { box, what } of halls) {
      for (let i = 0; i < what.length; i += 4) {
        const x0 = box[i], y0 = box[i + 1], x1 = box[i + 2], y1 = box[i + 3];
        if (x1 > left && x0 < right && y0 < high && y1 > low) boxes.push([(x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0, all[what[i] & 255][1]]);
      }
    }
    word.lay({ x, z }, drape(boxes, [x - em, z - em * 1.4 - fall, word.long + em * 2, em * 2.4 + fall], em / 24, 0.5));
  }

  // makes our shapes before somebody comes near, and says if all are here
  ready() {
    if (!this.tile && this.seat && this.reel.tile) this.build();
    return Boolean(this.tile || !this.seat);
  }

  // all shapes at once, for a picture nobody sees
  fill() {
    if (this.tile) this.halls.forEach((_, i) => (this.start(i, 0, 0).instanceCount = this.tile.halls[i].what.length / 4));
  }

  build() {
    const { origin, seat: { nets, feet, cells, star }, layout: { beats }, shared } = this, tile = this.tile = this.reel.tile;
    this.group.position.set(...origin, 0);
    // shapes of our eight flip-flops and of wires that leave from there
    const homes = cells.map(({ x, y, wide }) => [x - origin[0], y - origin[1], x - origin[0] + wide, y - origin[1] + ROW]), whose = new Uint8Array(tile.nodes);
    const [left, down, right, up] = [Math.min, Math.min, Math.max, Math.max].map((f, k) => f(...homes.map((h) => h[k])));
    nets.forEach((net, i) => (whose[net] = i + 1));
    for (const { box, what } of tile.halls) {
      for (let i = 0; i < what.length; i += 4) {
        let mine = whose[what[i + 1]];
        if (!mine && (what[i] & 255) <= VIA) {
          const x = (box[i] + box[i + 2]) / 2, y = (box[i + 1] + box[i + 3]) / 2;
          if (x > left && x < right && y > down && y < up) mine = homes.findIndex((h) => x > h[0] && x < h[2] && y > h[1] && y < h[3]) + 1;
        }
        what[i + 3] = mine;
      }
    }
    shared.best.value = star + 1;
    // all parts of a hall share two lists, each starts at its own place there
    this.starts = tile.halls.map(({ box, what, parts }) => {
      const lists = [box, what].map((list) => new THREE.InstancedInterleavedBuffer(list, 4));
      return parts.map(({ from }) => lists.map((list) => new THREE.InterleavedBufferAttribute(list, 4, from * 4)));
    });
    for (const [, about] of this.starts.flat()) about.gpuType = THREE.IntType;
    this.halls.forEach(({ children }, i) => children.forEach((_, k) => (this.start(i, k, 0).instanceCount = 0)));
    shared.power.value = tile.power;
    this.cells = tile.cells.map(({ kind, ...cell }) => ({ ...cell, cell: new Switches(this.kinds[kind]) }));
    this.readers = new Map(); // cells here that read each net
    for (const one of this.cells) {
      for (const net of new Set(one.nets)) {
        if (!this.readers.has(net)) this.readers.set(net, []);
        this.readers.get(net).push(one);
      }
    }
    const high = Math.ceil(tile.nodes / PER);
    this.level = new Uint8Array(high * PER);
    this.level[tile.power] = 1;
    this.wave = new Float32Array(high * PER * 2);
    this.fast = new Set();
    for (let i = 0; i < this.level.length; i++) this.wave.set([-1000, this.level[i]], i * 2);
    this.map?.dispose();
    this.map = this.shared.waves.value = new THREE.DataTexture(this.wave, PER, high, THREE.RGFormat, THREE.FloatType);
    this.map.internalFormat = "RG32F";
    this.map.needsUpdate = true;
    this.beats = [...this.readers.keys()].filter((net) => beats.has(net)).map((net) => [net, beats.get(net)]);
    feet.forEach(([x, y], b) => shared.feet.value[b].set(x - origin[0], y - origin[1], 1.2));
    cells.forEach(({ x, y, wide }, b) => shared.places.value[b].set(x - origin[0], y - origin[1], wide, ROW));
    const { mid, span } = this.seat, ball = new THREE.Sphere(new THREE.Vector3(mid[0] - origin[0], mid[1] - origin[1], span * 0.47), span); // around our drawing and all below
    for (const { geometry } of this.lights) geometry.boundingSphere = ball;
    this.say();
    this.restart();
  }

  // ---- what switches ----
  put(net, level, when) {
    if (this.level[net] === level) return;
    this.level[net] = level;
    if (when - this.wave[net * 2] < EYE) this.fast.add(net);
    else this.light(net, when);
  }

  light(net, when) {
    this.wave[net * 2] = when;
    this.wave[net * 2 + 1] = this.level[net];
    this.map.needsUpdate = true;
  }

  // wires that changed too soon show where these are by now
  rest() {
    for (const net of this.fast) {
      if (this.now - this.wave[net * 2] < EYE) continue;
      this.fast.delete(net);
      if (this.wave[net * 2 + 1] !== this.level[net]) this.light(net, this.now);
    }
  }

  // transistors of one cell follow its inputs, whatever is inside moves a moment later
  follow({ cell, nets, inside }, when, bit) {
    const ins = nets.map((net) => (net === NONE ? 0 : this.level[net]));
    if (bit === undefined) cell.set(ins);
    else cell.wake(ins, bit);
    for (let n = INSIDE; n < cell.kind.nodes; n++) this.put(inside + n - INSIDE, cell.level[n], when + 0.02);
  }

  change(net, level, when) {
    if (this.level[net] === level) return;
    this.put(net, level, when);
    for (const one of this.readers.get(net) ?? []) this.follow(one, when);
  }

  // ---- eight dots, one after another ----
  restart() {
    Object.assign(this, { t: 0, window: -1, events: [], next: 0 });
    this.whole = Infinity;
    for (const kept of this.shared.kept.value) kept.set(0, -1);
  }

  // jumps to a moment right before a bit comes, then lists all that follows
  open(i, bits) {
    const { levels, ticks } = bits[i], { now, layout: { nets, beats } } = this;
    for (let net = 0; net < nets; net++) if (this.level[net] !== levels[net] && !beats.has(net)) this.put(net, levels[net], now + (net * 7919 % 97) / 97 * SKIP);
    for (const one of this.cells) this.follow(one, now + SKIP * 0.5, this.level[one.out]);
    const seen = levels.slice();
    this.events = ticks.flatMap(({ moved, open }, n) => {
      const list = [];
      for (const [net, gate] of this.beats) if (open[gate]) list.push([0, net, 1], [CLOCK / 2, net, 0]);
      for (const m of moved.slice().sort((a, b) => a - b)) list.push([m >>> 16, m & 0xffff, seen[m & 0xffff] ^= 1]);
      return list.sort((a, b) => a[0] - b[0]).map(([time, net, level]) => [now + SKIP + (n + time / CLOCK) * BEAT, net, level]);
    });
    this.next = 0;
    this.window = i;
  }

  play(dt, tired) {
    const { reel, story: { looks }, letter, shared: { kept } } = this, bits = reel.close[letter], next = (this.turn + 1) % looks.length;
    if (!bits) return reel.look(letter);
    reel.look(looks[next]);
    if (this.calm) return this.still(bits);
    const long = SKIP + bits[0].ticks.length * BEAT, end = long * bits.length + REST;
    this.over = tired && this.t > end - 0.2; // all eight dots stay once nobody moves anything
    if (!this.over) this.t += dt;
    const i = Math.floor(this.t / long);
    if (i > this.window && i < bits.length) this.open(i, bits);
    while (this.next < this.events.length && this.events[this.next][0] <= this.now) {
      const [when, net, level] = this.events[this.next++];
      this.change(net, level, when);
    }
    this.rest();
    // a dot comes with its bit
    for (let b = 0; b <= Math.min(i, bits.length - 1); b++) {
      const { bit, value } = bits[b];
      if (kept.value[bit].y < 0 && this.t - b * long > SKIP + BEAT) kept.value[bit].set(this.now, value);
    }
    if (i >= bits.length) this.whole = Math.min(this.whole, this.now);
    if (this.t > end) {
      this.turn = next;
      this.restart();
    }
  }

  // all eight at rest, for visitors who want no motion
  still(bits) {
    if (this.window >= 0) return;
    this.open(bits.length - 1, bits);
    for (const [, net, level] of this.events) this.change(net, level, 0);
    for (const { bit, value } of bits) this.shared.kept.value[bit].set(-9, value);
    this.level.forEach((level, net) => this.wave.set([-1000, level], net * 2));
    this.fast.clear();
    this.whole = -9;
  }

  // our drawing stands over eight flip-flops, each holds one of its dots on a string, and one dot stands in front of its own flip-flop
  write() {
    const { tall, now, whole, story: { bytes }, origin, letter, seat: { mid, span, star, x, y, wide }, shared: { kept, tops } } = this;
    const bits = kept.value.map(({ x: when, y: value }) => (now > when + 0.14 ? value : -1)), one = Math.max(0, bits[star]), done = now >= whole;
    const key = [letter, tall, ...bits, one, done, ...origin].join();
    if (key === this.wrote) return;
    this.wrote = key;
    const size = span * (tall ? 0.04 : 0.027), up = span * 0.3, [mx, my] = mid.map((v, i) => v - origin[i]), all = [];
    const at = (byte, bit) => ({ x: mx + ((byte & 1) * 8 + 7 - bit - 7.5) * size, y: my, z: up + (15.5 - (byte >> 1)) * size });
    bytes.forEach((dots, byte) => {
      for (let bit = 0; bit < 8; bit++) {
        const on = dots >> bit & 1, spot = at(byte, bit);
        if (byte !== letter) {
          if (on) all.push({ ...spot, size: size * 0.8, lit: 0.16 });
          continue;
        }
        tops.value[bit].set(spot.x, my, spot.z - size * 0.45);
        all.push({ ...spot, size: size * (bits[bit] < 0 ? 0.3 : 0.92), lit: bits[bit] > 0 ? 1 : 0 });
      }
    });
    this.sign.write(all);
    this.dot.write([{ x: x - origin[0] + (tall ? wide * 0.5 + 5 : wide * 0.8), y: y - origin[1] - (tall ? 8 : 2.4), z: tall ? 1.8 : 1.1, size: tall ? 2.6 : 1.5, lit: one }]);
  }

  // far is a distance of our camera in micrometres
  act(dt, { far, here, camera, height, tired }) {
    const { shared, seat, reel, die: { light: { hole } } } = this, share = (a, b) => clamp(Math.log(a / far) / Math.log(a / b));
    const grow = here && seat && reel.tile ? share(seat.span * 9, seat.span * 3) : 0;
    this.group.visible = grow > 0.001;
    shared.show.value = this.deep = 0;
    this.over = true;
    this.die.light.dim.value = 1;
    if (!this.group.visible) return void hole.value.set(0, 0, -99);
    if (!this.tile) this.build();
    else if (Math.abs(this.said - camera.aspect) > 0.01) this.say(); // a phone was turned
    const { origin, tile } = this, { mid, span } = seat;
    shared.now.value = this.now += dt;
    shared.reach.value = (this.most + EDGE) * grow;
    hole.value.set(...origin, shared.reach.value);
    this.die.light.dim.value = 1 - grow * 0.8;
    const deep = share(span * 1.5, this.tall ? 46 : 25), soft = this.deep = shared.soft.value = deep * deep * (3 - 2 * deep), all = floors(1 + soft * 1.9);
    all.forEach((f, i) => shared.floors.value[i].set(...f));
    shared.top.value = all[11][1];
    shared.haze.value = soft / far * 0.55;
    shared.eye.value.copy(camera.position);
    this.group.worldToLocal(shared.eye.value);
    shared.cut.value = -this.most + (seat.y + 0.26 - origin[1] + this.most) * soft; // right behind a power rail
    shared.slow.value = Math.max(40, far * 4);
    shared.pixel.value = 2 * Math.tan(camera.fov * Math.PI / 360) / height;
    shared.show.value = share(span * 6, span * 3);
    this.play(dt, tired);
    this.write();
    this.sign.show(shared.show.value * (1 - soft));
    this.dot.show(soft);
    for (const mesh of this.lights) mesh.visible = shared.show.value > 0 && soft < 1;
    // shapes far behind are hidden in haze, and what lies on silicon is hidden from afar
    const wide = Math.min(shared.reach.value, far * 1.7 + 20);
    [Math.min(wide, (200 - far) * 0.9), wide, wide].forEach((v, i) => (this.wide[i].value = v));
  }

  // one draw call of a hall begins at one part
  start(i, call, part) {
    const { geometry } = this.halls[i].children[call], [box, what] = this.starts[i][part];
    return geometry.setAttribute("box", box).setAttribute("what", what);
  }

  // only parts in view are drawn, and parts next to each other in our list share one call
  see(i, view) {
    const { children } = this.halls[i], { parts } = this.tile.halls[i], wide = this.wide[i].value, { cut: { value: cut }, top: { value: top } } = this.shared;
    const layer = this.layer.aim(view, this.group, -0.5, top);
    let calls = 0, on = false, shape, first;
    for (const [k, { from, n, around: [x0, y0, x1, y1] }] of parts.entries()) {
      if (!n) continue;
      const was = on;
      on = Math.hypot(Math.max(x0, -x1, 0), Math.max(y0, -y1, 0)) < wide && y1 > cut && layer.box(x0, y0, x1, y1) >= 0;
      if (!on) continue;
      if (!was && calls < RUNS) { // else our last call goes on
        shape = this.start(i, calls++, k);
        first = from;
        room.makeEmpty();
      }
      shape.instanceCount = from + n - first;
      room.expandByPoint(end.set(x0, y0, -0.5)).expandByPoint(end.set(x1, y1, top)).getBoundingSphere(shape.boundingSphere);
    }
    children.forEach((mesh, k) => (mesh.visible = k < calls));
  }
}
