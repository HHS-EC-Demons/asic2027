// a visitor draws a number, it runs over four wires and our chip names it
import { context } from "./context.js";
import { Film, open } from "./film.js";
import { PROOF, cover, front, link, pin, print } from "./form.js";
import { post } from "./job.js";
import * as loading from "./loading.js";
import { dots } from "./number.js";
import { COLS, PEN, ROWS, written } from "./pad.js";
import { over } from "./sheet.js";
import { isTall, lens, shots } from "./shots.js";
import { Story, sample } from "./story.js";
import { Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const canvas = $("scene"), form = $("send"), pad = $("pad"), [clear, send] = form.querySelectorAll("button");
const nav = $("more"), proof = $("proof"), links = [...nav.children, ...proof.children], lid = $("lid"), all = [...links, lid];
const parts = [...document.querySelectorAll("section")], last = parts.length - 1;
// where our greeting lies on bare board without 3D, its middle from left to right, then from far to near
const LINE = { wide: [0.4, 7.7, 8.9], tall: [-0.1, 4.5, 5.4] };
const NOT = "Not a single digit number. Press Clear to try again.";
const LEFT = { some: $("left").textContent, none: "No number fits, so all ten drop out" };

// a browser that cannot draw our board, or only without a graphics card, gets a still and none of our 3D files
const gl = context(canvas, true), layout = gl && open(), code = gl && import("./stage.js");
for (const part of [layout, code]) part?.catch(() => {}); // whoever builds our scene hears about this
let stage = null;
let next = null; // newest story, maybe told before our scene was ready
let reel = null; // and what our gates did during it
let source = null; // text of number.s
let drawing = null; // strokes in dots of our pad, bytes our chip gets, null for none, and n grows with each change
let used = true; // an example or a drawing already sent, a next stroke starts over
let line = null; // what a pen is at right now
let before = []; // strokes and used as this pen came down
let soon = 0; // timer until a drawing goes to our chip
let newest = 0; // number of our newest run, older ones say nothing
let reading = 0; // n of its drawing until our chip has read it
let place = 0; // which scene is in the middle of our window
let film = null; // and which one our film shows while it runs
let sent = false; // a visitor pressed Send before our scene was ready
let begun = false; // our page is open

// ---- nothing moves or reacts until our page has all it needs ----
loading.way({ "core.wasm": 1, "die.bin": 3, stage: 3, board: 3, chip: 3, shaders: 1, first: 3, answer: 2, close: 2 });
const { night, scroll: [first] } = shots(isTall(innerWidth / innerHeight));
if (gl) loading.build(night ?? first);
else loading.flat();
history.scrollRestoration = "manual";

const any = (list) => list[Math.floor(Math.random() * list.length)];

// a sender nobody has told our chip about
function hide() {
  const [a, b, c, d] = [0, 1, 2, 3].map((v) => [Math.random(), v]).sort((p, q) => p[0] - q[0]).map((p) => p[1]);
  const kind = new URLSearchParams(location.search).get("device") ?? any(["uart", "i2c", "spi"]);
  if (kind === "uart") return { kind, wire: a, baud: any([460800, 230400, 115200]), inverted: any([true, false]) };
  if (kind === "i2c") return { kind, scl: a, sda: b, khz: any([100, 400]) };
  return { kind, cs: a, sck: b, mosi: c, miso: d, mode: any([0, 1, 2, 3]) };
}

async function run(mine) {
  clearTimeout(soon);
  const trace = new Trace(), id = ++newest;
  let heard = false;
  next = null;
  reading = mine.n;
  document.body.dataset.state = "busy";
  try {
    if (!source) {
      const answer = await fetch("programs/number.s");
      if (!answer.ok) throw new Error();
      source = await answer.text();
    }
  } catch {
    if (id === newest) fail("Program did not load. Check your connection, then press Send again.");
  }
  if (id !== newest || !source) return;
  post({ source, choice: hide(), dots: mine.bytes }, (m) => {
    if (id !== newest) return;
    if (m.error) return fail(m.error);
    if (m.trace) {
      trace.add(m.trace);
      if (!heard && trace.mark !== null && trace.wires.slice(0, 4).some((w) => w.n > 60)) {
        heard = true;
        stage?.hear(sample(trace));
      }
    }
    if (!m.result) return;
    reading = 0;
    next = new Story({ trace, result: m.result, drawing: mine });
    if (!next.found) return fail("Our chip could not read that. Draw a number again, then press Send.");
    if (!next.none && several(mine.strokes)) return fail(NOT); // a few pairs still look like one digit to our chip
    say(next.none ? NOT : `Our chip read ${next.digit}`);
    $("left").textContent = next.none ? LEFT.none : LEFT.some;
    document.body.dataset.state = "read";
    document.body.dataset.right = next.right;
    if (gl) reel = new Film(next, m.result);
    loading.tell("answer");
    stage?.show(next, reel);
  });
}

function say(text) {
  $("answer").textContent = text;
  $("answer").style.setProperty("--em", `${Math.min(80, 390 / Math.sqrt(text.length))}px`); // fills our second screen without 3D
}

function fail(text) {
  reading = 0;
  say(text);
  document.body.dataset.state = "failed";
  loading.tell("answer");
  loading.tell("close");
  stage?.stop();
}

function turn() {
  document.body.classList.toggle("film", film !== null);
  document.body.dataset.scene = film ?? (place === last ? "end" : place);
}

function told(scene) {
  if (scene === film) return;
  film = scene;
  turn();
}

const middle = new IntersectionObserver((seen) => {
  for (const { isIntersecting, target } of seen) if (isIntersecting) place = parts.indexOf(target);
  turn();
}, { rootMargin: "-50% 0px" });
for (const part of parts) middle.observe(part);

// our 3D view draws nothing while all stands still, and any scroll of a few pixels wakes it
const steps = new IntersectionObserver(() => stage?.stir(), { threshold: Array.from({ length: 251 }, (_, i) => i / 250) });
for (const part of parts) steps.observe(part);

const leave = () => stage?.film && stage.stop();

// ---- our real form lies unseen over our 3D sender and our real links over large keys ----
const size = () => [canvas.clientWidth, canvas.clientHeight];
function lay(view, scene = 0) {
  const at = [view, isTall(size()[0] / size()[1]), size()];
  if (!scene) cover(lid, ...at);
  if (scene < 2) pin(form, ...at);
  else scene > 6 ? link(nav, ...at) : link(proof, ...at, PROOF);
}
function settle() {
  const wide = size()[0] / size()[1], tall = isTall(wide), first = shots(tall).scroll[0], view = { ...first, fov: lens(first.fov, wide) };
  if (stage) return;
  lay(view);
  if (!begun) return;
  const title = document.querySelector("h1"), [mid, far, near] = LINE[tall ? "tall" : "wide"], half = (near - far) * title.offsetWidth / title.offsetHeight / 2;
  print($("answer"), view, tall, size());
  title.style.transform = over([title.offsetWidth, title.offsetHeight], front(view, tall, size(), [mid - half, mid + half, far, near]));
}
new ResizeObserver(settle).observe(canvas);

// what a visitor does there, our 3D view shows all of this
const mouse = matchMedia("(hover: hover)");
const wake = () => stage?.stir();
const hot = (el) => el.matches(mouse.matches ? ":hover, :focus-visible" : ":focus-visible");
let held = -1;
const desk = () => ({ on: Boolean(line) || pad.matches(":focus-visible"), warm: [clear, send].map(hot), hot: all.findIndex(hot), held });
for (const name of ["focus", "blur", "pointerenter", "pointerleave"]) for (const el of [pad, clear, send, ...all]) el.addEventListener(name, wake);
for (const el of [clear, send]) el.addEventListener("pointerdown", () => stage?.press(el.textContent));
all.forEach((el, i) => el.addEventListener("pointerdown", () => (held = i)));
lid.addEventListener("click", (e) => stage?.swept && e.preventDefault()); // whoever turned our board by our chip stays here
for (const name of ["pointerup", "pointercancel", "pagehide"]) addEventListener(name, () => (held = -1));

// ---- a drawing ----
function put(strokes) {
  drawing = { strokes, bytes: dots(strokes), n: (drawing?.n ?? 0) + 1 };
  if (document.body.classList.contains("flat")) paint();
}

const example = (digit) => put(written(digit));

const long = (path) => path.reduce((sum, [x, y], i) => sum + (i && Math.hypot(x - path[i - 1][0], y - path[i - 1][1])), 0);

// two tall groups of lines side by side are two digits
function several(strokes) {
  const reach = (paths, k) => [Math.min, Math.max].map((most) => most(...paths.flat().map((p) => p[k])));
  const high = (paths) => reach(paths, 1).reduce((top, low) => low - top), all = high(strokes);
  const groups = [];
  for (const path of [...strokes].sort((a, b) => reach([a], 0)[0] - reach([b], 0)[0])) {
    if (groups.length && reach([path], 0)[0] < reach(groups.at(-1), 0)[1] + all * 0.08) groups.at(-1).push(path);
    else groups.push([path]);
  }
  return groups.filter((paths) => high(paths) > all * 0.65).length > 1;
}

// goes to our chip once a hand rests
function changed(wait = 350) {
  if (document.body.dataset.state === "failed") document.body.dataset.state = "busy";
  stage?.ink(drawing);
  newest++;
  next = null;
  clearTimeout(soon);
  if (drawing.bytes) soon = setTimeout(run, wait, drawing);
}

// a point of our window in dots of our pad, style.css says where this lies on its sheet
function point({ clientX, clientY }) {
  const [x, y] = form.at(clientX, clientY);
  return [[x - pad.offsetLeft, pad.offsetWidth, COLS], [y - pad.offsetTop, pad.offsetHeight, ROWS]].map(([at, all, n]) => Math.min(n, Math.max(0, at / all * n)));
}

pad.addEventListener("pointerdown", (e) => {
  if (line || e.button) return;
  pad.setPointerCapture(e.pointerId);
  leave();
  line = [point(e)];
  before = [drawing.strokes, used];
  put([...used ? [] : drawing.strokes, line]);
  used = false;
  changed();
});
pad.addEventListener("pointermove", (e) => {
  if (!line) return;
  const some = e.getCoalescedEvents?.() ?? [], from = line.length;
  for (const p of (some.length ? some : [e]).map(point)) if (Math.hypot(p[0] - line.at(-1)[0], p[1] - line.at(-1)[1]) > 0.7) line.push(p);
  if (line.length === from) return;
  put(drawing.strokes);
  changed();
});
for (const name of ["pointerup", "pointercancel"]) {
  pad.addEventListener(name, () => {
    if (!line) return;
    if (long(line) < 3) { // a mere touch changes nothing
      put(before[0]);
      used = before[1];
    }
    line = null;
    changed();
  });
}
// whoever gets there by keyboard also gets its scene
pad.addEventListener("focus", () => place && !line && scrollTo(0, 0));
nav.addEventListener("focusin", () => place < last && scrollTo(0, document.documentElement.scrollHeight));
proof.addEventListener("focusin", () => place !== last - 1 && scrollTo(0, stage?.stops.at(-2)));

clear.addEventListener("click", () => {
  put([]);
  used = true;
  changed();
});

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!drawing.bytes) return fail("Draw a number first, then press Send.");
  used = true;
  if (stage) stage.play(drawing);
  else sent = true;
  if (![next?.drawing.n, reading].includes(drawing.n)) run(drawing);
});

// a digit key draws a number too, so nobody needs a pointer
pad.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const name = { Backspace: "Clear", Delete: "Clear", Enter: "Send" }[e.key];
  if (/^\d$/.test(e.key)) {
    leave();
    example(e.key);
    used = true;
    changed(0);
  } else if (name) {
    stage?.press(name);
    (name === "Send" ? send : clear).click();
  }
});
addEventListener("keydown", (e) => e.key === "Escape" && leave());
addEventListener("wheel", leave, { passive: true });
addEventListener("touchmove", (e) => Math.abs(e.touches[0].clientY - (leave.y ?? e.touches[0].clientY)) > 30 && leave(), { passive: true });
addEventListener("touchstart", (e) => (leave.y = e.touches[0].clientY), { passive: true });

// without 3D our pad shows its own ink
function paint() {
  const c = pad.getContext("2d");
  pad.width = pad.offsetWidth * 2;
  pad.height = pad.offsetHeight * 2;
  c.setTransform(pad.width / COLS, 0, 0, pad.height / ROWS, 0, 0);
  Object.assign(c, { lineWidth: PEN * 2, lineCap: "round", lineJoin: "round", strokeStyle: getComputedStyle(pad).color });
  for (const stroke of drawing.strokes) {
    c.beginPath();
    for (const [x, y] of [stroke[0], ...stroke]) c.lineTo(x, y);
    c.stroke();
  }
}

function begin() {
  begun = true;
  document.body.classList.toggle("flat", !stage);
  settle();
  if (stage) pad.width = 0; // our 3D pad shows this ink from now on
  else paint();
  stage?.open(drawing);
  if (sent) stage?.play(drawing);
}

example(any([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]));
run(drawing);
loading.all.then(begin);
try {
  if (!gl) throw new Error("this browser has no WebGL");
  // letters on our board need their font first
  await Promise.race([document.fonts.load("700 40px Saira"), new Promise((go) => setTimeout(go, 2500))]).catch(() => {});
  const { Stage } = await code, made = new Stage(canvas, { gl, calm, told, desk, links: links.map((a) => a.textContent), pin: lay, tell: loading.tell });
  loading.tell("stage");
  await made.start(layout);
  stage = canvas.stage = made;
  document.body.classList.add("live");
  if (next?.found) stage.show(next, reel);
} catch (e) {
  console.warn(`3D view is off, ${e.message}`);
  loading.still();
}
if (begun && stage) begin(); // our page was open before our 3D view was ready
