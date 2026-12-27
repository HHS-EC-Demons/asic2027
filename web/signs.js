// one small screen stands over each guess and shows what this guess has read so far
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { TOP, WIDE } from "./die.js";
import { glyph } from "./font.js";

const LETTERS = 10; // on one screen
const RIM = 2, HIGH = 8, ROWS = HIGH + RIM * 2; // dots
const HALF = SLOTS / 2, ACROSS = WIDE * 0.82 / HALF; // room for one screen, half of them stand side by side
const DOT = ACROSS * 0.031;

let map = null;
// dots of every letter as one picture
function font() {
  if (map) return map;
  const dots = new Uint8Array(256 * 6 * 8);
  for (let code = 0; code < 256; code++) {
    glyph(code).forEach((bits, c) => {
      for (let r = 0; r < 8; r++) if (bits >> r & 1) dots[r * 256 * 6 + code * 6 + c] = 255;
    });
  }
  map = new THREE.DataTexture(dots, 256 * 6, 8, THREE.RedFormat);
  map.needsUpdate = true;
  return map;
}

// a light is how sure a guess is of its place, x alive, y just proven wrong, z found right
const SHARED = `attribute float slot; varying vec2 vAt; varying vec3 vLight; varying float vSlot, vWide;
  uniform vec3 at[${SLOTS}], homes[${SLOTS}], slots[${SLOTS}]; uniform float wide[${SLOTS}], open, turn;
  float vLean, vSize;
  vec3 spin(vec3 v) {
    float c = cos(vLean), s = sin(vLean);
    v = vec3(v.x, v.y * c - v.z * s, v.y * s + v.z * c);
    c = cos(turn); s = sin(turn);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
  }
  // a screen comes out of our city, a wrong one falls on its back and a right one moves over its own cells
  vec3 middle(int i) {
    vLight = slots[i]; vAt = uv; vSlot = slot; vWide = wide[i] * 6.0 - 1.0 + ${(RIM * 2).toFixed(1)};
    float out_ = open * smoothstep(0.0, 0.2, max(vLight.x, vLight.y)), fall = step(vLight.x, 0.001) * (1.0 - vLight.y);
    fall *= fall;
    vLean = -0.42 - fall * 1.1;
    vSize = ${DOT.toFixed(5)} * (1.0 - vLight.z * 0.45) * step(0.01, out_);
    vec3 mid = mix(at[i], homes[i] + vec3(0.0, 0.3, 0.0), vLight.z) + spin(vec3(0.0, 0.0, vWide * 0.0015)); // long words stand before short ones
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
      .replace("#include <begin_vertex>", `vec3 half_ = vec3(vWide, ${ROWS.toFixed(1)}, 2.4) * vSize, transformed = mid + spin(position * half_);
        if (leg != 0.0) {
          vec3 foot = mid + spin(vec3(leg * (half_.x * 0.5 - vSize * 2.0), 0.0, -half_.z * 0.4));
          transformed = vec3(foot.x, mix(${TOP.toFixed(3)}, foot.y, position.y + 0.5), foot.z) + vec3(position.x, 0.0, position.z) * vSize * 0.9;
        }`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
        varying vec2 vAt; varying vec3 vLight; varying float vSlot, vWide, vFront; uniform sampler2D font, text;
        float lit() {
          vec2 grid = vec2(vAt.x, 1.0 - vAt.y) * vec2(vWide, ${ROWS.toFixed(1)}), spot = grid - ${RIM.toFixed(1)}, cell = fract(spot) - 0.5;
          float wide = fwidth(grid.x), dots = mix(1.0 - smoothstep(0.4, 0.5, max(abs(cell.x), abs(cell.y))), 0.92, clamp(wide * 3.0 - 0.3, 0.0, 1.0));
          if (min(spot.x, spot.y) < 0.0 || spot.x >= vWide - ${(RIM * 2).toFixed(1)} || spot.y >= ${HIGH}.0) return 0.0;
          spot = floor(spot);
          float code = floor(texture2D(text, (vec2(floor(spot.x / 6.0), vSlot) + 0.5) / vec2(${LETTERS}.0, ${SLOTS}.0)).r * 255.0 + 0.5);
          return texture2D(font, vec2(code * 6.0 + mod(spot.x, 6.0) + 0.5, spot.y + 0.5) / vec2(1536.0, 8.0)).r * dots;
        }`)
      .replace("#include <color_fragment>", "float wrong = step(vLight.x, 0.001);\ndiffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.003, 0.008, 0.006), vFront);")
      .replace("#include <emissivemap_fragment>", "if (vFront > 0.5) totalEmissiveRadiance += mix(vec3(4.4, 2.3, 0.55), vec3(5.0, 0.6, 0.12), wrong) * lit() + vec3(0.12, 0.012, 0.003) * wrong;");
  };
  return material;
}

// light under each screen, wide at its cells and narrow above
const BEAM = {
  vertexShader: `${SHARED}
    void main() {
      vec3 mid = middle(int(slot + 0.5)), low = mid + spin(vec3(0.0, ${(-ROWS / 2).toFixed(1)} * vSize, 0.0));
      vec4 p = mix(modelViewMatrix * vec4(homes[int(slot + 0.5)], 1.0), modelViewMatrix * vec4(low, 1.0), uv.y);
      p.x += position.x * mix(${(ACROSS * 0.5).toFixed(4)}, vWide * vSize * 0.8, uv.y) * step(0.0001, vSize);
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
    this.codes = new Uint8Array(SLOTS * LETTERS).fill(32);
    this.text = new THREE.DataTexture(this.codes, LETTERS, SLOTS, THREE.RedFormat);
    this.text.unpackAlignment = 1;
    this.text.needsUpdate = true;
    this.at = homes.map(() => new THREE.Vector3());
    this.open = { value: 0 };
    this.turn = { value: 0 };
    this.wide = { value: new Float32Array(SLOTS).fill(1) };
    const uniforms = { font: { value: font() }, text: { value: this.text }, slots, at: { value: this.at }, homes: { value: homes }, open: this.open, turn: this.turn, wide: this.wide };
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

  // two rows over our die, each screen near its thread and turned towards a visitor
  face(tall) {
    this.turn.value = tall ? -Math.PI / 2 : 0;
    const order = this.homes.map((h, i) => [h, i]).sort((a, b) => a[0].z - b[0].z);
    for (const row of [0, 1]) {
      order.slice(row * HALF, (row + 1) * HALF).sort((a, b) => a[0].x - b[0].x).forEach(([, i], k) => {
        // a far row stands higher, and so does every other screen, so none hides another
        this.at[i].set((k - (HALF - 1) / 2) * ACROSS, TOP + (tall ? 0.24 + row * 0.08 : row ? 0.26 : 0.42) + (k % 2) * 0.09, row ? 0.36 : -0.36);
      });
    }
  }

  // codes of a few letters for one guess, a screen is as wide as its letters
  write(slot, codes) {
    this.wide.value[slot] = Math.max(1, codes.length);
    for (let i = 0; i < LETTERS; i++) {
      const code = codes[i] ?? 32, at = slot * LETTERS + i;
      if (this.codes[at] === code) continue;
      this.codes[at] = code;
      this.text.needsUpdate = true;
    }
  }
}
