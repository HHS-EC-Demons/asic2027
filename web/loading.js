// our chip stands in for a page until all of it is here, base.css draws it, and until then nothing else can be used
const PATIENCE = 15000; // milliseconds without any news until our page opens anyway, over a picture if it has one
const LONGEST = 5000; // for which a picture may keep it closed
const FULL = 150; // until a visitor has seen all legs lit
const LEAST = 500; // and from our start, since a chip seen for less only flashes

const page = document.documentElement, chip = document.getElementById("load"), start = performance.now();
const others = [...document.body.children].filter((part) => part !== chip);
let lengths = {}, shares = {}, timer = 0, full = false, go;

export const all = new Promise((done) => (go = done));

// a script in our head did this before, so nothing else was ever seen, and from here on a fault is ours to handle
page.classList.add("loading");
window.onerror = null;
for (const part of others) part.inert = true;
tell();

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
  chip.style.setProperty("--done", done.toFixed(4));
  chip.ariaValueNow = Math.round(done * 100);
  full = done >= 1;
  chip.classList.toggle("full", full);
  clearTimeout(timer);
  timer = full ? setTimeout(open, Math.max(FULL, LEAST - performance.now() + start)) : setTimeout(still, PATIENCE);
}

// a page without 3D opens over a picture, and no other page gets one
export async function still() {
  document.body.classList.add("flat");
  const picture = new Image();
  picture.fetchPriority = "high";
  picture.src = getComputedStyle(document.body, "::before").backgroundImage.slice(5, -2);
  await Promise.race([picture.decode().catch(() => 0), new Promise((go) => setTimeout(go, LONGEST))]);
  setTimeout(open, Math.max(0, LEAST - performance.now() + start));
}

export function open() {
  clearTimeout(timer);
  full = true; // whatever comes later changes nothing here
  page.classList.remove("loading");
  for (const part of others) part.inert = false;
  go();
}
