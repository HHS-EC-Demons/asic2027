// unpacks our layout away from page drawing and hands over what our 3D board needs, then sorts it for a close view and draws one picture of it once somebody asks
import { owners } from "./owner.js";
import { photo } from "./photo.js";
import { sorted } from "./tiles.js";
import { unpack } from "./unpack.js";

let give;
const whole = new Promise((done) => (give = done));

async function first(packed) {
  if (!packed) throw new Error("Layout did not load. Reload this page.");
  const die = await unpack(packed);
  postMessage({ die: { ...die, own: owners(die) } });
  return die;
}

// across is how many dots our picture gets
async function rest(across) {
  const die = await whole, { kinds, blocks, stripes, width, height, box, what, node, wire, via, from, cells } = die;
  const { wires, vias, cells: near, nx, ny } = sorted(die);
  const pins = { in: cells.in.slice(), firstIn: cells.firstIn, firstOut: cells.firstOut };
  const all = { kinds, blocks, stripes, width, height, box: box.slice(), what: what.slice(), node: node.slice(), wire, via, from, pins, wires, vias, cells: near, nx, ny };
  const lists = [all.box, all.what, all.node, wire.ends, wire.about, via.at, via.low, from, pins.in, pins.firstIn, pins.firstOut, wires.first, wires.ends, wires.of, vias.first, vias.at, near.first, near.at, near.of];
  const same = { ...all, wires: { first: wires.first.slice(), ends: wires.ends.slice() }, cells: { at: near.at.slice(), of: { length: near.of.length } } };
  postMessage({ sorted: all }, [...new Set(lists.map((list) => list.buffer))]);
  const made = photo(same, across);
  postMessage({ photo: made }, [made.dots.buffer]);
}

const fail = (e) => postMessage({ error: e.message });
onmessage = ({ data: { files, across } }) => {
  if (files) give(first(...files));
  (files ? whole : rest(across)).catch(fail);
};
