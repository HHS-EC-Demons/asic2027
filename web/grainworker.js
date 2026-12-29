// draws our loading board in a thread of its own, so it moves on while our page reads files and makes shaders
import { Grains } from "./grains.js";

const QUICK = 11; // least milliseconds from one picture to a next one
const next = self.requestAnimationFrame ?? ((go) => setTimeout(() => go(performance.now()), 16));
let grains = null, sheet = null, last = 0, seen = 0, line = Promise.resolve();

function frame(now) {
  if (!grains.sheet) return next(frame); // our night picture is not read yet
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

// our night picture as bare dots, since safari may lose any other kind on its way to webgl
async function read(file) {
  const picture = await createImageBitmap(file), pen = new OffscreenCanvas(picture.width, picture.height).getContext("2d", { willReadFrequently: true });
  pen.drawImage(picture, 0, 0);
  return pen.getImageData(0, 0, picture.width, picture.height);
}

// one word from our page after another, since a file takes a while
async function hear({ night, canvas, size, share, leave, ...how }) {
  if (night) {
    sheet = read(await (await fetch(night, { cache: "force-cache" })).blob()); // our page has just loaded this file, so it comes from a cache
    sheet.catch(() => 0); // our canvas needs it below and hears of a fault there
  }
  if (canvas) {
    grains = new Grains(canvas, how); // our graphics card compiles while our picture gets read
    next(frame); // and a browser gets ready to show pictures
    grains.lay(await sheet);
  }
  if (!grains) return;
  if (size) grains.resize(...size);
  if (size && grains.rested) grains.draw();
  if (share !== undefined) grains.share = share;
  if (leave && grains.rested) next(frame);
  if (leave) {
    grains.leave();
    last = 0; // our clock stood still
  }
}

onmessage = ({ data }) => {
  if (data.end) {
    grains?.gl.getExtension("WEBGL_lose_context")?.loseContext(); // gives its memory back
    return close();
  }
  line = line.then(() => hear(data)).catch((fault) => setTimeout(() => { throw fault; })); // our page hears of no fault in a promise
};
