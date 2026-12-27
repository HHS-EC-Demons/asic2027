// draws stills of our board from its own 3D scene, two for first paint and one for shared links
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { SITE, end, fault, home, launch, open } from "./site.mjs";

// one picture, over is how much more than a visitor sees fits in there
function draw({ w, h, over, lit, type, quality }) {
  const { stage } = document.getElementById("scene"), { renderer, lens, camera, scene } = stage;
  if (!lit) Object.assign(stage, { story: null, reel: null, heard: false, t: 0 });
  Object.assign(stage, { scroll: 0, pose: null });
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  lens.resize(w, h);
  camera.aspect = stage.tall ? w / h : Math.max(1.6, w / h);
  stage.look(0);
  stage.act(0);
  camera.aspect = w / h;
  camera.fov = 360 / Math.PI * Math.atan(Math.tan(camera.fov * Math.PI / 360) * over);
  camera.updateProjectionMatrix();
  lens.render(scene, camera, { focus: stage.far, open: stage.pose.blur / over, shine: 0.55 });
  return stage.canvas.toDataURL(type, quality).split(",")[1];
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
await Promise.all([
  [1280, 800, [["share.jpg", { w: 1200, h: 630, over: 1, lit: true, type: "image/jpeg", quality: 0.86 }],
    ["wide.webp", { w: 1120, h: 860, over: 1.9, lit: false, type: "image/webp", quality: 0.72 }]]],
  [390, 844, [["tall.webp", { w: 680, h: 920, over: 1.15, lit: false, type: "image/webp", quality: 0.72 }]]],
].map(async ([width, height, stills]) => {
  const page = await open(browser, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
  await page.goto(`${home}?device=uart`);
  await page.waitForFunction(() => document.getElementById("scene").stage?.story, null, { timeout: 240000 }).catch(() => fault("no 3D view to draw"));
  for (const [name, how] of stills) {
    const file = Buffer.from(await page.evaluate(draw, how), "base64");
    writeFileSync(join(SITE, name), file);
    console.log(`${name} has ${file.length} bytes`);
  }
}));
await browser.close();
end("stills are drawn");
