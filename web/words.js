// six words of our page, each lies where its scene happens and only one is out
import { Roof, WIDE } from "./die.js";
import { Word, drape } from "./letters.js";
import { clamp } from "./shots.js";

const LID = [0, 0, 5, 5, 0.63]; // our chip as one box
const DEEP = 1.4; // our die from front to back
const BARE = 0.004; // our board itself, a hair higher so a shade never flickers on it

export class Words {
  constructor(scene, die, last) {
    const word = (text, em, deep, flat) => new Word(scene, text, { em, deep, flat });
    this.die = die;
    this.title = [word("Say hi to", 1.3, 0.12, true), word("our chip", 1.3, 0.12, true)];
    this.listening = word("Listening", 0.55, 0.065);
    this.guessing = word("Guessing", 0.23, 0.028);
    this.reading = word("Reading", 0.13, 0.018);
    this.answering = word("Answering", 0.5, 0.05);
    this.all = [this.title, [this.listening], [this.guessing], [this.reading], [last], [this.answering]];
    this.sheet = drape([LID], [-7, -7, 14, 14], 0.05, 0.7);
    this.rides = new Map(); // words on our die, each with its place and a roof below
  }

  // a goes to a visitor's right and b comes nearer, a tall window sees our board from its left side
  at(a, b, part = 0, turn = 0) {
    return this.tall ? { x: -b, z: a, part, turn: turn + Math.PI / 2 } : { x: a, z: b, part, turn };
  }

  face(tall) {
    this.tall = tall;
    // our greeting lies on bare board, on a phone our wires run between its two halves
    const [say, chip] = this.title, [em, from, to, front] = tall ? [0.78, -0.88, 0.84, 5.25] : [1.3, 0.45, 0.77, 8.7];
    for (const word of this.title) word.size(em, em * 0.09);
    say.lay(this.at(from, front, 1), () => BARE);
    chip.lay(this.at(to, front), () => BARE);
    this.answering.size(tall ? 0.8 : 0.5, tall ? 0.07 : 0.045);
    this.answering.lay(tall ? this.at(0, -11.9, 0.5) : this.at(10.2, 2.7, 0.5), () => BARE);
    this.listening.lay(tall ? this.at(0, 2.44, 0.5) : this.at(-4.95, 1.75, 0, 0.12), this.sheet);
    this.ride(this.guessing, tall ? this.at(0, 1.45, 0.5) : this.at(-0.75, 0.62));
    this.aim(this.home);
  }

  // our winner is read where it lives
  aim(home) {
    this.home = home;
    if (!home) return;
    const { tall, reading: { long } } = this, [a, b, wide, deep] = tall ? [home.z, -home.x, DEEP, WIDE] : [home.x, home.z, WIDE, DEEP], room = (wide - long) / 2 - 0.04;
    this.ride(this.reading, this.at(clamp(a, -room, room), Math.min(b + 0.24, deep / 2 - 0.05), 0.5));
  }

  // letters lie on towers and move with them
  ride(word, place) {
    const { em, long } = word, { x, z, part, turn } = place, [c, s] = [Math.cos(turn), Math.sin(turn)];
    const ends = [[-long * part - em, -em * 1.2], [long * (1 - part) + em, em * 0.6]].map(([u, v]) => [x + u * c - v * s, z + u * s + v * c]);
    const [x0, z0] = [0, 1].map((i) => Math.min(ends[0][i], ends[1][i])), [x1, z1] = [0, 1].map((i) => Math.max(ends[0][i], ends[1][i]));
    this.rides.set(word, { place, roof: new Roof(this.die, [x0, z0, x1 - x0, z1 - z0]) });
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
