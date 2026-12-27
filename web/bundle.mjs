// puts our pages into site/, each with its styles inside and its scripts in few small files
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { gzipSync } from "node:zlib";

const { build, transform } = createRequire(`${process.cwd()}/obj/`)("esbuild");
const read = (name) => readFileSync(`web/${name}`, "utf8");

// core.js comes from emscripten, and pack.yaml may bring another one later
async function bundle(...names) {
  const { metafile } = await build({
    entryPoints: names.map((name) => `web/${name}`), outdir: "site", bundle: true, splitting: names.length > 1, chunkNames: "shared", format: "esm", target: "es2022", minify: true,
    external: ["./core.js"], nodePaths: ["obj/node_modules"], metafile: true, logLevel: "warning",
  });
  for (const file of Object.keys(metafile.outputs)) console.log(`${file} has ${gzipSync(readFileSync(file)).length} bytes once zipped`);
}

// a page gets its styles inside, and three.js is part of stage.js here
async function page(from, to) {
  let text = read(from).replace(/<script type="importmap">.*\n/, "").replace(/(<link rel="modulepreload" href="three\/[\w.]+">\n)+/, '<link rel="modulepreload" href="shared.js">\n');
  const [links] = text.match(/(<link rel="stylesheet" href="[\w.]+">\n)+/), names = [...links.matchAll(/href="([\w.]+)"/g)].map((m) => m[1]);
  const { code } = await transform(names.map(read).join("\n"), { loader: "css", minify: true });
  writeFileSync(`site/${to}`, text.replace(links, `<style>${code.trim()}</style>\n`));
}

mkdirSync("site/chip", { recursive: true });
await Promise.all([
  bundle("main.js", "stage.js"), ...["lab.js", "layout.js", "worker.js", "gateworker.js", "layoutworker.js"].map((name) => bundle(name)),
  page("index.html", "index.html"), page("lab.html", "lab.html"), page("layout.html", "chip/index.html"),
]);
