// dot screen on a case that leans towards a visitor
import * as THREE from "three";
import { EPOXY, lean, wedge } from "./parts.js";

export class Screen {
  constructor(group, { w, d, low, high, cols, rows, body = EPOXY, wide = w - 0.5, back = 0 }) {
    Object.assign(this, { cols, rows, dots: new Uint8Array(cols * rows) }); // from our lowest row up
    this.map = new THREE.DataTexture(this.dots, cols, rows, THREE.RedFormat);
    this.map.unpackAlignment = 1;
    const frame = new THREE.Mesh(wedge(w, d, low, high), body);
    frame.castShadow = frame.receiveShadow = true;
    // things on this top move and turn with it
    this.top = new THREE.Group();
    this.top.position.y = (low + high) / 2;
    this.top.rotation.x = lean(d, low, high);
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(wide, wide * rows / cols), new THREE.ShaderMaterial({
      uniforms: { map: { value: this.map }, size: { value: new THREE.Vector2(cols, rows) } },
      vertexShader: "varying vec2 at; void main() { at = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: `varying vec2 at; uniform sampler2D map; uniform vec2 size;
        void main() {
          vec2 grid = at * size, cell = fract(grid) - 0.5;
          float on = texture2D(map, (floor(grid) + 0.5) / size).r;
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

  // light is from 0 to 255, places count from our top left dot
  fill(x, y, w, h, light = 255) {
    const { cols, rows, dots } = this;
    for (let r = Math.max(0, y); r < Math.min(rows, y + h); r++) dots.fill(light, (rows - 1 - r) * cols + Math.max(0, x), (rows - 1 - r) * cols + Math.min(cols, x + w));
  }

  // dots of a picture as wide as given, brightest one stays
  lay(picture, wide, x, y) {
    const { cols, rows, dots } = this;
    picture.forEach((v, i) => {
      const at = (rows - 1 - y - Math.floor(i / wide)) * cols + x + i % wide;
      if (v > dots[at]) dots[at] = v;
    });
  }

  // squares for each dot of a drawing, light gives how bright one is by its row, or nothing for a row that is not here, and none reaches below end
  drawing(bytes, x, y, size, light, end = Infinity) {
    for (let r = 0; r < bytes.length / 2; r++) {
      const v = light(r), top = y + r * size, mid = (size >> 1) - 1;
      if (!v || top >= end) continue;
      for (let c = 0; c < 16; c++) {
        if (bytes[r * 2 + (c >> 3)] >> (7 - c % 8) & 1) this.fill(x + c * size, top, size - 1, Math.min(size - 1, end - top), v);
        else if (top + mid < end) this.fill(x + c * size + mid, top + mid, 1, 1, 40);
      }
    }
  }
}
