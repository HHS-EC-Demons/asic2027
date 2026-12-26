// pointer, wheel and keys on a canvas of waves, moved gets every new time cursor
export function steer(waves, { moved, picked = () => {}, page = () => {} }) {
  const { canvas } = waves;
  const place = (e) => {
    const box = canvas.getBoundingClientRect();
    return [e.clientX - box.left, e.clientY - box.top];
  };

  canvas.addEventListener("pointerdown", (e) => {
    if (!waves.trace) return;
    canvas.setPointerCapture(e.pointerId);
    const [x, y] = place(e);
    const life = waves.near(x, y);
    if (life) picked(life);
    else moved(waves.clockAt(x));
  });
  canvas.addEventListener("pointermove", (e) => {
    if (e.buttons && waves.trace && Math.abs(e.movementX) > 0) moved(waves.clockAt(place(e)[0]));
  });

  // a pinch zooms and a sideways swipe pans, a plain wheel still scrolls this page
  canvas.addEventListener("wheel", (e) => {
    if (!waves.trace) return;
    const span = waves.to - waves.from;
    if (e.ctrlKey) waves.zoom(2 ** (e.deltaY / 100), waves.clockAt(place(e)[0]));
    else if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      const last = Math.max(waves.zero, waves.trace.clock - span);
      const from = Math.min(last, Math.max(waves.zero, waves.from + e.deltaX / waves.w * span));
      waves.show(from, from + span);
    } else return;
    e.preventDefault();
  }, { passive: false });

  canvas.addEventListener("keydown", (e) => {
    if (!waves.trace || e.metaKey || e.ctrlKey || e.altKey) return;
    const step = (waves.to - waves.from) / (e.shiftKey ? 10 : 100);
    const hold = (clock) => moved(Math.round(Math.min(waves.trace.clock, Math.max(waves.zero, clock))));
    const keys = {
      ArrowLeft: () => hold(waves.head - step),
      ArrowRight: () => hold(waves.head + step),
      Home: () => hold(waves.zero),
      End: () => hold(waves.trace.clock),
      PageUp: () => page(-1),
      PageDown: () => page(1),
      "+": () => waves.zoom(0.5),
      "=": () => waves.zoom(0.5),
      "-": () => waves.zoom(2),
    };
    if (!keys[e.key]) return;
    keys[e.key]();
    e.preventDefault();
  });
}
