// files as other programs save them, made from rows of a time in seconds and one bit for each wire
import { deflateRawSync } from "node:zlib";

const bit = (v, i) => v >> i & 1;
export const bytes = (text) => new TextEncoder().encode(text).buffer;

export function zip(files) {
  const parts = [], list = [];
  let at = 0;
  for (const [name, data, packed] of files) {
    const body = packed ? deflateRawSync(data) : Buffer.from(data), id = Buffer.from(name), head = Buffer.alloc(30), entry = Buffer.alloc(46);
    head.writeUInt32LE(0x04034b50, 0);
    head.writeUInt16LE(id.length, 26);
    entry.writeUInt32LE(0x02014b50, 0);
    entry.writeUInt16LE(packed ? 8 : 0, 10);
    entry.writeUInt32LE(body.length, 20);
    entry.writeUInt32LE(data.length, 24);
    entry.writeUInt16LE(id.length, 28);
    entry.writeUInt32LE(at, 42);
    parts.push(head, id, body);
    list.push(entry, id);
    at += 30 + id.length + body.length;
  }
  const end = Buffer.alloc(22), all = Buffer.concat(list);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(all.length, 12);
  end.writeUInt32LE(at, 16);
  return new Uint8Array(Buffer.concat([...parts, all, end])).buffer;
}

// one level for each sample, and some more after a last change
export function samples(rows, rate, more = 100) {
  const at = rows.map(([t]) => Math.round(t * rate)), all = new Uint8Array(at.at(-1) + more).fill(rows[0][1]);
  rows.forEach(([, v], i) => all.fill(v, at[i], at[i + 1] ?? all.length));
  return all;
}

// sigrok's own file, with parts packed or not and some bytes a sample
export function sr(rows, names, rate, { packed = true, unit = 1, part = 1 << 14 } = {}) {
  const info = `[global]\nsigrok version=0.6.0\n\n[device 1]\ncapturefile=logic-1\ntotal probes=${names.length}\nsamplerate=${rate / 1e6} MHz\ntotal analog=0\n`
    + `${names.map((name, i) => `probe${i + 1}=${name}\n`).join("")}unitsize=${unit}\n`;
  const each = samples(rows, rate), raw = new Uint8Array(each.length * unit), parts = [];
  each.forEach((v, i) => (raw[i * unit] = v));
  for (let i = 0; i * part < raw.length; i++) parts.push([`logic-1-${i + 1}`, raw.subarray(i * part, (i + 1) * part), packed]);
  return zip([["version", Buffer.from("2")], ["metadata", Buffer.from(info), packed], ...parts.reverse()]); // in no order of time
}

export const vcd = (rows, names) => bytes(`$timescale 1 ns $end\n$scope module top $end\n${names.map((name, i) => `$var wire 1 ${"!\"%&"[i]} ${name} $end`).join("\n")}\n$upscope $end\n$enddefinitions $end\n`
  + `${rows.map(([t, v]) => `#${Math.round(t * 1e9)}\n${names.map((_, i) => `${bit(v, i)}${"!\"%&"[i]}`).join("\n")}`).join("\n")}\n`);

export const csv = (rows, names) => bytes(`Time [s],${names.join(",")}\n${rows.map(([t, v]) => [t.toFixed(9), ...names.map((_, i) => bit(v, i))].join(",")).join("\n")}\n`);

// a text on wire 0 while others rest high
export function uart(baud, text, rest = 0) {
  const rows = [[0, rest | 1]];
  let t = 5e-4;
  for (const c of Buffer.from(text)) {
    for (const v of [0, ...Array.from({ length: 8 }, (_, i) => bit(c, i)), 1]) {
      if (v !== (rows.at(-1)[1] & 1)) rows.push([t, rest | v]);
      t += 1 / baud;
    }
    t += 2 / baud;
  }
  return rows;
}

// some wires of one of our page's recordings, in an order of our own
export function recorded({ steps, wires }, order) {
  let clock = 0;
  return Array.from({ length: steps.length / 2 }, (_, i) => [(clock += steps[2 * i]) / 60e6, order.reduce((all, name, k) => all | bit(steps[2 * i + 1], wires.indexOf(name)) << k, 0)]);
}
