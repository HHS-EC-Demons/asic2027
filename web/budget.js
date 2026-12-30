// finds out what a graphics card can do, so a weak one gets fewer dots to draw and stays free for other windows
const LEAST = 0.6; // of all dots in one direction, below that a picture gets too soft

const rest = () => new Promise((go) => setTimeout(go));

// comes back once a graphics card has done all it was given, our page stays free meanwhile
export async function done(gl) {
  const mark = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
  gl.flush();
  do await rest();
  while (!gl.isContextLost() && gl.getSyncParameter(mark, gl.SYNC_STATUS) !== gl.SIGNALED);
  gl.deleteSync(mark);
}

// milliseconds one picture takes
export async function measure(gl, draw) {
  const clock = gl.getExtension("EXT_disjoint_timer_query_webgl2"), costs = [];
  const time = async (n) => {
    const query = clock && gl.createQuery(), start = performance.now();
    if (clock) gl.beginQuery(clock.TIME_ELAPSED_EXT, query);
    for (let k = 0; k < n; k++) draw();
    if (clock) gl.endQuery(clock.TIME_ELAPSED_EXT);
    await done(gl);
    let cost = performance.now() - start;
    for (let k = 0; k < 5 && clock; k++) {
      if (gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) {
        cost = !gl.getParameter(clock.GPU_DISJOINT_EXT) && gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6 || cost; // without our own part of this work
        break;
      }
      await rest();
    }
    if (clock) gl.deleteQuery(query);
    return cost;
  };
  for (let i = 0; i < 6; i++) { // a card starts slowly and other work gets in between, so our best one counts
    const cost = await time(1), best = Math.min(...costs);
    costs.push(cost);
    if (cost > 100 && i || i > 1 && cost > best * 0.9) break; // no better than before
  }
  const one = Math.min(...costs);
  if (clock || one > 100) return one;
  // Safari and Firefox give no such clock, and ours also counts how long an answer takes, up to 30 ms, so only what four more pictures add counts here
  let five = await time(5);
  if (five < 150) five = Math.min(five, await time(5));
  return Math.max(five - one, five / 4) / 4;
}

// how much of a moving picture gets drawn, less once pictures keep coming late and more again after a while
export class Budget {
  part = 1;
  late = 0;
  good = 0;
  wait = 4;

  next(dt) {
    this.late = this.late * 0.96 + (dt > 0.036 ? 0.04 : 0);
    this.good = this.late < 0.1 ? this.good + dt : 0;
    if (this.late > 0.6 && this.part > LEAST) {
      this.part = Math.max(LEAST, this.part * 0.8);
      this.late = 0;
      this.wait *= 2; // so it never goes back and forth
    } else if (this.good > this.wait && this.part < 1) {
      this.part = Math.min(1, this.part * 1.25);
      this.good = 0;
    }
    return this.part;
  }
}
