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
