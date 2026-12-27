// our real layout as a map, from a whole chip down to single transistors, drawn only while something changes
import { Budget, measure } from "./budget.js";
import { load } from "./load.js";
import * as loading from "./loading.js";
import { photo } from "./photo.js";
import { THICK } from "./shaders.js";
import { Silicon } from "./silicon.js";
import { Touch } from "./touch.js";
import { NONE } from "./unpack.js";
import { View } from "./view.js";

const $ = (id) => document.getElementById(id);
const canvas = $("map"), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
// a browser picks our graphics card, since a stronger one often has to hand each picture over to a weaker one,
// and an opaque canvas without depth of its own costs a weak card less
const gl = canvas.getContext("webgl2", { alpha: false, depth: false, stencil: false, antialias: false });
const REST = 0.12; // seconds without a change until one sharp picture stays
const RUN = 0.4, FIRST = 1; // seconds until light has gone through a whole net, and through a first one nobody touched
const GONE = 0.12; // and until it is dark again
// milliseconds a plain picture takes on a good computer, on one that still moves well, and on one without a graphics card
const STRONG = 2, FAIR = 8, POOR = 60;
const LEAST = 4.5, TAP = 8; // a finger that moved less dots than this meant one place

const DOTS = 8e6; // most dots of one picture, a very large screen gets fewer for each of its own
const LONG = 1724, DEEP = 711; // micrometres of our chip, for a bar beside it before our layout is here

// a picture of our whole chip has this many dots across, and a phone needs fewer
const ACROSS = gl && Math.min(Math.min(screen.width, screen.height) < 600 ? 2048 : 4096, gl.getParameter(gl.MAX_TEXTURE_SIZE));

const best = () => Math.min(2, devicePixelRatio, Math.sqrt(DOTS / Math.max(1, canvas.clientWidth * canvas.clientHeight)));
let moving = { sharp: 1, samples: 0 }, still = { samples: 4 }, budget = new Budget();
let data, view, silicon, hand, next = 0, last = 0, quiet = 0, kept = false, now = null, begun = false;
const fingers = new Map(); // where each finger or mouse button holds our chip

function fail(text) {
  $("answer").textContent = text;
  loading.open();
}

// ---- a bar on our gold plate, and nothing reacts until all is here ----
loading.way({ "die.bin": 3, sorted: 3, shapes: 2, photo: 2, shaders: 2 });
const slot = new ResizeObserver(() => {
  const { clientWidth: w, clientHeight: h } = canvas, home = new View(LONG, DEEP, true);
  home.size(w, h);
  home.look();
  const ends = home.tall ? [[-70, DEEP], [-70, 0], [-110, 0], [-110, DEEP]] : [[0, -70], [LONG, -70], [LONG, -105], [0, -105]];
  loading.lay(ends.map(([x, y]) => home.cast(x, y, -THICK)).map(([px, py]) => [w / 2 + px, h / 2 - py]));
});
slot.observe(canvas);
loading.all.then(() => {
  slot.disconnect();
  begun = true;
  if (canvas.view) greet();
});

// ---- pictures ----
const draw = ({ sharp, samples } = moving, part = 1) => silicon.draw(view, { w: Math.round(view.w * sharp * part), h: Math.round(view.h * sharp * part), samples });
const keep = () => silicon.draw(view, { w: canvas.width, h: canvas.height, ...still, stays: true });

function run() {
  if (next || !silicon) return;
  last = performance.now() - 16;
  next = requestAnimationFrame(frame);
}

// our camera moves, or our window changes
function wake() {
  quiet = 0;
  kept = false;
  run();
}

function frame(time) {
  next = requestAnimationFrame(frame);
  const dt = Math.min(0.05, Math.max(0, (time - last) / 1000)), moves = view.step(dt, fingers.size > 0), shines = [glow(dt), silicon.marks.act(dt, view)].some(Boolean);
  last = time;
  if (moves) wake();
  if (kept) {
    // a finished picture stays, only light over it changes
    if (shines) return silicon.touch(view);
    cancelAnimationFrame(next);
    next = 0;
    return;
  }
  quiet += dt;
  if (quiet <= REST && (fingers.size || !calm)) return draw(moving, budget.next(dt));
  kept = true;
  if (over && !fingers.size) touch(over);
  if (now && now.high !== view.high) shine(now.net, true, now.first); // other floors stand in a closer view
  keep();
}

// ---- a net lights up under a pointer ----
function shine(net, done, first) {
  const old = now;
  if (old) old.on = false;
  now = null;
  if (net !== NONE) {
    const { boxes, reach } = hand.boxes(net, view);
    now = Object.assign(silicon.light(boxes, reach), { net, first, on: true, high: view.high });
    if (net === old?.net) {
      now.front = old.front / old.reach * reach;
      old.level = 0;
    }
    if (calm || done) now.front = reach;
    silicon.lit.push(now);
  }
  run();
}

function touch(at) {
  const net = at ? hand.net(view, ...at, silicon.rise(view).there) : NONE;
  if (net !== (now?.net ?? NONE)) shine(net);
}

function glow(dt) {
  const to = now && !now.first ? 1 : 0, step = calm ? 1 : dt / GONE, dim = silicon.dim;
  silicon.dim = to > dim ? Math.min(to, dim + step) : Math.max(to, dim - step);
  let more = silicon.dim !== dim;
  for (const one of [...silicon.lit]) {
    if (one.front < one.reach) {
      one.front += dt / (one.first ? FIRST : RUN) * one.reach;
      more = true;
    }
    if (one.on) continue;
    one.level -= step;
    more = true;
    if (one.level > 0) continue;
    silicon.lit.splice(silicon.lit.indexOf(one), 1);
    silicon.dark(one);
  }
  return more;
}

let over = null, asked = 0;
function hover(at) {
  over = at;
  asked ||= requestAnimationFrame(() => {
    asked = 0;
    if (silicon && !fingers.size) touch(over);
  });
}

// ---- hands on our chip ----
const spot = (e) => [e.clientX - view.w / 2, view.h / 2 - e.clientY];
let pinch = null, path = [], from = null;
function pair() {
  const [a, b] = [...fingers.values()].map(({ at }) => at);
  return { mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], far: Math.hypot(a[0] - b[0], a[1] - b[1]), turn: Math.atan2(a[1] - b[1], a[0] - b[0]) };
}
function hold() {
  const [first] = fingers.values();
  path = [];
  if (fingers.size === 2) {
    pinch = { ...pair(), high: view.high, from: view.turn };
    view.grab(...pinch.mid);
    from = null;
  } else if (!first.orbit) view.grab(...first.at);
}
canvas.addEventListener("pointerdown", (e) => {
  if (!silicon || fingers.size > 1) return;
  canvas.setPointerCapture(e.pointerId);
  fingers.set(e.pointerId, { at: spot(e), orbit: e.pointerType === "mouse" && (e.button === 2 || e.shiftKey || e.ctrlKey) });
  canvas.classList.add("held");
  from = spot(e);
  hold();
});
canvas.addEventListener("pointermove", (e) => {
  if (!silicon) return;
  const finger = fingers.get(e.pointerId), at = spot(e);
  if (e.pointerType === "mouse") over = at;
  if (!finger) return e.pointerType === "mouse" && hover(at);
  const [dx, dy] = [at[0] - finger.at[0], at[1] - finger.at[1]];
  finger.at = at;
  if (from && Math.hypot(at[0] - from[0], at[1] - from[1]) > TAP) from = null;
  if (from && fingers.size === 1) return;
  if (fingers.size === 2) {
    const two = pair();
    view.aim.high = Math.min(view.top * 1.1, Math.max(LEAST, pinch.high * pinch.far / Math.max(20, two.far)));
    view.aim.turn = pinch.from + two.turn - pinch.turn;
    view.drag(...two.mid);
  } else if (finger.orbit) view.orbit(-dx * 0.005, -dy * 0.004);
  else {
    path = [...path.filter(([t]) => e.timeStamp - t < 90), [e.timeStamp, ...at]];
    view.drag(...at);
  }
  wake();
});
function leave(e) {
  if (!fingers.delete(e.pointerId)) return;
  if (fingers.size) hold();
  else {
    canvas.classList.remove("held");
    const [a, b] = [path[0], path.at(-1)], t = a && e.timeStamp - b[0] < 60 ? (b[0] - a[0]) / 1000 : 0;
    if (from && e.type === "pointerup") touch(from);
    else if (t > 0.02) view.let((b[1] - a[1]) / t, (b[2] - a[2]) / t);
    if (!from) wake();
  }
  path = [];
}
for (const name of ["pointerup", "pointercancel"]) canvas.addEventListener(name, leave);
canvas.addEventListener("pointerleave", (e) => silicon && e.pointerType === "mouse" && hover(null));
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  if (!silicon) return;
  const by = Math.exp(-e.deltaY * (e.deltaMode ? 30 : 1) * (e.ctrlKey ? 0.01 : 0.0022));
  view.zoom(Math.min(3, Math.max(1 / 3, by)), ...spot(e));
  wake();
}, { passive: false });
canvas.addEventListener("dblclick", (e) => {
  if (!silicon) return;
  view.zoom(e.shiftKey ? 1 / 4 : 4, ...spot(e));
  wake();
});
for (const button of document.querySelectorAll("#zoom button")) button.addEventListener("click", () => {
  if (!silicon) return;
  view.zoom(Number(button.dataset.by));
  wake();
});
addEventListener("keydown", (e) => {
  if (!silicon || !begun || e.ctrlKey || e.metaKey || e.altKey) return;
  const step = view.unit * 0.25, way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
  if (way && e.shiftKey) view.orbit(way[0] * 0.2, way[1] * 0.12);
  else if (way) view.move(way[0] * step, way[1] * step);
  else if (e.key === "+" || e.key === "=") view.zoom(1.8);
  else if (e.key === "-" || e.key === "_") view.zoom(1 / 1.8);
  else if (["Escape", "Home", "0"].includes(e.key)) view.reset();
  else return;
  e.preventDefault();
  wake();
});

// ---- start, and again once a phone took our graphics away ----
async function start(picture) {
  const { net = NONE, first } = now ?? {};
  silicon = now = null;
  const made = await Silicon.make(gl, data);
  loading.tell("shapes");
  await made.take(await picture ?? photo(data, ACROSS));
  view.look();
  canvas.silicon = silicon = made; // our tests look in here too
  if (net !== NONE) shine(net, true, first);
}

async function open(got, picture) {
  data = got;
  hand = new Touch(data);
  view = new View(data.width, data.height, calm);
  view.best = best();
  const size = () => {
    view.best = best();
    view.size(canvas.clientWidth, canvas.clientHeight);
    const [w, h] = [view.w, view.h].map((n) => Math.round(n * view.best));
    if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
  };
  size();
  await start(picture);
  // a card that needs long for a plain picture draws fewer dots while something moves
  const cost = await measure(gl, () => draw({ sharp: 1, samples: 0 }));
  loading.tell("shaders", 0.2);
  if (cost < STRONG) moving = { sharp: Math.min(1.5, best()), samples: 4 };
  else if (cost > FAIR) moving.sharp = cost > POOR ? 0.5 : 0.75;
  if (cost > POOR) still.samples = 0;
  else if (cost > STRONG && best() > 1.5) still.samples = 2; // its dots are small already
  await warm();
  Object.assign(canvas, { view, hand, cost, moving, wake, draw, keep, touch, shine });
  new ResizeObserver(() => {
    size();
    wake();
  }).observe(canvas);
  keep();
  document.body.classList.add("live");
  if (begun) greet();
  else loading.tell("shaders");
}

// one signal shows what a touch does
function greet() {
  shine(hand.widest, false, true);
  wake();
}

// a first use of each shader is slow, so all of these come before anybody moves anything
async function warm() {
  const ways = [...new Set([moving.samples, still.samples])].flatMap((samples) => [130, 40, 12].map((high) => [samples, high]));
  for (const [i, [samples, high]] of ways.entries()) {
    await new Promise((go) => setTimeout(go));
    const near = Object.assign(Object.create(View.prototype), view, { high });
    silicon.scene(near.look(), 32, 32, silicon.frame("warm", 32, 32, samples));
    loading.tell("shaders", 0.2 + 0.7 * (i + 1) / ways.length);
  }
  silicon.free("warm");
}

const off = (e) => {
  console.warn(`layout is off, ${e.message}`);
  fail("Layout did not load. Reload this page.");
};
if (!gl) fail("This browser has no 3D. Open this page in another one.");
else {
  const worker = new Worker(new URL("layoutworker.js", import.meta.url), { type: "module" });
  worker.onerror = () => fail("Layout did not load. Reload this page.");
  worker.postMessage({ dots: ACROSS });
  load(worker, "die.bin");
  let there;
  const picture = new Promise((done) => (there = done));
  worker.onmessage = ({ data: got }) => {
    if (got.error) return fail(got.error);
    if (got.photo) {
      worker.terminate();
      loading.tell("photo");
      return there(got.photo);
    }
    loading.tell("sorted");
    document.fonts.load("700 96px Saira").catch(() => 0).then(() => open(got, picture)).catch(off);
  };
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    cancelAnimationFrame(next);
    next = 0;
  });
  canvas.addEventListener("webglcontextrestored", () => data && start().then(wake, off));
}
