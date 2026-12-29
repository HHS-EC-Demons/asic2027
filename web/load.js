import { tell } from "./loading.js";

const USUAL = 1e5; // bytes, for a packed file nobody tells how long it is, so what comes counts less and less

// one file, and our bar shows how much of it is here
async function whole(name) {
  const got = await fetch(new URL(name, import.meta.url), { priority: "low" });
  if (!got.ok) throw new Error(got.status);
  const parts = [], long = got.headers.get("content-encoding") ? 0 : Number(got.headers.get("content-length")), reader = got.body.getReader();
  let n = 0;
  for (let { done, value } = await reader.read(); !done; { done, value } = await reader.read()) {
    parts.push(value);
    n += value.length;
    tell(name, long ? Math.min(1, n / long) : n / (n + USUAL));
  }
  const file = new Uint8Array(n);
  parts.reduce((at, part) => (file.set(part, at), at + part.length), 0);
  return file.buffer;
}

// gets files for a worker, which could ask for these only after its own script came, or gives none once one does not load
export function load(worker, ...names) {
  Promise.all(names.map((name) => whole(name).finally(() => tell(name)))).catch(() => []).then((files) => worker.postMessage({ files }, files));
}
