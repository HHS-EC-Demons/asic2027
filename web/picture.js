// pictures our page draws itself, such as words, keys and our board
import * as THREE from "three";

const all = new Set();

// a graphics card keeps a copy, so ours goes away once that card has one
export function picture(w, h, draw, color = true) {
  const canvas = document.createElement("canvas"), map = new THREE.CanvasTexture(canvas);
  map.anisotropy = 8;
  if (color) map.colorSpace = THREE.SRGBColorSpace;
  map.draw = () => {
    canvas.width = w;
    canvas.height = h;
    draw(canvas.getContext("2d"), w, h);
    map.needsUpdate = true;
  };
  map.onUpdate = () => (canvas.width = canvas.height = 0);
  map.addEventListener("dispose", () => all.delete(map));
  map.draw();
  all.add(map);
  return map;
}

// a phone may take all graphics memory while a page rests
export function redraw() {
  for (const map of all) map.draw();
}
