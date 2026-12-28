// draws pictures for our about page from our own 3D scenes, without words and each seen from a place of its own
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { rice } from "./rice.mjs";
import { SITE, end, fault, home, launch, open } from "./site.mjs";

// what our camera looks at, how far away, turned and raised, how open its lens is, if our lid is off and at which stop of our page
const RICE = { to: [0.9, -0.9, 0.5], eye: [28, -26, 40], fov: 24, blur: 2.2, lid: 1, rice: true };
const PICTURES = {
  "about.jpg": { ...RICE, w: 1200, h: 630 }, // for shared links
  "about-rice.webp": RICE,
  "about-wires.webp": { to: [-6.3, 0.3, 0.5], eye: [14.5, -27, 37], fov: 30, blur: 1, lid: 0 },
  "about-guesses.webp": { to: [-0.6, 0.7, 0], eye: [5, -20, 27], fov: 30, blur: 0.7, lid: 1, stop: 2 },
  "about-board.webp": { to: [-1.4, 0, 0.7], eye: [27, -18, 38], fov: 38, blur: 0.8, lid: 0 },
};

function draw({ type, w = 1440, h = 960, to, eye: [far, turn, up], fov, blur, lid, stop = 0, rice }) {
  const { stage } = document.getElementById("scene"), { renderer, lens, camera, scene, words } = stage;
  const [a, b] = [turn, up].map((v) => v * Math.PI / 180), flat = Math.cos(b) * far;
  const from = [to[0] + Math.sin(a) * flat, to[1] + Math.sin(b) * far, to[2] + Math.cos(a) * flat];
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  lens.resize(w, h);
  camera.aspect = w / h;
  words.act = () => { for (const { mesh, shade } of words.all.flat()) mesh.visible = shade.visible = false; };
  Object.assign(stage, { scroll: stage.stops[stop], pose: null, part: 1, goal: () => ({ to, from, fov, blur, lid }), reel: stop ? window.reel : null }); // no gate works on rice
  stage.pass(0); // to a best moment of this stop
  stage.look(0);
  stage.act(0);
  const clear = rice && window.rice(stage);
  renderer.shadowMap.needsUpdate = true;
  lens.render(scene, camera, { focus: far, open: blur, shine: 0.55 });
  clear?.();
  const small = Object.assign(document.createElement("canvas"), { width: 800, height: 800 * h / w | 0 }), c = small.getContext("2d");
  c.imageSmoothingQuality = "high";
  c.drawImage(stage.canvas, 0, 0, small.width, small.height);
  return [stage.canvas, small].map((view) => view.toDataURL(type, 0.76).split(",")[1]);
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const page = await open(browser, 1280, 800, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
await page.goto(`${home}?device=uart`);
const ready = () => { const { shut, story, reel } = document.getElementById("scene").stage ?? {}; return shut === false && reel?.n > (story.whole - story.first) * 60; }; // gates have run as far as our pictures need
await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault("no 3D view"));
await page.evaluate(`window.rice = ${rice}; window.reel = document.getElementById("scene").stage.reel`);
for (const [name, how] of Object.entries(PICTURES)) {
  const webp = name.endsWith("webp"), files = (await page.evaluate(draw, { type: webp ? "image/webp" : "image/jpeg", ...how })).map((text) => Buffer.from(text, "base64"));
  writeFileSync(join(SITE, name), files[0]);
  if (webp) writeFileSync(join(SITE, name.replace(".", "-800.")), files[1]);
  console.log(`${name} has ${files[0].length} bytes, 800 dots wide ${files[1].length}`);
}
await browser.close();
end("pictures are drawn");
