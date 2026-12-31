// writes a language down from what our chip heard, in a worker of its own since nobody can stop this part of our page from outside
import { Sheet } from "./describe/sheet.js";
import { Wrong } from "./learn/bits.js";
import { Pair } from "./learn/exam.js";
import { learn, Unknown } from "./learn/learn.js";

// only once our learner is done, a judge holds its lines against true ones
function misheard(text, learned, scale) {
  try {
    new Pair(new Sheet(text), new Sheet(learned), scale);
  } catch (e) {
    if (e instanceof Wrong) return true;
    throw e;
  }
  return false;
}

onmessage = ({ data: { lines, text, scale } }) => {
  try {
    const learned = learn(lines);
    postMessage({ learned, wrong: misheard(text, learned, scale) });
  } catch (e) {
    if (!(e instanceof Unknown)) console.error(e);
    postMessage({ unknown: e instanceof Unknown ? e.message : "our learner stopped at a fault of its own, so press Learn by ear to hear two other strangers" });
  }
};
