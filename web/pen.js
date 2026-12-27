// hands out pens for 2D pictures, and main memory draws where Safari's graphics leave a picture empty
let plain = navigator.vendor.startsWith("Apple") ? undefined : false; // a check stops a page for up to 50 ms, so others get one only after a loss

// one dot shows if graphics draw, and our page checks again after a loss
export function check() {
  const c = document.createElement("canvas").getContext("2d");
  c.fillRect(0, 0, 1, 1);
  try {
    plain = !c.getImageData(0, 0, 1, 1).data[3];
  } catch {
    plain = true;
  }
}

export function pen(canvas) {
  if (plain === undefined) check();
  return canvas.getContext("2d", { willReadFrequently: plain });
}
