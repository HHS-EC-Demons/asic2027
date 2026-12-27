// a bar shows how far our page has come, and until all of it is here nothing else can be used
import { over } from "./sheet.js";

const BAR = [1000, 44]; // our bar as a flat sheet in pixels, base.css has this size too
const PATIENCE = 15000; // milliseconds without any news until our page opens anyway
const FULL = 120; // and until a visitor has seen a full bar

const page = document.documentElement, bar = document.getElementById("load");
const others = [...document.body.children].filter((part) => part !== bar);
let lengths = {}, shares = {}, timer = 0, full = false, go;

export const all = new Promise((done) => (go = done));

page.classList.add("loading");
for (const part of others) part.inert = true;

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
  const done = sum((name) => shares[name] ?? 0) / (sum(() => 1) || 1);
  bar.firstElementChild.style.transform = `scaleX(${done.toFixed(4)})`;
  bar.ariaValueNow = Math.round(done * 100);
  full = done >= 1;
  clearTimeout(timer);
  timer = setTimeout(open, full ? FULL : PATIENCE);
}

// lays our bar over four corners in a window
export const lay = (corners) => (bar.style.transform = over(BAR, corners));

export function open() {
  clearTimeout(timer);
  page.classList.remove("loading");
  for (const part of others) part.inert = false;
  go();
}
