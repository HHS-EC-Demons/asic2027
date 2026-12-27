// clean digits as small pictures of dots, for our signs and our answer
import { pen } from "./pen.js";

const made = new Map();

// one digit as high as given, in the middle of its picture, 0 to 255 from its top left dot on
export function digit(n, wide, high, tall = high) {
  const key = `${n} ${wide} ${high} ${tall}`;
  if (!made.has(key)) {
    const canvas = document.createElement("canvas");
    Object.assign(canvas, { width: wide, height: high });
    const c = pen(canvas);
    c.font = `700 ${tall / 0.7}px Saira, sans-serif`; // capitals measure about 0.7 of an em
    c.textAlign = "center";
    c.fillStyle = "#fff";
    const { actualBoundingBoxAscent: up, actualBoundingBoxDescent: down } = c.measureText(n);
    c.fillText(n, wide / 2, (high + up - down) / 2);
    const { data } = c.getImageData(0, 0, wide, high);
    made.set(key, Uint8Array.from({ length: wide * high }, (_, i) => data[i * 4 + 3]));
  }
  return made.get(key);
}
