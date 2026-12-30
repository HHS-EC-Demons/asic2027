// takes values of a true description to those of a learned one and back, a port of a part of learn/exam.py
//
// a learned description may cut a frame into other fields, so each frame goes from true values to bits to learned values
import { decode, encode, runs, Stream, times, Wrong } from "./bits.js";

// values as words of 16 bits, a host gets no constants
export function words(fields, v) {
  const out = [];
  for (const f of fields) {
    if (!f.name || !f.times && f.value !== null) continue;
    for (const x of v[f.name]) out.push(x & 0xffff, ...(f.bits > 16 ? [x >>> 16] : []));
  }
  return out;
}

// numbers of a frame, or null if it does not suit
function tried(...frame) {
  try {
    return decode(...frame);
  } catch (e) {
    if (!(e instanceof Wrong)) throw e;
    return null;
  }
}
