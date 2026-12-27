// a visitor types a message, it runs over four wires and our chip reads it back
import { BAUDS } from "./devices.js";
import { Film, layout } from "./film.js";
import { plain } from "./font.js";
import { front, pin } from "./form.js";
import { post } from "./job.js";
import * as loading from "./loading.js";
import { over } from "./sheet.js";
import { isTall, lens, shots } from "./shots.js";
import { Story, sample } from "./story.js";
import { Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const canvas = $("scene"), form = $("send"), field = form.elements.message, button = form.querySelector("button");
const parts = [...document.querySelectorAll("section")], last = parts.length - 1;
// where our bar and then our greeting lie on bare board, from left to right and from far to near
const SLOT = { wide: [-4.9, 5.65, 8.1, 8.55], tall: [-3.9, 3.7, 4.8, 5.13] }, LINE = { wide: [-4.9, 5.65, 7.7, 8.9], tall: [-3.9, 3.7, 4.5, 5.4] };

let stage = null;
let next = null; // newest story, maybe told before our scene was ready
let reel = null; // and what our gates did during it
let source = null; // text of identify.s
let soon = 0; // timer until typed letters are sent
let newest = 0; // number of our newest run, older ones say nothing
let reading = null; // its message until our chip has read it
let place = 0; // which scene is in the middle of our window
let film = null; // and which one our film shows while it runs
let sent = false; // a visitor pressed Send before our scene was ready
let begun = false; // our page is open

// ---- nothing moves or reacts until our page has all it needs ----
loading.way({ "core.wasm": 1, "die.bin": 3, stage: 3, board: 3, chip: 3, shaders: 1, first: 3, answer: 2, close: 2 });
history.scrollRestoration = "manual";

const any = (list) => list[Math.floor(Math.random() * list.length)];
const message = () => plain(field.value).trim();

// a sender nobody has told our chip about
function hide() {
  const [a, b, c, d] = [0, 1, 2, 3].map((v) => [Math.random(), v]).sort((p, q) => p[0] - q[0]).map((p) => p[1]);
  const kind = new URLSearchParams(location.search).get("device") ?? any(["uart", "i2c", "spi"]);
  if (kind === "uart") return { kind, wire: a, baud: any(BAUDS.slice(1, 5)), inverted: any([true, false]) };
  if (kind === "i2c") return { kind, scl: a, sda: b, khz: any([100, 400]) };
  return { kind, cs: a, sck: b, mosi: c, miso: d, mode: any([0, 1, 2, 3]) };
}

async function run(text) {
  clearTimeout(soon);
  const typed = [...new TextEncoder().encode(text)];
  const trace = new Trace(), mine = ++newest;
  let heard = false;
  next = null;
  reading = text;
  document.body.dataset.state = "busy";
  try {
    if (!source) {
      const answer = await fetch("programs/identify.s");
      if (!answer.ok) throw new Error();
      source = await answer.text();
    }
  } catch {
    if (mine === newest) fail("Program did not load. Check your connection, then press Send again.");
  }
  if (mine !== newest || !source) return;
  post({ source, choice: hide(), bytes: typed }, (m) => {
    if (mine !== newest) return;
    if (m.error) return fail(m.error);
    if (m.trace) {
      trace.add(m.trace);
      if (!heard && trace.mark !== null && trace.wires.slice(0, 4).some((w) => w.n > 60)) {
        heard = true;
        stage?.hear(sample(trace));
      }
    }
    if (!m.result) return;
    reading = null;
    next = new Story({ trace, result: m.result, typed });
    if (!next.found) return fail("Our chip could not read that. Type a longer message, then press Send.");
    $("answer").textContent = `Our chip read ${next.text}`;
    document.body.dataset.state = "read";
    document.body.dataset.right = next.right;
    reel = new Film(next, m.result);
    loading.tell("answer");
    stage?.show(next, reel);
  });
}

function fail(text) {
  reading = null;
  $("answer").textContent = text;
  document.body.dataset.state = "failed";
  loading.tell("answer");
  loading.tell("close");
  stage?.stop();
}

// our page ends as it starts, so our form works in both places
const home = () => !place || place === last;

function turn() {
  document.body.classList.toggle("film", film !== null);
  document.body.classList.toggle("end", place === last);
  document.body.dataset.scene = film ?? (home() ? 0 : place);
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

// ---- our real form lies unseen over our 3D sender, or over a still of this until 3D is ready ----
function lay(view) {
  const size = [canvas.clientWidth, canvas.clientHeight];
  pin(form, view, isTall(size[0] / size[1]), size);
}
function settle() {
  const size = [canvas.clientWidth, canvas.clientHeight], wide = size[0] / size[1], tall = isTall(wide), first = shots(tall).scroll[0], view = { ...first, fov: lens(first.fov, wide) };
  const place = (spots) => front(view, tall, size, spots[tall ? "tall" : "wide"]), title = document.querySelector("h1");
  if (!begun) loading.lay(place(SLOT));
  if (stage) return;
  lay(view);
  if (begun) title.style.transform = over([title.offsetWidth, title.offsetHeight], place(LINE));
}
new ResizeObserver(settle).observe(canvas);

// what a visitor does there, our 3D sender shows all of this
const mouse = matchMedia("(hover: hover)");
function desk() {
  const [from, to] = [field.selectionStart, field.selectionEnd].map((i) => plain(field.value.slice(0, i)).length);
  return { on: document.activeElement === field, text: plain(field.value), from, to, warm: button.matches(mouse.matches ? ":hover, :focus-visible" : ":focus-visible") };
}
const wake = () => stage?.stir();
document.addEventListener("selectionchange", wake);
for (const name of ["focus", "blur", "pointerenter", "pointerleave"]) for (const el of [field, button]) el.addEventListener(name, wake);
button.addEventListener("pointerdown", () => stage?.press("send"));

// a click goes to a letter on our 3D screen, two clicks pick all
field.addEventListener("click", (e) => {
  if (!stage) return;
  const at = stage.sender.screen.letter(e.offsetX / field.offsetWidth, e.offsetY / field.offsetHeight);
  if (e.detail > 1) field.select();
  else field.setSelectionRange(at, at);
});
field.addEventListener("focus", () => {
  leave();
  if (!home()) scrollTo(0, 0);
});
field.setSelectionRange(field.value.length, field.value.length);

// a key on our 3D sender works too
function typed(letter) {
  const { selectionStart: a, selectionEnd: b, value, maxLength } = field, back = letter === "\b";
  if (back) field.setRangeText("", a === b ? Math.max(0, a - 1) : a, b, "end");
  else if (value.length - (b - a) < maxLength) field.setRangeText(letter, a, b, "end");
  field.dispatchEvent(new InputEvent("input", { data: letter }));
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = message();
  field.setCustomValidity(text ? "" : "Type a few plain letters, then press Send.");
  if (!form.reportValidity()) return;
  field.value = text;
  field.blur();
  if (stage) stage.play(text);
  else sent = true;
  if (![next?.typed, reading].includes(text)) run(text);
});
field.addEventListener("input", (e) => {
  field.setCustomValidity("");
  const text = message();
  stage?.type(text, e.inputType?.startsWith("delete") ? "\b" : e.data);
  clearTimeout(soon);
  if (text) soon = setTimeout(run, 350, text);
});
addEventListener("keydown", (e) => {
  if (e.key === "Escape") leave();
  // letters typed anywhere go into our form, a space still scrolls
  const letter = e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey;
  if (letter && document.activeElement === document.body && film === null && home()) field.focus({ preventScroll: true });
});
addEventListener("wheel", leave, { passive: true });
addEventListener("touchmove", (e) => Math.abs(e.touches[0].clientY - (leave.y ?? e.touches[0].clientY)) > 30 && leave(), { passive: true });
addEventListener("touchstart", (e) => (leave.y = e.touches[0].clientY), { passive: true });

function begin() {
  begun = true;
  document.body.classList.toggle("flat", !stage);
  settle();
  stage?.open(message());
  if (sent) stage?.play(message());
}

run(message());
loading.all.then(begin);
// letters on our board need their font first
await Promise.race([document.fonts.load("700 40px Saira"), new Promise((go) => setTimeout(go, 2500))]).catch(() => {});
try {
  const { Stage } = await import("./stage.js"), made = new Stage(canvas, { calm, told, typed, desk, pin: lay, tell: loading.tell });
  loading.tell("stage");
  await made.start(layout);
  stage = canvas.stage = made;
  document.body.classList.add("live");
  if (next?.found) stage.show(next, reel);
} catch (e) {
  console.warn(`3D view is off, ${e.message}`);
  loading.open();
}
if (begun && stage) begin(); // our page was open before our 3D view was ready
