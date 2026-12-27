// turns a packed layout into arrays, cells with places and nets as wires that know how far a signal has come
const END = 0, FORK = 1, UP = 2, DOWN = 3; // then east, west, north and south
export const X = 0.12, Y = 0.105; // micrometres per wire unit
export const SITE = 0.48, ROW = 3.78; // micrometres per cell unit
export const BLOCK = 5; // micrometres from bottom to top of a memory as we draw it
export const NONE = 0xffff;

const KIND = { B: Uint8Array, H: Uint16Array };

async function open(from) {
  const got = typeof from === "string" ? await fetch(from) : new Response(from);
  if (!got.ok) throw new Error("Chip layout did not load. Reload this page.");
  return new Response(got.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

// from is an address or bytes
export async function unpack(from) {
  const all = await open(from);
  const size = new Uint32Array(all, 0, 1)[0];
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(all, 4, size)));
  const part = Object.fromEntries(Object.entries(head.parts).map(([name, [code, at, n]]) => [name, new KIND[code](all, 4 + size + at, n)]));
  let first = 0, side = 0;
  // transistors are last among boxes of a kind, side holds a node left and right of each
  const kinds = head.kinds.map(([name, wide, boxes, fets, role, ins, ...tables]) => ({
    name, wide, role, ins, outs: tables.length, tables: tables.map((t) => BigInt(`0x${t || 0}`)),
    first, last: first += boxes, fets, side: (side += fets) - fets,
  }));
  return {
    kinds, blocks: head.blocks, pins: head.pins, ports: head.ports, stripes: head.stripes, letters: head.letters, missing: head.missing, whole: head.whole,
    width: head.die[2] / 1000, height: head.die[3] / 1000,
    box: part.box, what: part.what, node: part.node, side: part.side, delay: part.delay, slot: part.slot,
    cells: cells(part, kinds), ...wires(part),
  };
}

function cells(part, kinds) {
  const n = part.kind.length;
  const out = {
    n, kind: part.kind, row: part.row, turn: part.turn, in: part.in,
    site: part.site.slice(), firstIn: new Uint32Array(n + 1), firstOut: new Uint32Array(n + 1),
  };
  for (let i = 0; i < n; i++) {
    const kind = kinds[part.kind[i]];
    if (i && part.row[i] === part.row[i - 1]) out.site[i] += out.site[i - 1];
    out.firstIn[i + 1] = out.firstIn[i] + kind.ins;
    out.firstOut[i + 1] = out.firstOut[i] + kind.outs;
  }
  return out;
}

// a wire is four numbers for its ends, then net, layer and distance from its driver
function wires({ layer, x, y, move, step }) {
  let nw = 0, nv = 0;
  for (const m of move) {
    if (m > DOWN) nw++;
    else if (m > FORK) nv++;
  }
  const wire = { n: nw, ends: new Uint16Array(nw * 4), about: new Uint16Array(nw * 4) };
  const via = { n: nv, at: new Uint16Array(nv * 4), low: new Uint8Array(nv) };
  const from = new Uint32Array(layer.length + 1); // first wire of each net
  const fork = [];
  let w = 0, v = 0, m = 0, s = 0;
  for (let net = 0; net < layer.length; net++) {
    from[net] = w;
    let l = layer[net], px = x[net], py = y[net], far = 0;
    fork.length = 0;
    for (;;) {
      const go = move[m++];
      if (go === END) {
        if (!fork.length) break;
        [l, px, py, far] = fork.pop();
      } else if (go === FORK) fork.push([l, px, py, far]);
      else if (go <= DOWN) {
        via.low[v] = go === UP ? l : l - 1;
        via.at.set([px, py, net, far], v++ * 4);
        l += go === UP ? 1 : -1;
      } else {
        let n = 0, shift = 0, b;
        do {
          b = step[s++];
          n |= (b & 127) << shift;
          shift += 7;
        } while (b & 128);
        n = n & 1 ? n >> 1 : (n >> 1) * 4;
        const qx = go === 4 ? px + n : go === 5 ? px - n : px, qy = go === 6 ? py + n : go === 7 ? py - n : py;
        wire.ends.set([px, py, qx, qy], w * 4);
        wire.about.set([net, l, far, 0], w++ * 4);
        far = Math.min(65535, far + n);
        px = qx;
        py = qy;
      }
    }
  }
  from[layer.length] = w;
  return { nets: layer.length, wire, via, from, start: { layer, x, y } };
}
