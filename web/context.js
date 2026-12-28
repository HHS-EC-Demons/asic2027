// how both 3D views draw, or null in a browser without WebGL
// a browser picks our graphics card, since a stronger one often has to hand each picture over to a weaker one,
// and an opaque canvas without depth of its own costs a weak card a fifth less
// with `card` it is null without a graphics card too, where each picture of a large scene would take a second
export function context(canvas, card = false) {
  const gl = canvas.getContext("webgl2", { alpha: false, depth: false, stencil: false, antialias: false, failIfMajorPerformanceCaveat: card });
  if (!gl || !card || !SLOW.test(driver(gl))) return gl;
  gl.getExtension("WEBGL_lose_context")?.loseContext(); // gives its memory back
  return null;
}

// some browsers draw 3D on their processor and never say so, except by their driver's name
const SLOW = /swiftshader|llvmpipe|softpipe|basic render/i;
function driver(gl) {
  const name = gl.getParameter(gl.RENDERER), more = /^WebKit/.test(name) && gl.getExtension("WEBGL_debug_renderer_info");
  return more ? gl.getParameter(more.UNMASKED_RENDERER_WEBGL) : name;
}
