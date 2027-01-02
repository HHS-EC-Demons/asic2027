// what our compiler makes of a description, a port of learn/ours.py
import { Limit, Sheet, write } from "../describe/describe.js";
import { KINDS } from "../describe/lines.js";

export const ROLES = ["controller", "device"];

// our compiler tries one place after another for an answer, and a last one counts
let turn, rest, inner, tail;

const Line = Object.getPrototypeOf(KINDS.uart).prototype, { quiet, speed } = Line;

// each try of our compiler starts here
Line.speed = function () {
  turn = this.b.turn;
  return speed.call(this);
};

// our chip looks for so much silence before a frame, a frame holds less, and a last bit goes on after our chip took it
Line.quiet = function (bits, live) {
  let last;
  [rest, [inner, last], tail] = [bits, this.still(), this.tail / this.t];
  if (this.s.code === "pulse" && live) tail += last; // a last mark tells a bit, and its space is still to come
  return quiet.call(this, bits, live);
};

const KNOWN = new Map();

// what our compiler cannot do, where in its window an answer comes, silence before a frame, most silence within and what a last bit goes on
//
// learned lines are never exact, so our chip gets no tight program for them
function made(text, role) {
  const key = `${role} ${text}`;
  if (!KNOWN.has(key)) {
    let stop = "";
    [turn, rest, inner, tail] = [0.5, null, 0, 0];
    try {
      write(text, role, [0]);
    } catch (e) {
      if (!(e instanceof Limit)) throw e;
      stop = e.message;
    }
    if (KNOWN.size > 3) KNOWN.delete(KNOWN.keys().next().value);
    KNOWN.set(key, { stop, turn, rest, inside: inner, tail });
  }
  return KNOWN.get(key);
}

// what our compiler cannot do, nothing for a role it can write
export const limits = (text) => ROLES.map((role) => [role, made(text, role).stop]).filter(([, stop]) => stop);

// bits after a request when our chip answers, null if it cannot
export function answers(text) {
  const { stop, turn } = made(text, "device"), [a, b] = new Sheet(text).after;
  return stop ? null : a + turn * (b - a);
}

// bits our chip rests before a frame, or null if it looks for no silence
export function rests(text, role = "device") {
  const { stop, rest, tail } = made(text, role), s = new Sheet(text);
  if (stop || !rest) return null;
  if (role === "controller") return rest - tail;
  if (!s.reply.length) return rest - tail * (s.code === "uart"); // a last bit of other codes may end with one more change
  return rest + 0.5 * (s.code !== "uart"); // a wire of ours is free half a bit later
}

// bits a frame may be silent, as far as our compiler knows
export const inside = (text) => made(text, "device").inside;
