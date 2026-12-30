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
