// films our front page, our chip page and then our Lab picture by picture, so a slow computer makes a smooth film too
// film.mjs part <n> <of> <file.mp4> makes one part, film.mjs look <folder> <second> ... draws single pictures
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { once } from "node:events";
import { join } from "node:path";
import { HIGH, LINKS, places } from "../web/form.js";
import { between, clamp, ease, shot, shots } from "../web/shots.js";
import { end as over, fault, home, launch, open } from "../web/test/site.mjs";
import { NAMED } from "../web/things.js";

const [W, H] = [1920, 1080], RATE = 60, DIGIT = "7", FINE = Number(process.env.FINE ?? 1.5); // dots drawn for each one of our film, along each side

// at our end a camera dives into a bare part of our golden key
const CHIP = 0, DIVE = 1.2, { wide } = LINKS, [x, z] = places(wide)[CHIP];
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
  // a next page comes up from below over what our camera saw last
  const flat = Object.assign(document.createElement("canvas"), { width: stage.canvas.width, height: stage.canvas.height }), c = flat.getContext("2d");
  const image = (data) => new Promise((done, bad) => Object.assign(new Image(), { onload() { done(this); }, onerror: bad, src: `data:image/png;base64,${data}` }));
  window.rise = async (below, above, k) => {
    c.drawImage(await image(below), 0, 0);
    c.drawImage(await image(above), 0, Math.round(flat.height * (1 - k)), flat.width, flat.height);
    return flat.toDataURL("image/png").split(",")[1];
  };
  // and a next view of our Lab comes from our right, below a bar which stays
  window.aside = async (was, now, top, k) => {
    const [old, next] = await Promise.all([was, now].map(image)), { width, height } = flat, x = Math.round(width * k);
    c.drawImage(old, -x, 0, width, height);
    c.drawImage(next, width - x, 0, width, height);
    c.drawImage(next, 0, 0, next.width, next.height * top, 0, 0, width, height * top);
    return flat.toDataURL("image/png").split(",")[1];
  };
  // and one gold gives way to another
  window.blend = async (was, now, k) => {
    const [old, next] = await Promise.all([was, now].map(image));
    c.globalAlpha = 1;
    c.drawImage(old, 0, 0, flat.width, flat.height);
    c.globalAlpha = k;
    c.drawImage(next, 0, 0, flat.width, flat.height);
    c.globalAlpha = 1;
    return flat.toDataURL("image/png").split(",")[1];
  };
  return SEND + (stage.story.done + 2.4 - 1.2) + REAL + GO + STAY + DOWN + dive.length * dt; // seconds until our chip page comes
}

// our open chip from as near to one golden name as we were to our key, then one named part after another lights up, and somebody touches one
function inside({ rate, fine, way, kind, name, turns, waits, touch, whole, swing }) {
  const { bench } = document.getElementById("scene"), dt = 1 / rate, draw = bench.draw.bind(bench), { tags, follow } = bench, goal = bench.goal.bind(bench);
  const out = way.length * dt, ease = (x) => { const v = Math.min(1, Math.max(0, x)); return v * v * v * (v * (v * 6 - 15) + 10); };
  cancelAnimationFrame(bench.next);
  bench.next = -1; // nothing wakes this page
  bench.most = fine;
  bench.still = { sharp: 1, samples: 4 };
  Object.assign(bench, { calm: false, weak: false, shut: false, spread: 2, night: null, moving: bench.still, pose: null, follow: 1e9, flow: 1, light: 0 });
  bench.budget.next = () => 1;
  bench.fit(bench.still);
  bench.choose(bench.main);
  Object.assign(bench, { hasty: false, tour: -waits, hold: 1e9 });
  tags.time = 99; // all names stand by now
  let s = 0, n = -1;
  bench.goal = () => way[n] ?? goal();
  const step = () => {
    n++;
    if (n === way.length) bench.follow = follow;
    if (s < touch && s + dt >= touch) bench.choose(bench.main, bench.piece(kind));
    bench.turn = swing * ease((s - out) / (whole - out)); // a slow walk around it shows how deep it is
    bench.look(dt);
    bench.act(dt);
    if (s < touch) tags.on.value[name] = Math.min(1, Math.max(0, 1 + (turns - s) / 0.25)); // our golden name turns dark like all others
    s += dt;
  };
  window.film = (to) => {
    while (n < to) step();
    draw();
    return bench.canvas.toDataURL("image/png").split(",")[1];
  };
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
const long = await page.evaluate(direct, { rate: RATE, fine: FINE, dive, key: CHIP }), first = Math.round(long * RATE);

// seconds until our camera is out of gold, until one more name lights up, until somebody touches a part, and until our Lab comes
const OUT = 1.6, TURNS = 1, WAITS = 0.7, TOUCH = 9.4, INSIDE = 13, MIX = 0.35, KIND = "program", SWING = -0.11;
const solid = first + Math.round(INSIDE * RATE); // so many pictures are 3D
let chip = null;
async function inChip(n) {
  if (!chip) {
    chip = await open(browser, W, H, { quiet: /GPU stall|GL Driver Message|KHR_parallel|404/ });
    await chip.goto(`${home}chip/`);
    await chip.waitForFunction(() => document.getElementById("scene").bench?.shut === false, null, { timeout: 240000 }).catch(() => fault("no 3D on our chip page"));
    const { close, key: { a, b, d } } = await chip.evaluate((kind) => { const { stage, tags } = document.getElementById("scene").bench; return { close: stage, key: tags.how.keys.find((key) => key.kind === kind) }; }, KIND);
    const gold = shot([a, 0.37, b + d * 0.37], [0.29 * d, -9, 80], 30, 0, 1), way = Array.from({ length: OUT * RATE }, (_, i) => between(gold, close, ease(i / (OUT * RATE - 1))));
    await chip.evaluate(inside, { rate: RATE, fine: FINE, way, kind: KIND, name: NAMED.indexOf(KIND), turns: TURNS, waits: WAITS, touch: TOUCH, whole: INSIDE, swing: SWING });
  }
  return chip.evaluate((n) => window.film(n), n);
}

// our Lab with a clock chip somebody recorded, drawn a third larger so a small video stays readable
const LARGER = 4 / 3, lab = await open(browser, W / LARGER, H / LARGER, { card: false, deviceScaleFactor: FINE * LARGER, quiet: /404/ });
await lab.addInitScript(() => {
  window.Worker = class extends Worker {
    constructor(url, how) {
      super(url, how);
      if (/\/worker\.js/.test(url)) window.speaker = this; // who runs our chips
      if (!/learnworker/.test(url)) return;
      let tell = null; // who learns tells our page once our film says so
      Object.defineProperty(this, "onmessage", { set: (fn) => (tell = fn) });
      this.addEventListener("message", ({ data }) => (window.lesson = () => tell({ data })));
    }
  };
  const fine = devicePixelRatio * 1.7;
  Object.defineProperty(window, "devicePixelRatio", { get: () => fine }); // our camera comes close to these waves
  const now = performance.now.bind(performance);
  performance.now = () => window.filmed ?? now(); // a glide goes by our film's clock
});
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
const RISE = 0.6, READ = 2.6, SINK = 1, GUESS = 7, TELL = 3, REST = 2.4, CLOSE = name * 1.1, NEAR = name * 0.03;
const soft = (v) => { const c = clamp(v); return c * c * (3 - 2 * c); };
const done = (x) => 0.35 * x / name + 0.65 * ends.reduce((sum, at) => sum + soft((x - at) / NEAR / 2 + 0.5), 0) / ends.length;
const heads = Array.from({ length: GUESS * RATE + 1 }, (_, i) => {
  const want = done(0) + (done(CLOSE) - done(0)) * i / (GUESS * RATE);
  let [low, high] = [0, CLOSE];
  for (let k = 0; k < 30; k++) [low, high] = done((low + high) / 2) < want ? [(low + high) / 2, high] : [low, (low + high) / 2];
  return high;
});
const LABS = READ + SINK + GUESS + TELL + REST;
// then two chips speak a language drawn on the spot, these are seconds for a way back up, a move aside, reading, one key, a text, all messages, a verdict and a first message once more
const UP = 0.8, ASIDE = 0.7, ALONE = 2.4, KEY = 0.15, WRITE = 3.2, TALK = 6, VERDICT = 1.4, AGAIN = 3;
// at last a third chip hears this language from two strangers, for a look at its key, their talk, a program at work, learned lines beside ours, a talk with this chip and an end
const BACK = 1.9, HEAR = 6.6, WORK = 2, LINES = 5.4, SPEAK = 5, LAST = 3.8;
const [press, wrote, said, again, back, hear, work, lines, own, end] = [ALONE, WRITE, TALK, VERDICT, AGAIN, BACK, HEAR, WORK, LINES, SPEAK].reduce((at, s) => [...at, at.at(-1) + s], [UP + ASIDE]).slice(1);
const all = solid + Math.round((LABS + end + LAST) * RATE);
console.log(`${(all / RATE).toFixed(2)} seconds, ${all} pictures, our chip from ${long.toFixed(2)} s on, our Lab from ${(solid / RATE).toFixed(2)} s on, ${ends.length} guesses end, one is left after ${name} of ${whole} ms, ${found}`);

// a picture of our Lab at so many seconds after it came, close enough to see each cross and then all of this run
let span = whole;
async function inLab(at, up = 0) {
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
  }), [head / whole, down * (ease((at - READ) / SINK) - ease(up)), wide / span]);
  span = wide;
  return (await lab.screenshot({ type: "png" })).toString("base64");
}

// ---- a language drawn on the spot ----
const DRAW = 294; // each machine draws one language
const shoot = async () => (await lab.screenshot({ type: "png" })).toString("base64");

// from now on our page hears nothing from both chips until our film tells
function hold(draw) {
  const worker = window.speaker;
  window.said ??= { tell: worker.onmessage };
  window.said.held = [];
  crypto.getRandomValues = (list) => list.fill(draw);
  worker.onmessage = ({ data }) => window.said.held.push(data);
}

// then our page hears each bit on our film's clock, and of a long talk more and more at once, since our page keeps all of it in view
function slowly([began, ended, long]) {
  const { held, tell } = window.said, traces = held.filter((m) => m.trace), lines = traces.flatMap((m) => [...m.trace.wires]);
  const { id, from, clock: end } = traces.at(-1), { frames } = held.find((m) => m.turn).turn, last = frames.at(-1);
  const one = 1.2 * (last.at + last.long - from) / (end - from), ONE = 0.25; // a first message, and which part of our time it gets
  let next = 0, sent = 0;
  window.talk = (at) => {
    const t = Math.min(1, Math.max(0, (at - began) / (ended - began))), now = Math.round(from + (end - from) * (!long ? t : t < ONE ? one * t / ONE : one ** ((1 - t) / (1 - ONE))));
    const due = (m) => m.trace || (m.text ? at >= began - 2.3 : m.turn ? now >= m.turn.end : m.result ? at >= ended + 0.3 : at >= began - 0.5);
    for (; next < held.length && due(held[next]); next++) if (!held[next].trace) tell({ data: held[next] });
    if (at < began || sent === lines.length) return;
    const first = sent;
    while (sent < lines.length && lines[sent] <= now) sent += 2;
    tell({ data: { id, trace: { wires: Uint32Array.from(lines.slice(first, sent)) }, clock: now, from } });
  };
  document.querySelector("#talk-head").max = 1e6;
  return [frames[0].at, last.at + last.long].map((at) => (at - from) / (end - from)); // where a first message lies in this run
}

// our camera looks at all of this page, at our language, at both chips, at all of this page again, at two strangers, at both texts, at our chip in place of chip A and at all once more
const MOVE = 1.1, ways = [[press + 0.3, 1], [wrote - 0.8, 2], [back, 0], [hear + 0.3, 2], [lines + 0.2, 3], [own + 0.3, 2], [end + 0.6, 0]];
const eye = (at) => ways.reduce(([x, y, w], [from, to]) => sights[to].map((v, i) => [x, y, w][i] + (v - [x, y, w][i]) * ease(clamp((at - from) / MOVE))), sights[0]);

// each key starts a talk, which our page hears between two moments
const TALKS = [["draw", press, wrote, said], ["learn", hear, hear + 1.3, work - 0.3, true], ["own", own, own + 1.4, end - 0.3]];
let aside = null, pressed = false, told = 0, reach = null, sights = null;

// presses a key, lets our page hear all of a talk before, and keeps what comes next until our film tells
async function talks(at) {
  for (; told < TALKS.length && at >= TALKS[told][1]; told++) {
    const [key, when, ...how] = TALKS[told];
    if (!pressed) {
      await lab.evaluate(() => window.talk?.(Infinity));
      if (key === "own") await lesson(lines);
      await lab.evaluate(([x, y, w]) => { document.body.style.transform = `scale(${innerWidth / w}) translate(${-x}px, ${-y}px)`; }, eye(when));
      const { x, y, width, height } = await lab.locator(`#talk-${key}`).boundingBox();
      await lab.mouse.move(x + width / 2, y + height / 2);
      await lab.mouse.down();
      pressed = true;
    }
    if (at < when + KEY) return;
    await lab.evaluate(hold, DRAW);
    await lab.mouse.up();
    pressed = false;
    await lab.waitForFunction(() => window.said.held.some((m) => m.result || m.error), null, { timeout: 240000 }).catch(() => fault(`nobody said a word after ${key}`));
    const first = await lab.evaluate(slowly, how);
    reach ??= first;
    await lab.mouse.move(1, 1);
  }
}

// our learner is done long before, but our page hears of it only now
let learned = false;
async function lesson(at) {
  if (at < lines || learned) return;
  learned = true;
  await lab.evaluate((at) => { window.talk(at); window.filmed = 1000 * at; }, at);
  await lab.waitForFunction(() => window.lesson, null, { timeout: 240000 }).catch(() => fault("nobody learned this language"));
  sights[3] = await lab.evaluate(() => {
    window.lesson();
    const { style } = document.body, old = style.transform, wide = innerWidth / innerHeight;
    style.transform = "none";
    const [text, page, hint] = ["#talk-text", "#talk-learned", "#talk-learned .hint"].map((id) => document.querySelector(id).getBoundingClientRect()), width = hint.right - text.left + 40;
    style.transform = old;
    return [text.left - 20, page.bottom + 20 - width / wide, width]; // learned lines are short, so our camera leaves out an empty part on their right
  });
  const says = await lab.textContent("#talk-says");
  if (!/learned your language/.test(says)) fault(`our film's language ends with ${says}`);
}

async function inTalk(at) {
  if (at < UP) return inLab(LABS, at / UP);
  if (!aside) {
    const was = await inLab(LABS, 1);
    await lab.click("[data-view=invent]");
    await lab.waitForFunction(() => /came through/.test(document.querySelector("#talk-says").textContent), null, { timeout: 240000 }).catch(() => fault("our two chips did not end"));
    await lab.mouse.move(1, 1);
    aside = [was, await shoot(), await lab.evaluate(() => document.querySelector("header").getBoundingClientRect().bottom / innerHeight)];
    // left, top and width of each place our camera looks at
    sights = await lab.evaluate(() => {
      const wide = innerWidth / innerHeight, [text, out] = ["#talk-text", "#talk-out"].map((id) => document.querySelector(id).getBoundingClientRect());
      document.documentElement.style.overflow = "hidden";
      document.body.style.transformOrigin = "0 0";
      const both = [out.left - 13, out.top - 10, out.width + 26];
      return [[0, 0, innerWidth], [text.left - 30, text.top - 30, (text.height + 60) * wide], both, both]; // a last one is known once lines are there
    });
  }
  if (at < UP + ASIDE) return page.evaluate(([was, now, top, k]) => window.aside(was, now, top, k), [...aside, 1 - (1 - (at - UP) / ASIDE) ** 4]);
  await talks(at);
  await lesson(at);
  await lab.evaluate(([at, part, x, y, w]) => new Promise((done) => {
    window.filmed = 1000 * at;
    window.talk?.(at);
    document.body.style.transform = `scale(${innerWidth / w}) translate(${-x}px, ${-y}px)`;
    const head = document.querySelector("#talk-head");
    if (part !== null) {
      head.value = part * head.max;
      head.dispatchEvent(new Event("input", { bubbles: true }));
    }
    requestAnimationFrame(() => requestAnimationFrame(done));
  }), [at, at < again || at >= hear ? null : reach[0] + (reach[1] - reach[0]) * clamp((at - again) / AGAIN), ...eye(at)]);
  return shoot();
}

const film = async (n) => (await page.evaluate((n) => window.film(n), n)).picture;
let gold, below, above;
async function picture(n) {
  if (n < first) return film(n);
  if (n < solid) {
    const now = await inChip(n - first), k = (n - first + 1) / RATE / MIX;
    if (k >= 1) return now;
    gold ??= await film(first - 1);
    return page.evaluate(([was, now, k]) => window.blend(was, now, k), [gold, now, ease(k)]);
  }
  const at = (n - solid + 1) / RATE;
  if (at >= LABS) return inTalk(at - LABS);
  if (at >= RISE) return inLab(at);
  below ??= await inChip(solid - first - 1);
  above ??= await inLab(0);
  return page.evaluate(([below, above, k]) => window.rise(below, above, k), [below, above, 1 - (1 - at / RISE) ** 4]);
}
// picture at which one part begins, one of our Lab takes a twentieth of one in 3D
const begins = (part, parts) => {
  const at = (solid + (all - solid) / 20) * part / parts;
  return Math.round(at < solid ? at : solid + (at - solid) * 20);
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
over("filmed");
