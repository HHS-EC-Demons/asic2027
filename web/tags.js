// names of all parts in our open chip, each on a small key which a gold wire joins to its part, and a dark plate for what one part does
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { tubes } from "./chip.js";
import { TOP } from "./die.js";
import { GOLD, soft } from "./parts.js";
import { picture } from "./picture.js";
import { RAD, away, clamp, lens } from "./shots.js";
import { back, turned, view, wrap } from "./spots.js";
import { INSIDE, NAMED, THINGS } from "./things.js";

// rows for a visitor, one behind our die and all others in front of it
const ROWS = {
  wide: [["bonds", "helpers", "tape"], ["legs", "program", "data"]],
  tall: [["tape", "data"], ["helpers", "program"], ["legs", "bonds"]],
};
const LOW = 0.3, HIGH = 0.07, GAP = 0.1; // our chip's body ends at this height, how high a key stands there, and room between two
const EM = 0.13, FAR = 1.25, NAME = [0.27, 0.2], LINE = 0.142, RIM = 0.13; // letters of a key, how much larger these are behind our die, letters of our plate's name in a wide and in a tall window and of its sentence, and an empty rim beside these
const READ = [15, 18], SIZES = [1, 1.15, 1.3, 1.5, 1.7, 1.9]; // letters of a key get larger until these are so many pixels high
const LEGS = 3.5; // our chip's legs end here
const THICK = 0.014, ARCH = 0.46; // half of what one of our wires measures across, and how high it may reach above both of its ends
const STAND = 0.16, LATE = 0.05, REACH = 0.3; // seconds until a key stands, until a next one comes, and until its wire is at its part
const DOTS = [1536, 192]; // our picture of all names, three in a row

const ruler = () => { const c = document.createElement("canvas").getContext("2d"); c.font = "700 100px Saira, sans-serif"; return (text) => c.measureText(text).width / 100; };

// middles of keys in one row, each as near to its part as it can be, and none covers another
function pack(wants, wides, gap) {
  const at = [...wants];
  for (let round = 0; round < 40; round++) {
    for (let i = 1; i < at.length; i++) {
      const over = at[i - 1] + (wides[i - 1] + wides[i]) / 2 + gap - at[i];
      if (over > 0) [at[i - 1], at[i]] = [at[i - 1] - over / 2, at[i] + over / 2];
    }
  }
  return at;
}

export class Tags {
  // ends tells where each part lies on our board
  constructor(scene, ends) {
    const n = NAMED.length + 1, list = () => ({ value: new Float32Array(n) });
    Object.assign(this, { ends, up: 0, on: list(), warm: list(), move: list(), reach: list(), names: { value: null } });
    this.move.value.fill(1);
    this.keys = new THREE.Mesh(new THREE.BufferGeometry(), this.skin(n));
    this.keys.receiveShadow = true;
    this.wires = new THREE.Mesh(new THREE.BufferGeometry(), this.gold(n));
    this.group = new THREE.Group().add(this.keys, this.wires);
    this.group.visible = false;
    scene.add(this.group);
  }

  // dark with light letters, and gold with dark ones once its part is chosen
  skin(n) {
    const material = new THREE.MeshStandardMaterial({ roughness: 0.5 }), colors = ["#1b2220", "#ffb43a", "#eef4ec", "#0b1a11"].map((c) => new THREE.Color(c));
    material.onBeforeCompile = (s) => {
      const { on, warm, move, names } = this;
      Object.assign(s.uniforms, { on, warm, move, names, colors: { value: colors } });
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float key; uniform float on[${n}], warm[${n}], move[${n}]; varying vec2 vName, vLit;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          int id = int(key + 0.5);
          vName = uv; vLit = vec2(on[id], warm[id]); transformed.y -= move[id] * ${(HIGH + 0.05).toFixed(2)};`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nuniform sampler2D names; uniform vec3 colors[4]; varying vec2 vName, vLit;")
        .replace("#include <map_fragment>", `
          float ink = texture2D(names, vName).r;
          diffuseColor.rgb = mix(mix(colors[0], colors[1], vLit.x), mix(colors[2], colors[3], vLit.x), ink);`)
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += mix(diffuseColor.rgb * (0.12 + vLit.x * 0.3), colors[1], vLit.y * (1.0 - vLit.x) * (0.16 + ink * 0.5));`);
    };
    return material;
  }

  // a wire grows from its key to its part and glows with both
  gold(n) {
    const gold = GOLD.clone();
    gold.onBeforeCompile = (s) => {
      const { on, warm, reach } = this;
      Object.assign(s.uniforms, { on, warm, reach });
      s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
        attribute float wire, along; uniform float on[${n}], warm[${n}], reach[${n}]; varying float vLight, vLeft;`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          int id = int(wire + 0.5);
          vLight = max(on[id], warm[id]); vLeft = reach[id] - along;`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vLight, vLeft;")
        .replace("#include <map_fragment>", "if (vLeft < 0.0) discard;")
        .replace("#include <emissivemap_fragment>", "totalEmissiveRadiance += vec3(1.0, 0.46, 0.05) * (0.1 + vLight * 1.5);");
    };
    return gold;
  }

  // where all of it goes if letters are this much larger, a runs to a visitor's right and b comes nearer
  plan(tall, big) {
    const long = this.long ??= ruler(), [em, name, line, rim, gap] = [EM, NAME[+tall], LINE, RIM, GAP].map((v) => v * big), tight = 1.85, d = em * tight, [inner, front] = tall ? [2.15, LEGS] : [1.25, 0];
    const rows = ROWS[tall ? "tall" : "wide"].map((kinds, row) => {
      const size = row ? em : em * FAR, wides = kinds.map((kind) => long(INSIDE[kind][0]) * size + rim * 1.5), b = row ? inner + (gap + d) * row - d / 2 : -inner - gap - size * tight / 2;
      const wants = kinds.map((kind) => (tall ? { legs: -1, bonds: 0.1, helpers: -0.9, program: 0.9 } : { legs: -2.5, bonds: -1.7 })[kind] ?? back(tall, ...this.at[kind])[0]);
      return pack(wants, wides, gap).map((a, i) => ({ kind: kinds[i], a, b, w: wides[i], d: size * tight, size }));
    });
    const all = [THINGS.chip, ...Object.values(INSIDE)], texts = all.map(([, text]) => (tall ? wrap(text) : text).split("\n")), most = Math.max(...texts.map((lines) => lines.length));
    const top = Math.max(front, inner + (gap + d) * (rows.length - 1) + gap), deep = rim * 2 + name * 0.72 + line * (1.75 + 1.12 * (most - 1)), w = Math.max(...texts.flat().map((text) => long(text) * line), ...all.map(([title]) => long(title) * name)) + rim * 2.4;
    const plate = { a: 0, b: top + deep / 2, w, d: deep, base: tall ? 0 : LOW };
    return { tall, big, keys: rows.flat(), plate, name, line, text: { a: -w / 2 + rim * 1.2, b: top + rim + name * 0.72, step: line * 1.55, ground: plate.base + HIGH } };
  }

  // as large as this window needs, and where our camera sees all of it
  fit(tall, size, way, least) {
    let how, close;
    this.at = this.ends(tall);
    for (const big of SIZES) {
      how = this.plan(tall, big);
      const { keys, plate } = how, sides = tall ? [] : [{ a: 0, b: 0, w: 5.9, d: 1 }], points = [...keys, plate, ...sides].flatMap(({ a, b, w, d, base = LOW }) => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([s, t]) => {
        const [x, z] = turned(tall, a + s * w / 2, b + t * d / 2);
        return [x, base, z];
      }));
      close = view(points, way, least, size, 0.35, 0);
      if (size[1] / 2 / Math.tan(lens(way.fov, size[0] / size[1]) * RAD / 2) / away(close) * EM * big >= READ[+tall]) break;
    }
    if (this.how?.tall !== tall || this.how.big !== how.big) this.build(how);
    return close;
  }
}
