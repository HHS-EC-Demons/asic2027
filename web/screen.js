// dot screen on a case that leans towards a visitor
import * as THREE from "three";
import { glyph } from "./font.js";
import { EPOXY, lean, wedge } from "./parts.js";

const COLS = 128, ROWS = 48;

// letters in largest size that keeps every word whole, each line with a number of its first letter
export function fit(text) {
  let n = 0;
  const { size, lines } = split(text);
  return { size, lines: lines.map((line) => {
    const at = text.indexOf(line, n);
    n = at + line.length;
    return { line, at };
  }) };
}

function split(text) {
  for (const size of [4, 3, 2, 1]) {
    const across = Math.floor((COLS + size) / (6 * size)), down = Math.floor((ROWS + size) / (8 * size));
    const words = text.split(" "), lines = [""];
    if (size > 1 && words.some((w) => w.length > across)) continue;
    for (const [i, word] of words.entries()) {
      const longer = i ? `${lines.at(-1)} ${word}` : word;
      if (longer.length <= across || !i) lines[lines.length - 1] = longer;
      else lines.push(word);
    }
    const all = lines.flatMap((l) => l.match(new RegExp(`.{1,${across}}`, "g")) ?? [""]);
    if (all.length <= down) return { size, lines: all };
  }
  return { size: 1, lines: [text] };
}

export class Screen {
  constructor(group, { w, d, low, high, body = EPOXY, wide = w - 0.5, back = 0 }) {
    this.dots = new Uint8Array(COLS * ROWS);
    this.map = new THREE.DataTexture(this.dots, COLS, ROWS, THREE.RedFormat);
    this.map.unpackAlignment = 1;
    const frame = new THREE.Mesh(wedge(w, d, low, high), body);
    frame.castShadow = frame.receiveShadow = true;
    // things on this top move and turn with it
    this.top = new THREE.Group();
    this.top.position.y = (low + high) / 2;
    this.top.rotation.x = lean(d, low, high);
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(wide, wide * ROWS / COLS), new THREE.ShaderMaterial({
      uniforms: { map: { value: this.map } },
      vertexShader: "varying vec2 at; void main() { at = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: `varying vec2 at; uniform sampler2D map;
        void main() {
          vec2 grid = at * vec2(${COLS}.0, ${ROWS}.0), cell = fract(grid) - 0.5;
          float on = texture2D(map, (floor(grid) + 0.5) / vec2(${COLS}.0, ${ROWS}.0)).r;
          float wide = fwidth(grid.x);
          float dot = mix(1.0 - smoothstep(0.36, 0.46, max(abs(cell.x), abs(cell.y))), 0.72, clamp(wide * 1.6 - 0.4, 0.0, 1.0));
          vec3 ink = vec3(3.6, 1.75, 0.34) * on * dot + vec3(0.012, 0.014, 0.012) * dot + vec3(0.004, 0.006, 0.006);
          gl_FragColor = vec4(ink, 1.0);
        }`,
    }));
    glass.rotation.x = -Math.PI / 2;
    glass.position.set(0, 0.006, back);
    this.top.add(glass);
    this.group = new THREE.Group();
    this.group.add(frame, this.top);
    group.add(this.group);
  }

  // stands at a place and looks towards us, or towards our left side for a tall window
  face({ x, z }, tall) {
    this.group.position.set(x, 0, z);
    this.group.rotation.y = tall ? -Math.PI / 2 : 0;
  }

  fill(x, y, w, h, on = true) {
    for (let r = Math.max(0, y); r < Math.min(ROWS, y + h); r++) {
      this.dots.fill(on ? 255 : 0, (ROWS - 1 - r) * COLS + Math.max(0, x), (ROWS - 1 - r) * COLS + Math.min(COLS, x + w));
    }
  }

  // first letters of a text, maybe with a caret before one letter, or with some picked ones in dark on light
  show(text, { shown = text.length, caret = -1, from = 0, to = 0 }) {
    const key = `${text}|${shown}|${caret}|${from}|${to}`;
    if (key === this.key) return;
    this.key = key;
    this.dots.fill(0);
    const { size, lines } = text === this.text ? this.form : (this.form = fit(text));
    this.text = text;
    const top = Math.round((ROWS - lines.length * 8 * size + size) / 2);
    lines.forEach(({ line, at }, row) => {
      const left = Math.round((COLS - line.length * 6 * size + size) / 2), y = top + row * 8 * size;
      for (let i = 0, n = at; i <= line.length; i++, n++) {
        const x = left + i * 6 * size, picked = n >= from && n < to && i < line.length;
        if (picked) this.fill(x - size, y - 1, 7 * size, 7 * size + 2);
        if (i < line.length && n < shown) {
          for (const [c, bits] of glyph(line.charCodeAt(i)).entries()) {
            for (let k = 0; k < 8; k++) if (bits >> k & 1) this.fill(x + c * size, y + k * size, size, size, !picked);
          }
        }
        if (n === caret && lines[row + 1]?.at !== n) { // behind a last letter there is room for a wide bar, between two letters only for a thin one
          const last = i === line.length, thick = last ? size : Math.max(1, size - 2);
          this.fill(Math.min(COLS - thick, last ? x : x - size + (size > 1)), y - 1, thick, 7 * size + 2);
        }
      }
    });
    this.map.needsUpdate = true;
  }

  // number of a letter at one place, both from 0 to 1
  letter(across, down) {
    const { size, lines } = this.form, high = lines.length * 8 * size - size;
    const row = Math.min(lines.length - 1, Math.max(0, Math.floor((down * ROWS - (ROWS - high) / 2) / (8 * size)))), { line: { length }, at } = lines[row];
    const i = Math.round((across * COLS - (COLS - length * 6 * size + size) / 2) / (6 * size));
    return at + Math.min(length, Math.max(0, i));
  }
}
