// small dot screen on our board, shows what our chip found
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { SCREEN } from "./board.js";
import { EPOXY } from "./parts.js";

const COLS = 128, ROWS = 48;
// 5 by 7 dots for each letter from space to tilde, one byte for each column
const FONT = "0000000000" + "00005F0000" + "0007000700" + "147F147F14" + "242A7F2A12" + "2313086462" + "3649562050" + "0008070300"
  + "001C224100" + "0041221C00" + "2A1C7F1C2A" + "08083E0808" + "0080703000" + "0808080808" + "0000606000" + "2010080402"
  + "3E5149453E" + "00427F4000" + "7249494946" + "2141494D33" + "1814127F10" + "2745454539" + "3C4A494931" + "4121110907"
  + "3649494936" + "464949291E" + "0000140000" + "0040340000" + "0008142241" + "1414141414" + "0041221408" + "0201590906"
  + "3E415D594E" + "7C1211127C" + "7F49494936" + "3E41414122" + "7F4141413E" + "7F49494941" + "7F09090901" + "3E41415173"
  + "7F0808087F" + "00417F4100" + "2040413F01" + "7F08142241" + "7F40404040" + "7F021C027F" + "7F0408107F" + "3E4141413E"
  + "7F09090906" + "3E4151215E" + "7F09192946" + "2649494932" + "03017F0103" + "3F4040403F" + "1F2040201F" + "3F4038403F"
  + "6314081463" + "0304780403" + "6159494D43" + "007F414141" + "0204081020" + "004141417F" + "0402010204" + "4040404040"
  + "0003070800" + "2054547840" + "7F28444438" + "3844444428" + "384444287F" + "3854545418" + "00087E0902" + "18A4A49C78"
  + "7F08040478" + "00447D4000" + "2040403D00" + "7F10284400" + "00417F4000" + "7C04780478" + "7C08040478" + "3844444438"
  + "FC18242418" + "18242418FC" + "7C08040408" + "4854545424" + "04043F4424" + "3C4040207C" + "1C2040201C" + "3C4030403C"
  + "4428102844" + "4C9090907C" + "4464544C44" + "0008364100" + "0000770000" + "0041360800" + "0201020402";

export class Screen {
  constructor(group) {
    this.dots = new Uint8Array(COLS * ROWS);
    this.map = new THREE.DataTexture(this.dots, COLS, ROWS, THREE.RedFormat);
    this.map.unpackAlignment = 1;
    this.light = { value: 1 };
    const frame = new THREE.Mesh(new RoundedBoxGeometry(SCREEN.w, 0.34, SCREEN.d, 4, 0.08), EPOXY);
    frame.position.set(SCREEN.x, 0.18, SCREEN.z);
    frame.castShadow = frame.receiveShadow = true;
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(SCREEN.w - 0.5, (SCREEN.w - 0.5) * ROWS / COLS), new THREE.ShaderMaterial({
      uniforms: { map: { value: this.map }, light: this.light },
      vertexShader: "varying vec2 at; void main() { at = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: `varying vec2 at; uniform sampler2D map; uniform float light;
        void main() {
          vec2 grid = at * vec2(${COLS}.0, ${ROWS}.0), cell = fract(grid) - 0.5;
          float on = texture2D(map, (floor(grid) + 0.5) / vec2(${COLS}.0, ${ROWS}.0)).r;
          float wide = fwidth(grid.x);
          float dot = mix(1.0 - smoothstep(0.36, 0.46, max(abs(cell.x), abs(cell.y))), 0.72, clamp(wide * 1.6 - 0.4, 0.0, 1.0));
          vec3 ink = vec3(3.6, 1.75, 0.34) * on * dot * light + vec3(0.012, 0.014, 0.012) * dot + vec3(0.004, 0.006, 0.006);
          gl_FragColor = vec4(ink, 1.0);
        }`,
    }));
    glass.rotation.x = -Math.PI / 2;
    glass.position.set(SCREEN.x, 0.356, SCREEN.z);
    group.add(frame, glass);
  }

  // letters of one size, middle of a line at x 64
  write(text, y, size) {
    const wide = text.length * 6 * size - size;
    let x = Math.round((COLS - wide) / 2);
    for (const letter of text) {
      const at = (letter.charCodeAt(0) - 32) * 10;
      for (let i = 0; i < 5; i++) {
        const bits = parseInt(FONT.slice(at + i * 2, at + i * 2 + 2), 16) || 0;
        for (let k = 0; k < 8; k++) if (bits >> k & 1) this.fill(x + i * size, y + k * size, size);
      }
      x += 6 * size;
    }
  }

  fill(x, y, size) {
    for (let a = 0; a < size; a++) {
      for (let b = 0; b < size; b++) {
        const c = x + a, r = ROWS - 1 - y - b;
        if (c >= 0 && c < COLS && r >= 0 && r < ROWS) this.dots[r * COLS + c] = 255;
      }
    }
  }

  // a big word, or once sure a small word above what was read
  show({ word, text, sure }, t) {
    const beat = word || text ? 0 : Math.floor(t * 5);
    const key = `${word}|${text}|${beat}`;
    if (key === this.key) return;
    this.key = key;
    this.dots.fill(0);
    if (!word) {
      for (let i = 0; i < 9; i++) { // bars while it listens
        const h = 4 + Math.round(12 * Math.abs(Math.sin(i * 1.7 + beat * 2.1)));
        for (let y = -h; y < h; y += 2) this.fill(38 + i * 6, 24 + y, 2);
      }
    } else if (!sure || word.length > 5) this.write(word, word.length > 5 ? 17 : 10, word.length > 5 ? 2 : 4);
    else if (!text) this.write(word, 10, 4);
    else {
      const large = wrap(text, 10), lines = large.length < 3 ? large : wrap(text, 21), size = lines === large ? 2 : 1;
      const step = size * 9, top = 13 + Math.round((ROWS - 13 - lines.length * step) / 2);
      this.write(word, 2, 1);
      lines.slice(0, 3).forEach((l, i) => this.write(l, top + i * step, size));
    }
    this.map.needsUpdate = true;
  }
}

function wrap(text, most) {
  const lines = [""];
  for (const word of text.split(/(?<= )/)) {
    if ((lines.at(-1) + word).trimEnd().length > most && lines.at(-1)) lines.push("");
    lines[lines.length - 1] += word;
  }
  return lines.flatMap((l) => l.trimEnd().match(new RegExp(`.{1,${most}}`, "g")) ?? []);
}
