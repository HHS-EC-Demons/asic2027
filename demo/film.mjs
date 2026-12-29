// films our front page and then our Lab picture by picture, so a slow computer makes a smooth film too
// film.mjs part <n> <of> <file.mp4> makes one part, film.mjs look <folder> <second> ... draws single pictures
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { once } from "node:events";
import { join } from "node:path";
import { HIGH, LINKS, places } from "../web/form.js";
import { between, clamp, ease, shot, shots } from "../web/shots.js";
import { end, fault, home, launch, open } from "../web/test/site.mjs";

const [W, H] = [1920, 1080], RATE = 60, DIGIT = "7", FINE = Number(process.env.FINE ?? 1.5); // dots drawn for each one of our film, along each side

// at our end a camera dives into a bare part of our Lab key
const LAB = 1, DIVE = 1.2, { wide } = LINKS, [x, z] = places(wide, 4)[LAB];
const bare = shot([x, HIGH, z + wide.d * 0.37], [0.5, -9, 80], 30, 0, 0);
const dive = Array.from({ length: DIVE * RATE }, (_, i) => between(shots(false).end, bare, ease(i / (DIVE * RATE - 1))));

// our page's own clock stands still from here on, and each call of window.film goes on by one picture
function direct({ rate, fine, dive, key }) {
  const { stage } = document.getElementById("scene"), dt = 1 / rate, { stops } = stage, [SEE, TRUE, END] = [6, 7, 8].map((i) => stops[i]);
  const draw = stage.draw.bind(stage), ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * v * (v * (v * 6 - 15) + 10); };
  cancelAnimationFrame(stage.next);
  stage.next = -1; // nothing wakes our page
  stage.most = fine; // a computer without a graphics card would draw fewer
  stage.still = { sharp: 1, samples: 4 };
  Object.assign(stage, { calm: false, weak: false, shut: false, spread: 0, t: 0, scroll: 0, waits: true, film: false, moving: stage.still, pose: null });
  stage.close.calm = false;
  stage.budget.next = () => 1; // all dots in each picture
  stage.fit(stage.still);
  stage.look(0);
  stage.act(9); // lid and words are where they belong before any light spreads
  const SEND = 4.3, GO = 1.9, REAL = 8, STAY = 3.2, DOWN = 0.12; // seconds until Send goes down, for a move, a real board, our last view and one key
  const goal = stage.goal.bind(stage), desk = { on: false, warm: [false, false], hot: -1, held: -1 };
  let deep = -1; // which picture of our dive comes
  stage.goal = () => dive[Math.min(deep, dive.length - 1)] ?? goal();
  stage.desk = () => desk;
  let s = 0, over = null; // where our film is, and when our answer has been read
  const step = () => {
    if (s < SEND && s + dt >= SEND) {
      stage.press("Send");
      stage.play(stage.drawing);
      stage.scroll = SEE; // our camera stays with our answer after that
    }
    if (over === null && s > SEND + 1 && !stage.film) over = s;
    if (over !== null) {
      const at = s - over;
      stage.scroll = at < REAL ? SEE + (TRUE - SEE) * ease(at / GO) : TRUE + (END - TRUE) * ease((at - REAL) / GO);
      if (at >= REAL + GO + STAY) desk.held = desk.hot = key;
      if (at >= REAL + GO + STAY + DOWN) deep++;
    }
    if (stage.spread < 2) stage.spread += dt;
    else stage.pass(dt);
    stage.flow = 1;
    stage.idle = 0;
    stage.step(dt);
    s += dt;
  };
  // on to picture n, which alone gets drawn
  let n = -1;
  window.film = (to) => {
    stage.draw = () => {};
    while (n < to - 1) { step(); n++; }
    stage.draw = draw;
    step();
    n++;
    return { picture: stage.canvas.toDataURL("image/png").split(",")[1], over };
  };
  // our Lab comes up from below over what our camera saw last
  const flat = Object.assign(document.createElement("canvas"), { width: stage.canvas.width, height: stage.canvas.height }), c = flat.getContext("2d");
  const image = (data) => new Promise((done, bad) => Object.assign(new Image(), { onload() { done(this); }, onerror: bad, src: `data:image/png;base64,${data}` }));
  window.rise = async (below, above, k) => {
    c.drawImage(await image(below), 0, 0);
    c.drawImage(await image(above), 0, Math.round(flat.height * (1 - k)), flat.width, flat.height);
    return flat.toDataURL("image/png").split(",")[1];
  };
  return SEND + (stage.story.done + 2.4 - 1.2) + REAL + GO + STAY + DOWN + dive.length * dt; // seconds until our Lab comes
}

const browser = await launch("--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist");
const page = await open(browser, W, H, { quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
await page.goto(`${home}?device=uart`);
const live = () => document.getElementById("scene").stage?.shut === false;
await page.waitForFunction(live, null, { timeout: 240000 }).catch(() => fault("no 3D view"));
await page.locator("#pad").focus();
await page.keyboard.press(DIGIT);
await page.locator("#pad").blur(); // so a hand draws this number in our film
const ready = () => { const { story, reel, drawing } = document.getElementById("scene").stage; return story?.drawing.n === drawing.n && reel?.n > (story.whole - story.first) * 60; };
await page.waitForFunction(ready, null, { timeout: 240000 }).catch(() => fault("our chip gave no answer"));
const long = await page.evaluate(direct, { rate: RATE, fine: FINE, dive, key: LAB }), first = Math.round(long * RATE);

// our Lab with a clock chip somebody recorded, drawn a third larger so a small video stays readable
const LARGER = 4 / 3, lab = await open(browser, W / LARGER, H / LARGER, { card: false, deviceScaleFactor: FINE * LARGER, quiet: /404/ });
await lab.goto(`${home}lab.html#kind=clock&scl=2&sda=0`);
await lab.waitForFunction(() => document.querySelector("#run").textContent === "Run" && document.querySelector("#verdict").textContent && !document.documentElement.classList.contains("loading"), null, { timeout: 240000 })
  .catch(() => fault("our Lab did not end"));
const { found, name, whole, ends, down } = await lab.evaluate(() => {
  const [verdict, head, time] = ["#verdict", "#head", "#time"].map((id) => document.querySelector(id)), ms = (el) => parseFloat(el.textContent);
  head.max = 1e6; // finer steps than a hand needs
  document.body.style.paddingBottom = "50vh"; // so bytes which come in later never move our view
  return {
    found: verdict.textContent, whole: ms(time), name: ms(document.querySelector("#log .won span")),
    ends: [...document.querySelectorAll("#log button:not(.won) span:first-child")].map(ms),
    down: verdict.getBoundingClientRect().top - 28,
  };
});
if (!/found/.test(found)) fault(`our Lab says ${found}`);
// a time cursor goes slower where guesses end, so each cross gets its moment, and rushes on once one guess is left
const RISE = 0.6, READ = 2.6, SINK = 1, GUESS = 7, TELL = 3, REST = 4.4, CLOSE = name * 1.1, NEAR = name * 0.03;
const soft = (v) => { const c = clamp(v); return c * c * (3 - 2 * c); };
const done = (x) => 0.35 * x / name + 0.65 * ends.reduce((sum, at) => sum + soft((x - at) / NEAR / 2 + 0.5), 0) / ends.length;
const heads = Array.from({ length: GUESS * RATE + 1 }, (_, i) => {
  const want = done(0) + (done(CLOSE) - done(0)) * i / (GUESS * RATE);
  let [low, high] = [0, CLOSE];
  for (let k = 0; k < 30; k++) [low, high] = done((low + high) / 2) < want ? [(low + high) / 2, high] : [low, (low + high) / 2];
  return high;
});
const all = first + Math.round((READ + SINK + GUESS + TELL + REST) * RATE);
console.log(`${(all / RATE).toFixed(2)} seconds, ${all} pictures, our Lab from ${long.toFixed(2)} s on, ${ends.length} guesses end, one is left after ${name} of ${whole} ms, ${found}`);

// a picture of our Lab at so many seconds after it came, close enough to see each cross and then all of this run
let span = whole;
async function inLab(at) {
  const guess = at - READ - SINK, tell = guess - GUESS, late = ease(tell / TELL);
  const head = tell > 0 ? CLOSE + (whole - CLOSE) * late : heads[Math.round(clamp(guess / GUESS) * GUESS * RATE)];
  const wide = Math.min(whole, Math.max(head * 1.04, tell > 0 ? CLOSE * (whole / CLOSE) ** ease(tell / 1.6) : whole * (CLOSE / whole) ** ease((at - READ) / SINK)));
  await lab.evaluate(([part, y, by]) => new Promise((done) => {
    const head = document.querySelector("#head"), waves = document.querySelector("#race canvas");
    scrollTo(0, y);
    const { left, top } = waves.getBoundingClientRect(); // a pinch at its left edge
    waves.dispatchEvent(new WheelEvent("wheel", { ctrlKey: true, deltaY: 100 * Math.log2(by), clientX: left, clientY: top + 9, bubbles: true, cancelable: true }));
    head.value = part * head.max;
    head.dispatchEvent(new Event("input", { bubbles: true }));
    requestAnimationFrame(() => requestAnimationFrame(done));
  }), [head / whole, down * ease((at - READ) / SINK), wide / span]);
  span = wide;
  return (await lab.screenshot({ type: "png" })).toString("base64");
}

const film = async (n) => (await page.evaluate((n) => window.film(n), n)).picture;
let below, above;
async function picture(n) {
  if (n < first) return film(n);
  const at = (n - first + 1) / RATE;
  if (at >= RISE) return inLab(at);
  below ??= await film(first - 1);
  above ??= await inLab(0);
  return page.evaluate(([below, above, k]) => window.rise(below, above, k), [below, above, 1 - (1 - at / RISE) ** 4]);
}
// picture at which one part begins, one of our Lab takes a twentieth of one in 3D
const begins = (part, parts) => {
  const at = (first + (all - first) / 20) * part / parts;
  return Math.round(at < first ? at : first + (at - first) * 20);
};

const [way, ...rest] = process.argv.slice(2);
if (way === "look") {
  const [folder, ...at] = rest;
  mkdirSync(folder, { recursive: true });
  for (const s of at.length ? at.map(Number) : Array.from({ length: Math.ceil(all / RATE) }, (_, i) => i))
    writeFileSync(join(folder, `${s.toFixed(2).padStart(5, "0")}.png`), Buffer.from(await picture(Math.min(all - 1, Math.round(s * RATE))), "base64"));
} else {
  const [part, parts, file] = [Number(rest[0]), Number(rest[1]), rest[2]], from = begins(part, parts), to = begins(part + 1, parts);
  const made = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "png", "-framerate", RATE, "-i", "-", "-c:v", "libx264", "-crf", "8", "-preset", "fast",
    "-pix_fmt", "yuv420p", "-vf", `scale=${W}:${H}:flags=lanczos:out_color_matrix=bt709:out_range=tv`, "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", file].map(String), { stdio: ["pipe", "inherit", "inherit"] });
  const start = Date.now();
  for (let n = from; n < to; n++) {
    if (!made.stdin.write(Buffer.from(await picture(n), "base64"))) await once(made.stdin, "drain");
    if ((n - from) % 30 === 29) console.log(`picture ${n + 1 - from} of ${to - from}, ${((Date.now() - start) / 1000 / (n + 1 - from)).toFixed(2)} s each`);
  }
  made.stdin.end();
  const [bad] = await once(made, "close");
  if (bad) fault(`ffmpeg ended with ${bad}`);
}
await browser.close();
end("filmed");
