// draws stills of both our boards from their own 3D scenes, two of each for browsers without 3D, two for our loading screen and one for shared links
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SITE, dusk, end, fault, home, launch, open } from "./site.mjs";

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

// our board before light spreads from its die, in three strips below each other, one without any lamp on, one with only what light changes, and a small gray one
// which tells how high each place is, base.css lays two of these over each other while a page loads and grains.js builds our board from all three,
// x, y, w and h are parts of a window's height from its middle on
function night({ x, y, w, h, wide, high, dots, top, type, quality }) {
  const { stage, bench } = document.getElementById("scene"), room = stage ?? bench, { renderer, lens, camera, canvas } = room;
  renderer.setPixelRatio(dots);
  renderer.setSize(wide, high, false);
  lens.resize(canvas.width, canvas.height);
  Object.assign(room, { pose: null, part: 1 });
  camera.aspect = wide / high;
  room.look(0);
  const one = high * dots, size = [Math.round(w * one), Math.round(h * one)], sheet = (high) => {
    const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    [pen.canvas.width, pen.canvas.height] = [size[0], high];
    return pen;
  };
  const seen = () => {
    const pen = sheet(size[1]);
    pen.drawImage(canvas, Math.round(canvas.width / 2 + x * one), Math.round(canvas.height / 2 + y * one), ...size, 0, 0, ...size);
    return pen.getImageData(0, 0, ...size);
  };
  const [off, on] = [0, 1].map((power) => {
    room.power = power;
    room.act(0);
    room.draw();
    return seen();
  });
  // our lens knows where each dot lies, a lamp lies flat on our board, so it moves as one, and heights get soft, so no edge tears once a camera moves
  const { final: { vertexShader, fragmentShader, uniforms } } = lens, deep = new lens.final.constructor({ glslVersion: "300 es", vertexShader, depthTest: false, depthWrite: false });
  deep.uniforms = uniforms;
  deep.fragmentShader = fragmentShader.replace(/void main\(\)[^]*/, `void main() {
    vec3 p = place(at, texture(depth, at).r * 2.0 - 1.0);
    ink = vec4(vec3(abs(p.x) < 4.5 && abs(p.z - 6.0) < 0.5 ? 0.0 : sqrt(max(p.y - 0.004, 0.0) / ${top.toFixed(1)})), 1.0);
  }`);
  lens.pass(deep, null);
  const third = size.map((n) => Math.ceil(n / 3)), uneven = sheet(size[1]), soft = sheet(size[1]);
  uneven.putImageData(seen(), 0, 0);
  soft.filter = `blur(${one / 270}px)`;
  soft.drawImage(uneven.canvas, 0, 0);
  const heights = soft.getImageData(0, 0, ...size);
  const spots = sheet(size[1]), wider = sheet(size[1]), all = sheet(size[1] * 2 + third[1]), mark = spots.createImageData(...size), low = spots.createImageData(...third);
  for (let i = 0; i < mark.data.length; i += 4) mark.data[i + 3] = [0, 1, 2].some((k) => Math.abs(on.data[i + k] - off.data[i + k]) > 5) ? 255 : 0;
  spots.putImageData(mark, 0, 0);
  wider.filter = `blur(${one / 150}px)`;
  wider.drawImage(spots.canvas, 0, 0);
  const near = wider.getImageData(0, 0, ...size).data;
  for (let i = 3; i < near.length; i += 4) on.data[i] = near[i] > 40 ? 255 : 0;
  for (let j = 0, i = 0; j < third[1]; j++) for (let k = 0; k < third[0]; k++, i += 4) {
    const from = (Math.min(j * 3 + 1, size[1] - 1) * size[0] + Math.min(k * 3 + 1, size[0] - 1)) * 4;
    low.data.set(heights.data.subarray(from, from + 4), i);
  }
  for (const [i, part] of [off, on, low].entries()) all.putImageData(part, 0, size[1] * i);
  return all.canvas.toDataURL(type, quality).split(",")[1];
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const board = { url: `${home}?device=uart`, ready: () => document.getElementById("scene").stage?.shut === false && document.body.dataset.state === "read" };
const chip = { url: `${home}chip/`, ready: () => document.getElementById("scene").bench?.shut === false };
const webp = { type: "image/webp", quality: 0.72 }, jpeg = { type: "image/jpeg", quality: 0.86 };
const wide = { x: -0.5, y: -0.3, w: 1.15, h: 0.66, wide: 1440, high: 900, dots: 1.5, top: 2, ...webp, quality: 0.64 }, tall = { x: -0.36, y: -0.3, w: 0.78, h: 0.53, wide: 800, high: 1000, dots: 1.5, top: 2, ...webp, quality: 0.64 }; // base.css has these numbers too
await Promise.all([
  [board, 1280, 800, [["share.jpg", { w: 1200, h: 630, over: 1, lit: true, ...jpeg }], ["wide.webp", { w: 1120, h: 860, over: 1.9, ...webp }], ["night-wide.webp", wide]]],
  [board, 390, 844, [["tall.webp", { w: 680, h: 920, over: 1.15, ...webp }], ["night-tall.webp", tall]]],
  [chip, 1280, 800, [["chip.jpg", { w: 1200, h: 630, over: 1, lit: true, ...jpeg }], ["chip-wide.webp", { w: 1600, h: 840, over: 1.2, ...webp }], ["night-chip-wide.webp", wide]]],
  [chip, 390, 844, [["chip-tall.webp", { w: 766, h: 1152, over: 1.3, ...webp }], ["night-chip-tall.webp", tall]]],
].map(async ([{ url, ready }, width, height, stills]) => {
  const page = await open(browser, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel/ });
  await page.route("**/*.webp", (route) => route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg"/>' })); // a slow page opens over a still, which comes only now
  await page.goto(url);
  await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault(`no 3D view at ${url}`));
  for (const [name, how] of stills) {
    if (how.dots) await page.evaluate(dusk);
    const file = Buffer.from(await page.evaluate(how.dots ? night : draw, how), "base64");
    writeFileSync(join(SITE, name), file);
    console.log(`${name} has ${file.length} bytes`);
  }
}));

// our mark as dots, for browsers which take no svg, and on green for a phone's home screen
const mark = readFileSync(new URL("../icon.svg", import.meta.url), "utf8");
for (const [name, size, part, ground] of [["icon.png", 96, "100%", "none"], ["touch.png", 180, "80%", "linear-gradient(#1b7347, #0a2f1e)"]]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(`<style>body { display: grid; place-items: center; height: 100vh; margin: 0; background: ${ground}; } svg { width: ${part}; }</style>${mark}`);
  writeFileSync(join(SITE, name), await page.screenshot({ omitBackground: true }));
}
await browser.close();
end("stills are drawn");
