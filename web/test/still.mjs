// draws stills of both our boards from their own 3D scenes, two of each for browsers without 3D and one for shared links
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { SITE, end, fault, home, launch, open } from "./site.mjs";

// one picture, over is how much more than a visitor sees fits in there, a lit one shows an answer or words, others stay empty for ink of their own page
function draw({ w, h, over, lit, type, quality }) {
  const { stage, bench } = document.getElementById("scene"), room = stage ?? bench, { renderer, lens, camera, scene } = room;
  if (stage) {
    const { sender, story } = stage;
    Object.assign(stage, { waits: false, scroll: 0 }, lit ? { t: story.done + 1 } : { story: null, reel: null, heard: false, t: 0, shut: true });
    if (!lit) sender.show({ strokes: [], n: 0 });
  } else bench.shut = !lit;
  Object.assign(room, { pose: null, part: 1 });
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  lens.resize(w, h);
  camera.aspect = room.tall ? w / h : Math.max(1.6, w / h);
  room.look(0);
  room.act(0);
  camera.aspect = w / h;
  camera.fov = 360 / Math.PI * Math.atan(Math.tan(camera.fov * Math.PI / 360) * over);
  camera.updateProjectionMatrix();
  lens.render(scene, camera, { focus: room.far, open: room.pose.blur / over, shine: 0.55 });
  return room.canvas.toDataURL(type, quality).split(",")[1];
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const board = { url: `${home}?device=uart`, ready: () => document.getElementById("scene").stage?.shut === false && document.body.dataset.state === "read" };
const chip = { url: `${home}chip/`, ready: () => document.getElementById("scene").bench?.shut === false };
const webp = { type: "image/webp", quality: 0.72 }, jpeg = { type: "image/jpeg", quality: 0.86 };
await Promise.all([
  [board, 1280, 800, [["share.jpg", { w: 1200, h: 630, over: 1, lit: true, ...jpeg }], ["wide.webp", { w: 1120, h: 860, over: 1.9, ...webp }]]],
  [board, 390, 844, [["tall.webp", { w: 680, h: 920, over: 1.15, ...webp }]]],
  [chip, 1280, 800, [["chip.jpg", { w: 1200, h: 630, over: 1, lit: true, ...jpeg }], ["chip-wide.webp", { w: 1600, h: 840, over: 1.2, ...webp }]]],
  [chip, 390, 844, [["chip-tall.webp", { w: 766, h: 1152, over: 1.3, ...webp }]]],
].map(async ([{ url, ready }, width, height, stills]) => {
  const page = await open(browser, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel/ });
  await page.route("**/*.webp", (route) => route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg"/>' })); // a slow page opens over a still, which comes only now
  await page.goto(url);
  await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault(`no 3D view at ${url}`));
  for (const [name, how] of stills) {
    const file = Buffer.from(await page.evaluate(draw, how), "base64");
    writeFileSync(join(SITE, name), file);
    console.log(`${name} has ${file.length} bytes`);
  }
}));
await browser.close();
end("stills are drawn");
