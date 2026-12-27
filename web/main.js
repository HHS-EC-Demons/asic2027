// a visitor types a message, it runs over four wires and our chip reads it back
import { BAUDS } from "./devices.js";
import { Film, layout } from "./film.js";
import { post } from "./job.js";
import { Stage } from "./stage.js";
import { Story, sample } from "./story.js";
import { Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const form = $("send"), field = form.elements.message;
const parts = [...document.querySelectorAll("section")];

let stage = null;
let next = null; // newest story, maybe told before our scene was ready
let reel = null; // and what our gates did during it
let source = null; // text of identify.s
let soon = 0; // timer until typed letters are sent
let newest = 0; // number of our newest run, older ones say nothing
let reading = null; // its message until our chip has read it
let place = 0; // which scene is in the middle of our window
let film = null; // and which one our film shows while it runs

const any = (list) => list[Math.floor(Math.random() * list.length)];
const plain = (text) => text.normalize("NFKD").replace(/[^ -~]/g, "").trim();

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
    stage?.show(next, reel);
  });
}

function fail(text) {
  reading = null;
  $("answer").textContent = text;
  document.body.dataset.state = "failed";
  stage?.stop();
}

// words of one scene are on screen, all others are not
function turn() {
  document.body.classList.toggle("film", film !== null);
  for (const [i, part] of parts.entries()) part.classList.toggle("on", i === (film ?? place));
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

// a key on our 3D sender works too
function typed(letter) {
  if (field.value.length >= field.maxLength) return;
  field.value += letter;
  field.dispatchEvent(new InputEvent("input", { data: letter }));
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = plain(field.value);
  field.setCustomValidity(text ? "" : "Type a few plain letters, then press Send.");
  if (!form.reportValidity()) return;
  field.value = text;
  field.blur();
  stage?.play(text);
  if (![next?.typed, reading].includes(text)) run(text);
});
field.addEventListener("input", (e) => {
  field.setCustomValidity("");
  const text = plain(field.value);
  stage?.type(text, e.data);
  clearTimeout(soon);
  if (text) soon = setTimeout(run, 350, text);
});
const leave = () => stage?.film && stage.stop();
$("skip").onclick = leave;
addEventListener("keydown", (e) => e.key === "Escape" && leave());
addEventListener("wheel", leave, { passive: true });
addEventListener("touchmove", (e) => Math.abs(e.touches[0].clientY - (leave.y ?? e.touches[0].clientY)) > 30 && leave(), { passive: true });
addEventListener("touchstart", (e) => (leave.y = e.touches[0].clientY), { passive: true });

run(plain(field.value));
// letters on our board need their font first
await Promise.race([document.fonts.load("700 40px Saira"), new Promise((go) => setTimeout(go, 2500))]).catch(() => {});
try {
  const made = new Stage($("scene"), { calm, told, typed });
  made.text = plain(field.value);
  await made.start(layout);
  stage = $("scene").stage = made;
  document.body.classList.add("live");
} catch (e) {
  console.warn(`3D view is off, ${e.message}`);
  document.body.classList.add("flat");
}
if (next?.found) stage?.show(next, reel);
