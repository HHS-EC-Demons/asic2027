// small device a visitor types on, letters show on its screen and leave on four wires
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { CAN } from "./form.js";
import { copies, soft, TIN } from "./parts.js";
import { picture } from "./picture.js";
import { Screen } from "./screen.js";

const PITCH = 0.4, DEEP = 0.37, GAP = 0.06, FRONT = 0.02; // between keys, and where a first line starts
const LINES = ["1234567890", "qwertyuiop", "asdfghjkl\b", "zxcvbnm"];
const AREA = { w: 4.1, d: DEEP * 5 }; // painted part of our keyboard

// middle and size of each key, seen from above, in a grid of ten by five
const key = (letter, i, k, wide = 1, deep = 1) => ({
  letter, x: (i + wide / 2 - 5) * PITCH, z: FRONT + (k + deep / 2) * DEEP, w: wide * PITCH - GAP, d: deep * DEEP - GAP });
const KEYS = [...LINES.flatMap((line, k) => [...line].map((letter, i) => key(letter, i, k))), key(" ", 0, 4, 7), key("send", 7, 3, 3, 2)];
const SEND = KEYS.length - 1;

export class Sender {
  constructor(group) {
    const body = new THREE.MeshStandardMaterial({ color: "#b9bfc2", roughness: 0.36, metalness: 1 });
    this.screen = new Screen(group, { ...CAN, body, wide: 3.94, back: -1.13 });
    const { top } = this.screen;
    this.rim = new THREE.MeshStandardMaterial({ color: "#0c100f", roughness: 0.4, emissive: "#ff9d1c", emissiveIntensity: 0 });
    const rim = new THREE.Mesh(soft(4.1, 0.02, 1.64, 0.01), this.rim);
    rim.position.set(0, -0.006, -1.13);
    this.keys = this.keyboard();
    top.add(rim, this.keys);
    // four pins where our wires start
    group.add(copies(soft(0.42, 0.1, 0.16, 0.03), TIN, [-1.5, -0.5, 0.5, 1.5].map((k) => [CAN.x + CAN.w / 2 + 0.08, 0.06, k * 0.62])));
  }

  local = new THREE.Ray();
  back = new THREE.Matrix4();

  keyboard() {
    const caps = new Map(); // nearly all keys share one shape
    const parts = KEYS.map(({ x, z, w, d }, i) => {
      const size = `${w.toFixed(3)} ${d.toFixed(3)}`;
      if (!caps.has(size)) caps.set(size, soft(w, 0.16, d, 0.045));
      const shape = caps.get(size).clone().translate(x, 0.06, z);
      const at = shape.attributes.position, n = at.count, uv = shape.attributes.uv;
      for (let k = 0; k < n; k++) uv.setXY(k, at.getX(k) / AREA.w + 0.5, 1 - (at.getZ(k) - FRONT) / AREA.d);
      shape.setAttribute("key", new THREE.BufferAttribute(new Float32Array(n).fill(i), 1));
      return shape;
    });
    const map = picture(1024, Math.round(1024 * AREA.d / AREA.w), (c, w, h) => {
      const dots = w / AREA.w;
      c.fillStyle = "#1b2220";
      c.fillRect(0, 0, w, h);
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.lineJoin = c.lineCap = "round";
      for (const { letter, x: kx, z, w: kw, d } of KEYS) {
        const x = (kx + AREA.w / 2) * dots, y = (z - FRONT + 0.012) * dots, big = letter === "send";
        if (big) {
          c.fillStyle = "#ffb43a";
          c.fillRect(x - (kw + GAP) / 2 * dots, y - (d + GAP) / 2 * dots, (kw + GAP) * dots, (d + GAP) * dots);
        }
        c.fillStyle = c.strokeStyle = big ? "#0b1a11" : "#eef4ec";
        c.font = `700 ${(big ? 0.32 : 0.21) * dots}px Saira, sans-serif`;
        if (letter !== "\b") c.fillText(big ? "Send" : letter, x, y);
        else { // takes a letter back
          c.lineWidth = 0.03 * dots;
          c.beginPath();
          for (const [i, [a, b]] of [[0.08, 0], [-0.08, 0], [-0.02, -0.06], [-0.08, 0], [-0.02, 0.06]].entries()) c[i ? "lineTo" : "moveTo"](x + a * dots, y + b * dots);
          c.stroke();
        }
      }
    });
    const material = new THREE.MeshStandardMaterial({ map, roughness: 0.55 });
    this.down = { value: new Float32Array(KEYS.length) };
    this.warm = { value: 0 }; // more light from our gold key while a pointer is there
    material.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { down: this.down, warm: this.warm });
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float key; uniform float down[${KEYS.length}]; varying float vDown, vSend;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          vDown = down[int(key + 0.5)]; vSend = step(${(SEND - 0.5).toFixed(1)}, key); transformed.y -= vDown * 0.07;`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vDown, vSend; uniform float warm;")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += vec3(1.5, 0.72, 0.13) * vDown * (0.25 + diffuseColor.g * 1.6) + diffuseColor.rgb * vSend * (0.35 + warm * 0.5);`);
    };
    const mesh = new THREE.Mesh(mergeGeometries(parts), material);
    mesh.receiveShadow = true;
    return mesh;
  }

  press(letter) {
    const i = KEYS.findIndex((k) => k.letter === letter.toLowerCase());
    if (i >= 0) this.down.value[i] = 1;
  }

  // keys come up again, says if any still moves
  act(dt) {
    const f = Math.exp(-dt * 16);
    this.down.value.forEach((v, i, all) => (all[i] = v < 0.01 ? 0 : v * f));
    return this.down.value.some(Boolean);
  }

  // letter of a key under a ray, if any
  under(ray) {
    const { origin, direction } = this.local.copy(ray).applyMatrix4(this.back.copy(this.screen.top.matrixWorld).invert());
    const far = (0.12 - origin.y) / direction.y, x = origin.x + direction.x * far, z = origin.z + direction.z * far;
    return far > 0 ? KEYS.find((k, i) => i !== SEND && Math.abs(x - k.x) < (k.w + GAP) / 2 && Math.abs(z - k.z) < (k.d + GAP) / 2)?.letter : undefined;
  }
}
