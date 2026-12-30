// large keys at our board's front edge, they come up at our page's end and each is one real link
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { GAP, HIGH, LINKS, places } from "./form.js";
import { soft } from "./parts.js";
import { picture } from "./picture.js";
import { clamp } from "./shots.js";

const LATE = 0.35; // a next key comes up this much later

export class Links {
  constructor(scene, names, all = LINKS) {
    Object.assign(this, { names, all });
    this.move = { value: new Float32Array(names.length).fill(1) }; // how far down each key is, 1 hides it in our board
    this.warm = { value: new Float32Array(names.length) }; // more light while a pointer is there
    this.down = new Float32Array(names.length);
    this.mesh = new THREE.Mesh(new THREE.BufferGeometry(), this.skin());
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.visible = false;
    scene.add(this.mesh);
  }

  skin() {
    const n = this.names.length, material = new THREE.MeshStandardMaterial({ roughness: 0.5 });
    material.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { move: this.move, warm: this.warm });
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float key; uniform float move[${n}], warm[${n}]; varying float vWarm;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          vWarm = warm[int(key + 0.5)]; transformed.y -= move[int(key + 0.5)] * ${(HIGH + 0.08).toFixed(2)};`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vWarm;")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += diffuseColor.rgb * (0.12 + vWarm * 0.8);`);
    };
    return material;
  }

  // all in one row, or in two in a tall window
  face(tall) {
    const how = this.all[tall ? "tall" : "wide"], { d } = how, { names } = this, all = places(how), wide = all.reduce((sum, [, , w]) => sum + w + GAP, 0);
    const mids = all.map(([, , w], i) => all.slice(0, i).reduce((sum, [, , v]) => sum + v + GAP, (w + GAP) / 2)); // of each name in one long picture
    const shape = mergeGeometries(all.map(([x, z, w], i) => {
      const one = soft(w, HIGH, d, 0.07, 3), { position: at, uv } = one.attributes, n = at.count;
      for (let k = 0; k < n; k++) uv.setXY(k, (mids[i] + at.getX(k)) / wide, 0.5 - at.getZ(k) / d);
      one.setAttribute("key", new THREE.BufferAttribute(new Float32Array(n).fill(i), 1));
      return one.translate(x, HIGH / 2, z);
    }));
    const map = picture(2048, Math.round(2048 * d / wide), (c, across, high) => {
      const dots = across / wide, font = (size) => (c.font = `700 ${size * dots}px Saira, sans-serif`);
      Object.assign(c, { textAlign: "center", textBaseline: "middle" });
      font(1);
      const fit = names.map((name, i) => Math.min(0.5 * d, (all[i][2] - 0.56) * dots / c.measureText(name).width)), rest = Math.min(...fit.slice(1));
      names.forEach((name, i) => {
        const [mid, w] = [mids[i] * dots, all[i][2] + GAP];
        c.fillStyle = i ? "#1b2220" : "#ffb43a";
        c.fillRect(mid - w / 2 * dots, 0, w * dots + 1, high);
        c.fillStyle = i ? "#eef4ec" : "#0b1a11";
        font(i ? rest : fit[0]);
        c.fillText(name, mid, high / 2 + 0.05 * dots);
      });
    });
    shape.computeBoundingSphere();
    shape.boundingSphere.radius += HIGH; // our shader moves these down
    this.mesh.geometry.dispose();
    this.mesh.material.map?.dispose();
    this.mesh.geometry = shape;
    this.mesh.material.map = map;
  }

  // up goes from 0 to 1 as our last view comes, hot says which key has a pointer on it and held which one is pressed, says if any still moves
  act(dt, up, { hot, held }) {
    const n = this.names.length, step = 1 - Math.exp(-dt * 22);
    let moving = false;
    for (let i = 0; i < n; i++) {
      const rise = clamp(up * (1 + LATE * (n - 1)) - LATE * i), hide = (1 - rise) ** 3;
      this.down[i] += ((held === i ? 0.3 : 0) - this.down[i]) * step;
      this.move.value[i] = Math.max(hide, this.down[i]);
      const want = Number(hot === i);
      moving ||= Math.abs(want - this.warm.value[i]) > 0.01 || this.down[i] > 0.005 && held !== i;
      this.warm.value[i] += (want - this.warm.value[i]) * step;
    }
    this.mesh.visible = up > 0;
    return moving;
  }
}
