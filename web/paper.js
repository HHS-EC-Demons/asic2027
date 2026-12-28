// paper and water for our wash, four soft noises side by side which go on without a seam
import * as THREE from "three";
import { random } from "./board.js";
import { mix } from "./shots.js";

const SIZE = 128;
const CELLS = [4, 5, 7, 24]; // hills of each noise from side to side, each has finer ones on top

export function paper() {
  const dots = new Uint8Array(SIZE * SIZE * 4), rand = random(11), soft = (f) => f * f * (3 - 2 * f);
  for (const [k, first] of CELLS.entries()) {
    const sum = new Float32Array(SIZE * SIZE);
    for (let cells = first, high = 1; cells < SIZE / 2; cells *= 2, high *= 0.5) {
      const hill = Float32Array.from({ length: cells * cells }, rand);
      for (let y = 0, i = 0; y < SIZE; y++) {
        const v = y / SIZE * cells, a = Math.floor(v), b = (a + 1) % cells, fy = soft(v - a);
        for (let x = 0; x < SIZE; x++, i++) {
          const u = x / SIZE * cells, c = Math.floor(u), d = (c + 1) % cells, fx = soft(u - c);
          sum[i] += high * mix(mix(hill[a * cells + c], hill[a * cells + d], fx), mix(hill[b * cells + c], hill[b * cells + d], fx), fy);
        }
      }
    }
    const [low, top] = sum.reduce(([l, t], v) => [Math.min(l, v), Math.max(t, v)], [Infinity, -Infinity]);
    for (let i = 0; i < sum.length; i++) dots[i * 4 + k] = (sum[i] - low) / (top - low) * 255;
  }
  const map = new THREE.DataTexture(dots, SIZE, SIZE);
  Object.assign(map, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, generateMipmaps: true, needsUpdate: true });
  return map;
}
