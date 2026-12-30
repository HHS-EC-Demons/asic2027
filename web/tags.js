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

  build(how) {
    const { tall, keys, plate } = this.how = how, [wide, high] = DOTS, cell = [wide / 3, high / 2], most = Math.max(...keys.map(({ w }) => w)), dots = Math.min(cell[0] / most, cell[1] / keys[0].d); // names behind our die are our largest ones
    const place = (shape, { a, b, base = LOW }) => {
      const [x, z] = turned(tall, a, b);
      return (tall ? shape.rotateY(-Math.PI / 2) : shape).translate(x, base + HIGH / 2, z);
    };
    const shape = mergeGeometries([...keys, plate].map((one, i) => {
      const part = soft(one.w, HIGH, one.d, 0.03, 2), { position: at, uv } = part.attributes, n = at.count, key = keys[i] && NAMED.indexOf(one.kind), col = i % 3, row = i / 3 | 0;
      for (let k = 0; k < n; k++) uv.setXY(k, keys[i] ? ((col + 0.5) * cell[0] + at.getX(k) * dots) / wide : 0, keys[i] ? 1 - ((row + 0.5) * cell[1] + at.getZ(k) * dots) / high : 1);
      part.setAttribute("key", new THREE.BufferAttribute(new Float32Array(n).fill(key ?? NAMED.length), 1));
      return place(part, one);
    }));
    const map = picture(wide, high, (c) => {
      c.fillStyle = "#000";
      c.fillRect(0, 0, wide, high);
      Object.assign(c, { fillStyle: "#fff", textAlign: "center", textBaseline: "middle" });
      for (const [i, { kind, size }] of keys.entries()) {
        c.font = `700 ${size * dots}px Saira, sans-serif`;
        c.fillText(INSIDE[kind][0], (i % 3 + 0.5) * cell[0], ((i / 3 | 0) + 0.5) * cell[1] + size * dots * 0.06);
      }
    }, false);
    this.names.value?.dispose();
    this.names.value = map;
    // each wire leaves its key towards its part, one which comes nearer stays low at first, so it never covers its own name
    const paths = keys.map(({ kind, a, b, d }) => {
      const end = this.at[kind], [ea, eb] = back(tall, end[0], end[1]), side = Math.sign(eb - b), [x, z] = turned(tall, clamp(ea, a - 0.12, a + 0.12), b + side * d * 0.46), y = LOW + HIGH * 0.7, low = end[2] ?? TOP + 0.02;
      const far = Math.hypot(end[0] - x, end[1] - z), arch = Math.min(ARCH, far * 0.6), on = side > 0 ? 0.36 : 0.05, at = (f, h) => new THREE.Vector3(x + (end[0] - x) * f, h, z + (end[1] - z) * f);
      return new THREE.CubicBezierCurve3(at(0, y), at(on, y + (side > 0 ? Math.min(ARCH, far * 0.42) : arch)), at(0.8, low + arch), at(1, low));
    });
    const wire = tubes(paths, 0, THICK), { wire: own } = wire.attributes, each = own.count / paths.length, rings = [...own.array].map((_, i) => i % each / each);
    own.array.forEach((i, k) => (own.array[k] = NAMED.indexOf(keys[i].kind)));
    wire.setAttribute("along", new THREE.Float32BufferAttribute(rings, 1));
    for (const [mesh, next] of [[this.keys, shape], [this.wires, wire.toNonIndexed()]]) {
      mesh.geometry.dispose();
      mesh.geometry = next;
    }
  }

  // which name lies there, a finger may miss it by more
  hit([x, z], more) {
    if (this.up < 1) return null;
    const [a, b] = back(this.how.tall, x, z), all = this.how.keys.map((key) => [Math.max(0, Math.abs(a - key.a) - key.w / 2), Math.max(0, Math.abs(b - key.b) - key.d / 2), key.kind]);
    return all.filter(([p, q]) => Math.max(p, q) <= more).sort((p, q) => Math.hypot(p[0], p[1]) - Math.hypot(q[0], q[1]))[0]?.[2] ?? null;
  }

  // up says if our chip is open for a visitor, chosen and lit are kinds of parts, true while something moves
  act(dt, up, chosen, lit) {
    const n = NAMED.length, last = STAND + LATE * n + REACH, f = 1 - Math.exp(-dt * 20), order = this.how.keys;
    this.time = clamp((this.time ?? 0) + (up ? dt : -dt * 2.5), 0, last);
    this.up = this.time / last;
    this.group.visible = this.up > 0;
    order.forEach(({ kind }, i) => {
      const k = NAMED.indexOf(kind), stood = clamp((this.time - i * LATE) / STAND);
      this.on.value[k] += (Number(chosen === kind) - this.on.value[k]) * f;
      this.warm.value[k] += (Number(lit === kind) - this.warm.value[k]) * f;
      this.move.value[k] = Math.max((1 - stood) ** 3, this.on.value[k] * 0.25);
      this.reach.value[k] = 1 - (1 - clamp((this.time - i * LATE - STAND) / REACH)) ** 3;
    });
    this.move.value[n] = (1 - clamp(this.time / STAND)) ** 3;
  }
}
