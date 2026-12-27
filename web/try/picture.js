// our pictures drawn in several ways, to see which of these reach Safari's textures
import * as THREE from "three";

const all = new Set(), how = globalThis.TRY ?? "now", trace = (globalThis.trace ??= []);
const say = (...a) => trace.push(`${Math.round(performance.now())} ${a.join(" ")}`);
const dot = (g, w, h) => {
  try {
    const { data } = g.getImageData(w >> 2, h >> 1, w >> 1, 1);
    let sum = 0;
    for (const v of data) sum += v;
    return `sum ${sum}`;
  } catch (e) { return `${e.name} ${e.message}`; }
};
say("way", how);

export function picture(w, h, draw, color = true) {
  const make = () => how === "offscreen" ? new OffscreenCanvas(w, h) : document.createElement("canvas");
  let canvas = make();
  const map = new THREE.CanvasTexture(canvas);
  map.anisotropy = 8;
  if (color) map.colorSpace = THREE.SRGBColorSpace;
  map.draw = () => {
    if (how === "fresh") map.image = canvas = make();
    canvas.width = w;
    canvas.height = h;
    const g = canvas.getContext("2d", how === "soft" ? { willReadFrequently: true } : undefined);
    draw(g, w, h);
    say("drew", `${w}x${h}`, how === "blind" ? "" : dot(g, w, h));
    map.needsUpdate = true;
  };
  map.onUpdate = () => {
    say("sent", `${w}x${h}`);
    if (how !== "keep") canvas.width = canvas.height = 0;
  };
  map.addEventListener("dispose", () => all.delete(map));
  map.draw();
  all.add(map);
  return map;
}

export function redraw() {
  say("redraw");
  for (const map of all) map.draw();
}
