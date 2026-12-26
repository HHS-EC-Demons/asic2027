// cells down to single transistors, a transistor joins its two sides while its gate node says so
import { NONE } from "./unpack.js";

export const OUT = 8, VDD = 13, VSS = 14, INSIDE = 16; // numbers of nodes in a cell, inputs come first
export const P = 5; // layer of p transistors, n is one lower

// transistors of each kind of cell, four numbers for each, its gate, both sides and a level that joins these
export function wiring({ kinds, what, node, side }) {
  return kinds.map((kind) => {
    const fets = new Uint8Array(kind.fets * 4), from = kind.last - kind.fets;
    for (let i = 0; i < kind.fets; i++) fets.set([node[from + i], side[(kind.side + i) * 2], side[(kind.side + i) * 2 + 1], what[from + i] === P ? 0 : 1], i * 4);
    let nodes = INSIDE;
    for (let b = kind.first; b < kind.last; b++) nodes = Math.max(nodes, node[b] + 1);
    for (let i = 0; i < fets.length; i++) if (i % 4 < 3) nodes = Math.max(nodes, fets[i] + 1);
    return { fets, nodes, role: kind.role, ins: kind.ins, outs: kind.outs };
  });
}

const reach = new Uint8Array(256);
// a node takes a level from power or from an input through transistors, one cut off keeps what it has
function settle({ fets, nodes, ins }, level) {
  const fixed = (n) => n < ins || n === VDD || n === VSS;
  for (let turn = 0; turn < 40; turn++) {
    for (let n = 0; n < nodes; n++) reach[n] = fixed(n) ? 1 << level[n] : 0;
    for (let more = true; more;) {
      more = false;
      for (let i = 0; i < fets.length; i += 4) {
        if (level[fets[i]] !== fets[i + 3]) continue;
        const a = fets[i + 1], b = fets[i + 2], both = reach[a] | reach[b];
        if (reach[a] !== both && !fixed(a)) more = reach[a] = both;
        if (reach[b] !== both && !fixed(b)) more = reach[b] = both;
      }
    }
    let rest = true;
    for (let n = 0; n < nodes; n++) {
      if (!reach[n] || reach[n] > 2 || level[n] === reach[n] - 1) continue;
      level[n] = reach[n] - 1;
      rest = false;
    }
    if (rest) return;
  }
}

// one cell of our chip, level holds 0 or 1 for each of its nodes
export class Switches {
  constructor(kind) {
    this.kind = kind;
    this.level = new Uint8Array(kind.nodes);
    this.level[VDD] = 1;
  }

  // new levels of inputs, a pin without a net is low
  set(ins) {
    for (let i = 0; i < this.kind.ins; i++) this.level[i] = ins[i];
    settle(this.kind, this.level);
  }

  // same with a stored bit that is known, written like any other bit, by one clock
  wake(ins, bit) {
    if (this.kind.role === "flop") {
      const with_ = (clock, data) => this.set([clock, data, ...ins.slice(2).map(() => 1)]);
      with_(0, bit);
      with_(1, bit);
    }
    this.set([0, ...ins.slice(1)]);
    this.set(ins);
  }
}

// nets on input pins of one cell
export const inputs = ({ cells }, c) => Array.from({ length: cells.firstIn[c + 1] - cells.firstIn[c] }, (_, i) => cells.in[cells.firstIn[c] + i]);
export const levelOf = (value, net) => (net === NONE ? 0 : value[net]);
