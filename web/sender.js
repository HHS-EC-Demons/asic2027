// small device a visitor draws on, its dots leave on four wires
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { Copies } from "./copies.js";
import { CAN, DOT } from "./form.js";
import { COLS, ROWS, ink, part } from "./pad.js";
import { soft, TIN } from "./parts.js";
import { picture } from "./picture.js";
import { Screen } from "./screen.js";

export const BACK = -0.7; // middle of our pad on this top
const SIZE = 6; // dots of our pad for each dot our chip gets
// middle and size of both keys, seen from above
const KEYS = [["Clear", -1.6, 1.8], ["Send", 0.95, 3.1]].map(([name, x, w]) => ({ name, x, z: 1.98, w, d: 1.12 }));
const AREA = { w: 5.2, d: 1.3 }; // painted part of both

export class Sender {
  constructor(group) {
    const body = new THREE.MeshStandardMaterial({ color: "#b9bfc2", roughness: 0.36, metalness: 1 });
    this.screen = new Screen(group, { ...CAN, body, cols: COLS, rows: ROWS, wide: COLS * DOT, back: BACK });
    this.rim = new THREE.MeshStandardMaterial({ color: "#0c100f", roughness: 0.4, emissive: "#ff9d1c", emissiveIntensity: 0 });
    const rim = new THREE.Mesh(soft(COLS * DOT + 0.18, 0.02, ROWS * DOT + 0.18, 0.01), this.rim);
    rim.position.set(0, -0.006, BACK);
    this.keys = this.keyboard();
    this.screen.top.add(rim, this.keys);
    // four pins where our wires start
    this.pins = new Copies(soft(0.42, 0.1, 0.16, 0.03), TIN, [-1.5, -0.5, 0.5, 1.5].map((k) => [CAN.x + CAN.w / 2 + 0.08, 0.06, k * 0.62]));
    group.add(this.pins);
  }

  keyboard() {
    const parts = KEYS.map(({ x, z, w, d }, i) => {
      const shape = soft(w, 0.2, d, 0.06, 2).translate(x, 0.07, z);
      const at = shape.attributes.position, n = at.count, uv = shape.attributes.uv;
      for (let k = 0; k < n; k++) uv.setXY(k, at.getX(k) / AREA.w + 0.5, 0.5 - (at.getZ(k) - z) / AREA.d);
      shape.setAttribute("key", new THREE.BufferAttribute(new Float32Array(n).fill(i), 1));
      return shape;
    });
    const map = picture(1024, Math.round(1024 * AREA.d / AREA.w), (c, w, h) => {
      const dots = w / AREA.w;
      c.textAlign = "center";
      c.textBaseline = "middle";
      for (const { name, x, w: wide } of KEYS) {
        const mid = (x + AREA.w / 2) * dots, gold = name === "Send";
        c.fillStyle = gold ? "#ffb43a" : "#1b2220";
        c.fillRect(mid - (wide / 2 + 0.05) * dots, 0, (wide + 0.1) * dots, h);
        c.fillStyle = gold ? "#0b1a11" : "#eef4ec";
        c.font = `700 ${(gold ? 0.62 : 0.46) * dots}px Saira, sans-serif`;
        c.fillText(name, mid, h / 2 + 0.03 * dots);
      }
    });
    const material = new THREE.MeshStandardMaterial({ map, roughness: 0.55 });
    this.down = { value: new Float32Array(KEYS.length) };
    this.warm = { value: new Float32Array(KEYS.length) }; // more light while a pointer is there
    material.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { down: this.down, warm: this.warm });
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float key; uniform float down[${KEYS.length}], warm[${KEYS.length}]; varying float vDown, vWarm;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          vDown = down[int(key + 0.5)]; vWarm = step(0.5, key) * 0.35 + warm[int(key + 0.5)] * 0.5; transformed.y -= vDown * 0.1;`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vDown, vWarm;")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += vec3(1.5, 0.72, 0.13) * vDown * (0.25 + diffuseColor.g * 1.6) + diffuseColor.rgb * vWarm;`);
    };
    const mesh = new THREE.Mesh(mergeGeometries(parts), material);
    mesh.receiveShadow = true;
    return mesh;
  }

  press(name) {
    const i = KEYS.findIndex((k) => k.name === name);
    if (i >= 0) this.down.value[i] = 1;
  }

  // keys come up again, says if any still moves
  act(dt) {
    const f = Math.exp(-dt * 16);
    this.down.value.forEach((v, i, all) => (all[i] = v < 0.01 ? 0 : v * f));
    return this.down.value.some(Boolean);
  }

  // drawn is how much of a drawing is there, a line then turns ink into dots from top to bottom, and sent rows leave one after another
  show({ strokes, bytes, n }, { drawn = 1, line = 0, sent = 0 } = {}) {
    const { screen } = this, y = Math.round(line * ROWS), gone = sent * 16, key = [n, drawn, y, gone.toFixed(1)].join();
    if (key === this.key) return;
    this.key = key;
    screen.dots.fill(0);
    if (y < ROWS) {
      const dots = ink(drawn < 1 ? part(strokes, drawn) : strokes);
      screen.lay(dots.fill(0, 0, y * COLS), COLS, 0, 0);
    }
    if (y && bytes) {
      screen.drawing(bytes, (COLS - 16 * SIZE) / 2, 0, SIZE, (r) => (r + 1 < gone ? 105 : r < gone ? 255 : 200), y);
      if (y < ROWS) screen.fill(0, y, COLS, 1);
    }
    screen.map.needsUpdate = true;
  }
}
