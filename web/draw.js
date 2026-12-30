// draws wires and lanes of a run on a canvas
import { pen } from "./pen.js";
import { FOREVER, spare } from "./trace.js";

const AXIS = 26, HEAD = 26, GAP = 12, RIGHT = 10;
const MS = 60000;

export const time = (clocks, digits = 3) => `${(clocks / MS).toFixed(digits)} ms`;

// rows hold { wire, label } for a wire, { slot } for a lane, { gap } or { tall } for so many pixels of something else
export class Waves {
  constructor(canvas, rows, { name = () => "", title = () => "", idle = "" } = {}) {
    Object.assign(this, { canvas, rows, name, title, idle });
    this.ctx = pen(canvas);
    this.clear();
    new ResizeObserver(() => this.resize()).observe(canvas);
    document.fonts.ready.then(() => this.resize());
    document.addEventListener("visibilitychange", () => this.queue()); // a phone may clear our canvas while a page rests
  }

  clear() {
    Object.assign(this, { trace: null, zero: 0, from: 0, to: 4 * MS, head: 0, picked: null, roles: {} });
    this.queue();
  }

  resize() {
    const { canvas } = this;
    const css = getComputedStyle(canvas);
    const color = (name) => css.getPropertyValue(name).trim();
    this.color = Object.fromEntries(["silk", "dim", "band", "lane", "page", "accent", "on-accent"].map((k) => [k, color(`--${k}`)]));
    this.font = css.fontFamily;
    this.wide = new Map(); // how wide each text is, asked only once
    this.w = canvas.clientWidth;
    this.h = canvas.clientHeight;
    this.scale = devicePixelRatio || 1;
    canvas.width = Math.round(this.w * this.scale);
    canvas.height = Math.round(this.h * this.scale);
    this.ctx.font = `600 13px ${this.font}`;
    this.gutter = this.side();
    this.queue();
  }

  // pixels for names left of all waves
  side() {
    return !this.rows.some((r) => r.slot !== undefined) ? 56 : this.w < 600 ? 150 : 210;
  }

  queue() {
    this.frame ??= requestAnimationFrame(() => {
      this.frame = null;
      if (this.w > this.gutter + RIGHT) this.draw(); // hidden or too narrow to show any time
    });
  }

  long(text) {
    if (!this.wide.has(text)) this.wide.set(text, this.ctx.measureText(text).width);
    return this.wide.get(text);
  }

  // ---- places ----
  x(clock) {
    return this.gutter + (clock - this.from) / (this.to - this.from) * (this.w - this.gutter - RIGHT);
  }

  clockAt(x) {
    const part = (x - this.gutter) / (this.w - this.gutter - RIGHT);
    return Math.round(this.from + Math.min(1, Math.max(0, part)) * (this.to - this.from));
  }

  layout() {
    const fixed = this.rows.map((r) => (r.gap ? GAP : r.tall)).filter(Boolean);
    const each = (this.h - AXIS - HEAD - fixed.reduce((a, b) => a + b, 0)) / (this.rows.length - fixed.length);
    let y = HEAD;
    for (const row of this.rows) {
      Object.assign(row, { y, h: row.gap ? GAP : row.tall ?? each });
      y += row.h;
    }
    this.bottom = y;
  }

  show(from, to) {
    const least = 60; // clocks across a view
    cancelAnimationFrame(this.going);
    this.from = from;
    this.to = Math.max(to, from + least);
    this.queue();
  }

  // comes closer within a moment, so an eye can follow
  glide(from, to, long = 600) {
    const start = performance.now(), was = this.from, wide = this.to - was, span = to - from;
    const step = () => {
      const t = Math.min(1, (performance.now() - start) / long), now = wide * (span / wide) ** (1 - (1 - t) ** 3), at = from + (was - from) * (now - span) / (wide - span || 1);
      this.show(at, at + now);
      if (t < 1) this.going = requestAnimationFrame(step);
    };
    step();
  }

  zoom(by, around = this.head) {
    const span = Math.min((this.to - this.from) * by, (this.trace?.clock ?? this.to) - this.zero);
    const at = around < this.from || around > this.to ? (this.from + this.to) / 2 : around;
    const part = (at - this.from) / (this.to - this.from);
    const from = Math.max(this.zero, at - part * span);
    this.show(from, from + span);
  }

  // moves a cursor and keeps it in view
  move(clock) {
    this.head = clock;
    const span = this.to - this.from;
    if (clock < this.from || clock > this.to) {
      const last = Math.max(this.zero, this.trace.clock - span);
      const from = Math.min(last, Math.max(this.zero, clock - span / 5));
      this.show(from, from + span);
    }
    this.queue();
  }

  // life whose end mark is nearest to a point
  near(x, y) {
    const row = this.rows.find((r) => y >= r.y && y < r.y + r.h);
    if (row?.slot === undefined || !this.trace) return null;
    let best = null, far = 14;
    for (const life of this.trace.lanes[row.slot]) {
      const d = Math.abs(this.x(life.end) - x);
      if (life.how === "failed" && d < far) [best, far] = [life, d];
    }
    return best;
  }

  // ---- drawing ----
  draw() {
    const { ctx, color, trace } = this;
    this.layout();
    ctx.setTransform(this.scale, 0, 0, this.scale, 0, 0);
    ctx.clearRect(0, 0, this.w, this.h);
    ctx.font = `600 13px ${this.font}`;
    ctx.textBaseline = "middle";
    ctx.lineWidth = 1;

    ctx.save();
    ctx.beginPath();
    ctx.rect(this.gutter - 5, 0, this.w, this.h);
    ctx.clip();
    if (trace?.wires) this.drawRun();
    ctx.restore();

    for (const row of this.rows) this.label(row);
    this.axis();
    if (trace) this.cursor();
    else {
      ctx.fillStyle = color.dim;
      ctx.textAlign = "center";
      ctx.fillText(this.idle, (this.gutter + this.w) / 2, Math.min(HEAD + 60, (HEAD + this.bottom) / 2), this.w - this.gutter - 20);
      ctx.textAlign = "left";
    }
  }

  drawRun() {
    const { ctx, color, trace } = this;
    const lanes = this.rows.filter((r) => r.slot !== undefined);
    if (lanes.length) this.drawRounds();
    for (const row of this.rows) if (row.wire !== undefined) this.wave(row, trace.wires[row.wire]);
    for (const row of lanes) for (const life of trace.lanes[row.slot]) this.life(row, life);
    for (const row of lanes) for (const life of trace.lanes[row.slot]) this.mark(row, life);
    this.dim();
  }

  // what comes after a cursor stays faint
  dim() {
    const { ctx, color } = this;
    ctx.globalAlpha = 0.62;
    ctx.fillStyle = color.page;
    const x = Math.max(this.gutter, this.x(this.head));
    ctx.fillRect(x, 0, this.w - x, this.bottom);
    ctx.globalAlpha = 1;
  }

  drawRounds() {
    const { ctx, color, trace } = this;
    trace.rounds.forEach((round, i) => {
      const a = this.x(round.start), b = this.x(trace.rounds[i + 1]?.start ?? trace.clock);
      if (b < this.gutter || a > this.w) return;
      if (i % 2 === 0) { // every other round sits on a lighter band
        ctx.fillStyle = color.band;
        ctx.fillRect(Math.max(a, this.gutter), 0, Math.min(b, this.w) - Math.max(a, this.gutter), this.bottom);
      }
      const left = Math.max(a, this.gutter) + 5;
      const room = Math.min(b, this.w - RIGHT) - left - 3;
      const text = [`round ${i + 1} ${this.title(round)}`, `${i + 1}`].find((t) => this.long(t) < room);
      ctx.fillStyle = color.dim;
      if (text) ctx.fillText(text, left, HEAD / 2);
    });
  }

  wave({ y, h }, wire, ink = this.color.accent, from = this.from, to = this.to) {
    const { ctx } = this;
    const high = Math.round(y + h * 0.2) + 0.5, low = Math.round(y + h * 0.8) + 0.5;
    const end = Math.min(to, this.to, this.trace.clock);
    const pixel = (this.to - this.from) / (this.w - this.gutter - RIGHT);
    let i = wire.before(Math.max(from, this.from) - 1);
    let level = wire.first ^ (i & 1);
    const place = () => (level ? high : low);
    ctx.strokeStyle = ctx.fillStyle = ink;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(Math.max(this.gutter, this.x(from)), place());
    while (i < wire.n && wire.at[i] <= end) {
      const x = this.x(wire.at[i]);
      ctx.lineTo(x, place());
      let j = i; // toggles closer than a pixel become one block
      while (j + 1 < wire.n && wire.at[j + 1] <= end && wire.at[j + 1] - wire.at[j] < pixel * 1.5) j++;
      if (j - i > 2) {
        ctx.fillRect(x, high, Math.max(1, this.x(wire.at[j]) - x), low - high);
        level ^= (j - i + 1) & 1;
        ctx.moveTo(this.x(wire.at[j]), place());
        i = j + 1;
      } else {
        level ^= 1;
        ctx.lineTo(x, place());
        i++;
      }
    }
    ctx.lineTo(this.x(end), place());
    ctx.stroke();
    ctx.lineWidth = 1;
  }

  // parts of a view with one ink each, by which of two chips speaks, where a part too short to see belongs to one before
  *inks(mine, yours) {
    const { color } = this, end = Math.min(this.to, this.trace.clock), pixel = (this.to - this.from) / (this.w - this.gutter - RIGHT);
    const ink = (clock) => (mine.level(clock) ? color.accent : yours.level(clock) ? color.silk : color.lane);
    const next = (clock) => Math.min(...[mine, yours].map((wire) => wire.at[wire.before(clock)] || Infinity));
    for (let from = this.from, to = from; from < end; from = to) {
      const now = ink(from);
      do to = Math.max(next(to), from + pixel); while (to < end && ink(to) === now);
      yield [now, from, Math.min(to, end)];
    }
  }

  life({ y, h }, life) {
    const { ctx, color, trace } = this;
    if (!life.round || spare(life)) return;
    const end = Math.min(life.end === FOREVER ? trace.clock : life.end, trace.clock);
    const a = Math.max(this.gutter, this.x(life.start)), b = this.x(end);
    if (b < this.gutter || a > this.w) return;
    const mine = life === trace.winner;
    const top = Math.round(y + 2), tall = Math.max(4, Math.round(h - 4));
    ctx.fillStyle = mine ? color.accent : color.lane;
    ctx.fillRect(a, top, Math.max(1.5, b - a - (mine ? 0 : 1.5)), tall);

    ctx.fillStyle = mine ? color["on-accent"] : color.silk;
    const name = this.name(life);
    const texts = mine && life.won ? [`${name}, alone since ${time(life.won - this.zero)}`, name] : [name];
    const text = texts.find((t) => this.long(t) < Math.min(b, this.w) - a - 16);
    if (text && h > 13) ctx.fillText(text, a + 5, y + h / 2 + 0.5);
  }

  // a cross for a failed claim, a line for a copy its rival cut
  mark({ y, h }, life) {
    if (!life.round || spare(life)) return;
    const x = this.x(life.end);
    if (x < this.gutter - 5 || x > this.w) return;
    if (life.how === "failed") this.cross(x, y + h / 2, life === this.picked);
    else if (life.how === "cut") this.stroke(x, y + 2, x, y + h - 2, this.color.silk, 1.5);
  }

  cross(x, y, picked) {
    const { ctx, color } = this;
    const r = picked ? 5 : 3.5;
    if (picked) {
      ctx.beginPath();
      ctx.arc(x, y, 8, 0, 7);
      ctx.fillStyle = color.page;
      ctx.fill();
      ctx.strokeStyle = color.accent;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    this.stroke(x - r, y - r, x + r, y + r, color.silk, 1.75);
    this.stroke(x - r, y + r, x + r, y - r, color.silk, 1.75);
  }

  stroke(x0, y0, x1, y1, style, width = 1) {
    const { ctx } = this;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.strokeStyle = style;
    ctx.lineWidth = width;
    ctx.stroke();
    ctx.lineWidth = 1;
  }

  label(row) {
    if (row.gap || row.tall) return;
    const { ctx, color, trace } = this;
    const y = row.y + row.h / 2 + 0.5;
    ctx.fillStyle = color.silk;
    if (row.wire !== undefined) {
      ctx.fillText(row.label, 0, y);
      const role = this.roles[row.wire];
      if (role) {
        ctx.fillStyle = color.accent;
        ctx.fillText(role, 64, y);
      }
      return;
    }
    const life = trace ? trace.life(row.slot, this.head) : { copy: row.slot, round: { y: 0 }, start: 0, end: FOREVER };
    ctx.fillStyle = color.dim;
    ctx.fillText(String(row.slot), 0, y);
    if (!life?.round) return;
    const alive = life.end > this.head;
    ctx.fillStyle = !alive ? color.dim : life === trace?.winner && this.head >= life.won ? color.accent : color.silk;
    ctx.fillText(this.name(life), 28, y, this.gutter - 36);
  }

  axis() {
    const { ctx, color } = this;
    const wide = this.w - this.gutter - RIGHT;
    const span = (this.to - this.from) / MS;
    const least = span * 78 / wide; // room for one label
    const power = 10 ** Math.floor(Math.log10(least));
    const step = [1, 2, 5, 10].map((n) => n * power).find((s) => s >= least);
    const digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    ctx.fillStyle = color.dim;
    const first = Math.ceil((this.from - this.zero) / MS / step - 1e-9);
    for (let i = first; ; i++) {
      const clock = this.zero + i * step * MS;
      if (clock > this.to) break;
      const x = this.x(clock);
      const text = `${(i * step).toFixed(digits)} ms`;
      const width = this.long(text);
      ctx.fillText(text, Math.min(x - (i ? width / 2 : 0), this.w - width), this.bottom + 13);
    }
  }

  cursor() {
    const x = this.x(this.head);
    if (x < this.gutter - 1 || x > this.w) return;
    this.stroke(x, HEAD - 4, x, this.bottom, this.color.silk, 2.5);
  }
}
