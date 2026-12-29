// our board stands in for a page until all of it is here, and until then nothing else can be used, base.css has a picture of it,
// and with a graphics card it stands in depth and gets built from grains of light, which grains.js draws in a thread of its own
import { isTall } from "./shots.js";

const PATIENCE = 15000; // milliseconds without any news until our page opens anyway, over a picture if it has one
const LONGEST = 5000; // for which a picture may keep it closed
const FULL = 220; // until a visitor has seen all lamps lit
const LAMPS = 14;
const LEAST = 500; // and from our start, since a board seen for less only flashes
const HOLD = 180; // for which our finished board stands still, until light spreads over it
const SLOW = 1100; // until our page opens if our thread gives no answer
const SEEN = 600; // for which all files may be here before our thread's first picture
const SOON = 300; // and if this picture came no longer ago than so when our last file comes, our page opens at once too
const THIN = 200; // for which our last picture of grains thins out over our 3D one, base.css has a little less
const LEAVE = 1500; // until our board is gone from a page without 3D, which it leaves in grains, and a quick computer needs half of this

const page = document.documentElement, board = document.getElementById("load"), start = performance.now();
const others = [...document.body.children].filter((part) => part !== board);
const live = () => document.body.classList.contains("live"); // our page has a 3D view and this one runs
let lengths = {}, shares = {}, done = 0, timer = 0, full = false, go;
let thread = null, moves = 0, leaves = false; // builds our board from grains, since when a visitor sees this, and whether our board leaves in these, since no 3D view follows

export const all = new Promise((done) => (go = done));

// a script in our head did this before, so nothing else was ever seen, and from here on a fault is ours to handle
page.classList.add("loading");
window.onerror = null;
for (const part of others) part.inert = true;
tell();

// one thing comes next, and a newer one takes its place
function next(what, ms) {
  clearTimeout(timer);
  timer = setTimeout(what, ms);
}

// names each part of our way and how long it takes, compared with others
export function way(parts) {
  lengths = parts;
  tell();
}

// a part is here, or a share of it
export function tell(part, share = 1) {
  if (full) return;
  if (part) shares[part] = Math.max(shares[part] ?? 0, share);
  const names = Object.keys(lengths), sum = (of) => names.reduce((s, name) => s + lengths[name] * of(name), 0);
  done = sum((name) => shares[name] ?? 0) / (sum(() => 1) || 1);
  board.style.setProperty("--lamps", Math.floor(done * LAMPS));
  board.ariaValueNow = Math.round(done * 100);
  full = done >= 1;
  const late = full && thread && leaves && (!moves || performance.now() - moves < SOON); // all files came first or as soon, as from a cache, so our page opens with its first grains
  board.classList.toggle("full", full && !late);
  thread?.postMessage({ share: done });
  if (!full) next(still, PATIENCE);
  else if (late) next(open, moves ? 0 : SEEN);
  else if (moves) next(open, SLOW);
  else flat();
}

// no grains here, so our picture shows all of our board
export function flat() {
  thread?.terminate();
  thread = null;
  moves = 0;
  board.classList.add("whole");
  board.classList.toggle("full", full);
  board.querySelector("canvas")?.remove();
  if (full) next(open, Math.max(FULL, LEAST - performance.now() + start));
}

// builds our board from grains, seen by a page's first camera, its place and our word's come from base.css
export async function build({ from, to, fov }, alone = false) {
  leaves = alone;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || !HTMLCanvasElement.prototype.transferControlToOffscreen) return flat();
  let mine = null;
  try {
    mine = thread = new Worker(new URL("grainworker.js", import.meta.url), { type: "module" });
    const word = board.querySelector("b"), night = new Image();
    mine.onerror = (fault) => {
      fault.preventDefault(); // our picture stands in, so this is no news for a visitor
      if (thread === mine) flat();
    };
    mine.onmessage = ({ data }) => {
      if (thread !== mine) return;
      moves ||= performance.now();
      if (data === "rest") next(open, HOLD);
      else if (full) open();
    };
    const font = document.fonts.load("600 40px Saira").catch(() => 0);
    await new Promise((go, no) => {
      night.onload = go;
      night.onerror = () => no(board.style.setProperty("--night", "none")); // else a browser would try again at each blink
      night.src = getComputedStyle(board, "::before").backgroundImage.match(/url\("([^"]+)/)[1];
    });
    mine.postMessage({ night: night.src }); // our thread reads this file by itself, since safari may lose a picture on its way there
    await font;
    if (thread !== mine) return; // all else was quicker
    const canvas = document.createElement("canvas"), size = () => [canvas.clientWidth, canvas.clientHeight, Math.min(2, devicePixelRatio)];
    board.append(canvas);
    const narrow = () => isTall(innerWidth / innerHeight), [w, h, dots] = size(), tall = narrow(), u = Math.min(h, w / (tall ? 0.46 : 1.6)), rect = board.getBoundingClientRect(), text = word.getBoundingClientRect();
    // our word as a picture, with room for whatever sticks out of its line, drawn in memory, since our thread gets its bare dots
    const pen = document.createElement("canvas").getContext("2d", { willReadFrequently: true }), room = text.height * 0.25, sharp = dots * 2, style = getComputedStyle(word);
    [pen.canvas.width, pen.canvas.height] = [text.width, text.height].map((n) => Math.ceil((n + room * 2) * sharp));
    pen.scale(sharp, sharp);
    Object.assign(pen, { font: style.font, letterSpacing: style.letterSpacing, fillStyle: "#fff" });
    const { fontBoundingBoxAscent: up, fontBoundingBoxDescent: down } = pen.measureText(word.textContent);
    pen.fillText(word.textContent, room, room + (text.height + up - down) / 2);
    const place = { box: [(rect.left - w / 2) / u, (rect.top - h / 2) / u, rect.width / u, rect.height / u], foot: [((text.left + text.right - w) / 2) / u, (text.bottom + room - h / 2) / u], high: (text.height + room * 2) / u };
    const letters = pen.getImageData(0, 0, pen.canvas.width, pen.canvas.height);
    if (letters.data.slice(0, 40).some((v) => v > 9)) return flat(); // our word leaves its corner free, but some browsers hide what a canvas holds and give any dots
    const screen = canvas.transferControlToOffscreen();
    mine.postMessage({ canvas: screen, word: letters, view: { from, to, fov, ...place }, tall, leaves, size: size(), share: done }, [screen]);
    addEventListener("resize", () => thread && (narrow() === tall ? mine.postMessage({ size: size() }) : flat())); // another window needs another picture
  } catch {
    if (thread === mine) flat();
  }
}

// a page whose 3D is off opens over a picture, and no other page gets one
export async function still() {
  document.body.classList.add("flat");
  const picture = new Image();
  picture.fetchPriority = "high";
  picture.src = getComputedStyle(document.body, "::before").backgroundImage.slice(5, -2);
  await Promise.race([picture.decode().catch(() => 0), new Promise((go) => setTimeout(go, LONGEST))]);
  setTimeout(open, Math.max(0, LEAST - performance.now() + start));
}

export function open() {
  if (!page.classList.contains("loading")) return; // it is open
  clearTimeout(timer);
  full = true; // whatever comes later changes nothing here
  page.classList.remove("loading");
  const rid = () => {
    thread?.postMessage({ end: true });
    thread = null;
    board.classList.remove("last");
    board.querySelector("canvas")?.remove();
  };
  // our last picture stays above our page for a moment, and without 3D it leaves in grains, as soon as our page below is drawn
  const last = moves && (live() || !document.hidden);
  board.classList.toggle("last", last);
  if (last) setTimeout(rid, live() ? THIN : LEAVE);
  else rid();
  if (last && !live()) {
    thread.onmessage = ({ data }) => data === "gone" && rid();
    requestAnimationFrame(() => setTimeout(() => thread?.postMessage({ leave: true })));
  }
  for (const part of others) part.inert = false;
  go();
}
