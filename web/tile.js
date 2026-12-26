// every real shape around one place of our layout, in micrometres from there
import { homes } from "./bits.js";
import { INSIDE, OUT, VDD, inputs, wiring } from "./switches.js";
import { NONE, ROW, SITE, X, Y } from "./unpack.js";

export const RING = 4; // shapes are sorted into rings this wide, so a near view draws only a few
const HALL = [0, 0, 0, 1, 0, 0, 1, 1, 1, 2, 2, 2]; // and into three halls, what lies on silicon, two low metals and two high ones
export const STEP = 0.11; // micrometres for each step of a distance along a wire
// sorts of shapes, first ones in one order with layout/pack.py, then what lies above a cell
export const METAL = 3, VIA = 6;

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));

// cell that drives a net, last one whose first output is not above this net
function driver({ cells, kinds }, net) {
  let low = 0, high = cells.n;
  while (high - low > 1) {
    const half = low + high >> 1;
    if (cells.firstOut[half] <= net) low = half;
    else high = half;
  }
  return { x: cells.site[low] * SITE, y: cells.row[low] * ROW, wide: kinds[cells.kind[low]].wide * SITE };
}

// eight flip-flops that hold a letter of one thread, and which of these is a one in most letters
export function seat(die, { slot, bits, bytes }) {
  const nets = homes(die, { slot, ...bits }), { start: { x, y } } = die;
  if (nets.some((net) => net === NONE)) return null;
  const feet = nets.map((net) => [x[net] * X, y[net] * Y]);
  const mid = [0, 1].map((i) => feet.reduce((s, p) => s + p[i], 0) / 8);
  const ones = nets.map((_, b) => bytes.filter((v) => v >> b & 1).length), far = feet.map((p) => Math.hypot(p[0] - mid[0], p[1] - mid[1]));
  const star = ones.reduce((best, n, b) => (n > ones[best] || (n === ones[best] && far[b] < far[best]) ? b : best), 0);
  const cells = nets.map((net) => driver(die, net));
  return { nets, feet, mid, star, cells, ...cells[star], span: Math.max(46, 2 * Math.max(...far)) };
}
