// pictures our page draws itself, such as words, keys and our board
import * as THREE from "three";
import { check, pen } from "./pen.js";

const all = new Set();

// a graphics card keeps a copy, so ours goes away once that card has one
export function picture(w, h, draw, color = true) {
  const map = new THREE.CanvasTexture();
  map.anisotropy = 8;
  if (color) map.colorSpace = THREE.SRGBColorSpace;
  map.draw = () => {
    const canvas = map.image = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    draw(pen(canvas), w, h);
    map.needsUpdate = true;
  };
  map.onUpdate = () => (map.image.width = map.image.height = 0);
  map.addEventListener("dispose", () => all.delete(map));
  map.draw();
  all.add(map);
  return map;
}

// a phone may take all graphics memory while a page rests
export function redraw() {
  check();
  for (const map of all) map.draw();
}
