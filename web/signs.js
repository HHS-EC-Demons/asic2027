// one small sign stands in light over each guess and shows what this guess has read so far
import * as THREE from "three";
import { SLOTS } from "./asm.js";
import { TOP, WIDE } from "./die.js";
import { glyph } from "./font.js";

export const LETTERS = 10; // on one sign
const RIM = 2.5, ROWS = 7 + RIM * 2; // dots
const ACROSS = WIDE * 0.82 / (SLOTS / 2); // room for one sign, half of them stand side by side
const DOT = ACROSS * 0.033;

let map = null;
// dots of every letter as one picture
export function font() {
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

const SHARED = `attribute float slot; varying vec2 vAt; varying vec3 vLight; varying float vSlot, vWide;
  uniform vec3 at[${SLOTS}], homes[${SLOTS}], slots[${SLOTS}]; uniform float wide[${SLOTS}]; uniform float open;
  // a wrong guess drops, a right one grows and moves over its own cells
  vec4 middle(int i) {
    vLight = slots[i]; vAt = uv; vSlot = slot; vWide = wide[i] * 6.0 - 1.0 + ${(RIM * 2).toFixed(1)};
    float fall = step(vLight.x, 0.001) * (1.0 - vLight.y) * 0.22;
    return modelViewMatrix * vec4(mix(at[i] - vec3(0.0, fall, 0.0), homes[i] + vec3(0.0, 0.42, 0.0), vLight.z), 1.0);
  }
  float seen() { return max(vLight.x, vLight.y) * open; }`;

const SIGN = {
  vertexShader: `${SHARED}
    void main() {
      vec4 mid = middle(int(slot + 0.5));
      float shake = vLight.y * sin(vLight.y * 60.0 + slot) * 0.03;
      mid.xy += position.xy * vec2(vWide, ${ROWS.toFixed(1)} * smoothstep(0.0, 0.6, seen())) * ${DOT.toFixed(5)} * (1.0 - vLight.z * 0.15) + vec2(shake, 0.0);
      mid.z += vWide * 0.004; // letters stand before question marks
      gl_Position = projectionMatrix * mid;
    }`,
  fragmentShader: `varying vec2 vAt; varying vec3 vLight; varying float vSlot, vWide; uniform sampler2D font, text; uniform float open;
    void main() {
      if (max(vLight.x, vLight.y) * open < 0.02) discard;
      vec2 full = vec2(vWide, ${ROWS.toFixed(1)}), grid = vec2(vAt.x, 1.0 - vAt.y) * full;
      if (length(max(abs(grid - full * 0.5) - full * 0.5 + 2.2, 0.0)) > 2.2) discard;
      vec2 spot = grid - ${RIM.toFixed(1)}, cell = fract(spot) - 0.5;
      float on = 0.0;
      if (min(spot.x, spot.y) >= 0.0 && spot.x < vWide - ${(RIM * 2).toFixed(1)} && spot.y < 7.0) {
        spot = floor(spot);
        float code = floor(texture2D(text, (vec2(floor(spot.x / 6.0), vSlot) + 0.5) / vec2(${LETTERS}.0, ${SLOTS}.0)).r * 255.0 + 0.5);
        on = texture2D(font, vec2(code * 6.0 + mod(spot.x, 6.0) + 0.5, spot.y + 0.5) / vec2(1536.0, 8.0)).r;
      }
      float wide = fwidth(grid.x);
      float dot = mix(1.0 - smoothstep(0.4, 0.5, max(abs(cell.x), abs(cell.y))), 0.92, clamp(wide * 2.0 - 0.3, 0.0, 1.0));
      vec3 ink = vec3(4.4, 2.3, 0.55) * vLight.x + vec3(5.0, 0.6, 0.12) * vLight.y;
      gl_FragColor = vec4(vec3(0.004, 0.012, 0.008) + ink * on * dot + vec3(0.5, 0.05, 0.01) * vLight.y, 1.0);
    }`,
};
// light under each sign, wide at its cells and narrow at its sign
const BEAM = {
  vertexShader: `${SHARED}
    void main() {
      vec4 top = middle(int(slot + 0.5)), foot = modelViewMatrix * vec4(homes[int(slot + 0.5)], 1.0);
      vec4 p = mix(foot, top, uv.y);
      p.x += position.x * mix(${(ACROSS * 0.5).toFixed(4)}, vWide * ${(DOT * 0.6).toFixed(5)}, uv.y);
      gl_Position = projectionMatrix * p;
    }`,
  fragmentShader: `varying vec2 vAt; varying vec3 vLight; uniform float open;
    void main() {
      float side = 1.0 - abs(vAt.x * 2.0 - 1.0);
      vec3 ink = vec3(1.0, 0.55, 0.14) * vLight.x * (0.2 + vLight.z * 0.25) + vec3(1.0, 0.16, 0.03) * vLight.y * 0.5;
      gl_FragColor = vec4(ink * side * side * (1.0 - vAt.y * 0.55) * open, 1.0);
    }`,
};

// two rows over our die, each sign near its thread
function places(homes) {
  const at = [], order = homes.map((h, i) => [h, i]).sort((a, b) => a[0].z - b[0].z), half = SLOTS / 2;
  for (const row of [0, 1]) {
    order.slice(row * half, (row + 1) * half).sort((a, b) => a[0].x - b[0].x).forEach(([, i], k) => {
      // a far row stands higher, and so does every other sign, so none hides another
      at[i] = new THREE.Vector3((k - (half - 1) / 2) * ACROSS, TOP + (row ? 0.36 : 0.54) + (k % 2) * 0.1, row ? 0.36 : -0.36);
    });
  }
  return at;
}

export class Signs {
  constructor(group, slots, homes) {
    this.codes = new Uint8Array(SLOTS * LETTERS).fill(32);
    this.text = new THREE.DataTexture(this.codes, LETTERS, SLOTS, THREE.RedFormat);
    this.text.unpackAlignment = 1;
    this.text.needsUpdate = true;
    this.open = { value: 0 };
    this.wide = { value: new Float32Array(SLOTS).fill(1) };
    const shape = new THREE.InstancedBufferGeometry().copy(new THREE.PlaneGeometry(1, 1));
    shape.instanceCount = SLOTS;
    shape.setAttribute("slot", new THREE.InstancedBufferAttribute(new Float32Array(SLOTS).map((_, i) => i), 1));
    const uniforms = { font: { value: font() }, text: { value: this.text }, slots, at: { value: places(homes) }, homes: { value: homes }, open: this.open, wide: this.wide };
    for (const [i, material] of [
      new THREE.ShaderMaterial({ ...BEAM, uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }),
      new THREE.ShaderMaterial({ ...SIGN, uniforms, transparent: true }),
    ].entries()) {
      const mesh = new THREE.Mesh(shape, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = 5 + i;
      group.add(mesh);
    }
  }

  // codes of a few letters for one guess, a sign is as wide as its letters
  write(slot, codes, dt) {
    const { value } = this.wide, want = Math.max(1, codes.length);
    value[slot] = codes.length > value[slot] ? value[slot] + (want - value[slot]) * (1 - Math.exp(-dt * 14)) : want;
    for (let i = 0; i < LETTERS; i++) {
      const code = codes[i] ?? 32, at = slot * LETTERS + i;
      if (this.codes[at] === code) continue;
      this.codes[at] = code;
      this.text.needsUpdate = true;
    }
  }
}
