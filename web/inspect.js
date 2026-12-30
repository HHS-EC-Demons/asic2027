// our open chip with each of its parts, our board around it with every part a visitor can touch, and our real layout inside our chip
import { context } from "./context.js";
import { load } from "./load.js";
import * as loading from "./loading.js";
import { dots } from "./number.js";
import { written } from "./pad.js";
import { HOME, isTall } from "./shots.js";
import { INSIDE, KINDS, THINGS } from "./things.js";

const LATER = 1200, FIRST = 3000; // milliseconds after our chip is open until its layout gets ready, by then our camera stands still, and as our page opens so much more
const $ = (id) => document.getElementById(id), where = document.body.dataset;
const canvas = $("scene"), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const gl = context(canvas, true), code = gl && import("./stage.js");
code?.catch(() => {}); // whoever builds our scene hears about this
let bench = null, begun = false;

loading.way(gl ? { "die.bin": 3, stage: 3, board: 3, chip: 3, shaders: 1, first: 3 } : { "die.bin": 1 });
if (gl) loading.build(isTall(innerWidth / innerHeight) ? HOME.night : HOME.wide);
else loading.flat();

// ---- a worker unpacks our layout, first for our open chip and later for a close view ----
const LOST = "Our chip did not load. Reload this page.";
const answers = ["die", "sorted", "photo"].map((name) => {
  const one = { name };
  one.got = new Promise((done, fail) => Object.assign(one, { done, fail }));
  one.got.catch(() => {}); // whoever needs this hears about a fault
  return one;
}), [die, sorted, photo] = answers.map(({ got }) => got);
const worker = new Worker(new URL("layoutworker.js", import.meta.url), { type: "module" });
const lost = () => { for (const { fail } of answers) fail(new Error(LOST)); };
worker.onerror = lost;
worker.onmessage = ({ data }) => {
  if (data.error) return lost();
  for (const { name, done } of answers) if (data[name]) done(data[name]);
  if (data.photo) worker.terminate();
};
load(worker, "die.bin");

function ask(across) {
  worker.postMessage({ across });
  return [sorted, photo];
}

// ---- every part once more as a real button, or as plain words below a picture ----
function list() {
  $("parts").replaceChildren(...KINDS.map((kind) => {
    const [name, text] = THINGS[kind] ?? INSIDE[kind];
    const line = document.createElement("li"), title = document.createElement(bench ? "button" : "b");
    title.textContent = name;
    if (bench) Object.assign(title, { type: "button" }).dataset.kind = kind;
    line.append(title, ` ${text}`);
    return line;
  }));
}
$("parts").addEventListener("click", ({ target: { dataset: { kind } } }) => kind && bench?.pick(kind));
$("parts").addEventListener("focusin", ({ target: { dataset: { kind } } }) => bench?.mark(kind));
$("parts").addEventListener("focusout", () => bench?.mark(null));

// words on our board say this too, except for a loud one
function say(text, loud = false) {
  $("said").textContent = text;
  $("said").classList.toggle("loud", loud);
}

let soon = 0;
function told(what) {
  where.at = what ? what.chip ? "chip" : "part" : "board";
  $("back").textContent = what?.chip && !what.inner ? "Whole board" : "Back";
  $("next").textContent = what ? "Next part" : "Our chip";
  say(what ? `${what.name}. ${what.text}.` : "");
  clearTimeout(soon);
  if (what?.chip) soon = setTimeout(() => ready().catch(() => {}), soon ? LATER : LATER + FIRST);
}

// ---- down into our real layout and up again ----
let map = null, moves = false;
const ready = () => (map ??= import("./map.js").then(async (made) => {
  await made.open($("map"), { calm, ask, up });
  return made;
}));

async function down() {
  if (moves || where.at === "map") return;
  moves = true;
  try {
    const [made, place] = await Promise.all([ready(), bench?.dive()]);
    made.show(place);
    where.at = "map";
    bench?.sleep();
    $("map").focus({ preventScroll: true });
  } catch (e) {
    console.warn(`layout is off, ${e.message}`);
    $("dive").hidden = true;
    say(LOST, true);
    bench?.up();
  }
  moves = false;
}

async function up() {
  if (moves) return;
  moves = true;
  const view = await (await map).hide();
  bench?.up(view);
  where.at = bench ? "chip" : "board";
  moves = false;
}

const back = () => (where.at === "map" ? up() : bench?.backward());
$("back").addEventListener("click", back);
$("dive").addEventListener("click", down);
$("next").addEventListener("click", () => bench.onward());
addEventListener("keydown", (e) => e.key === "Escape" && back());

// a browser which cannot draw our board shows a picture of it with all words below
function begin() {
  begun = true;
  document.body.classList.toggle("flat", !bench);
  $("title").textContent = bench ? "Touch any part of our chip" : "What each part of our chip and board does";
  list();
  $("dive").textContent = bench ? "Zoom in" : "Open our chip";
  if (bench) return bench.open();
  $("dive").hidden = !document.createElement("canvas").getContext("webgl2");
  if ($("dive").hidden) say("This browser has no 3D. Open this page in another one to touch each part.");
}

loading.all.then(begin);
try {
  if (!gl) throw new Error("this browser has no graphics card for it");
  // letters on our board need their font first
  await Promise.race([document.fonts.load("700 40px Saira"), new Promise((go) => setTimeout(go, 2500))]).catch(() => {});
  const { Bench } = await code, strokes = written(7);
  const made = new Bench(canvas, { gl, calm, told, deeper: down, drawing: { strokes, bytes: dots(strokes), n: 1 }, number: 7, tell: loading.tell });
  loading.tell("stage");
  await made.start(die);
  bench = canvas.bench = made;
  document.body.classList.add("live");
} catch (e) {
  console.warn(`3D board is off, ${e.message}`);
  loading.still();
}
if (begun && bench) begin(); // our page was open before our 3D board was ready
