// a visitor hides a message on four wires and our chip reads it back
import { BAUDS } from "./devices.js";
import { post } from "./job.js";
import { Stage } from "./stage.js";
import { Story, sample } from "./story.js";
import { Trace } from "./trace.js";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const form = $("send"), field = form.elements.message;

let stage = null;
let next = null; // a story told before our scene was ready
let source = null; // text of identify.s

const any = (list) => list[Math.floor(Math.random() * list.length)];

// a device nobody has told our chip about
function hide() {
  const [a, b, c, d] = [0, 1, 2, 3].map((v) => [Math.random(), v]).sort((p, q) => p[0] - q[0]).map((p) => p[1]);
  const kind = new URLSearchParams(location.search).get("device") ?? any(["uart", "i2c", "spi"]);
  if (kind === "uart") return { kind, wire: a, baud: any(BAUDS.slice(1, 5)), inverted: any([true, false]) };
  if (kind === "i2c") return { kind, scl: a, sda: b, khz: any([100, 400]) };
  return { kind, cs: a, sck: b, mosi: c, miso: d, mode: any([0, 1, 2, 3]) };
}

async function run(text, film) {
  const typed = [...new TextEncoder().encode(text)];
  const trace = new Trace();
  let heard = false;
  document.body.dataset.state = "busy";
  if (film) stage?.wait();
  try {
    if (!source) {
      const answer = await fetch("programs/identify.s");
      if (!answer.ok) throw new Error();
      source = await answer.text();
    }
  } catch {
    return fail("Program did not load. Check your connection, then press Send again.");
  }
  post({ source, choice: hide(), bytes: typed }, (m) => {
    if (m.error) return fail(m.error);
    if (m.trace) {
      trace.add(m.trace);
      if (film && !heard && trace.mark !== null && trace.wires.slice(0, 4).some((w) => w.n > 60)) {
        heard = true;
        stage?.hear(sample(trace));
      }
    }
    if (!m.result) return;
    const story = new Story({ trace, result: m.result, typed });
    $("answer").textContent = story.verdict ? `Our chip read ${story.text} over ${story.verdict}` : "No guess fits, so try a longer message";
    document.body.dataset.state = story.verdict ? "read" : "lost";
    document.body.dataset.right = story.right;
    next = story;
    stage?.show(story, film);
  });
}

function fail(text) {
  $("answer").textContent = text;
  document.body.dataset.state = "failed";
  stage?.stop();
}

// big words over our film
function told({ word, text, sure, live, film }) {
  document.body.classList.toggle("film", film);
  const line = sure ? text : word && live ? `${live} ${live === 1 ? "guess" : "guesses"} left` : "";
  if ($("word").textContent !== (word || "Listening")) $("word").textContent = word || "Listening";
  if ($("line").textContent !== line) $("line").textContent = line;
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = field.value.normalize("NFKD").replace(/[^ -~]/g, "").trim();
  field.setCustomValidity(text ? "" : "Type a few plain letters, then press Send.");
  if (!form.reportValidity()) return;
  field.value = text;
  field.blur();
  run(text, true);
});
field.addEventListener("input", () => field.setCustomValidity(""));
const leave = () => stage?.film && stage.stop();
$("skip").onclick = leave;
addEventListener("keydown", (e) => e.key === "Escape" && leave());
addEventListener("wheel", leave, { passive: true });
addEventListener("touchmove", (e) => Math.abs(e.touches[0].clientY - (leave.y ?? e.touches[0].clientY)) > 30 && leave(), { passive: true });
addEventListener("touchstart", (e) => (leave.y = e.touches[0].clientY), { passive: true });

run(field.value, false);
// letters on our board need their font first
await Promise.race([document.fonts.load("700 40px Saira"), new Promise((go) => setTimeout(go, 2500))]).catch(() => {});
try {
  const made = new Stage($("scene"), { calm, told });
  await made.start();
  stage = $("scene").stage = made;
} catch (e) {
  console.warn(`3D view is off, ${e.message}`);
  document.body.classList.add("flat");
}
if (next) stage?.show(next, false);
