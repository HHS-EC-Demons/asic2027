// sends drawings through our front page, with 3D and without
import { SAMPLES } from "../number.js";
import { lens, seen as places } from "../shots.js";
import { end, fault, home, launch, loads, measure, open, shoot, start } from "./site.mjs";

const NOT = "Not a single digit number. Press Clear to try again.";
const SCRAWL = [[[0.1, 0.1], [0.45, 0.9], [0.9, 0.05]], [[0.25, 0.15], [0.75, 0.75]], [[0.7, 0.1], [0.3, 0.8]]];

const read = (page) => page.waitForFunction(() => !["busy", undefined].includes(document.body.dataset.state), null, { timeout: 120000 });

// where a drawing lies in our window, since our pad is part of a sheet over our 3D world
const spots = (strokes) => {
  const pad = document.getElementById("pad"), sheet = new DOMMatrix(getComputedStyle(pad.parentElement).transform);
  return strokes.map((stroke) => stroke.map(([x, y]) => {
    const { x: px, y: py, w } = sheet.transformPoint(new DOMPoint(pad.offsetLeft + pad.offsetWidth * (0.2 + x * 0.6), pad.offsetTop + pad.offsetHeight * (0.1 + y * 0.8)));
    return [px / w, py / w];
  }));
};

// draws some lines, by mouse or by finger
async function draw(page, strokes, finger) {
  const touch = finger && await page.context().newCDPSession(page);
  const tell = (type, ...points) => touch.send("Input.dispatchTouchEvent", { type, touchPoints: points.map(([x, y]) => ({ x, y })) });
  const [move, down, up] = finger ? [(at) => tell("touchMove", at), (at) => tell("touchStart", at), () => tell("touchEnd")]
    : [(at) => page.mouse.move(...at), (at) => page.mouse.move(...at).then(() => page.mouse.down()), () => page.mouse.up()];
  for (const [first, ...rest] of await page.evaluate(spots, strokes)) {
    await down(first);
    for (const at of rest) await move(at);
    await up();
  }
}

// draws a first number by key and sends another one as our chip starts to read
const early = ([first, digit]) => new Promise((done) => {
  const pad = document.getElementById("pad"), press = (key) => pad.dispatchEvent(new KeyboardEvent("keydown", { key }));
  new MutationObserver((_, watch) => {
    if (document.body.dataset.state !== "busy") return;
    watch.disconnect();
    if (digit !== first) press(digit);
    press("Enter");
    done(true);
  }).observe(document.body, { attributeFilter: ["data-state"] });
  press(first);
  setTimeout(done, 30000, false);
});

async function send(page, name, digit, how, first) {
  if (how === "early") {
    if (!(await page.evaluate(early, [String(first), String(digit)]))) fault(`${name} never read ${first}`);
  } else if (how === "key") {
    await page.focus("#pad");
    for (const key of [String(digit), "Enter"]) await page.keyboard.press(key);
  } else {
    await draw(page, SAMPLES[digit], how === "finger");
    await page.click("#send button:last-child");
  }
  await read(page).catch(() => fault(`${name} gave no answer`));
  const answer = await page.textContent("#answer");
  if (answer !== `Our chip read ${digit}` || await page.evaluate(() => document.body.dataset.right !== "true")) fault(`${name} said ${answer} for a ${digit}`);
  console.log(`${name}, ${answer} from a ${how}`);
}

// a drawing which is no digit gets no number
async function scrawl(page, name, how) {
  await draw(page, SCRAWL, how === "finger");
  await page.click("#send button:last-child");
  await read(page).catch(() => fault(`${name} gave no answer to a scribble`));
  const answer = await page.textContent("#answer");
  if (answer !== NOT) fault(`${name} said ${answer} for a scribble`);
  console.log(`${name}, ${answer} from a ${how}`);
}

// without 3D all lines lie on our second screen, away from our keys
async function apart(page) {
  const { text, ok } = await page.evaluate(() => {
    const [a, b] = ["answer", "send"].map((id) => document.getElementById(id)), [at, keys] = [a, b].map((el) => el.getBoundingClientRect());
    return { text: a.textContent, ok: at.width > 99 && at.left >= 0 && at.right <= innerWidth && at.top >= 0 && (at.bottom < keys.top || at.left > keys.right) };
  });
  if (!ok) fault(`"${text}" does not lie on our second screen`);
}

// gates of our layout must hold what a visitor sent, bit by bit
async function gates(page, name) {
  const near = () => {
    const { reel, close } = document.getElementById("scene").stage;
    return Boolean(reel.tile && reel.close[close.letter]);
  };
  await page.waitForFunction(near, null, { timeout: 120000 }).catch(() => fault(`${name} has no close look`));
  const [want, got] = await page.evaluate(() => {
    const { reel, story, close: { letter } } = document.getElementById("scene").stage;
    return [story.bytes[letter], reel.close[letter]?.reduce((v, { bit, value }) => v | value << bit, 0)];
  });
  if (got !== want) fault(`${name} gates hold ${got}, not ${want}`);
  console.log(`${name}, eight flip-flops hold ${got}`);
}

// our page rests once one sharp picture is there
const drawn = () => {
  const { stage } = document.getElementById("scene");
  return stage.scroll === scrollY && !stage.dirty && !stage.next && stage.mode === stage.still;
};

// how bright our picture is, and how far our large screen is out
const look = () => {
  const { stage } = document.getElementById("scene"), { lens, scene, camera, far, pose, signs, renderer } = stage, gl = renderer.getContext();
  const [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], dots = new Uint8Array(w * h * 4);
  lens.render(scene, camera, { focus: far, open: pose.blur, shine: 0.55 });
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, dots);
  return { light: dots.reduce((sum, v) => sum + v, 0) / dots.length, large: signs.large.value };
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

// any guess may win, so words of our close look need room beside flip-flops of each, on our die and on top of memories,
// and views tell from where our camera looks at which corners of these words
const room = async () => {
  const { stage } = document.getElementById("scene"), { close, story, reel, homes, lens, die, tall } = stage, bad = [], views = [];
  lens.render = () => {}; // nobody looks, so nothing is drawn
  for (const slot of homes.keys()) {
    close.aim(Object.create(story, { slot: { value: slot } }), reel);
    while (!close.tile) {
      stage.dirty = true;
      await new Promise(requestAnimationFrame);
    }
    const { word: { em, long, fall, shape }, origin: [mx, my], layout: { width, height, blocks } } = close, at = shape.attributes.position;
    const points = Array.from({ length: at.count }, (_, i) => [mx + at.getX(i), my - at.getZ(i), at.getY(i)]);
    const x = Math.min(...points.map((p) => p[0])) + em * 0.15, y = Math.min(...points.map((p) => p[1])) + em * 0.35; // where our last line starts
    if (x < 0 || x + long > width || y < em * 0.2 || y + fall + em * 0.75 > height) bad.push(`${slot} lies off our die, ${[x, y, long, fall, close.seat.span].map(Math.round)}`);
    const inside = ([px, py], { x: bx, y: by, size: [w, h] }) => px > bx / 1000 + 1 && px < bx / 1000 + w - 1 && py > by / 1000 + 1 && py < by / 1000 + h - 1;
    if (points.some((p) => p[2] < 4 && blocks.some((block) => inside(p, block)))) bad.push(`${slot} lies under a memory`);
    views.push([slot, close.shots(tall)[0], [x, x + long].flatMap((u) => [y - em * 0.25, y + fall + em * 0.75].map((v) => die.at(u, v, 5).toArray()))]);
  }
  delete lens.render;
  close.aim(story, reel);
  stage.dirty = true;
  return { bad, views };
};

// each large key is a real link that fits in our window, with nothing over it
const keys = (nav) => [...document.querySelectorAll(`${nav} a`)].map((a) => {
  const { left, right, top, bottom, width, height } = a.getBoundingClientRect(), hit = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
  return left < 0 || top < 0 || right > innerWidth || bottom > innerHeight ? "cut off" : Math.min(width, height) < 44 ? "too small" : hit !== a ? "covered" : "";
});

// a software GPU is slow, so pictures come from still frames
const three = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"), quiet = /GPU stall|GL Driver Message|KHR_parallel_shader_compile/;
// a first visit runs alone, so its files can be counted, and with motion, since our grains take one file more, but no file is held back, as this turns a browser's cache off
const first = await open(three, 1280, 760, { quiet });
await first.goto(`${home}?device=uart`, { waitUntil: "domcontentloaded" });
await first.waitForFunction(() => !document.documentElement.classList.contains("loading"), null, { timeout: 180000 }).catch(() => fault("first visit never opened"));
const { files, bytes } = loads;
console.log(`first visit loads ${files} files with ${bytes} bytes`);
if (files > 13 || bytes > 1.455e6) fault("a first visit loads too much, at most 13 files with 1455000 bytes");
await first.close();
await Promise.all([["wide", 1280, 760, "uart", 7, "mouse"], ["phone", 390, 844, "spi", 4, "finger"]].map(async ([size, width, height, kind, digit, how]) => {
  const page = await open(three, width, height, { reducedMotion: "reduce", hasTouch: how === "finger", quiet });
  await start(page, size, `${home}?device=${kind}`, "core.wasm");
  if (!(await page.evaluate(() => document.getElementById("scene").stage?.story))) fault(`${size} has no 3D view`);
  await read(page);
  await measure(page, `front ${size}`);
  await send(page, `${size} ${kind}`, digit, how);
  if (await page.evaluate(() => scrollY)) fault(`${size} scrolled while a ${how} drew`);
  await page.click("#send button:last-child"); // same drawing once more, and our screen still shows an answer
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
    const nav = { 0: "section:first-child", 7: "#proof", 8: "#more" }[i], wrong = nav ? await page.evaluate(keys, nav) : [];
    if (nav && !wrong.length || wrong.some(Boolean)) fault(`${size} links of ${nav} are ${wrong}`);
  }
  const words = await page.evaluate(() => [document.getElementById("scene").stage.words.reading.text.replaceAll("\n", " "), document.querySelector("section:has(#proof) h2").textContent]);
  if (words[0] !== words[1]) fault(`${size} shows and reads two texts, ${words}`);
  // a keyboard gets to our pad from any scene, and to our links
  await send(page, `${size} from its end`, 3, "key");
  if (await page.evaluate(() => scrollY)) fault(`${size} hides its pad from a keyboard`);
  for (const [nav, at] of [["#proof", 7], ["#more", 8]]) {
    await page.focus(`${nav} a`);
    if (await page.evaluate((top) => Math.abs(scrollY - top) > 2, stops[at])) fault(`${size} hides links of ${nav} from a keyboard`);
  }
  const { bad, views } = await page.evaluate(room);
  for (const one of bad) fault(`${size} word of guess ${one}`);
  for (const [slot, view, corners] of views) {
    const all = corners.map(places({ ...view, fov: lens(view.fov, width / height) }, [width, height]));
    if (all.some(([x, y]) => Math.min(x, y, width - x, height - y) < 8)) fault(`${size} cuts words of guess ${slot}, corners at ${all.map((at) => at.map(Math.round))}`);
  }
  await visit(0);
  await scrawl(page, `${size} ${kind}`, how);
  const left = await page.evaluate(() => [document.getElementById("scene").stage.words.all[4][0].text.replaceAll("\n", " "), document.getElementById("left").textContent]);
  if (left.some((text) => text !== "No number fits, so all ten drop out")) fault(`${size} says of a scribble ${left}`);
  for (const i of [5, 6]) {
    await visit(i);
    await shoot(page, `front-${size}-none-${i}`, false);
  }
  const before = await visit(0);
  await page.evaluate(forget);
  const light = [before, await visit(0)].map((a) => a.light.toFixed(1)), lid = await page.evaluate(late), { large } = await visit(2);
  if (Math.abs(light[0] - light[1]) > 1) fault(`${size} came back with light ${light[1]}, not ${light[0]}`);
  if (lid !== 0) fault(`${size} threw its lid to ${lid}`);
  if (seen[2].large < 1 || large < 1) fault(`${size} hides its large screen`);
  await page.close();
}));
await three.close();

// a computer without a graphics card gets no 3D, and still sends and reads drawings
const plain = await launch("--disable-gpu", "--enable-unsafe-swiftshader");
const page = await open(plain, 390, 844, { card: false, quiet: /WebGL|3D view is off|GPU stall|GL Driver Message/ });
for (const [kind, digit] of [["uart", 0], ["i2c", 5], ["spi", 8]]) {
  await page.goto(`${home}?device=${kind}`);
  await page.waitForSelector("body.flat", { timeout: 60000 }).catch(() => fault("page without 3D has no plain look"));
  await read(page);
  await send(page, `plain ${kind}`, digit, "mouse");
  await send(page, `plain ${kind}`, 6, "early", 6);
  await send(page, `plain ${kind}`, 2, "early", 9);
}
await apart(page);
if (await page.evaluate(() => performance.getEntriesByType("resource").some((r) => /stage|die\.bin/.test(r.name)))) fault("plain front loads 3D files");
await measure(page, "plain front");
await shoot(page, "front-plain");
await page.click("#send button");
await page.click("#send button:last-child");
const hint = await page.textContent("#answer");
if (hint !== "Draw a number first, then press Send.") fault(`empty pad said ${hint}`);
await apart(page);
await scrawl(page, "plain", "mouse");
await apart(page);

// two digits side by side are no single digit, and a mere touch changes nothing
const pad = await page.locator("#pad").boundingBox(), pen = async (...path) => {
  for (const [i, [x, y]] of path.entries()) {
    await page.mouse.move(pad.x + pad.width * x, pad.y + pad.height * y, { steps: 5 });
    if (!i) await page.mouse.down();
  }
  await page.mouse.up();
};
const ink = () => page.evaluate(() => document.getElementById("pad").toDataURL());
await page.click("#send button");
await pen([0.3, 0.2], [0.3, 0.8]);
const one = await ink();
await pen([0.8, 0.3]);
if (await ink() !== one) fault("a touch leaves a dot");
await pen([0.7, 0.2], [0.7, 0.8]);
const said = (text) => document.getElementById("answer").textContent === text;
await page.waitForFunction(said, NOT, { timeout: 20000 }).catch(async () => fault(`two digits gave ${await page.textContent("#answer")}`));
await plain.close();
end("front page works");
