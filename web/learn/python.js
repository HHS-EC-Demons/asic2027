// parts of python our learner counts on and javascript lacks, so both reckon alike to a last bit
export { fixed, round } from "../describe/lines.js";

// how many ones a text of bits holds
export function count(bits) {
  let n = 0;
  for (let i = 0; i < bits.length; i++) n += bits.charCodeAt(i) & 1;
  return n;
}
