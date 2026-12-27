// unpacks and sorts our layout away from page drawing, then hands all of it over
import { sorted } from "./tiles.js";
import { unpack } from "./unpack.js";

unpack("die.bin").then((die) => {
  const { kinds, blocks, stripes, width, height, box, what, node, wire, via, from, cells } = die, { wires, vias, cells: near, nx, ny } = sorted(die);
  const pins = { in: cells.in.slice(), firstIn: cells.firstIn, firstOut: cells.firstOut };
  const all = { kinds, blocks, stripes, width, height, box: box.slice(), what: what.slice(), node: node.slice(), wire, via, from, pins, wires, vias, cells: near, nx, ny };
  const lists = [all.box, all.what, all.node, wire.ends, wire.about, via.at, via.low, from, pins.in, pins.firstIn, pins.firstOut, wires.first, wires.ends, wires.of, vias.first, vias.at, near.first, near.at, near.of];
  postMessage(all, [...new Set(lists.map((list) => list.buffer))]);
}).catch((e) => postMessage({ error: e.message }));
