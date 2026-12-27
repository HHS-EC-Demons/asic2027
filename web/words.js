// what our page says, each sentence lies where its scene happens and only one is out
import { Roof, WIDE } from "./die.js";
import { Word, drape } from "./letters.js";
import { clamp } from "./shots.js";

const LID = [0, 0, 5, 5, 0.63]; // our chip as one box
const DEEP = 1.4; // our die from front to back
const GENTLE = 0.45; // small letters need softer hills, or single towers stick out of these
const BARE = 0.004; // our board itself, a hair higher so a shade never flickers on it

// each sentence and how large its letters are, first for a wide window and then for a phone
const SAYS = {
  draw: [["Draw a", 1.3], ["Draw a", 0.76]],
  number: [["number", 1.3], ["number", 0.76]],
  what: [["High school\nstudents\ndesigned this\ncomputer chip", 0.66], ["High school\nstudents\ndesigned this\ncomputer chip", 0.68]],
  listening: [["Four wires carry\nyour drawing\nto our chip", 0.5], ["Four wires carry\nyour drawing\nto our chip", 0.5]],
  guessing: [["Our chip tries 12 ways to read your drawing", 0.09], ["Our chip tries\n12 ways to read\nyour drawing", 0.13]],
  reading: [["One way works,\nso your drawing\nappears", 0.066], ["One way works,\nso your drawing\nappears", 0.085]],
  naming: [["Wrong numbers drop out until one is left", 0.09], ["Wrong numbers\ndrop out until\none is left", 0.13]],
  answering: [["Your drawing and our chip's answer", 0.34], ["Your drawing and\nour chip's answer", 0.62]],
};

export class Words {
  constructor(scene, die, last) {
    this.die = die;
    for (const [name, [[, em]]] of Object.entries(SAYS)) this[name] = new Word(scene, "", { em, deep: 0, flat: ["draw", "number", "what", "answering"].includes(name) });
    this.title = [this.draw, this.number, this.what];
    this.all = [this.title, [this.listening], [this.guessing], [this.reading], [last], [this.answering], [this.naming]];
    this.sheet = drape([LID], [-7, -7, 14, 14], 0.05, 0.7);
    this.rides = new Map(); // words on our die, each with its place and a roof below
  }

  // a goes to a visitor's right and b comes nearer, a tall window sees our board from its left side
  at(a, b, part = 0, turn = 0) {
    return this.tall ? { x: -b, z: a, part, turn: turn + Math.PI / 2 } : { x: a, z: b, part, turn };
  }

  face(tall) {
    this.tall = tall;
    for (const [name, both] of Object.entries(SAYS)) {
      const [text, em] = both[Number(tall)];
      this[name].write(text);
      this[name].size(em, em * 0.1);
    }
    const { draw, number, what, listening, guessing, naming, answering } = this;
    // our greeting lies on bare board, on a phone our wires run between its two halves
    const [from, to, front] = tall ? [-1.02, 0.96, 5.42] : [-1.25, -0.93, 8.7];
    draw.lay(this.at(from, front, 1), () => BARE);
    number.lay(this.at(to, front), () => BARE);
    what.lay(this.at(-2.25, 2), () => LID[4]);
    listening.lay(tall ? this.at(0, 2.2, 0.5) : this.at(-2.25, 2.1), this.sheet);
    answering.lay(tall ? this.at(0, -11.9, 0.5) : this.at(10.2, 2.7, 0.5), () => BARE);
    for (const word of [guessing, naming]) this.ride(word, tall ? this.at(0, 1.62, 0.5) : this.at(-0.75, 0.62));
    this.aim(this.home);
  }

  // what our last guess reads is told beside its sign, and on a phone in front of it
  aim(home) {
    this.home = home;
    if (!home) return;
    const { tall, reading: { long, fall } } = this, { x, z } = home, room = (DEEP - long) / 2 - 0.04, left = x - long - 0.25;
    this.ride(this.reading, tall ? this.at(clamp(z - 0.1, -room, room), Math.min(0.34 + fall - x, WIDE / 2 - 0.05), 0.5)
      : left > 0.04 - WIDE / 2 ? this.at(left, z) : this.at(x + 0.2, z + 0.36));
  }

  // letters lie on towers and move with them
  ride(word, place) {
    const { em, long, fall } = word, { x, z, part, turn } = place, [c, s] = [Math.cos(turn), Math.sin(turn)];
    const ends = [[-long * part - em, -em * 1.2 - fall], [long * (1 - part) + em, em * 0.6]].map(([u, v]) => [x + u * c - v * s, z + u * s + v * c]);
    const [x0, z0] = [0, 1].map((i) => Math.min(ends[0][i], ends[1][i])), [x1, z1] = [0, 1].map((i) => Math.max(ends[0][i], ends[1][i]));
    const roof = new Roof(this.die, [x0, z0, x1 - x0, z1 - z0]);
    roof.fall *= GENTLE;
    this.rides.set(word, { place, roof });
  }

  act(dt, which, camera, height) {
    for (const [i, list] of this.all.entries()) {
      for (const word of list) {
        word.show(i === which, dt);
        if (word.mesh.visible) word.fit(camera, height);
      }
    }
    for (const [word, { place, roof }] of this.rides) {
      if (!word.mesh.visible) continue;
      roof.act(dt);
      word.lay(place, roof.at);
    }
  }
}
