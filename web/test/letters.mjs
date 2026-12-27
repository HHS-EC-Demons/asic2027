// sends a message from one device after another, then compares each letter with flip-flops of our layout
import { end, fault, home, launch, open } from "./site.mjs";

const TEXT = "ok 7";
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
async function send([devices, text]) {
  const at = (name) => new URL(`/${name}`, location.href).href;
  const [{ Trace }, { Story }, source] = await Promise.all([import(at("source/trace.js")), import(at("source/story.js")),
    fetch(at("programs/identify.s")).then((r) => r.text())]);
  const [model, gates] = await Promise.all([["worker.js", "core.wasm"], ["gateworker.js", "die.bin", "gates.wasm"]].map(async ([name, ...names]) => {
    const worker = new Worker(at(name), { type: "module" }), files = await Promise.all(names.map((file) => fetch(at(file)).then((r) => r.arrayBuffer())));
    worker.postMessage({ files }, files);
    return worker;
  }));
  const typed = [...new TextEncoder().encode(text)], out = [];
  for (const [i, choice] of devices.entries()) {
    const id = i + 1, trace = new Trace();
    const result = await new Promise((go) => {
      model.onmessage = ({ data }) => {
        if (data.trace) trace.add(data.trace);
        if (data.result || data.error) go(data.result ?? data);
      };
      model.onerror = () => go({ error: "worker did not start" });
      setTimeout(go, 90000, { error: "no answer in 90 s" });
      model.postMessage({ id, source, choice, bytes: typed });
    });
    if (result.error) return [...out, { choice, error: result.error }];
    const story = new Story({ trace, result, typed }), { pins, loaded, began } = result;
    const held = [];
    const error = await new Promise((go) => {
      gates.onerror = (e) => go(e.message);
      gates.onmessage = ({ data }) => {
        if (data.error) go(data.error);
        if (data.id !== id || !data.bits) return;
        held[data.letter] = data.bits.reduce((v, { bit, value }) => v | value << bit, 0);
        if (Object.keys(held).length === story.words.length) go();
      };
      setTimeout(go, 90000, "no answer in 90 s");
      gates.postMessage({ id, pins, loaded, began, frames: story.frames(60) });
      story.words.forEach((word, letter) => gates.postMessage({ id, letter, word: word + 2, slot: story.slot, ...story.bits }));
    });
    out.push({ choice, error, read: story.text, held });
  }
  return out;
}

const browser = await launch();
await Promise.all(LISTS.map(async (devices) => {
  const page = await open(browser, 800, 600);
  await page.goto(`${home}programs/identify.s`);
  const want = [...new TextEncoder().encode(TEXT)].join();
  for (const { choice, error, read, held } of await page.evaluate(send, [devices, TEXT])) {
    const name = Object.values(choice).join(" ");
    if (error) fault(`${name} stopped, ${error}`);
    else if (read !== TEXT || held.join() !== want) fault(`${name} read ${read} and gates hold ${held}, not ${want}`);
    else console.log(`${name}, gates hold ${held}`);
  }
}));
await browser.close();
end("every letter sits in our flip-flops");
