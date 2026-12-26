// a close look at one letter in our chip, real shapes of every cell and wire around eight flip-flops that hold it
import * as THREE from "three";
import { font } from "./signs.js";
import { INSIDE, Switches, wiring } from "./switches.js";
import { RING, STEP, VIA, seat } from "./tile.js";
import { NONE, ROW } from "./unpack.js";

const PER = 256; // nets in one line of a table
const EDGE = 12; // micrometres on which our city sinks and these shapes rise
const GOLD = "vec3(1.0, 0.56, 0.13)", EMBER = "vec3(1.0, 0.3, 0.05)";
const FOUR = [[0.93, 0.4], [1.88, 0.45], [2.88, 0.45], [3.88, 0.45]]; // low end and thickness of each metal, in micrometres
// how each sort of shape looks, colour, then how rough and how metallic
const LOOKS = [
  [0.03, 0.2, 0.12, 0.6, 0], [0.5, 0.46, 0.34, 0.5, 0], [0.62, 0.42, 0.2, 0.4, 1], [0.95, 0.56, 0.22, 0.35, 1], [0.3, 0.2, 0.1, 0.6, 0], [0.3, 0.2, 0.1, 0.6, 0],
  [0.62, 0.42, 0.2, 0.4, 1], [0.98, 0.62, 0.26, 0.3, 1], [0.62, 0.42, 0.2, 0.4, 1], [1, 0.68, 0.32, 0.25, 1], [0.62, 0.42, 0.2, 0.4, 1], [1, 0.74, 0.4, 0.2, 1],
];

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));

// low and high end of each sort of shape, floors move apart as spread grows
function floors(spread) {
  const [a, b, c, d] = FOUR.map(([low, thick]) => [low * spread, low * spread + thick]);
  return [[-0.3, 0.02], [0.02, 0.18], [0.02, a[0]], a, [0.01, 0.2], [0.01, 0.2], [a[1], b[0]], b, [b[1], c[0]], c, [c[1], d[0]], d];
}

const WAVE = `uniform highp sampler2D waves; uniform float now, slow;
  // light needs time to come along a wire, a long way takes little more than a short one
  float late(float far) { return 0.22 * (1.0 - exp(-far / (slow * 0.22))); }`;

// three sides of a box are enough, its top and two that face our camera
function box() {
  const shape = new THREE.InstancedBufferGeometry(), at = [], index = [];
  for (let side = 0; side < 3; side++) {
    for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 1]]) at.push(u, v, side);
    index.push(...[0, 1, 2, 0, 2, 3].map((i) => side * 4 + i));
  }
  shape.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  shape.setIndex(index);
  shape.instanceCount = 0;
  return shape;
}

const SHAPES = {
  vertexShader: `attribute vec4 box; attribute uvec4 what;
    uniform vec2 floors[12]; uniform vec3 tints[12]; uniform vec2 skins[12]; uniform vec3 eye; uniform float cut, reach, power, soft, best; ${WAVE}
    flat varying vec4 vWave; flat varying vec3 vTint, vSide, vSize; flat varying vec3 vSkin; varying vec3 vPlace, vUm; varying float vFar;
    void main() {
      int sort = int(what.x & 255u), way = int(what.x >> 8);
      vec4 b = box;
      if (sort == 4 || sort == 5) b += vec4(-0.006, 0.0, 0.006, 0.0);
      b.y = max(b.y, cut); // our view into this chip is cut open
      vec2 deep = floors[sort], half_ = (b.zw - b.xy) * 0.5;
      vec3 mid = vec3(b.xy + half_, 0.0), side = step(mid, eye); // which sides face us
      vec3 part = position.z < 0.5 ? vec3(position.xy, 1.0) : position.z < 1.5 ? vec3(side.x, position.xy) : vec3(position.x, side.y, position.y);
      vSide = position.z < 0.5 ? vec3(0.0, 0.0, 1.0) : position.z < 1.5 ? vec3(side.x * 2.0 - 1.0, 0.0, 0.0) : vec3(0.0, side.y * 2.0 - 1.0, 0.0);
      vec2 um = mix(b.xy, b.zw, part.xy);
      float up = clamp((reach - length(um)) / ${EDGE.toFixed(1)}, 0.0, 1.0);
      vUm = vec3(um, mix(deep.x, deep.y, part.z) * up - (1.0 - up) * 0.4);
      if (b.w <= b.y) vUm = vec3(0.0, 0.0, -99.0);
      vFar = float(what.z) * ${STEP} + (way == 1 ? um.x - box.x : way == 2 ? box.z - um.x : way == 3 ? um.y - box.y : way == 4 ? box.w - um.y : 0.0);
      vec4 wave = texelFetch(waves, ivec2(int(what.y) & ${PER - 1}, int(what.y) >> ${Math.log2(PER)}), 0);
      float supply = step(power, float(what.y)) * step(float(what.y), power + 1.0);
      vWave = vec4(wave.xy, sort == 5 ? -1.0 : sort == 4 ? 1.0 : 0.0, supply > 0.0 ? -1.0 : float(sort));
      // whatever holds our letter is gold, all else is dark green metal
      float whose = float(what.w), ours = mix(step(0.5, whose), step(abs(whose - best), 0.5), soft) * (1.0 - supply * 0.6);
      vTint = mix(vec3(0.07, 0.26, 0.17), tints[sort], sort == 0 || sort == 1 ? 1.0 : mix(0.16, 1.0, ours));
      vSkin = vec3(skins[sort], mix(0.46, 1.0, ours) * (1.0 - supply * 0.55));
      vSize = vec3(b.zw - b.xy, deep.y - deep.x);
      vPlace = (part - 0.5) * vSize;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(vUm, 1.0);
    }`,
  fragmentShader: `flat varying vec4 vWave; flat varying vec3 vTint, vSide, vSize; flat varying vec3 vSkin; varying vec3 vPlace, vUm; varying float vFar;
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
      vec3 bright = mix(vTint, vec3(1.0), pow(1.0 - facing, 5.0) * 0.8);
      vec3 metal = bright * sky(reflect(-v, n), vSkin.x);
      vec3 plain = vTint * (0.16 + 0.9 * max(dot(n, normalize(vec3(-0.5, 0.3, 0.8))), 0.0)) + sky(reflect(-v, n), 0.5) * 0.05;
      vec3 c = mix(plain, metal, vSkin.y) * shade;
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

// ---- a soft light over each flip-flop of a letter ----
function marks(shared) {
  const shape = box();
  shape.instanceCount = 8;
  const mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
    uniforms: shared, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `uniform vec4 places[8]; uniform vec2 kept[8]; uniform vec3 eye; uniform float top; varying vec2 vAt; flat varying vec2 vKept; flat varying float vRoof;
      void main() {
        vec4 b = places[gl_InstanceID];
        vec2 side = step(b.xy + b.zw * 0.5, eye.xy);
        vec3 part = position.z < 0.5 ? vec3(position.xy, 1.0) : position.z < 1.5 ? vec3(side.x, position.xy) : vec3(position.x, side.y, position.y);
        vAt = position.xy;
        vRoof = step(position.z, 0.5);
        vKept = kept[gl_InstanceID];
        gl_Position = projectionMatrix * modelViewMatrix * vec4(b.xy + part.xy * b.zw, part.z * (top + 1.5), 1.0);
      }`,
    fragmentShader: `varying vec2 vAt; flat varying vec2 vKept; flat varying float vRoof; uniform float now, show, soft;
      void main() {
        float age = now - vKept.x, one = max(vKept.y, 0.0) * smoothstep(0.0, 0.1, age), here = step(0.0, vKept.y);
        vec2 rim = min(vAt, 1.0 - vAt) / fwidth(vAt);
        float line = 1.0 - smoothstep(0.8, 2.2, min(rim.x, rim.y));
        float a = line * (0.22 + one * 1.4) + one * (0.12 + vRoof * 0.12) + here * exp(-max(age, 0.0) * 5.0) * 0.6;
        gl_FragColor = vec4(${GOLD} * a * show * (1.0 - soft), 1.0);
      }`,
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = 6;
  return mesh;
}

// ---- strings of light from each digit of a sign down to its flip-flop ----
function strings(shared) {
  const shape = new THREE.InstancedBufferGeometry().copy(new THREE.PlaneGeometry(1, 1, 48, 1).translate(0.5, 0, 0));
  shape.instanceCount = 8;
  const mesh = new THREE.Mesh(shape, new THREE.ShaderMaterial({
    uniforms: shared, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `uniform vec3 tops[8], feet[8]; uniform vec2 kept[8]; uniform float pixel, soft; varying vec2 vAt; flat varying vec2 vKept; flat varying float vStay;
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
    fragmentShader: `varying vec2 vAt; flat varying vec2 vKept; flat varying float vStay; uniform float now, show;
      void main() {
        float age = now - vKept.x, front = age * 3.4, one = max(vKept.y, 0.0), here = step(0.0, vKept.y);
        float core = exp(-vAt.y * vAt.y * 14.0) + exp(-vAt.y * vAt.y * 2.5) * 0.16;
        float pulse = exp(-abs(vAt.x - front) * 16.0) * here * (0.5 + one);
        float on = smoothstep(vAt.x, vAt.x + 0.05, front) * here;
        gl_FragColor = vec4(${GOLD} * core * (0.07 + on * one * 0.6 + pulse * 2.2) * show * (1.0 - vAt.y * vAt.y) * vStay, 1.0);
      }`,
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = 7;
  return mesh;
}

// ---- a sign with one letter over its eight bits ----
const PLATE = [52, 36]; // dots
function plate(shared) {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
    uniforms: { ...shared, font: { value: font() } }, transparent: true, depthTest: false, depthWrite: false,
    vertexShader: `uniform vec3 middle; uniform float dot_; varying vec2 vAt;
      void main() {
        vec4 at = modelViewMatrix * vec4(middle, 1.0);
        float size = length(modelViewMatrix[0].xyz) * dot_;
        at.xy += position.xy * vec2(${PLATE.map((v) => v.toFixed(1))}) * size;
        vAt = uv;
        gl_Position = projectionMatrix * at;
      }`,
    fragmentShader: `varying vec2 vAt; uniform sampler2D font; uniform float now, show, soft, code, whole; uniform vec2 kept[8];
      float ink(float code, vec2 spot) { return texture2D(font, vec2(code * 6.0 + spot.x + 0.5, spot.y + 0.5) / vec2(1536.0, 8.0)).r; }
      float dotted(vec2 at) { vec2 c = abs(fract(at) - 0.5); return 1.0 - smoothstep(0.4, 0.5, max(c.x, c.y)); }
      void main() {
        vec2 full = vec2(${PLATE.map((v) => v.toFixed(1))}), grid = vec2(vAt.x, 1.0 - vAt.y) * full;
        float on = 0.0;
        vec2 big = (grid - vec2(18.5, 2.5)) / 3.0, low = grid - vec2(2.5, 26.5);
        if (min(big.x, big.y) >= 0.0 && big.x < 5.0 && big.y < 7.0) {
          float age = now - whole;
          on = ink(code, floor(big)) * dotted(big) * (age < 0.0 ? 0.1 : 1.0 + exp(-age * 4.0) * 3.0);
        }
        if (min(low.x, low.y) >= 0.0 && low.x < 47.0 && low.y < 7.0) {
          vec2 bit = kept[7 - int(low.x / 6.0)];
          float age = now - bit.x - 0.28;
          if (bit.y >= 0.0 && age > 0.0) on = ink(48.0 + bit.y, floor(vec2(mod(low.x, 6.0), low.y))) * dotted(low) * (0.2 + bit.y * 0.8 + exp(-age * 5.0) * 2.0);
        }
        vec2 shade = smoothstep(vec2(0.0), vec2(9.0, 8.0), min(grid, full - grid));
        gl_FragColor = vec4(mix(vec3(0.003, 0.014, 0.009), vec3(4.4, 2.3, 0.55), min(on, 1.0)) * max(1.0, on), show * (1.0 - soft) * max(0.72 * shade.x * shade.y, min(on, 1.0)));
      }`,
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = 8;
  return mesh;
}

// ---- a bit of its own, once we are down at one flip-flop ----
function digit(shared) {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
    uniforms: { ...shared, font: { value: font() } }, transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `uniform vec3 star; uniform float dots; varying vec2 vAt;
      void main() {
        vec4 at = modelViewMatrix * vec4(star, 1.0);
        at.xy += position.xy * vec2(5.0, 7.0) * length(modelViewMatrix[0].xyz) * dots;
        vAt = uv;
        gl_Position = projectionMatrix * at;
      }`,
    fragmentShader: `varying vec2 vAt; uniform sampler2D font; uniform vec2 bit; uniform float now, soft;
      void main() {
        vec2 at = vec2(vAt.x, 1.0 - vAt.y) * vec2(5.0, 7.0), c = abs(fract(at) - 0.5);
        float age = now - bit.x, on = texture2D(font, vec2((48.0 + max(bit.y, 0.0)) * 6.0 + floor(at.x) + 0.5, floor(at.y) + 0.5) / vec2(1536.0, 8.0)).r;
        if (bit.y < 0.0) discard;
        gl_FragColor = vec4(vec3(4.4, 2.3, 0.55) * on * (1.0 - smoothstep(0.4, 0.5, max(c.x, c.y))) * (0.12 + bit.y * 0.8 + exp(-max(age, 0.0) * 5.0) * 1.6) * soft, 1.0);
      }`,
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = 8;
  return mesh;
}

const CLOCK = 1667; // one clock of our chip in 10 ps
const BEAT = 0.27; // seconds for one clock here
const SKIP = 0.16; // and to rush on to its next bit
const REST = 1.7; // a whole letter stays this long

export class Close {
  constructor(die, layout, { small, calm }) {
    Object.assign(this, { die, layout, calm, most: small ? 62 : 96, kinds: wiring(layout), now: 0, t: 0, letter: 0, seat: null, tile: null, reel: null });
    this.group = new THREE.Group();
    this.group.visible = false;
    const list = (n, make) => ({ value: Array.from({ length: n }, make) });
    this.shared = {
      waves: { value: null }, now: { value: 0 }, slow: { value: 200 }, floors: list(12, () => new THREE.Vector2()), cut: { value: -999 }, reach: { value: 0 },
      tints: { value: LOOKS.map((l) => new THREE.Vector3(...l)) }, skins: { value: LOOKS.map((l) => new THREE.Vector2(l[3], l[4])) },
      eye: { value: new THREE.Vector3() }, top: { value: 4 }, haze: { value: 0 }, power: { value: 0 }, soft: { value: 0 }, best: { value: 0 }, star: { value: new THREE.Vector3() }, dots: { value: 0.4 }, bit: { value: new THREE.Vector2(0, -1) },
      places: list(8, () => new THREE.Vector4()),
      tops: list(8, () => new THREE.Vector3()), feet: list(8, () => new THREE.Vector3()), kept: list(8, () => new THREE.Vector2(0, -1)),
      middle: { value: new THREE.Vector3() }, dot_: { value: 1 }, show: { value: 0 }, code: { value: 32 }, whole: { value: 1e9 }, pixel: { value: 0.001 },
    };
    const material = new THREE.ShaderMaterial({ ...SHAPES, uniforms: this.shared, side: THREE.DoubleSide });
    this.halls = [0, 1, 2].map((i) => {
      const mesh = new THREE.Mesh(box(), material);
      mesh.frustumCulled = false;
      mesh.renderOrder = -i; // upper halls first
      return mesh;
    });
    this.group.add(...this.halls, marks(this.shared), strings(this.shared), plate(this.shared), digit(this.shared));
    this.right = new THREE.Vector3();
    die.group.add(this.group);
  }

  // goes to flip-flops of one winner, or to none
  aim(story, reel) {
    Object.assign(this, { story, reel, letter: 0, tile: null, seat: story?.slot >= 0 && story.bytes.length ? seat(this.layout, story) : null });
    this.group.visible = false;
    if (!this.seat) return;
    const { x, y, wide, mid } = this.seat, room = this.most * 0.35;
    this.origin = [x + wide / 2, y + ROW / 2].map((v, i) => v + clamp(mid[i] - v, -room, room));
    reel.near(this.origin, this.most);
    reel.look(0);
  }

  // where a camera stands for all eight bits, then for one of them
  shots(shot, tall) {
    if (!this.seat) return [];
    const { die, seat: { x, y, wide, mid, span } } = this, RAD = Math.PI / 180;
    this.tall = tall;
    const from = (to, far, turn, up) => [to.x + Math.sin(turn * RAD) * Math.cos(up * RAD) * far * die.k, to.y + Math.sin(up * RAD) * far * die.k, to.z + Math.cos(turn * RAD) * Math.cos(up * RAD) * far * die.k];
    const letter = die.at(mid[0], mid[1], span * (tall ? 0.26 : 0.16)), one = die.at(x + wide / 2, y + ROW * 0.5, 2.3);
    return [
      shot(from(letter, span * (tall ? 3.6 : 2.4), -24, 40), letter.toArray(), tall ? 42 : 32, 0.9, 1),
      shot(from(one, tall ? 40 : 21, 16, 25), one.toArray(), tall ? 42 : 34, 0.7, 1),
    ];
  }

  build() {
    const { origin, seat: { nets, feet, cells, star }, layout: { beats }, shared } = this, tile = this.tile = this.reel.tile;
    this.group.position.set(...origin, 0);
    // shapes of our eight flip-flops and of wires that leave from there
    const homes = cells.map(({ x, y, wide }) => [x - origin[0], y - origin[1], x - origin[0] + wide, y - origin[1] + ROW]);
    for (const { box, what } of tile.halls) {
      for (let i = 0; i < what.length; i += 4) {
        const x = (box[i] + box[i + 2]) / 2, y = (box[i + 1] + box[i + 3]) / 2, low = (what[i] & 255) <= VIA;
        what[i + 3] = nets.indexOf(what[i + 1]) + 1 || (low && homes.findIndex((h) => x > h[0] && x < h[2] && y > h[1] && y < h[3]) + 1);
      }
    }
    shared.best.value = star + 1;
    tile.halls.forEach(({ box, what }, i) => {
      const shape = this.halls[i].geometry, about = new THREE.InstancedBufferAttribute(what, 4);
      about.gpuType = THREE.IntType;
      shape.setAttribute("box", new THREE.InstancedBufferAttribute(box, 4));
      shape.setAttribute("what", about);
    });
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
    for (let i = 0; i < this.level.length; i++) this.wave.set([-1000, this.level[i]], i * 2);
    this.map?.dispose();
    this.map = this.shared.waves.value = new THREE.DataTexture(this.wave, PER, high, THREE.RGFormat, THREE.FloatType);
    this.map.internalFormat = "RG32F";
    this.map.needsUpdate = true;
    this.beats = [...this.readers.keys()].filter((net) => beats.has(net)).map((net) => [net, beats.get(net)]);
    feet.forEach(([x, y], b) => shared.feet.value[b].set(x - origin[0], y - origin[1], 1.2));
    cells.forEach(({ x, y, wide }, b) => shared.places.value[b].set(x - origin[0], y - origin[1], wide, ROW));
    this.restart();
  }

  // ---- what switches ----
  put(net, level, when) {
    if (this.level[net] === level) return;
    this.level[net] = level;
    this.wave[net * 2] = when;
    this.wave[net * 2 + 1] = level;
    this.map.needsUpdate = true;
    if (net === this.seat.nets[this.seat.star]) this.shared.bit.value.set(when, level); // what our flip-flop holds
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

  // ---- one letter, bit after bit ----
  restart() {
    Object.assign(this, { t: 0, window: -1, events: [], next: 0 });
    this.shared.code.value = this.story.bytes[this.letter];
    this.shared.whole.value = 1e9;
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

  play(dt) {
    const { reel, story: { bytes }, letter, shared: { kept, whole } } = this, bits = reel.close[letter];
    if (!bits) return reel.look(letter);
    reel.look((letter + 1) % bytes.length);
    if (this.calm) return this.still(bits);
    this.t += dt;
    const long = SKIP + bits[0].ticks.length * BEAT, i = Math.floor(this.t / long);
    if (i > this.window && i < bits.length) this.open(i, bits);
    while (this.next < this.events.length && this.events[this.next][0] <= this.now) {
      const [when, net, level] = this.events[this.next++];
      this.change(net, level, when);
    }
    // a digit comes with its bit
    for (let b = 0; b <= Math.min(i, bits.length - 1); b++) {
      const { bit, value } = bits[b];
      if (kept.value[bit].y < 0 && this.t - b * long > SKIP + BEAT) kept.value[bit].set(this.now, value);
    }
    if (i >= bits.length && whole.value > this.now + 1) whole.value = this.now;
    if (this.t > long * bits.length + REST) {
      this.letter = (letter + 1) % bytes.length;
      this.restart();
    }
  }

  // a whole letter at rest, for visitors who want no motion
  still(bits) {
    if (this.window >= 0) return;
    this.open(bits.length - 1, bits);
    for (const [, net, level] of this.events) this.change(net, level, 0);
    for (const { bit, value } of bits) this.shared.kept.value[bit].set(-9, value);
    for (let i = 0; i < this.wave.length; i += 2) this.wave[i] = -1000;
    this.shared.whole.value = -9;
  }

  // far is a distance of our camera in micrometres
  act(dt, { far, here, camera, height }) {
    const { shared, seat, reel, die: { light: { hole } } } = this, share = (a, b) => clamp(Math.log(a / far) / Math.log(a / b));
    const grow = here && seat && reel.tile ? share(seat.span * 9, seat.span * 3) : 0;
    this.group.visible = grow > 0.001;
    this.deep = 0;
    this.die.light.dim.value = 1;
    if (!this.group.visible) return void hole.value.set(0, 0, -99);
    if (!this.tile) this.build();
    const { origin, tile } = this, { mid, span } = seat;
    shared.now.value = this.now += dt;
    shared.reach.value = (this.most + EDGE) * grow;
    hole.value.set(...origin, shared.reach.value);
    this.die.light.dim.value = 1 - grow * 0.8;
    const deep = share(span * 1.5, this.tall ? 46 : 25), soft = this.deep = shared.soft.value = deep * deep * (3 - 2 * deep), all = floors(1 + soft * 1.9);
    all.forEach((f, i) => shared.floors.value[i].set(...f));
    shared.top.value = all[11][1];
    // its digit stands on our floor in front of our flip-flop
    shared.star.value.set(seat.x - origin[0] + (this.tall ? seat.wide * 0.5 + 5 : seat.wide * 0.8), seat.y - origin[1] - (this.tall ? 8 : 2.4), 1.3);
    shared.dots.value = this.tall ? 0.72 : 0.4;
    shared.haze.value = soft / far * 0.55;
    shared.eye.value.copy(camera.position);
    this.group.worldToLocal(shared.eye.value);
    shared.cut.value = -this.most + (seat.y + 0.26 - origin[1] + this.most) * soft; // right behind a power rail
    shared.slow.value = Math.max(40, far * 4);
    shared.pixel.value = 2 * Math.tan(camera.fov * Math.PI / 360) / height;
    shared.show.value = share(span * 6, span * 3);
    // our sign stands over all eight, its digits hang on strings
    const size = span * (this.tall ? 0.84 : 0.62) / PLATE[0], up = span * 0.34, right = this.right.setFromMatrixColumn(camera.matrixWorld, 0);
    shared.dot_.value = size;
    shared.middle.value.set(mid[0] - origin[0], mid[1] - origin[1], up + PLATE[1] * size * 0.5);
    for (let b = 0; b < 8; b++) {
      const side = (3.5 - b) * 6 * size;
      shared.tops.value[b].set(shared.middle.value.x + right.x * side, shared.middle.value.y - right.z * side, up);
    }
    this.play(dt);
    // what lies on silicon is hidden from afar
    const wide = far * 1.7 + 14, seen = [Math.min(wide, Math.max(0, (190 - far) * 0.9)), wide, wide];
    this.halls.forEach((mesh, i) => {
      const { counts } = tile.halls[i];
      mesh.geometry.instanceCount = seen[i] ? counts[Math.min(counts.length - 1, Math.ceil(seen[i] / RING))] : 0;
    });
  }
}
