// one small screen stands over each guess and shows what this guess makes of our wires
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { TOP, WIDE } from "./die.js";
import { digit } from "./digits.js";

const SIDE = 16, RIM = 2, ALL = SIDE + RIM * 2; // dots of a drawing on each side, a rim beside these and both
const HALF = SLOTS / 2, ACROSS = WIDE * 0.82 / HALF; // room for one screen, half of them stand side by side
const DOT = ACROSS * 0.046;
const FEW = 70; // so many dots shine with full power, more of them share this

// a light is how sure a guess is of its place, x alive, y just proven wrong, z found right
const SHARED = `attribute float slot; varying vec2 vAt; varying vec3 vLight; varying float vSlot;
  uniform vec3 at[${SLOTS}], homes[${SLOTS}], slots[${SLOTS}]; uniform float open, turn;
  float vLean, vSize;
  vec3 spin(vec3 v) {
    float c = cos(vLean), s = sin(vLean);
    v = vec3(v.x, v.y * c - v.z * s, v.y * s + v.z * c);
    c = cos(turn); s = sin(turn);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
  }
  // a screen comes out of our city, a wrong one falls on its back and a right one moves over its own cells
  vec3 middle(int i) {
    vLight = slots[i]; vAt = uv; vSlot = slot;
    float out_ = open * smoothstep(0.0, 0.2, max(vLight.x, vLight.y)), fall = step(vLight.x, 0.001) * (1.0 - vLight.y);
    fall *= fall;
    vLean = -0.42 - fall * 1.1;
    vSize = ${DOT.toFixed(5)} * step(0.01, out_);
    vec3 mid = mix(at[i], homes[i] + vec3(0.0, 0.3, 0.0), vLight.z);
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
      .replace("#include <begin_vertex>", `vec3 half_ = vec3(${ALL}.0, ${ALL}.0, 2.4) * vSize, transformed = mid + spin(position * half_);
        if (leg != 0.0) {
          vec3 foot = mid + spin(vec3(leg * (half_.x * 0.5 - vSize * 2.0), 0.0, -half_.z * 0.4));
          transformed = vec3(foot.x, mix(${TOP.toFixed(3)}, foot.y, position.y + 0.5), foot.z) + vec3(position.x, 0.0, position.z) * vSize * 0.9;
        }`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
        varying vec2 vAt; varying vec3 vLight; varying float vSlot, vFront; uniform sampler2D dots;
        // light of our dot here, and how much of this place a dot covers
        vec2 lit() {
          vec2 grid = vec2(vAt.x, 1.0 - vAt.y) * ${ALL}.0, spot = grid - ${RIM}.0, cell = fract(spot) - 0.5;
          float wide = fwidth(grid.x), cover = mix(1.0 - smoothstep(0.4, 0.5, max(abs(cell.x), abs(cell.y))), 0.92, clamp(wide * 3.0 - 0.3, 0.0, 1.0));
          if (min(spot.x, spot.y) < 0.0 || max(spot.x, spot.y) >= ${SIDE}.0) return vec2(0.0);
          spot = floor(spot) + vec2(0.5, floor(vSlot + 0.5) * ${SIDE}.0 + 0.5);
          return vec2(texture2D(dots, spot / vec2(${SIDE}.0, ${SIDE * SLOTS}.0)).r, 1.0) * cover;
        }`)
      .replace("#include <color_fragment>", "float wrong = step(vLight.x, 0.001);\ndiffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.003, 0.008, 0.006), vFront);")
      .replace("#include <emissivemap_fragment>", `if (vFront > 0.5) {
        vec2 ink = lit();
        totalEmissiveRadiance += mix(vec3(4.4, 2.3, 0.55), vec3(5.0, 0.6, 0.12), wrong) * ink.x + mix(vec3(0.016, 0.018, 0.015) * ink.y, vec3(0.12, 0.012, 0.003), wrong);
      }`);
  };
  return material;
}

// light under each screen, wide at its cells and narrow above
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
      vec3 ink = vec3(1.0, 0.55, 0.14) * vLight.x * (0.2 + vLight.z * 0.25) + vec3(1.0, 0.16, 0.03) * vLight.y * 0.5;
      gl_FragColor = vec4(ink * side * side * (1.0 - vAt.y * 0.55) * open, 1.0);
    }`,
};

export class Signs {
  constructor(group, slots, homes) {
    this.homes = homes;
    this.dots = new Uint8Array(SLOTS * SIDE * SIDE);
    this.map = new THREE.DataTexture(this.dots, SIDE, SIDE * SLOTS, THREE.RedFormat);
    this.map.needsUpdate = true;
    this.shown = homes.map(() => ({}));
    this.at = homes.map(() => new THREE.Vector3());
    this.open = { value: 0 };
    this.turn = { value: 0 };
    const uniforms = { dots: { value: this.map }, slots, at: { value: this.at }, homes: { value: homes }, open: this.open, turn: this.turn };
    const beam = new THREE.InstancedBufferGeometry().copy(new THREE.PlaneGeometry(1, 1));
    for (const [form, material] of [
      [shape(), screens(uniforms)],
      [beam, new THREE.ShaderMaterial({ ...BEAM, uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide })],
    ]) {
      form.instanceCount = SLOTS;
      form.setAttribute("slot", new THREE.InstancedBufferAttribute(new Float32Array(SLOTS).map((_, i) => i), 1));
      const mesh = new THREE.Mesh(form, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = material.transparent ? 5 : -4; // screens stand before everything else
      group.add(mesh);
    }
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
  }

  // first rows of a drawing for one guess, or one number
  write(slot, { bytes, rows = SIDE, digit: n }) {
    const was = this.shown[slot];
    if (was.bytes === bytes && was.rows === rows && was.n === n) return;
    this.shown[slot] = { bytes, rows, n };
    const { dots } = this, from = slot * SIDE * SIDE;
    dots.fill(0, from, from + SIDE * SIDE);
    if (n !== undefined) dots.set(digit(n, SIDE, SIDE, 13), from);
    else if (bytes) {
      const on = Array.from({ length: SIDE * SIDE }, (_, i) => i).filter((i) => bytes[i >> 3] >> (7 - (i & 7)) & 1), light = Math.min(1, (FEW / on.length) ** 0.7) * 255;
      for (const i of on) if (i < rows * SIDE) dots[from + i] = light;
    }
    this.map.needsUpdate = true;
  }
}
