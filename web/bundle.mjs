// puts our pages into site/, each holds its styles and what it runs first, so all else loads side by side
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { gzipSync } from "node:zlib";

const { build, transform } = createRequire(`${process.cwd()}/obj/`)("esbuild");
const read = (name) => readFileSync(`web/${name}`, "utf8");
const save = (name, text) => {
  writeFileSync(`site/${name}`, text);
  console.log(`${name} has ${gzipSync(text).length} bytes once zipped`);
};

// core.js comes from emscripten, pack.yaml may bring another one later, stage.js holds three.js for a page that can draw,
// map.js is for whoever opens our chip, pair.js for whoever makes up a protocol, duo.js and pairs.js for whoever lets two chips talk
const LATE = ["stage.js", "map.js", "pair.js", "learned.js", "duo.js", "pairs.js"];
async function bundle(name) {
  const { outputFiles: [{ text }] } = await build({
    entryPoints: [`web/${name}`], bundle: true, write: false, format: "esm", target: "es2022", minify: true,
    external: ["core.js", ...LATE].map((name) => `./${name}`), nodePaths: ["obj/node_modules"], logLevel: "warning",
  });
  return text.trim();
}

async function page(from, to) {
  const text = read(from).replace(/<script type="importmap">.*\n(<link rel="modulepreload" href="three\/.*\n)+/, "");
  const [links] = text.match(/(<link rel="stylesheet" href="[\w.]+">\n)+/), [tag = "", script] = text.match(/<script type="module" src="([\w.]+)"><\/script>\n/) ?? [];
  const styles = [...links.matchAll(/href="([\w.]+)"/g)].map((m) => read(m[1])).join("\n").replace("icon.svg", () => `data:image/svg+xml,${encodeURIComponent(read("icon.svg"))}`);
  const [{ code }, made] = await Promise.all([transform(styles, { loader: "css", minify: true }), script && bundle(script)]);
  // safari looks for "./stage.js" beside a page in a folder and not at its base, so each address is a whole one
  const run = made?.replace(/\bimport\("\.\/([\w.]+)"\)/g, 'import(new URL("$1",import.meta.url))');
  save(to, text.replace(tag, "").replace(links, () => `<style>${code.trim()}</style>\n`)
    .replace("</body>", () => (run ? `<script type="module">${run.replaceAll("</script", "<\\/script")}</script>\n</body>` : "</body>")));
}

for (const name of ["about", "chip"]) mkdirSync(`site/${name}`, { recursive: true });
save("icon.svg", read("icon.svg"));
await Promise.all([
  page("index.html", "index.html"), page("lab.html", "lab.html"), page("inspect.html", "chip/index.html"), page("about.html", "about/index.html"),
  ...[...LATE, "worker.js", "gateworker.js", "grainworker.js", "layoutworker.js", "learnworker.js"].map(async (name) => save(name, await bundle(name))),
]);
