// our real layout below our open chip, from a whole die down to single transistors, drawn only while something changes
import { Budget, measure } from "./budget.js";
import { context } from "./context.js";
import { photo } from "./photo.js";
import { Silicon } from "./silicon.js";
import { Touch } from "./touch.js";
import { NONE } from "./unpack.js";
import { View } from "./view.js";

const REST = 0.12; // seconds without a change until one sharp picture stays
const RUN = 0.4, FIRST = 1; // seconds until light has gone through a whole net, and through a first one nobody touched
const GONE = 0.12; // and until it is dark again
// milliseconds a plain picture takes on a good computer, on one that still moves well, and on one without a graphics card
const STRONG = 2, FAIR = 8, POOR = 60;
const LEAST = 4.5, TAP = 8; // a finger that moved less dots than this meant one place
const LAND = 110; // micrometres in our frame once we have come down, all wires stand up there
const FRESH = 250; // a wheel that lay still for so many milliseconds begins anew
const DOTS = 8e6; // most dots of one picture, a very large screen gets fewer for each of its own

let canvas, gl, calm, out, across; // across is how many dots a picture of our whole chip has
let moving = { sharp: 1, samples: 0 }, still = { samples: 4 }, budget = new Budget();
let data, view, silicon, hand, next = 0, last = 0, quiet = 0, kept = false, now = null;
let shown = false, landed = null, gone = null; // what happens once our camera is down, and once it is up again
const fingers = new Map(); // where each finger or mouse button holds our chip

const best = () => Math.min(2, devicePixelRatio, Math.sqrt(DOTS / Math.max(1, canvas.clientWidth * canvas.clientHeight)));
const free = () => silicon && shown && !gone; // whether a visitor may move anything

// ---- pictures ----
const draw = ({ sharp, samples } = moving, part = 1) => silicon.draw(view, { w: Math.round(view.w * sharp * part), h: Math.round(view.h * sharp * part), samples });
const keep = () => silicon.draw(view, { w: canvas.width, h: canvas.height, ...still, stays: true });

function run() {
  if (next || !silicon || !shown) return;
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
  if (gone && Math.abs(Math.log(view.aim.high / view.high)) < 0.02) return gone();
  if (moves) wake();
  else if (landed) {
    const first = landed;
    landed = null;
    first();
  }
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
    if (!first) silicon.marks.tip = null; // our visitor knows by now
  }
  run();
}

const below = (at) => hand.net(view, ...at, silicon.rise(view).there);

function touch(at) {
  const net = at ? below(at) : NONE;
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
    if (free() && !fingers.size) touch(over);
  });
}

// ---- hands on our chip ----
const spot = (e) => [e.clientX - view.w / 2, view.h / 2 - e.clientY];
let pinch = null, path = [], from = null, rolled = 0;
function pair() {
  const [a, b] = [...fingers.values()].map(({ at }) => at);
  return { mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], far: Math.hypot(a[0] - b[0], a[1] - b[1]), turn: Math.atan2(a[1] - b[1], a[0] - b[0]) };
}
function hold() {
  const [first] = fingers.values();
  path = [];
  if (fingers.size === 2) {
    pinch = { ...pair(), high: view.high, from: view.turn, top: whole() };
    view.grab(...pinch.mid);
    from = null;
  } else if (!first.orbit) view.grab(...first.at);
}

// our whole chip is in view, so whoever wants to see even more goes up to our board
const whole = () => view.aim.high > view.top * 0.99;
function zoom(by, ...at) {
  if (by < 1 && whole()) return out();
  view.zoom(by, ...at);
  wake();
}

function listen() {
  canvas.addEventListener("pointerdown", (e) => {
    if (!free() || fingers.size > 1) return;
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId, { at: spot(e), orbit: e.pointerType === "mouse" && (e.button === 2 || e.shiftKey || e.ctrlKey) });
    canvas.classList.add("held");
    from = spot(e);
    hold();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!free()) return;
    const finger = fingers.get(e.pointerId), at = spot(e);
    if (e.pointerType === "mouse") over = at;
    if (!finger) return e.pointerType === "mouse" && hover(at);
    const [dx, dy] = [at[0] - finger.at[0], at[1] - finger.at[1]];
    finger.at = at;
    if (from && Math.hypot(at[0] - from[0], at[1] - from[1]) > TAP) from = null;
    if (from && fingers.size === 1) return;
    if (fingers.size === 2) {
      const two = pair();
      if (pinch.top && two.far < pinch.far * 0.8) return out();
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
  for (const name of ["pointerup", "pointercancel"]) canvas.addEventListener(name, (e) => {
    if (!fingers.delete(e.pointerId)) return;
    if (fingers.size) hold();
    else {
      canvas.classList.remove("held");
      const [a, b] = [path[0], path.at(-1)], t = a && e.timeStamp - b[0] < 60 ? (b[0] - a[0]) / 1000 : 0;
      if (from && name === "pointerup") touch(from);
      else if (t > 0.02) view.let((b[1] - a[1]) / t, (b[2] - a[2]) / t);
      if (!from) wake();
    }
    path = [];
  });
  canvas.addEventListener("pointerleave", (e) => free() && e.pointerType === "mouse" && hover(null));
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const by = Math.exp(-e.deltaY * (e.deltaMode ? 30 : 1) * (e.ctrlKey ? 0.01 : 0.0022)), fresh = e.timeStamp - rolled > FRESH;
    rolled = e.timeStamp;
    if (free() && (fresh || by > 1 || !whole())) zoom(Math.min(3, Math.max(1 / 3, by)), ...spot(e)); // one long turn of a wheel ends at our whole chip
  }, { passive: false });
  canvas.addEventListener("dblclick", (e) => free() && zoom(e.shiftKey ? 1 / 4 : 4, ...spot(e)));
  for (const button of document.querySelectorAll("#zoom button")) button.addEventListener("click", () => free() && zoom(Number(button.dataset.by)));
  addEventListener("keydown", (e) => {
    if (!free() || e.ctrlKey || e.metaKey || e.altKey) return;
    const step = view.unit * 0.25, way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (way && e.shiftKey) view.orbit(way[0] * 0.2, way[1] * 0.12);
    else if (way) view.move(way[0] * step, way[1] * step);
    else if (e.key === "+" || e.key === "=") zoom(1.8);
    else if (e.key === "-" || e.key === "_") zoom(1 / 1.8);
    else if (["Home", "0"].includes(e.key)) view.reset();
    else return;
    e.preventDefault();
    wake();
  });
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    cancelAnimationFrame(next);
    next = 0;
  });
  canvas.addEventListener("webglcontextrestored", () => start().then(wake));
}

// ---- start, and again once a phone took our graphics away ----
async function start(picture) {
  const { net = NONE, first } = now ?? {}, { tip = null } = silicon?.marks ?? {};
  silicon = now = null;
  const made = await Silicon.make(gl, data);
  await made.take(await picture ?? photo(data, across));
  view.look();
  made.marks.tip = tip;
  canvas.silicon = silicon = made; // our tests look in here too
  if (net !== NONE) shine(net, true, first);
}

function size() {
  view.best = best();
  view.size(canvas.clientWidth, canvas.clientHeight);
  const [w, h] = [view.w, view.h].map((n) => Math.round(n * view.best));
  if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
}

// makes all ready while nobody sees us, ask gets our layout from its worker, and up hears that a visitor wants to go back to our board
export async function open(place, { calm: quiet, ask, up }) {
  [canvas, calm, out] = [place, quiet, up];
  gl = context(canvas);
  if (!gl) throw new Error("this browser has no WebGL");
  across = Math.min(Math.min(screen.width, screen.height) < 600 ? 2048 : 4096, gl.getParameter(gl.MAX_TEXTURE_SIZE)); // a phone needs fewer
  const [sorted, picture] = ask(across);
  [data] = await Promise.all([sorted, document.fonts.load("700 96px Saira").catch(() => 0)]);
  hand = new Touch(data);
  view = new View(data.width, data.height, calm);
  size();
  await start(picture);
  // a card that needs long for a plain picture draws fewer dots while something moves
  const cost = await measure(gl, () => draw({ sharp: 1, samples: 0 }));
  if (cost < STRONG) moving = { sharp: Math.min(1.5, best()), samples: 4 };
  else if (cost > FAIR) moving.sharp = cost > POOR ? 0.5 : 0.75;
  if (cost > POOR) still.samples = 0;
  else if (cost > STRONG && best() > 1.5) still.samples = 2; // its dots are small already
  await warm();
  listen();
  Object.assign(canvas, { view, hand, cost, moving, wake, draw, keep, touch, shine });
  new ResizeObserver(() => {
    size();
    wake();
  }).observe(canvas);
}

// a first use of each shader is slow, so all of these come before anybody moves anything
async function warm() {
  for (const samples of new Set([moving.samples, still.samples])) for (const high of [130, 40, 12]) {
    await new Promise((go) => setTimeout(go));
    const near = Object.assign(Object.create(View.prototype), view, { high });
    silicon.scene(near.look(), 32, 32, silicon.frame("warm", 32, 32, samples));
  }
  silicon.free("warm");
}

// takes over from our 3D board, whose camera stands at our gate near this place by now, and goes on down to it, without a place all of our chip is in view
export function show(place) {
  size();
  view.reset(true);
  if (place) {
    const [x, y] = place, { x: gx, y: gy, high } = view.gate(x, y);
    Object.assign(view, { x: gx, y: gy, high, hold: null, speed: null });
    Object.assign(view.aim, { x, y, high: Math.min(high, LAND * (view.tall ? 1.6 : 1)) });
    if (calm) view.step(1);
  }
  shown = true;
  draw(moving);
  // one signal shows what a touch does
  landed = () => {
    const net = place ? below([0, 0]) : NONE;
    shine(net === NONE ? hand.widest : net, false, true);
    if (place) silicon.marks.tip = { x: view.x, y: view.y, high: view.high, turn: view.turn };
    wake();
  };
  wake();
}

// goes up until our 3D board can take over again, and tells from which view
export function hide() {
  return new Promise((done) => {
    const { x, y, high } = view.gate();
    fingers.clear();
    landed = over = null;
    view.hold = view.speed = null;
    gone = () => {
      gone = null;
      shown = false;
      cancelAnimationFrame(next);
      next = 0;
      canvas.classList.remove("held");
      silicon.marks.tip = null;
      shine(NONE);
      done(view);
    };
    if (calm || view.high >= high) return gone();
    view.stay();
    Object.assign(view.aim, { x, y, high });
    wake();
  });
}
