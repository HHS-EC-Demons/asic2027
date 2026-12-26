// one scene, one camera and one clock
import * as THREE from "three";
import { board } from "./board.js";
import { Chip, STREET, dieZ } from "./chip.js";
import { Lens } from "./lens.js";
import { Lamps, Mystery, parts } from "./parts.js";
import { Screen } from "./screen.js";
import { Signals } from "./signal.js";
import { LISTEN } from "./story.js";

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = (x) => { const v = clamp(x); return v * v * v * (v * (v * 6 - 15) + 10); };
const mix = (a, b, f) => a + (b - a) * f;
const RAD = Math.PI / 180;
const street = dieZ(STREET);

// where a camera stands, looks and how open its lens is, plus how far our lid is off
const shot = (from, to, fov, blur, lid) => ({ from, to, fov, blur, lid });
const WIDE = {
  scroll: [
    shot([-8.4, 10, 18.4], [-1.1, 0, 2.5], 34, 1, 0),
    shot([-10.6, 3.4, 6.6], [-5.2, 0.2, 0], 30, 2.4, 0),
    shot([-1.1, 3.7, 3.1], [-0.1, 0.25, 0], 30, 0.9, 1),
    shot([-1.72, 0.92, 0.86], [-0.28, 0.27, street + 0.02], 32, 1.3, 1),
    shot([8, 6.6, 11.8], [8.2, 0, 1], 32, 1.3, 1),
    shot([0, 30, 9], [0, 0, 0.6], 38, 0.4, 0),
  ],
  can: shot([-13.6, 3.6, 5.4], [-8.4, 0.5, 0], 32, 2, 0),
  wires: shot([-7.4, 1.5, 3.7], [-3.6, 0.2, 0], 34, 2.6, 0.2),
  above: shot([-0.3, 4.1, 2.9], [-0.1, 0.27, 0], 30, 1.2, 1),
  low: shot([-1.4, 1.25, 1.3], [-0.12, 0.27, -0.12], 30, 1.2, 1),
  screen: shot([10.2, 5.8, 5.9], [10.2, 0.2, 0.1], 34, 1, 1),
};
const TALL = {
  scroll: [
    shot([-13, 17, 17], [0.4, 0, -0.6], 42, 0.9, 0),
    shot([-13, 5.2, 8.2], [-6, 0.2, 0.2], 44, 2.2, 0),
    shot([-1, 7.6, 4.6], [0, 0.25, 0.2], 40, 1.2, 1),
    shot([-1.7, 1.6, 1.2], [-0.3, 0.27, street], 44, 1.2, 1),
    shot([9.6, 11.4, 13], [10.1, 0, 2.2], 44, 1, 1),
    shot([-10, 25, 14], [0, 0, 1.6], 48, 0.5, 0),
  ],
  can: shot([-14.5, 6, 8.4], [-9, 0.4, 0.4], 44, 1.8, 0),
  wires: shot([-9.5, 2.6, 4.4], [-4.4, 0.2, 0], 48, 2.4, 0.2),
  above: shot([-0.2, 6.6, 3.7], [0, 0.27, 0.15], 40, 1, 1),
  low: shot([-1.9, 1.7, 1.5], [-0.3, 0.27, 0], 42, 1.8, 1),
  screen: shot([10.2, 13, 9.4], [10.2, 0.2, 1.2], 42, 0.8, 1),
};

function between(a, b, f) {
  const three = (p, q) => p.map((x, i) => mix(x, q[i], f));
  return shot(three(a.from, b.from), three(a.to, b.to), mix(a.fov, b.fov, f), mix(a.blur, b.blur, f), mix(a.lid, b.lid, f));
}

// soft lamps around our table, seen only as reflections
function sky(renderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#07130d");
  const lamp = (x, y, z, w, h, power, tint) => {
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(power), side: THREE.DoubleSide }));
    mesh.position.set(x, y, z);
    mesh.lookAt(0, 0, 0);
    scene.add(mesh);
  };
  lamp(-6, 7, -9, 10, 4, 5, "#fff4e0");
  lamp(9, 6, -6, 3, 9, 3.4, "#dff1ff");
  lamp(2, 11, 3, 9, 3, 1.8, "#ffffff");
  lamp(-11, 3, 5, 2, 7, 2.5, "#ffdca8");
  lamp(5, 3, 11, 12, 2, 1.2, "#e6fff0");
  const maker = new THREE.PMREMGenerator(renderer);
  const map = maker.fromScene(scene, 0.02).texture;
  maker.dispose();
  return map;
}

