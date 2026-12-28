// sends a drawing from one device after another, then compares some of its bytes with flip-flops of our layout
import { SAMPLES, dots } from "../number.js";
import { end, fault, home, launch, open } from "./site.mjs";

const DIGIT = 5, DOTS = [...dots(SAMPLES[DIGIT])];
// wires rest at other levels in each next device, so nothing of one may stay for another
const LISTS = [
  [
    { kind: "uart", wire: 0, baud: 460800, inverted: false },
    { kind: "uart", wire: 3, baud: 57600, inverted: true },
    { kind: "spi", cs: 2, sck: 0, mosi: 3, miso: 1, mode: 3 },
    { kind: "i2c", scl: 1, sda: 0, khz: 400 },
  ],
  [
    { kind: "i2c", scl: 3, sda: 2, khz: 100 },
    { kind: "spi", cs: 1, sck: 3, mosi: 0, miso: 2, mode: 0 },
    { kind: "uart", wire: 1, baud: 230400, inverted: true },
    { kind: "uart", wire: 2, baud: 115200, inverted: false },
  ],
  [
    { kind: "spi", cs: 0, sck: 1, mosi: 2, miso: 3, mode: 2 },
    { kind: "uart", wire: 2, baud: 115200, inverted: true },
    { kind: "spi", cs: 3, sck: 2, mosi: 1, miso: 0, mode: 1 },
    { kind: "uart", wire: 1, baud: 57600, inverted: false },
  ],
];

// runs in a page, with both workers our front page has
async function send([devices, dots]) {
  const at = (name) => new URL(`/${name}`, location.href).href;
  const [{ Trace }, { Story }, source] = await Promise.all([import(at("source/trace.js")), import(at("source/story.js")),
    fetch(at("programs/number.s")).then((r) => r.text())]);
  const [model, gates] = await Promise.all([["worker.js", "core.wasm"], ["gateworker.js", "die.bin", "gates.wasm"]].map(async ([name, ...names]) => {
    const worker = new Worker(at(name), { type: "module" }), files = await Promise.all(names.map((file) => fetch(at(file)).then((r) => r.arrayBuffer())));
    worker.postMessage({ files }, files);
    return worker;
  }));
  const bytes = Uint8Array.from(dots), out = [];
  for (const [i, choice] of devices.entries()) {
    const id = i + 1, trace = new Trace();
    const result = await new Promise((go) => {
      model.onmessage = ({ data }) => {
        if (data.trace) trace.add(data.trace);
        if (data.result || data.error) go(data.result ?? data);
      };
      model.onerror = () => go({ error: "worker did not start" });
      setTimeout(go, 90000, { error: "no answer in 90 s" });
      model.postMessage({ id, source, choice, dots: bytes });
    });
    if (result.error) return [...out, { choice, error: result.error }];
    const story = new Story({ trace, result, drawing: { bytes } }), { pins, loaded, began } = result;
    const held = [];
    const error = await new Promise((go) => {
      gates.onerror = (e) => go(e.message);
      gates.onmessage = ({ data }) => {
        if (data.error) go(data.error);
        if (data.id !== id || !data.bits) return;
        held.push([data.letter, data.bits.reduce((v, { bit, value }) => v | value << bit, 0)]);
        if (held.length === story.looks.length) go();
      };
      setTimeout(go, 90000, "no answer in 90 s");
      gates.postMessage({ id, pins, loaded, began, frames: story.frames(60) });
      for (const letter of story.looks) gates.postMessage({ id, letter, word: story.words[letter] + 2, slot: story.slot, ...story.bits });
    });
    out.push({ choice, error, digit: story.digit, right: story.right, held });
  }
  return out;
}

const browser = await launch();
await Promise.all(LISTS.map(async (devices) => {
  const page = await open(browser, 800, 600);
  await page.goto(`${home}programs/number.s`);
  for (const { choice, error, digit, right, held } of await page.evaluate(send, [devices, DOTS])) {
    const name = Object.values(choice).join(" "), wrong = held?.filter(([i, byte]) => byte !== DOTS[i]);
    if (error) fault(`${name} stopped, ${error}`);
    else if (!right || digit !== DIGIT) fault(`${name} read ${digit}${right ? "" : " from wrong dots"}`);
    else if (wrong.length || !held.length) fault(`${name} gates hold other bytes at ${wrong.map(([i]) => i)}`);
    else console.log(`${name} read ${digit}, gates hold ${held.map(([, byte]) => byte)}`);
  }
}));
await browser.close();
end("every dot sits in our flip-flops");
