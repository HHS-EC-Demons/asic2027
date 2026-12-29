// draws our loading board in a thread of its own, so it moves on while our page reads files and makes shaders
import { Grains } from "./grains.js";

const QUICK = 11; // least milliseconds from one picture to a next one
const next = self.requestAnimationFrame ?? ((go) => setTimeout(() => go(performance.now()), 16));
let grains = null, last = 0, seen = 0, told = false;

function frame(now) {
  if (!grains) return;
  if (now - last < QUICK) return next(frame);
  grains.step(Math.min(0.05, (now - last) / 1000)); // whatever stops us for a while never makes a jump
  last = now;
  grains.draw();
  if (++seen === 2) postMessage("seen");
  if (grains.rested && !told) {
    told = true;
    postMessage("rest");
  }
  if (!grains.done) next(frame);
}

onmessage = ({ data: { canvas, size, share, end, ...how } }) => {
  if (canvas) grains = new Grains(canvas, how);
  if (!grains) return;
  if (size) grains.resize(...size);
  if (size && grains.done) grains.draw();
  if (share !== undefined) grains.share = share;
  if (canvas) next(frame);
  if (!end) return;
  grains.gl.getExtension("WEBGL_lose_context")?.loseContext(); // gives its memory back
  close();
};
