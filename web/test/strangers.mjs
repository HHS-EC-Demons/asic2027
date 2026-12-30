// opens recordings of strangers as a visitor of our lab would, no browser needed
// strangers.mjs <folder> <table with path and row> <part/parts> presses Run until our chip has a name, a file ends or a visitor gives up
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { assemble } from "../asm.js";
import { Fault, read } from "../capture.js";
import { long, roles } from "../nine.js";
import { four, Own } from "../own.js";
import { hide } from "../run.js";

const SITE = process.env.SITE ?? join(import.meta.dirname, "../../site");
const { default: create } = await import(join(SITE, "core.js"));
const core = await create({ wasmBinary: readFileSync(join(SITE, "core.wasm")) });
const prog = assemble(readFileSync(join(SITE, "programs/nine.s"), "utf8"));
const [folder, table, share = "0/1"] = process.argv.slice(2), [mine, all] = share.split("/").map(Number);
const PRESSES = 5;

const rows = readFileSync(table, "utf8").split("\n").map((line) => line.split(","));
const [path, row] = ["path", "row"].map((name) => rows[0].indexOf(name));
const text = (value) => (/[",]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value);

for (const [n, cells] of rows.slice(1).filter((cells) => cells.length > 1).entries()) {
  if (n % all !== mine) continue;
  const own = new Own([0, 1, 2, 3].map(() => ({ value: "" }))), want = cells[row].split(" ")[0], start = performance.now();
  let name = null, presses = 0, said = "";
  try {
    const { buffer, byteOffset, byteLength } = readFileSync(join(folder, cells[path]));
    own.capture = await read(buffer.slice(byteOffset, byteOffset + byteLength));
    const wires = four(own.capture), names = wires.map((c) => own.capture.names[c]).join(" ");
    wires.forEach((c, i) => (own.selects[i].value = String(c)));
    own.turn();
    do {
      const record = own.next(), r = await hide(core, prog, { kind: "own", 0: 0, 1: 1, 2: 2, 3: 3 }, [], () => {}, undefined, record);
      presses++;
      name = r.name && own.real(r.name);
      own.over(!!name);
    } while (!name && own.from > -Infinity && presses < PRESSES);
    said = name ? Object.entries(roles(name)).map(([wire, role]) => `${role} ${own.capture.names[own.selects[wire].value]}`).join(" ") : `${names} of ${own.capture.names.filter((n) => n !== null).join(" ")}`;
  } catch (e) {
    said = e instanceof Fault ? e.message : e.stack.split("\n").slice(0, 2).join(" ");
    if (!(e instanceof Fault)) console.log(`FAIL ${cells[path]} ${e.stack}`);
  }
  const verdict = !name ? "" : name.kind === want ? "right" : want === "other" ? "named" : "wrong";
  console.log(["row", cells[path], cells[row], verdict, name ? long(name) : "", presses, own.now?.speed ?? "", said, ((performance.now() - start) / 1000).toFixed(1)].map((v) => text(String(v))).join(","));
}
