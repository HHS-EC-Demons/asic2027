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

// ---- order ----
// below 0, 0 or above it, lists go part by part
export function order(a, b) {
  if (!Array.isArray(a)) return a < b ? -1 : a > b ? 1 : 0;
  for (let i = 0; i < a.length && i < b.length; i++) {
    const c = order(a[i], b[i]);
    if (c) return c;
  }
  return a.length - b.length;
}

const own = (v) => v;

export function sorted(list, key = null) {
  if (key) return Array.from(list, (v) => [key(v), v]).sort((a, b) => order(a[0], b[0])).map(([, v]) => v);
  const out = [...list];
  return out.sort(typeof out[0] === "number" ? (a, b) => a - b : order);
}

// a first one which suits, python stops as well if there is none
export function first(list, suits = () => true) {
  for (const v of list) if (suits(v)) return v;
  throw new Error("nothing suits");
}

// a first one of these with a smallest or a largest key
export function least(list, key = own, sign = 1) {
  let best, low;
  for (const v of list) {
    const k = key(v);
    if (low === undefined || order(k, low) * sign < 0) [best, low] = [v, k];
  }
  if (low === undefined) throw new Error("nothing to compare");
  return best;
}
export const most = (list, key = own) => least(list, key, -1);

// one of a kind with fields of its own
export const copy = (one) => Object.assign(Object.create(Object.getPrototypeOf(one)), one);

export const same = (a, b) => (Array.isArray(a) && Array.isArray(b) ? a.length === b.length && a.every((v, i) => same(v, b[i])) : a === b);

// how many of a sorted list stand in front of v, or also those equal to v
export function bisect(list, v, right = true, key = own) {
  let a = 0, b = list.length;
  while (a < b) {
    const mid = a + b >> 1, x = key(list[mid]);
    if (right ? x <= v : x < v) a = mid + 1;
    else b = mid;
  }
  return a;
}

// how often each comes, in order of first ones, and most common ones first
export function tally(list) {
  const out = new Map();
  for (const v of list) out.set(v, (out.get(v) ?? 0) + 1);
  return out;
}
export const common = (counts, n) => [...counts].sort((a, b) => b[1] - a[1]).slice(0, n);

// ---- ways to pick ----
export const product = (...lists) => lists.reduce((out, list) => out.flatMap((some) => list.map((v) => [...some, v])), [[]]);

export function* combinations(list, n, from = 0) {
  if (!n) yield [];
  else for (let i = from; i <= list.length - n; i++) for (const more of combinations(list, n - 1, i + 1)) yield [list[i], ...more];
}

// ---- big numbers, a column of bits holds one bit of each frame ----
export const full = (n) => (1n << BigInt(n)) - 1n;

export function size(v) {
  if (typeof v === "number") return v < 2 ** 32 ? 32 - Math.clz32(v) : v.toString(2).length;
  const text = v.toString(16);
  return text === "0" ? 0 : 4 * text.length - Math.clz32(parseInt(text[0], 16)) + 28;
}

// how many bits are set
export function ones(v) {
  let n = 0;
  if (typeof v === "number") for (; v; v &= v - 1) n++;
  else for (const c of v.toString(2)) n += c === "1";
  return n;
}

