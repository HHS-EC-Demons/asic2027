// ten small screens stand over our chip with one number each, and one large screen fills with a drawing as its dots come in
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { Blocks } from "./blocks.js";
import { finger } from "./chip.js";
import { TOP, WIDE } from "./die.js";
import { digit } from "./digits.js";

const SIDE = 16, RIM = 2, ALL = SIDE + RIM * 2; // dots of a drawing on each side, a rim beside these and both
const HALF = SLOTS / 2, ACROSS = WIDE * 0.82 / HALF; // room for one small screen, half of them stand side by side
const DOT = ACROSS * 0.046, WIDER = 0.062; // one dot of a small screen, and of our large one
const THICK = 2.4; // of a case, in its own dots
const LEAN = 0.42; // how far a screen leans back
const LARGE = SLOTS; // our large screen comes after all small ones
const FEW = 70, POWER = 150; // so many dots shine with full power, more of them share this
export const FLY = 0.8; // seconds a dot flies from its wire to its place

// a light is how sure a guess is of its number, x alive and y just proven wrong, and large is how far our large screen has come up
const SHARED = `attribute float slot; varying vec2 vAt; varying vec3 vLight; varying float vSlot;
  uniform vec3 at[${SLOTS + 1}], homes[${SLOTS}], slots[${SLOTS}]; uniform float open, turn, large;
  float vLean, vSize;
  vec3 spin(vec3 v) {
    float c = cos(vLean), s = sin(vLean);
    v = vec3(v.x, v.y * c - v.z * s, v.y * s + v.z * c);
    c = cos(turn); s = sin(turn);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
  }
  // a screen comes out of our city, and a wrong one falls on its back
  vec3 middle(int i) {
    vec3 mid = at[i];
    vAt = uv; vSlot = slot; vLean = -${LEAN};
    if (i == ${LARGE}) {
      vLight = vec3(1.0, 0.0, 0.0);
      vSize = ${WIDER} * step(0.001, large);
      mid.y -= (1.0 - large) * ${(WIDER * ALL).toFixed(3)};
      return mid;
    }
    vLight = slots[i];
    float out_ = open * smoothstep(0.0, 0.2, max(vLight.x, vLight.y)), fall = step(vLight.x, 0.001) * (1.0 - vLight.y);
    fall *= fall;
    vLean -= fall * 1.1;
    vSize = ${DOT.toFixed(5)} * step(0.01, out_);
    mid.y = ${TOP.toFixed(3)} + (mid.y - ${TOP.toFixed(3)}) * out_ * (1.0 - fall);
    return mid;
  }`;

// a case, and two posts that carry this
function shape() {
  const all = new THREE.InstancedBufferGeometry(), lists = { position: [], normal: [], uv: [] }, legs = [], index = [];
  for (const leg of [0, -1, 1]) {
    const one = new THREE.BoxGeometry(1, 1, 1), from = legs.length;
    for (const [name, list] of Object.entries(lists)) list.push(...one.attributes[name].array);
    for (let i = 0; i < one.attributes.position.count; i++) legs.push(leg);
    index.push(...Array.from(one.index.array, (i) => i + from));
  }
  for (const [name, list] of Object.entries(lists)) all.setAttribute(name, new THREE.Float32BufferAttribute(list, name === "uv" ? 2 : 3));
  all.setAttribute("leg", new THREE.Float32BufferAttribute(legs, 1));
  all.setIndex(index);
  return all;
}

function screens(uniforms) {
  const material = new THREE.MeshStandardMaterial({ color: "#1b2521", roughness: 0.42, metalness: 0.35 });
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>\nattribute float leg; varying float vFront;\n${SHARED}`)
      .replace("#include <beginnormal_vertex>", `vec3 mid = middle(int(slot + 0.5)), objectNormal = leg == 0.0 ? spin(normal) : normal;
        vFront = leg == 0.0 ? step(0.5, normal.z) : 0.0;`)
      .replace("#include <begin_vertex>", `vec3 half_ = vec3(${ALL}.0, ${ALL}.0, ${THICK}) * vSize, transformed = mid + spin(position * half_);
        if (leg != 0.0) {
          vec3 foot = mid + spin(vec3(leg * (half_.x * 0.5 - vSize * 2.0), 0.0, -half_.z * 0.4));
          transformed = vec3(foot.x, mix(${TOP.toFixed(3)}, foot.y, position.y + 0.5), foot.z) + vec3(position.x, 0.0, position.z) * vSize * 0.9;
        }`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
        varying vec2 vAt; varying vec3 vLight; varying float vSlot, vFront; uniform sampler2D dots;
        // light of our dot here, and how much of this place a dot covers
        vec2 lit() {
          vec2 grid = vec2(vAt.x, 1.0 - vAt.y) * ${ALL}.0, spot = grid - ${RIM}.0, cell = fract(spot) - 0.5;
          float wide = fwidth(grid.x), edge = vSlot > ${LARGE - 0.5} ? 0.43 : 0.5, cover = mix(1.0 - smoothstep(edge - 0.08, edge, max(abs(cell.x), abs(cell.y))), 0.92, clamp(wide * 3.0 - 0.3, 0.0, 1.0));
          if (min(spot.x, spot.y) < 0.0 || max(spot.x, spot.y) >= ${SIDE}.0) return vec2(0.0);
          spot = floor(spot) + vec2(0.5, floor(vSlot + 0.5) * ${SIDE}.0 + 0.5);
          return vec2(texture2D(dots, spot / vec2(${SIDE}.0, ${SIDE * (SLOTS + 1)}.0)).r, 1.0) * cover;
        }`)
      .replace("#include <color_fragment>", "float wrong = step(vLight.x, 0.001);\ndiffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.003, 0.008, 0.006), vFront);")
      .replace("#include <emissivemap_fragment>", `if (vFront > 0.5) {
        vec2 ink = lit();
        totalEmissiveRadiance += mix(vec3(4.4, 2.3, 0.55), vec3(5.0, 0.6, 0.12), wrong) * ink.x + mix(vec3(0.016, 0.018, 0.015) * ink.y, vec3(0.12, 0.012, 0.003), wrong);
      }`);
  };
  return material;
}

// light under each small screen, wide at its cells and narrow above
const BEAM = {
  vertexShader: `${SHARED}
    void main() {
      vec3 mid = middle(int(slot + 0.5)), low = mid + spin(vec3(0.0, ${(-ALL / 2).toFixed(1)} * vSize, 0.0));
      vec4 p = mix(modelViewMatrix * vec4(homes[int(slot + 0.5)], 1.0), modelViewMatrix * vec4(low, 1.0), uv.y);
      p.x += position.x * mix(${(ACROSS * 0.5).toFixed(4)}, ${(ALL * 0.8).toFixed(1)} * vSize, uv.y) * step(0.0001, vSize);
      gl_Position = projectionMatrix * p;
    }`,
  fragmentShader: `varying vec2 vAt; varying vec3 vLight; uniform float open;
    void main() {
      float side = 1.0 - abs(vAt.x * 2.0 - 1.0);
      vec3 ink = vec3(1.0, 0.55, 0.14) * vLight.x * 0.2 + vec3(1.0, 0.16, 0.03) * vLight.y * 0.5;
      gl_FragColor = vec4(ink * side * side * (1.0 - vAt.y * 0.55) * open, 1.0);
    }`,
};

export class Signs {
  constructor(group, slots, homes) {
    this.homes = homes;
    this.dots = new Uint8Array((SLOTS + 1) * SIDE * SIDE);
    this.map = new THREE.DataTexture(this.dots, SIDE, SIDE * (SLOTS + 1), THREE.RedFormat);
    this.map.needsUpdate = true;
    this.at = Array.from({ length: SLOTS + 1 }, () => new THREE.Vector3());
    Object.assign(this, { shown: [], open: { value: 0 }, turn: { value: 0 }, large: { value: 0 } });
    const uniforms = { dots: { value: this.map }, slots, at: { value: this.at }, homes: { value: homes }, open: this.open, turn: this.turn, large: this.large };
    const beam = new THREE.InstancedBufferGeometry().copy(new THREE.PlaneGeometry(1, 1));
    for (const [form, material, n] of [
      [shape(), screens(uniforms), SLOTS + 1],
      [beam, new THREE.ShaderMaterial({ ...BEAM, uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }), SLOTS],
    ]) {
      form.instanceCount = n;
      form.setAttribute("slot", new THREE.InstancedBufferAttribute(new Float32Array(n).map((_, i) => i), 1));
      const mesh = new THREE.Mesh(form, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = material.transparent ? 5 : -4; // screens stand before everything else
      group.add(mesh);
    }
    // dots on their way have a world of their own, where y goes into our large screen and z up along its front
    this.air = new THREE.Group();
    this.flying = new Blocks(this.air, SIDE * SIDE);
    group.add(this.air);
  }

  // two rows over our die, each screen near its thread and turned towards a visitor, far ones stand higher so none hides another or our words in front
  face(tall) {
    this.turn.value = tall ? -Math.PI / 2 : 0;
    const order = this.homes.map((h, i) => [h, i]).sort((a, b) => a[0].z - b[0].z);
    for (const row of [0, 1]) {
      order.slice(row * HALF, (row + 1) * HALF).sort((a, b) => a[0].x - b[0].x).forEach(([, i], k) => {
        this.at[i].set((k - (HALF - 1) / 2) * ACROSS + (tall ? 0.13 : 0), TOP + (tall ? 0.24 + k * 0.06 : row ? 0.28 : 0.4), row ? 0.36 : -0.36);
      });
    }
    this.tall = tall;
    this.air.position.copy(this.at[LARGE].set(tall ? -0.6 : 0.35, TOP + 0.02 + WIDER * ALL / 2 * Math.cos(LEAN), tall ? 0 : -0.25));
    this.air.rotation.set(-LEAN - Math.PI / 2, this.turn.value, 0, "YXZ");
    this.air.updateMatrixWorld();
  }

  // one picture for one screen, light tells how bright each of its dots is
  put(slot, key, fill) {
    if (this.shown[slot] === key) return;
    this.shown[slot] = key;
    const { dots } = this, from = slot * SIDE * SIDE;
    fill(dots.subarray(from, from + SIDE * SIDE));
    this.map.needsUpdate = true;
  }

  // one number for one small screen
  write(slot, n) {
    this.put(slot, n, (dots) => dots.set(digit(n, SIDE, SIDE, 13)));
  }

  // our large screen, up is how far this has come out of our city, dots that have landed shine there and next ones fly from their gold wire
  fill(up, story, t) {
    this.large.value = up;
    this.flying.show(up);
    if (!up || !story) return;
    const { lit } = story, { tip: [x, z] } = finger("left", story.wire - 1.5), way = new THREE.CubicBezierCurve3(), air = [];
    way.v0 = this.air.worldToLocal(new THREE.Vector3(x, 0.31, z));
    way.v1 = this.air.worldToLocal(new THREE.Vector3(x + 0.4, 1.1, this.tall ? 0.45 : z)); // on a phone all go past our words
    let n = 0;
    for (const [k, i] of lit.entries()) {
      const f = 1 - (story.lands(k) - t) / FLY;
      if (f >= 1) n = k + 1;
      if (f <= 0 || f >= 1) continue;
      way.v3.set((i % SIDE - 7.5) * WIDER, (0.4 - THICK / 2) * WIDER, (7.5 - (i >> 4)) * WIDER);
      way.v2.copy(way.v3).y -= 0.7; // each comes from a visitor's side
      air.push({ ...way.getPoint(f), size: WIDER * (0.5 + 0.4 * f), lit: 1 });
    }
    this.flying.write(air);
    this.put(LARGE, `${story.drawing.n} ${n}`, (dots) => {
      dots.fill(0);
      for (const i of lit.slice(0, n)) dots[i] = POWER * Math.min(1, (FEW / lit.length) ** 0.7);
    });
  }
}
