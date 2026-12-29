// draws our loading board in a thread of its own, so it moves on while our page reads files and makes shaders
import { Grains } from "./grains.js";

const QUICK = 11; // least milliseconds from one picture to a next one
const next = self.requestAnimationFrame ?? ((go) => setTimeout(() => go(performance.now()), 16));
let grains = null, last = 0, seen = 0;

function frame(now) {
  if (!grains) return;
  last ||= now - 16;
  if (now - last < QUICK) return next(frame);
  grains.step(Math.min(grains.gone >= 0 ? 0.1 : grains.share < 1 ? 0.05 : 0.2, (now - last) / 1000)); // whatever stops us for a while makes no jump, and our end comes in time
  last = now;
  grains.draw();
  if (++seen === 2) postMessage("seen");
  if (grains.gone > 1) postMessage("gone");
  else if (grains.rested && seen > 1 && grains.gone < 0) postMessage("rest");
  else next(frame);
}

onmessage = ({ data: { canvas, size, share, leave, end, ...how } }) => {
  if (end) {
    grains?.gl.getExtension("WEBGL_lose_context")?.loseContext(); // gives its memory back
    return close();
  }
  if (canvas) grains = new Grains(canvas, how);
  if (!grains) return;
  if (size) grains.resize(...size);
  if (size && grains.rested) grains.draw();
  if (share !== undefined) grains.share = share;
  if (canvas || leave && grains.rested) next(frame);
  if (leave) {
    grains.leave();
    last = 0; // our clock stood still
  }
};
