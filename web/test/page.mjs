// sends messages through our front page, with 3D and without
import { end, fault, home, launch, loads, measure, open, shoot, start } from "./site.mjs";

const read = (page) => page.waitForFunction(() => !["busy", undefined].includes(document.body.dataset.state), null, { timeout: 120000 });

// types a first message and sends another at the moment our chip starts to read
const early = ([first, text]) => new Promise((done) => {
  const field = document.getElementById("message");
  const type = (letters) => {
    field.value = letters;
    field.dispatchEvent(new InputEvent("input", { data: letters }));
  };
  new MutationObserver((_, watch) => {
    if (document.body.dataset.state !== "busy") return;
    watch.disconnect();
    if (text !== first) type(text);
    document.querySelector("#send button").click();
    done(true);
  }).observe(document.body, { attributeFilter: ["data-state"] });
  type(first);
  setTimeout(done, 30000, false);
});

async function send(page, name, text, first) {
  if (!first) {
    await page.fill("#message", text);
    await page.click("#send button");
  } else if (!(await page.evaluate(early, [first, text]))) fault(`${name} never read ${first}`);
  await read(page).catch(() => fault(`${name} gave no answer`));
  const answer = await page.textContent("#answer");
  if (await page.evaluate(() => document.body.dataset.state !== "read" || document.body.dataset.right !== "true")) fault(`${name} said ${answer}`);
  console.log(`${name}, ${answer}`);
}

// gates of our layout must hold what a visitor sent, bit by bit
async function gates(page, name) {
  const near = () => {
    const { reel } = document.getElementById("scene").stage;
    return Boolean(reel.tile && reel.close[0]);
  };
  await page.waitForFunction(near, null, { timeout: 120000 }).catch(() => fault(`${name} has no close look`));
  const [want, got] = await page.evaluate(() => {
    const { reel, story } = document.getElementById("scene").stage;
    return [story.bytes[0], reel.close[0]?.reduce((v, { bit, value }) => v | value << bit, 0)];
  });
  if (got !== want) fault(`${name} gates hold ${got}, not ${want}`);
  console.log(`${name}, eight flip-flops hold ${got}`);
}

// our page rests once one sharp picture is there
const drawn = () => {
  const { stage } = document.getElementById("scene");
  return stage.scroll === scrollY && !stage.dirty && !stage.next && stage.mode === stage.still;
};

// how bright our picture is, and how far question screens are open
const look = () => {
  const { stage } = document.getElementById("scene"), { lens, scene, camera, far, pose, signs, renderer } = stage, gl = renderer.getContext();
  const [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
  lens.render(scene, camera, { focus: far, open: pose.blur, shine: 0.55 });
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
  return { light: dots.reduce((sum, v) => sum + v, 0) / dots.length, signs: signs.open.value };
};

// takes our graphics memory away and gives it back, as a phone does while a page rests, and like Safari then draws 2D only in main memory
const forget = async () => {
  const memory = document.getElementById("scene").stage.renderer.getContext().getExtension("WEBGL_lose_context"), old = HTMLCanvasElement.prototype.getContext;
  memory.loseContext();
  await new Promise((go) => setTimeout(go, 300));
  HTMLCanvasElement.prototype.getContext = function (kind, how) {
    const c = old.call(this, kind, how);
    if (kind !== "2d" || how?.willReadFrequently) return c;
    c.clip(new Path2D());
    c.getImageData = () => { throw new DOMException("The object is in an invalid state.", "InvalidStateError"); };
    return c;
  };
  memory.restoreContext();
  await new Promise((go) => setTimeout(go, 300));
};

// where our lid is after a frame whose time lies before our start, as on a busy computer
const late = () => {
  const { stage } = document.getElementById("scene"), next = window.requestAnimationFrame;
  window.requestAnimationFrame = () => 0;
  stage.calm = false;
  stage.frame(stage.last - 3000);
  window.requestAnimationFrame = next;
  Object.assign(stage, { calm: true, dirty: true });
  return stage.lid;
};

// any guess may win, so our last word needs room beside flip-flops of each, on our die and on top of memories
const room = async () => {
  const { stage } = document.getElementById("scene"), { close, story, reel, homes, lens } = stage, bad = [];
  lens.render = () => {}; // nobody looks, so nothing is drawn
  for (const slot of homes.keys()) {
    close.aim(Object.create(story, { slot: { value: slot } }), reel);
    while (!close.tile) {
      stage.dirty = true;
      await new Promise(requestAnimationFrame);
    }
    const { word: { em, long, shape }, origin: [mx, my], layout: { width, height, blocks } } = close, at = shape.attributes.position;
    const points = Array.from({ length: at.count }, (_, i) => [mx + at.getX(i), my - at.getZ(i), at.getY(i)]);
    const x = Math.min(...points.map((p) => p[0])) + em * 0.15, y = Math.min(...points.map((p) => p[1])) + em * 0.35; // where our line starts
    if (x < 0 || x + long > width || y < em * 0.2 || y + em * 0.75 > height) bad.push(`${slot} lies off our die`);
    const inside = ([px, py], { x: bx, y: by, size: [w, h] }) => px > bx / 1000 + 1 && px < bx / 1000 + w - 1 && py > by / 1000 + 1 && py < by / 1000 + h - 1;
    if (points.some((p) => p[2] < 4 && blocks.some((block) => inside(p, block)))) bad.push(`${slot} lies under a memory`);
  }
  delete lens.render;
  close.aim(story, reel);
  stage.dirty = true;
  return bad;
};

// a software GPU is slow, so pictures come from still frames
const three = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
let counted; // a first visit runs alone, so its files can be counted
const alone = new Promise((done) => (counted = done));
await Promise.all([["wide", 1280, 760, "uart"], ["phone", 390, 844, "spi"]].map(async ([size, width, height, kind]) => {
  const page = await open(three, width, height, { reducedMotion: "reduce", quiet: /GPU stall|GL Driver Message|KHR_parallel_shader_compile/ });
  if (size === "phone") await alone;
  await start(page, size, `${home}?device=${kind}`, "core.wasm");
  if (!(await page.evaluate(() => document.getElementById("scene").stage?.story))) fault(`${size} has no 3D view`);
  if (size === "wide") {
    const { files, bytes } = loads;
    console.log(`first visit loads ${files} files with ${bytes} bytes`);
    if (files > 12 || bytes > 1.4e6) fault("a first visit loads too much, at most 12 files with 1400000 bytes");
    counted();
  }
  await read(page);
  await measure(page, `front ${size}`);
  await send(page, `${size} ${kind}`, "meet me at noon");
  await page.click("#send button"); // same words once more, and our screen still shows an answer
  if (await page.evaluate(() => { const { t, story } = document.getElementById("scene").stage; return !story || t < story.done; })) fault(`${size} lost its answer`);
  await gates(page, `${size} ${kind}`);
  const stops = await page.evaluate(() => document.getElementById("scene").stage.stops), seen = [];
  const visit = async (i) => {
    await page.evaluate((top) => scrollTo(0, top), stops[i]);
    await page.waitForFunction(drawn, null, { timeout: 120000 }).catch(() => fault(`${size} never drew scene ${i}`));
    return page.evaluate(look);
  };
  for (const i of stops.keys()) {
    seen.push(await visit(i));
    await shoot(page, `front-${size}-${i}`, false);
  }
  // our page ends with our whole board, and our form works there too
  await send(page, `${size} at its end`, "one more");
  if (await page.evaluate(() => scrollY < innerHeight)) fault(`${size} left its end for a message`);
  for (const bad of await page.evaluate(room)) fault(`${size} word of guess ${bad}`);
  const before = await visit(0);
  await page.evaluate(forget);
  const light = [before, await visit(0)].map((a) => a.light.toFixed(1)), lid = await page.evaluate(late), { signs } = await visit(2);
  if (Math.abs(light[0] - light[1]) > 1) fault(`${size} came back with light ${light[1]}, not ${light[0]}`);
  if (lid !== 0) fault(`${size} threw its lid to ${lid}`);
  if (seen[2].signs < 1 || signs < 1) fault(`${size} hides its question screens`);
  await page.close();
}));
await three.close();

// a browser without 3D still sends and reads messages
const plain = await launch("--disable-gpu", "--disable-3d-apis");
const page = await open(plain, 390, 844, { quiet: /WebGL|3D view is off/ });
for (const kind of ["uart", "i2c", "spi"]) {
  await page.goto(`${home}?device=${kind}`);
  await page.waitForSelector("body.flat", { timeout: 60000 }).catch(() => fault("page without 3D has no plain look"));
  await read(page);
  await send(page, `plain ${kind}`, "hello world");
  await send(page, `plain ${kind}`, "ok", "ok");
  await send(page, `plain ${kind}`, "12 guesses listen, 1 wins", "hi");
}
await measure(page, "plain front");
await shoot(page, "front-plain");
await page.fill("#message", "   ");
await page.click("#send button");
const hint = await page.$eval("#message", (el) => el.validationMessage);
if (!hint.startsWith("Type a few plain letters")) fault(`empty message said ${hint}`);
await plain.close();
end("front page works");
