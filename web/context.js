// how both 3D views draw, or null in a browser without WebGL
// a browser picks our graphics card, since a stronger one often has to hand each picture over to a weaker one,
// and an opaque canvas without depth of its own costs a weak card a fifth less
// with `card` it is null without a graphics card too, where each picture of a large scene would take a second
export const context = (canvas, card = false) =>
  canvas.getContext("webgl2", { alpha: false, depth: false, stencil: false, antialias: false, failIfMajorPerformanceCaveat: card });
