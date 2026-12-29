// every real shape around one place of our layout, in micrometres from there
import { homes } from "./bits.js";
import { INSIDE, OUT, VDD, inputs, wiring } from "./switches.js";
import { NONE, ROW, SITE, X, Y } from "./unpack.js";

export const SQUARES = 16; // on each side of our tile, so a near view draws only those it sees, long wires come before these in rows and columns
const HALL = [0, 0, 0, 1, 0, 0, 1, 1, 1, 2, 2, 2]; // and three halls, what lies on silicon, two low metals and two high ones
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

// eight flip-flops that hold a byte of one thread, and which of these is a one in most of our bytes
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

// a free place for lines of words, its last one wants to start at x and y, on our die and in our tile, off all eight flip-flops and rather off memories,
// it only moves up, away from a window's lower edge, but stays in front of our drawing there, aside tells how much a step sideways costs against that,
// inside says if a point lies in our window, and none may be found
export function spot(die, { span, cells, mid }, [mx, my], reach, { long, em, fall }, [x, y], aside, inside) {
  const low = em * 0.4, high = em + fall, side = em * 0.2, step = span / 25, blocks = die.blocks.map(({ x: bx, y: by, size: [w, h] }) => [bx / 1000, by / 1000, w, h]);
  const over = (a, b, [ox, oy, w, h]) => Math.max(0, Math.min(a + long + side, ox + w) - Math.max(a - side, ox)) * Math.max(0, Math.min(b + high, oy + h) - Math.max(b - low, oy));
  let best = null, least = Infinity;
  for (let j = 0; j <= 30; j++) {
    for (let i = -30; i <= 30; i++) {
      const a = x + i * step, b = y + j * step, away = Math.hypot(i * aside, j) / 25;
      if (away >= least || a < side || b < low || a + long + side > die.width || b + fall + em * 0.5 > mid[1]) continue;
      if (Math.hypot(Math.max(mx - a, a + long - mx), Math.max(my - b + low, b + high - my)) > reach) continue;
      if (![a, a + long].every((u) => inside(u, b - low) && inside(u, b + high))) continue;
      const cost = away + blocks.reduce((sum, block) => sum + over(a, b, block), 0) / (long * high) * 0.4
        + cells.reduce((sum, { x: cx, y: cy, wide }) => sum + over(a, b, [cx, cy, wide, ROW]) / (wide * ROW) * 2, 0);
      if (cost < least) [best, least] = [[a, b], cost];
    }
  }
  return best;
}

export function tile(die, [mx, my], reach) {
  const { cells, box, what, node, wire, via, nets } = die, wired = die.wired ??= wiring(die);
  const halls = Array.from({ length: 3 }, () => Array.from({ length: SQUARES * (SQUARES + 2) }, () => []));
  const side = reach * 2 / SQUARES, along = (a, b) => clamp(Math.floor(((a + b) / 2 + reach) / side), 0, SQUARES - 1);
  const put = (x0, y0, x1, y1, sort, way, net, far) => {
    if (Math.hypot(Math.max(x0, -x1, 0), Math.max(y0, -y1, 0)) > reach) return; // from our middle to its nearest edge
    const column = along(x0, x1), row = along(y0, y1), part = x1 - x0 > side ? row : y1 - y0 > side ? SQUARES + column : SQUARES * (row + 2) + column;
    halls[HALL[sort]][part].push([sort, x0, y0, x1, y1, sort | way << 8, net, far]);
  };
  const power = nets; // two nodes for power, then nodes inside cells
  let next = nets + 2;

  // ---- wires, cut where our view ends ----
  const cut = (v) => clamp(v, -reach, reach);
  for (let w = 0; w < wire.n; w++) {
    const i = w * 4, net = wire.about[i], layer = wire.about[i + 1];
    const x0 = wire.ends[i] * X - mx, y0 = wire.ends[i + 1] * Y - my, x1 = wire.ends[i + 2] * X - mx, y1 = wire.ends[i + 3] * Y - my;
    if (Math.max(x0, x1) < -reach || Math.min(x0, x1) > reach || Math.max(y0, y1) < -reach || Math.min(y0, y1) > reach) continue;
    const a = cut(x0), b = cut(y0), c = cut(x1), d = cut(y1), gone = Math.abs(a - x0) + Math.abs(b - y0);
    const half = layer === 1 ? 0.08 : 0.1, way = c > a ? 1 : c < a ? 2 : d >= b ? 3 : 4;
    put(Math.min(a, c) - half, Math.min(b, d) - half, Math.max(a, c) + half, Math.max(b, d) + half, METAL + (layer === 1 ? 0 : layer * 2), way, net, Math.min(65535, wire.about[i + 2] + gone / STEP));
  }
  const landings = new Map(); // where wires come down to cells
  for (let v = 0; v < via.n; v++) {
    const i = v * 4, x = via.at[i] * X - mx, y = via.at[i + 1] * Y - my;
    if (Math.abs(x) > reach || Math.abs(y) > reach) continue;
    const net = via.at[i + 2], far = via.at[i + 3];
    put(x - 0.095, y - 0.095, x + 0.095, y + 0.095, VIA + (via.low[v] - 1) * 2, 0, net, far);
    if (via.low[v] !== 1) continue;
    if (!landings.has(net)) landings.set(net, []);
    landings.get(net).push([x, y, far]);
  }
  for (const [, wide, x, low, high] of die.stripes) put((x - wide / 2) / 1000 - mx, low / 1000 - my, (x + wide / 2) / 1000 - mx, high / 1000 - my, METAL + 8, 0, power, 0);

  // ---- cells, then plain ones in gaps between ----
  const near = [];
  const draw = (kind, x, y, turn, of, far) => {
    const w = kind.wide * SITE, flipX = turn === 1 || turn === 3, flipY = turn > 1;
    for (let b = kind.first; b < kind.last; b++) {
      let [x0, y0, x1, y1] = box.subarray(b * 4, b * 4 + 4);
      [x0, y0, x1, y1] = [x0, y0, x1, y1].map((v) => (v - 100) / 200);
      if (flipX) [x0, x1] = [w - x1, w - x0];
      if (flipY) [y0, y1] = [ROW - y1, ROW - y0];
      put(x + x0, y + y0, x + x1, y + y1, what[b], 0, of(node[b]), far(node[b]));
    }
  };
  const fills = die.kinds.filter((k) => k.role === "fill" && /^fill/.test(k.name)).sort((a, b) => b.wide - a.wide);
  const ends = new Map(); // where cells of each row end
  const plain = (row, turn, from, to) => {
    let at = from;
    for (const kind of fills) {
      for (; at + kind.wide <= to; at += kind.wide) draw(kind, at * SITE - mx, row * ROW - my, turn, (n) => power + (n === VDD ? 0 : 1), () => 0);
    }
  };
  for (let c = 0; c < cells.n; c++) {
    const row = cells.row[c], y = row * ROW - my;
    if (Math.abs(y) > reach + ROW) continue;
    const kind = die.kinds[cells.kind[c]], wide = kind.wide * SITE, x = cells.site[c] * SITE - mx;
    const seen = Math.hypot(clamp(0, x, x + wide), clamp(0, y, y + ROW)) < reach;
    if (seen && ends.has(row)) plain(row, cells.turn[c] & 2 ? 2 : 0, ends.get(row), cells.site[c]);
    ends.set(row, cells.site[c] + kind.wide);
    if (!seen) continue;
    const ins = inputs(die, c), out = cells.firstOut[c], inside = next;
    const ways = ins.map((net) => {
      let best = Infinity, way = 0;
      for (const [lx, ly, far] of landings.get(net) ?? []) {
        const d = Math.hypot(lx - clamp(lx, x, x + wide), ly - clamp(ly, y, y + ROW));
        if (d < best) [best, way] = [d, far];
      }
      return way;
    });
    next += wired[cells.kind[c]].nodes - INSIDE;
    draw(kind, x, y, cells.turn[c], (n) => {
      if (n < kind.ins) return ins[n] === NONE ? power + 1 : ins[n];
      if (n >= OUT && n < OUT + kind.outs) return out + n - OUT;
      return n >= INSIDE ? inside + n - INSIDE : power + (n === VDD ? 0 : 1);
    }, (n) => (n < kind.ins ? ways[n] : 0));
    near.push({ kind: cells.kind[c], nets: ins, out, inside });
  }

  return {
    power, nodes: next, cells: near,
    // each part tells where its shapes start, how many these are and a box around all of them
    halls: halls.map((parts) => {
      const all = parts.reduce((n, part) => n + part.length, 0), out = { parts: [], box: new Float32Array(all * 4), what: new Uint16Array(all * 4) };
      let n = 0;
      for (const part of parts) {
        const around = [Infinity, Infinity, -Infinity, -Infinity], from = n;
        for (const [, x0, y0, x1, y1, ...about] of part.sort((a, b) => b[0] - a[0])) { // upper ones first, they hide lower ones
          out.box.set([x0, y0, x1, y1], n * 4);
          out.what.set(about, n++ * 4);
          [x0, y0].forEach((v, i) => (around[i] = Math.min(around[i], v)));
          [x1, y1].forEach((v, i) => (around[i + 2] = Math.max(around[i + 2], v)));
        }
        out.parts.push({ from, n: part.length, around });
      }
      return out;
    }),
  };
}
