// small device a visitor types on, letters show on its screen and leave on four wires
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { CAN } from "./board.js";
import { copies, label, TIN } from "./parts.js";
import { Screen } from "./screen.js";

const LINES = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"];
const PITCH = 0.385, DEEP = 0.33, FRONT = 0.2; // between keys, and where a first line starts
const AREA = { w: 4.2, d: 1.8 }; // painted part of our keyboard

// middle and width of each key, seen from above
const KEYS = LINES.flatMap((line, k) => [...line].map((letter, i) => (
  { letter, x: (i - (line.length - 1) / 2) * PITCH, z: FRONT + k * DEEP, w: PITCH - 0.06 })));
KEYS.push({ letter: " ", x: 0, z: FRONT + 4 * DEEP, w: PITCH * 5 });

export class Sender {
  constructor(group) {
    const body = new THREE.MeshStandardMaterial({ color: "#b9bfc2", roughness: 0.36, metalness: 1 });
    this.screen = new Screen(group, { ...CAN, low: 0.5, high: 1.5, body, wide: 3.9, back: -0.92 });
    const { top } = this.screen;
    const rim = new THREE.Mesh(new RoundedBoxGeometry(4.06, 0.02, 1.64, 3, 0.01), new THREE.MeshStandardMaterial({ color: "#0c100f", roughness: 0.4 }));
    rim.position.set(0, -0.006, -0.92);
    this.keys = this.keyboard();
    top.add(rim, this.keys);
    // four pins where our wires start
    group.add(copies(new RoundedBoxGeometry(0.42, 0.1, 0.16, 2, 0.03), TIN, [-1.5, -0.5, 0.5, 1.5].map((k) => [CAN.x + CAN.w / 2 + 0.08, 0.06, k * 0.62])));
  }

  local = new THREE.Ray();
  back = new THREE.Matrix4();

  keyboard() {
    const parts = KEYS.map(({ x, z, w }, key) => {
      const shape = new RoundedBoxGeometry(w, 0.16, DEEP - 0.06, 3, 0.045).translate(x, 0.06, z);
      const at = shape.attributes.position, n = at.count, uv = shape.attributes.uv;
      for (let i = 0; i < n; i++) uv.setXY(i, at.getX(i) / AREA.w + 0.5, 1 - (at.getZ(i) - FRONT + DEEP / 2) / AREA.d);
      shape.setAttribute("key", new THREE.BufferAttribute(new Float32Array(n).fill(key), 1));
      return shape;
    });
    const map = label(1024, Math.round(1024 * AREA.d / AREA.w), (c, w) => {
      const dots = w / AREA.w;
      c.fillStyle = "#1b2220";
      c.fillRect(0, 0, 1024, 1024);
      c.fillStyle = "#eef4ec";
      c.font = `700 ${0.2 * dots}px Saira, sans-serif`;
      c.textAlign = "center";
      c.textBaseline = "middle";
      for (const { letter, x, z } of KEYS) c.fillText(letter, (x + AREA.w / 2) * dots, (z - FRONT + DEEP / 2 + 0.012) * dots);
    });
    const material = new THREE.MeshStandardMaterial({ map, roughness: 0.55 });
    this.down = { value: new Float32Array(KEYS.length) };
    material.onBeforeCompile = (s) => {
      s.uniforms.down = this.down;
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float key; uniform float down[${KEYS.length}]; varying float vDown;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          vDown = down[int(key + 0.5)]; transformed.y -= vDown * 0.07;`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vDown;")
        .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance += vec3(1.5, 0.72, 0.13) * vDown * (0.25 + diffuseColor.g * 1.6);");
    };
    const mesh = new THREE.Mesh(mergeGeometries(parts), material);
    mesh.castShadow = false;
    mesh.receiveShadow = true;
    return mesh;
  }

  press(letter) {
    const key = KEYS.findIndex((k) => k.letter === letter.toLowerCase());
    if (key >= 0) this.down.value[key] = 1;
  }

  // keys come up again
  act(dt) {
    const f = Math.exp(-dt * 16);
    this.down.value.forEach((v, i, all) => (all[i] = v < 0.01 ? 0 : v * f));
  }

  // letter of a key under a ray, if any
  under(ray) {
    const { origin, direction } = this.local.copy(ray).applyMatrix4(this.back.copy(this.screen.top.matrixWorld).invert());
    const far = (0.12 - origin.y) / direction.y, x = origin.x + direction.x * far, z = origin.z + direction.z * far;
    return far > 0 ? KEYS.find((k) => Math.abs(x - k.x) < k.w / 2 + 0.03 && Math.abs(z - k.z) < DEEP / 2)?.letter : undefined;
  }
}
