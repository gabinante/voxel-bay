// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT
// One controller for the two things that cost frame time: the render scale (cost per pixel) and World.detail (cost per
// voxel face). One of them moves at a time, by the median frame of half a second, and is then left to settle. If a
// step down did not help, it is undone and the other one is used. A step up that could not hold is undone. After any step
// down nothing is raised for a while, twice as long each time (up to 5 minutes), so neither goes back and forth;
// clear headroom or a much lighter view ends the wait.
const SLOW = 20, FAST = 17.5, WINDOW = 500, HOME = 4                    // ms; HOME: the detail to aim for before full sharpness
const SCALES = [.6, .7, .8, .9, 1, 1.15, 1.3, 1.5, 1.75, 2], DETAILS = [1.6, 2, 2.4, 2.8, 3.2, 3.6, HOME, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9]
type Lever = { steps: number[]; i: number; apply: (v: number) => void; useless: number; dull: number }
export interface Load { pending: number; quads: number }
export class Resolution {
  locked = false; private scale: Lever; private detail: Lever; private max: () => number; private top = 0
  private f: number[] = []; private sum = 0; private fast = 0; private slow = 0; private settle = 2; private blocked = 0; private wait = 10e3; private at = 0
  private down?: { lever: Lever; from: number; ms: number; n: number }; private up?: { lever: Lever; from: number; at: number }
  constructor(scale: (v: number) => void, detail: (v: number) => void, max: () => number) {
    const lever = (steps: number[], i: number, apply: (v: number) => void): Lever => ({ steps, i, apply, useless: 0, dull: 60e3 })
    this.max = max; this.scale = lever([], 0, scale); this.detail = lever(DETAILS, DETAILS.indexOf(HOME), detail); this.rebuild(); detail(HOME)
  }
  get state() { return { scale: this.scale.steps[this.scale.i], detail: this.detail.steps[this.detail.i] } }
  private rebuild() {
    const s = this.scale, full = s.i === s.steps.length - 1, was = s.steps[s.i]; this.top = this.max(); s.steps = [...SCALES.filter(v => v < this.top - .01), this.top]
    s.i = s.steps.length - 1; if (!full) while (s.i > 0 && s.steps[s.i] > was + .01) s.i--
    s.apply(s.steps[s.i])
  }
  private set(l: Lever, i: number) { l.i = i; this.fast = this.slow = 0; l.apply(l.steps[i]); this.settle = l === this.scale ? 1 : 2 }     // the window after a change carries its own cost
  private hold(now: number, quads: number) { this.blocked = now + this.wait; this.wait = Math.min(300e3, this.wait * 2); this.at = quads }
  /** ms: time since the last frame. Call every frame. */
  frame(ms: number, now: number, load: Load) {
    if (this.locked || ms > 1000) { this.f = []; this.sum = 0; return }
    this.f.push(ms); this.sum += ms; if (this.sum < WINDOW || this.f.length < 8) return
    const m = this.f.sort((a, b) => a - b)[this.f.length >> 1], mean = this.sum / this.f.length, { scale: s, detail: d } = this; this.f = []; this.sum = 0
    if (this.max() !== this.top) { this.rebuild(); this.settle = 2; this.down = this.up = undefined; return }
    if (load.pending && this.down?.lever === d) return          // new tiles still coming: the step has not shown its effect
    if (this.settle > 0) { this.settle--; return }
    if (m <= SLOW) this.down = undefined
    if (m > SLOW) {
      this.fast = 0; if (++this.slow < (load.pending ? 4 : 2)) return
      const u = this.up; this.up = undefined
      if (u && now - u.at < 20e3) { this.hold(now, load.quads); this.set(u.lever, u.from); return }
      const can = (l: Lever, floor = 0) => l.i > floor && now >= l.useless && !(l === d && load.pending); let t = this.down
      if (t && mean < t.ms * .94) t = undefined
      if (t && (t.n > 1 || !can(t.lever))) { t.lever.useless = now + t.lever.dull; t.lever.dull = Math.min(1800e3, t.lever.dull * 3); this.down = undefined; this.set(t.lever, t.from); return }
      const l = t?.lever ?? (can(s, s.steps.findIndex(v => v >= this.top * .7)) ? s : can(d, 2) ? d : can(s) ? s : can(d) ? d : undefined); if (!l) return
      let j = l.i - 1; if (l === s) { const want = s.steps[s.i] * Math.sqrt(SLOW / m); while (j > 0 && j > s.i - 3 && s.steps[j] > want) j-- } else if (m > 28) j = Math.max(0, j - 1)
      if (!t) this.hold(now, load.quads)
      this.down = t ? { ...t, n: t.n + 1 } : { lever: l, from: l.i, ms: mean, n: 1 }; this.set(l, j)
    } else if (m < FAST && !load.pending) {
      this.slow = 0; if (m < SLOW / 2 || load.quads < this.at * .6) this.blocked = 0
      if (++this.fast < (this.wait > 40e3 ? 12 : 4) || now < this.blocked) return
      const l = d.i < DETAILS.indexOf(HOME) ? d : s.i < s.steps.length - 1 ? s : load.quads < 12e6 && d.i < d.steps.length - 1 ? d : undefined
      if (l) { this.up = { lever: l, from: l.i, at: now }; this.set(l, l.i + 1) }
    } else this.fast = this.slow = 0
  }
}
