// unpacks and sorts our layout away from page drawing, hands all of it over, and then one picture of it
import { photo } from "./photo.js";
import { sorted } from "./tiles.js";
import { unpack } from "./unpack.js";

async function sort(packed) {
  if (!packed) throw new Error("Layout did not load. Reload this page.");
  const die = await unpack(packed), { kinds, blocks, stripes, width, height, box, what, node, wire, via, from, cells } = die, { wires, vias, cells: near, nx, ny } = sorted(die);
  const pins = { in: cells.in.slice(), firstIn: cells.firstIn, firstOut: cells.firstOut };
  const all = { kinds, blocks, stripes, width, height, box: box.slice(), what: what.slice(), node: node.slice(), wire, via, from, pins, wires, vias, cells: near, nx, ny };
  const lists = [all.box, all.what, all.node, wire.ends, wire.about, via.at, via.low, from, pins.in, pins.firstIn, pins.firstOut, wires.first, wires.ends, wires.of, vias.first, vias.at, near.first, near.at, near.of];
  const same = { ...all, wires: { first: wires.first.slice(), ends: wires.ends.slice() }, cells: { at: near.at.slice(), of: { length: near.of.length } } };
  postMessage(all, [...new Set(lists.map((list) => list.buffer))]);
  const made = photo(same, across);
  postMessage({ photo: made }, [made.dots.buffer]);
}
let across; // how many dots this picture gets
onmessage = ({ data: { files, dots } }) => {
  if (dots) across = dots;
  else sort(...files).catch((e) => postMessage({ error: e.message }));
};
