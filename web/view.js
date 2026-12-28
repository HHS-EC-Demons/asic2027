// where our camera stands over our layout, all places in micrometres on silicon and all dots from our window's middle, up is plus
const RAD = Math.PI / 180;
const LENS = 2 * Math.tan(15 * RAD); // height of our frame one unit away
const HOME = { wide: { turn: 24, tilt: 50, frame: 1.5 }, tall: { turn: 78, tilt: 42, frame: 0.52 } }; // frame is width by height of a still behind our canvas
const NEAR = 58; // tilt close to transistors
const LEAST = 4.5; // micrometres in our frame at most zoom
const QUICK = 16; // how fast our camera follows, by this many times a second

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

export class View {
  constructor(width, height, calm) {
    Object.assign(this, { width, height, calm, x: width / 2, y: height / 2, high: 1000, turn: 0, lean: 0, hold: null, speed: null, eye: [0, 0, 0] });
    this.aim = { x: this.x, y: this.y, high: 1000, turn: 0, lean: 0 };
  }

  // a window of w by h dots
  size(w, h) {
    const tall = w / h < 0.85, first = this.tall !== tall, rest = this.high === this.home?.high;
    Object.assign(this, { w, h, tall });
    this.base = HOME[tall ? "tall" : "wide"];
    this.unit = Math.min(h, w / this.base.frame);
    if (!first) return;
    this.home = this.fit();
    if (rest || !this.seen) this.reset(true);
    this.seen = true;
  }

  // our whole chip in our frame
  fit() {
    const old = { x: this.x, y: this.y, high: this.high, turn: this.turn, lean: this.lean, w: this.w, h: this.h, unit: this.unit };
    const { width, height, base } = this, ends = [[0, 0], [width, 0], [width, height], [0, height]];
    Object.assign(this, { x: width / 2, y: height / 2, high: 1500, top: 1500, turn: base.turn * RAD, lean: 0, w: base.frame, h: 1, unit: 1 });
    for (let i = 0; i < 12; i++) {
      this.look();
      const spots = ends.map(([x, y]) => this.cast(x, y, 0)), [a, b] = [0, 1].map((k) => [Math.min(...spots.map((s) => s[k])), Math.max(...spots.map((s) => s[k]))]);
      const [x, y] = this.ground((a[0] + a[1]) / 2, (b[0] + b[1]) / 2);
      this.high = this.top *= Math.max((a[1] - a[0]) / base.frame, b[1] - b[0]) / 0.88;
      this.x = x;
      this.y = y;
    }
    const home = { x: this.x, y: this.y, high: this.high, turn: this.turn, lean: 0 };
    Object.assign(this, old, { top: home.high });
    return home;
  }

  // a camera near this place, just so high that nothing but silicon is in our window
  gate(px = this.x, py = this.y) {
    const { width, height, w, h, home } = this, one = Object.assign(Object.create(View.prototype), this, { x: width / 2, y: height / 2, turn: home.turn, lean: 0 });
    const ends = () => {
      const spots = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => one.look().ground(a * w / 2, b * h / 2));
      return [0, 1].map((k) => [Math.min, Math.max].map((most) => most(...spots.map((spot) => spot[k])) - (k ? one.y : one.x)));
    };
    let [near, far] = [LEAST, this.top];
    for (let i = 0; i < 20; i++) {
      one.high = (near + far) / 2;
      const [[x0, x1], [y0, y1]] = ends();
      if (Math.max(-x0, x1) < width / 2 && Math.max(-y0, y1) < height / 2) near = one.high;
      else far = one.high;
    }
    one.high = near * 0.85;
    const [[x0, x1], [y0, y1]] = ends();
    one.x = clamp(px, -x0, width - x1);
    one.y = clamp(py, -y0, height - y1);
    return one.look();
  }

  // works out our camera from what this view holds
  look() {
    const { x, y, w, h, high, turn, unit, base, top } = this, away = high / LENS;
    // a dive leans our camera over, so shapes show their sides
    const deep = clamp(Math.log(top / high) / Math.log(top / 40), 0, 1);
    const tilt = clamp(base.tilt * RAD + this.lean + (NEAR - base.tilt) * RAD * deep, 0, 72 * RAD);
    const [s, c, S, C] = [Math.sin(turn), Math.cos(turn), Math.sin(tilt), Math.cos(tilt)];
    const eye = [x - away * S * s, y - away * S * c, away * C];
    const right = [c, -s, 0], ahead = [S * s, S * c, -C], up = [s * C, c * C, S];
    Object.assign(this, { eye, right, ahead, up, away, tilt, focal: unit / LENS });
    const near = away * 0.12, far = away * 1.5 + 2600, a = (far + near) / (far - near), b = -2 * far * near / (far - near);
    const row = (v, k) => [v[0] * k, v[1] * k, v[2] * k, -(v[0] * eye[0] + v[1] * eye[1] + v[2] * eye[2]) * k];
    const [p, q, z, d] = [row(right, 2 * this.focal / w), row(up, 2 * this.focal / h), row(ahead, a), row(ahead, 1)];
    z[3] += b;
    this.matrix = [0, 1, 2, 3].flatMap((i) => [p[i], q[i], z[i], d[i]]);
    return this;
  }

  // dots of a place
  cast(x, y, z) {
    const { eye, right, up, ahead, focal } = this, q = [x - eye[0], y - eye[1], z - eye[2]];
    const dot = (v) => v[0] * q[0] + v[1] * q[1] + v[2] * q[2], far = dot(ahead);
    return [focal * dot(right) / far, focal * dot(up) / far, far];
  }

  // place under some dots at one height
  ground(px, py, z = 0) {
    const { eye, right, up, ahead, focal } = this, way = [0, 1, 2].map((i) => ahead[i] * focal + right[i] * px + up[i] * py);
    const t = (z - eye[2]) / Math.min(way[2], -1e-3 * focal);
    return [eye[0] + way[0] * t, eye[1] + way[1] * t];
  }

  // ---- what a visitor does ----
  grab(px, py) {
    const [x, y] = this.ground(px, py);
    this.hold = { px, py, x, y };
    this.speed = null;
  }

  drag(px, py) {
    Object.assign(this.hold, { px, py });
  }

  // a push goes on for a moment, vx and vy in dots a second
  let(vx = 0, vy = 0) {
    if (this.calm || Math.hypot(vx, vy) < 60) this.hold = this.speed = null;
    else this.speed = [vx, vy];
    this.stay();
  }

  stay() {
    Object.assign(this.aim, { x: this.x, y: this.y });
  }

  // by times closer, whatever is under these dots stays there
  zoom(by, px = 0, py = 0) {
    this.aim.high = clamp(this.aim.high / by, LEAST, this.top * 1.1);
    this.grab(px, py);
  }

  move(px, py) {
    const [x, y] = this.ground(px, py);
    this.hold = this.speed = null;
    this.aim.x = clamp(this.aim.x + x - this.x, 0, this.width);
    this.aim.y = clamp(this.aim.y + y - this.y, 0, this.height);
  }

  orbit(turn, lean) {
    const { aim, base } = this;
    this.hold = this.speed = null;
    this.stay();
    aim.turn += turn;
    aim.lean = clamp(aim.lean + lean, -base.tilt * RAD, 20 * RAD);
  }

  reset(now) {
    this.hold = this.speed = null;
    // a turn ends where it is shortest
    const turns = Math.round((this.turn - this.home.turn) / (2 * Math.PI)) * 2 * Math.PI;
    Object.assign(this.aim, this.home, { turn: this.home.turn + turns });
    if (now) Object.assign(this, this.aim);
  }

  // one step in time, tells whether anything still moves
  step(dt, held) {
    const { aim, width, height, hold } = this, f = this.calm ? 1 : 1 - Math.exp(-dt * QUICK);
    const to = (name, least) => {
      const way = aim[name] - this[name], done = Math.abs(way) < least;
      this[name] = done ? aim[name] : this[name] + way * f;
      return !done;
    };
    const ratio = Math.log(aim.high / this.high), dive = Math.abs(ratio) > 0.002;
    this.high = dive ? this.high * Math.exp(ratio * f) : aim.high;
    let more = [to("turn", 5e-4), to("lean", 5e-4), dive].some(Boolean);
    if (this.speed) {
      const [vx, vy] = this.speed, slow = Math.exp(-dt * 5);
      hold.px += vx * dt;
      hold.py += vy * dt;
      this.speed = [vx * slow, vy * slow];
      if (Math.hypot(vx, vy) < 12) this.speed = null;
      more = true;
    }
    if (hold) {
      this.look();
      const [x, y] = this.ground(hold.px, hold.py);
      this.x = clamp(this.x + hold.x - x, 0, width);
      this.y = clamp(this.y + hold.y - y, 0, height);
      this.stay();
      if (!more && !held) this.hold = null;
    } else more = [to("x", this.high * 5e-4), to("y", this.high * 5e-4), more].some(Boolean);
    this.look();
    return more;
  }
}
