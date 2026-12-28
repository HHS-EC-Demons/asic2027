// pictures from our gate simulation, what switched and what was stored at each moment of a story
import { load } from "./load.js";

export const RATE = 60; // pictures in one second of a story

let worker = null, film = null, films = 0;

// starts our gates and gives our layout, only a page that can draw has a use for these
export const open = () => new Promise((give, fail) => {
  worker = new Worker(new URL("gateworker.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.die) give(data.die);
    else if (data.error) fail(new Error(data.error));
    else if (data.id !== film?.id) return;
    else if (data.tile) film.tile = data.tile;
    else if (data.bits) film.close[data.letter] = data.bits;
    else film.add(data);
    film?.news?.();
  };
  worker.onerror = () => fail(new Error("Chip layout did not start. Reload this page, or try a newer browser."));
  load(worker, "die.bin", "gates.wasm");
});

export class Film {
  constructor(story, { pins, loaded, began }) {
    this.id = ++films;
    this.first = story.first;
    this.parts = [];
    this.stored = null; // what our memories held as this film began
    this.n = 0; // pictures so far
    this.tile = null; // shapes around one place, made on request
    this.close = []; // letters bit by bit, same
    this.story = story;
    film = this;
    worker.postMessage({ id: this.id, pins, loaded, began, frames: story.frames(RATE) });
  }

  near(middle, reach) {
    worker.postMessage({ id: this.id, middle, reach });
  }

  // starts a close look at one letter, its bits are in close soon after
  look(letter) {
    const { words, bits, slot } = this.story;
    if (letter in this.close || !(letter in words)) return;
    this.close[letter] = null;
    worker.postMessage({ id: this.id, letter, word: words[letter] + 2, slot, ...bits }); // two words with a guess came first
  }

  add(part) {
    if (part.stored) this.stored = part.stored;
    else {
      this.parts.push(part);
      this.n = part.from + part.ends.length;
    }
  }

  // number of a picture at one moment, or as far as our gates got
  picture(t) {
    return Math.min(this.n - 1, Math.round((t - this.first) * RATE));
  }

  part(f) {
    return this.parts.find((p) => f < p.from + p.ends.length);
  }

  // calls fn with a list of nets and where this picture starts and ends in there
  nets(f, fn) {
    const p = this.part(f), i = f - p.from;
    fn(p.nets, i ? p.ends[i - 1] : 0, p.ends[i]);
  }

  // rows our memories read, -1 for a memory at rest
  rows(f, fn) {
    const p = this.part(f), wide = p.rows.length / p.ends.length;
    for (let m = 0; m < wide; m++) fn(m, p.rows[(f - p.from) * wide + m]);
  }

  // every write after one picture up to another
  writes(after, to, fn) {
    for (const p of this.parts) {
      if (p.from + p.ends.length <= after || p.from > to) continue;
      for (let i = 0; i < p.writes.length; i += 3) {
        if (p.writes[i] > after && p.writes[i] <= to) fn(p.writes[i + 1] >> 9, p.writes[i + 1] & 511, p.writes[i + 2]);
      }
    }
  }
}
