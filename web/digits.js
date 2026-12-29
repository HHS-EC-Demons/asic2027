// clean digits and words as small pictures of dots, for our signs and our answer
import { pen } from "./pen.js";

export const INK = 13; // height of a number on 16 large dots, on our signs
const made = new Map();

// one digit as high as given, in the middle of its picture, 0 to 255 from its top left dot on, words begin at their left and stand on one line
export function digit(n, wide, high, tall = high, base = 0) {
  const key = `${n} ${wide} ${high} ${tall}`;
  if (!made.has(key)) {
    const canvas = document.createElement("canvas");
    Object.assign(canvas, { width: wide, height: high });
    const c = pen(canvas);
    c.font = `700 ${tall / 0.7}px Saira, sans-serif`; // capitals measure about 0.7 of an em
    c.textAlign = base ? "left" : "center";
    c.fillStyle = "#fff";
    const { actualBoundingBoxAscent: up, actualBoundingBoxDescent: down } = c.measureText(n);
    c.fillText(n, base ? 0 : wide / 2, base || (high + up - down) / 2);
    const { data } = c.getImageData(0, 0, wide, high);
    made.set(key, Uint8Array.from({ length: wide * high }, (_, i) => data[i * 4 + 3]));
  }
  return made.get(key);
}
