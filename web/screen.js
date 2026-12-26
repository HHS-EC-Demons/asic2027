// dot screen on a case that leans towards a visitor
import * as THREE from "three";
import { glyph } from "./font.js";
import { EPOXY, lean, wedge } from "./parts.js";

const COLS = 128, ROWS = 48;
const DIM = 70, BRIGHT = 255;

// letters in largest size that keeps every word whole
export function fit(text) {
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
  constructor(group, { x, z, w, d, low, high, body = EPOXY, wide = w - 0.5, back = 0 }) {
    this.dots = new Uint8Array(COLS * ROWS);
    this.map = new THREE.DataTexture(this.dots, COLS, ROWS, THREE.RedFormat);
    this.map.unpackAlignment = 1;
    const frame = new THREE.Mesh(wedge(w, d, low, high), body);
    frame.position.set(x, 0, z);
    frame.castShadow = frame.receiveShadow = true;
    // things on this top move and turn with it
    this.top = new THREE.Group();
    this.top.position.set(x, (low + high) / 2, z);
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
    group.add(frame, this.top);
  }

  fill(x, y, w, h, ink) {
    for (let r = Math.max(0, y); r < Math.min(ROWS, y + h); r++) {
      this.dots.fill(ink, (ROWS - 1 - r) * COLS + Math.max(0, x), (ROWS - 1 - r) * COLS + Math.min(COLS, x + w));
    }
  }

  // first letters of a text, bright up to one point, and a block that blinks where a next one goes
  show(text, shown, bright, t) {
    const beat = shown < text.length || !text ? Math.floor(t * 2.6) % 2 : 0;
    const key = `${text}|${shown}|${bright}|${beat}`;
    if (key === this.key) return;
    this.key = key;
    this.dots.fill(0);
    const { size, lines } = text === this.text ? this.form : (this.form = fit(text));
    this.text = text;
    const top = Math.round((ROWS - lines.length * 8 * size + size) / 2);
    let n = 0;
    lines.forEach((line, row) => {
      const left = Math.round((COLS - line.length * 6 * size + size) / 2), y = top + row * 8 * size;
      for (const [i, letter] of [...line].entries()) {
        const x = left + i * 6 * size;
        if (n === shown && beat) this.fill(x, y, 5 * size, 7 * size, DIM);
        if (n < shown) {
          for (const [c, bits] of glyph(letter.charCodeAt(0)).entries()) {
            for (let k = 0; k < 8; k++) if (bits >> k & 1) this.fill(x + c * size, y + k * size, size, size, n < bright ? BRIGHT : DIM);
          }
        }
        n += 1;
      }
      n += 1; // a space at each line's end
    });
    if (!text && beat) this.fill(COLS / 2 - 8, 10, 15, 28, DIM);
    this.map.needsUpdate = true;
  }
}
