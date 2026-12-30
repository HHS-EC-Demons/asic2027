// parts of python our learner counts on and javascript lacks, so both reckon alike to a last bit
export { fixed, round } from "../describe/lines.js";

// how many ones a text of bits holds
export function count(bits) {
  let n = 0;
  for (let i = 0; i < bits.length; i++) n += bits.charCodeAt(i) & 1;
  return n;
}

const { abs, floor, log } = Math;

// adds numbers as python does since 3.12, what each step rounds away comes back at its end
export function sum(list) {
  let out = 0, lost = 0;
  for (const v of list) {
    const x = Number(v), now = out + x;
    lost += abs(out) >= abs(x) ? out - now + x : x - now + out;
    out = now;
  }
  return lost && Number.isFinite(lost) ? out + lost : out;
}

// log of a gamma function of a whole number from 1 on, by a formula of lanczos as python has it
const G = 6.024680040776729583740234375;
const TOP = [23531376880.41076, 42919803642.6491, 35711959237.35567, 17921034426.03721, 6039542586.352028, 1439720407.3117216, 248874557.86205417,
  31426415.58540019, 2876370.6289353725, 186056.26539522348, 8071.672002365816, 210.82427775157935, 2.5066282746310002];
const BOTTOM = [0, 39916800, 120543840, 150917976, 105258076, 45995730, 13339535, 2637558, 357423, 32670, 1925, 66, 1];
export function lgamma(x) {
  if (x <= 2) return 0;
  const horner = (list) => (x < 5 ? list.reduceRight((out, c) => out * x + c, 0) : list.reduce((out, c) => out / x + c, 0));
  return log(horner(TOP) / horner(BOTTOM)) - G + (x - 0.5) * (log(x + G - 0.5) - 1);
}

// a remainder which is never below 0
export const mod = (a, n) => a - n * floor(a / n);

export const range = (from, to, step = 1) => Array.from({ length: Math.max(0, Math.ceil((to - from) / step)) }, (_, i) => from + i * step);
