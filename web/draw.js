// draws wires and lanes of a run on a canvas
import { FOREVER, spare } from "./trace.js";

const AXIS = 22, HEAD = 20, GAP = 9, RIGHT = 10;
const MS = 60000;

export const time = (clocks, digits = 3) => `${(clocks / MS).toFixed(digits)} ms`;

// rows hold { wire, label } for a wire, { slot } for a lane or { gap }
export class Waves {
  constructor(canvas, rows, { name = () => "", title = () => "", idle = "" } = {}) {
    Object.assign(this, { canvas, rows, name, title, idle });
    this.ctx = canvas.getContext("2d");
    this.clear();
    new ResizeObserver(() => this.resize()).observe(canvas);
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => this.resize());
  }

  clear() {
    Object.assign(this, { trace: null, zero: 0, from: 0, to: 4 * MS, head: 0, picked: null, roles: {} });
    this.queue();
  }

  resize() {
    const { canvas } = this;
    const css = getComputedStyle(canvas);
    const color = (name) => css.getPropertyValue(name).trim();
    this.color = Object.fromEntries(["ink", "dim", "line", "bar", "page", "accent", "on-accent"].map((k) => [k, color(`--${k}`)]));
    this.font = css.fontFamily;
    this.w = canvas.clientWidth;
    this.h = canvas.clientHeight;
    this.scale = devicePixelRatio || 1;
    canvas.width = Math.round(this.w * this.scale);
    canvas.height = Math.round(this.h * this.scale);
    this.gutter = this.w < 600 ? 142 : 176;
    this.queue();
  }

  queue() {
    this.frame ??= requestAnimationFrame(() => {
      this.frame = null;
      if (this.w) this.draw();
    });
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
    const gaps = this.rows.filter((r) => r.gap).length;
    const each = (this.h - AXIS - HEAD - gaps * GAP) / (this.rows.length - gaps);
    let y = HEAD;
    for (const row of this.rows) {
      Object.assign(row, { y, h: row.gap ? GAP : each });
      y += row.h;
    }
    this.bottom = y;
  }

  show(from, to) {
    const least = 60; // clocks across a view
    this.from = from;
    this.to = Math.max(to, from + least);
    this.queue();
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
}
