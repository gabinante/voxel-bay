// Moves vehicles along their timetables. The server sends each vehicle's stop times for the next few minutes
// (server/transit.mjs); where it is between stops is a function of the clock alone: it pulls away, cruises and brakes.
// When the times change, the vehicle runs a little faster or slower until it is back on them, so it never jumps or reverses.
// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT
export type Mode = 's' | 'e' | 'l'
export interface Net { v: string; name: string; routes: [id: string, short: string, long: string, kind: string, color: string][]; shapes: { v: number[]; y: number[]; k: [number, number][]; f?: [number, number][] }[]; stops: string[]; patterns: [shape: number, stops: number[], at: number[]][]; heads: string[] }
export interface Row { p: number; r: number; h: number; i0: number; T: Float64Array }
export interface Vehicle { id: string; v: string; m: Mode; d?: number; g: number[][] }
export const rowsOf = (g: number[][]): Row[] => g.map(([p, r, h, i0, ...d]) => { let a = 0; return { p, r, h, i0, T: Float64Array.from(d, x => a += x) } })
/** Length and pace by vehicle kind. far: metres beyond which it is too small to draw. */
export const KIND: Record<string, { cars: number; len: number; gap: number; acc: number; dwell: number; side: number; rail: number; far: number }> = {
  BART: { cars: 6, len: 21.3, gap: .6, acc: 1, dwell: 20, side: 2.4, rail: 60, far: 12000 }, EBART: { cars: 2, len: 20.4, gap: .3, acc: .9, dwell: 20, side: 2.4, rail: 60, far: 12000 },
  OAC: { cars: 3, len: 9, gap: .4, acc: .7, dwell: 20, side: 2, rail: 60, far: 6000 }, CALTRAIN: { cars: 7, len: 24.6, gap: .5, acc: .8, dwell: 40, side: 2.4, rail: 60, far: 12000 },
  LRV: { cars: 1, len: 22.9, gap: 0, acc: 1, dwell: 20, side: 1.9, rail: 20, far: 5000 }, VLRV: { cars: 2, len: 27.4, gap: .5, acc: 1, dwell: 20, side: 1.9, rail: 40, far: 5000 },
  PCC: { cars: 1, len: 14.2, gap: 0, acc: 1, dwell: 15, side: 1.9, rail: 10, far: 4000 }, CABLE: { cars: 1, len: 8.6, gap: 0, acc: .8, dwell: 12, side: 1.7, rail: 10, far: 4000 },
  BUS: { cars: 1, len: 12.2, gap: 0, acc: 1.1, dwell: 12, side: 2.8, rail: 0, far: 4000 }, VBUS: { cars: 1, len: 12.2, gap: 0, acc: 1.1, dwell: 12, side: 2.8, rail: 0, far: 4000 },
}
/** Metres covered `t` seconds into a run of `T` seconds over `D` metres, at an even rate of pulling away and braking. */
export function run(t: number, T: number, D: number, acc: number) {
  if (t >= T || T <= 0) return D; if (t <= 0) return 0
  const q = T * T - 4 * D / acc, a = q > 0 ? Math.max(1, (T - Math.sqrt(q)) / 2) : T / 2, v = D / (T - a)
  return t < a ? v / a * t * t / 2 : t < T - a ? v * (t - a / 2) : D - v / a * (T - t) ** 2 / 2
}
export interface Pos { row: number; p: number; s: number; next: number; eta: number; glide?: number }
/** Buses call at about two stops in three. */
const calls = (k: string, p: number, i: number) => k !== 'BUS' && k !== 'VBUS' || (Math.imul(p * 131 + i, 2654435761) >>> 0) / 2 ** 32 < .66
/** Seconds of leg i spent standing at its first stop: taken out of the run where the timetable gives no stop of its own. */
function dwell(n: Net, w: Row, j: number) { const k = n.routes[w.r][3], i = w.i0 + j, T = w.T; return i && T[2 * j + 1] - T[2 * j] < 5 && calls(k, w.p, i) ? Math.min(KIND[k].dwell, .3 * (T[2 * j + 2] - T[2 * j + 1])) : 0 }
const along = (n: Net, w: Row, j: number, t: number) => { const S = n.patterns[w.p][2], T = w.T, i = w.i0 + j, d = dwell(n, w, j), t0 = T[2 * j + 1] + d; return S[i] + run(t - t0, T[2 * j + 2] - t0, S[i + 1] - S[i], KIND[n.routes[w.r][3]].acc) }
/** Where the vehicle is at time t (epoch seconds), or null when it is not out. */
export function locate(n: Net, rows: Row[], t: number): Pos | null {
  for (let r = 0; r < rows.length; r++) {
    const w = rows[r], T = w.T, m = T.length / 2, S = n.patterns[w.p][2]
    if (t < T[0]) return null
    if (t > T[2 * m - 1]) {      // crossing to the platform or stop where its next trip starts
      const x = rows[r + 1]; if (x && t < x.T[0] && x.T[0] - T[2 * m - 1] <= 40 && x.i0 === 0) return { row: r, p: w.p, s: S[w.i0 + m - 1], next: x.i0, eta: 0, glide: (t - T[2 * m - 1]) / (x.T[0] - T[2 * m - 1]) }
      continue
    }
    let j = 0; while (j < m - 1 && T[2 * j + 2] <= t) j++
    if (t <= T[2 * j + 1] || j === m - 1) return { row: r, p: w.p, s: S[w.i0 + j], next: w.i0 + j, eta: 0 }
    return { row: r, p: w.p, s: along(n, w, j, t), next: w.i0 + j + 1, eta: T[2 * j + 2] - t }
  }
  return null
}
/** The time nearest `t` at which the plan puts the vehicle at distance s of pattern p, or null if it never does. */
export function when(n: Net, rows: Row[], p: number, s: number, t: number): number | null {
  const w = rows.find(w => w.p === p); if (!w) return null
  const S = n.patterns[p][2], T = w.T, m = T.length / 2, clamp = (a: number, b: number) => Math.max(a, Math.min(b, t))
  if (s <= S[w.i0] + .5) return clamp(T[0], T[1]); if (s >= S[w.i0 + m - 1] - .5) return clamp(T[2 * m - 2], T[2 * m - 1])
  for (let j = 0; j < m - 1; j++) { const i = w.i0 + j
    if (Math.abs(s - S[i]) <= .5) return clamp(T[2 * j], T[2 * j + 1] + dwell(n, w, j)); if (s > S[i + 1] - .5) continue
    let a = T[2 * j + 1], b = T[2 * j + 2]; for (let k = 0; k < 24; k++) { const c = (a + b) / 2; if (along(n, w, j, c) < s) a = c; else b = c } return b }
  return null
}
/** Takes up a changed plan at a quarter of real time, so a vehicle runs at 75% to 125% of its pace meanwhile. */
export const ease = (off: number, dt: number) => Math.abs(off) > 600 ? 0 : off > 0 ? Math.max(0, off - dt * .25) : Math.min(0, off + dt * .25)

export const STEP = 20, BRIDGE = 3
export interface Pt { x: number; z: number; dx: number; dz: number }
/** A route's line in world metres. Extends straight past either end. */
export class Shape {
  x: Float64Array; z: Float64Array; s: Float64Array; base: Float32Array; kind: Uint8Array; sure: Uint8Array; y: Float32Array; stamp: Int32Array
  constructor(sh: Net['shapes'][number]) {
    const n = sh.v.length / 2, m = sh.y.length; this.x = new Float64Array(n); this.z = new Float64Array(n); this.s = new Float64Array(n); this.base = new Float32Array(m); this.kind = new Uint8Array(m); this.y = new Float32Array(m); this.stamp = new Int32Array(m).fill(-1)
    for (let i = 0, a = 0, b = 0; i < n; i++) { a += sh.v[2 * i]; b += sh.v[2 * i + 1]; this.x[i] = a / 10; this.z[i] = b / 10; if (i) this.s[i] = this.s[i - 1] + Math.hypot(this.x[i] - this.x[i - 1], this.z[i] - this.z[i - 1]) }
    for (let i = 0, a = 0; i < m; i++) this.base[i] = (a += sh.y[i]) / 2
    this.sure = new Uint8Array(m); for (const [a, b] of sh.f ?? []) this.sure.fill(1, a, b); this.y.set(this.base); sh.k.forEach(([i, k], j) => this.kind.fill(k, i, sh.k[j + 1]?.[0] ?? m))
  }
  at(s: number, o: Pt) {
    const S = this.s; let lo = 0, hi = S.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (S[m] <= s) lo = m; else hi = m }
    const l = S[hi] - S[lo] || 1; o.dx = (this.x[hi] - this.x[lo]) / l; o.dz = (this.z[hi] - this.z[lo]) / l; o.x = this.x[lo] + o.dx * (s - S[lo]); o.z = this.z[lo] + o.dz * (s - S[lo]); return o
  }
  under(s: number) { const k = this.kind[Math.max(0, Math.min(this.kind.length - 1, Math.round(s / STEP)))]; return k === 1 || k === 2 }
  height(s: number, sample: (k: number) => void) {
    const m = this.y.length - 1, u = Math.max(0, Math.min(m, s / STEP)), k = Math.min(m - 1, Math.floor(u)); if (m < 1) return this.y[0]
    sample(k); sample(k + 1); return this.y[k] + (this.y[k + 1] - this.y[k]) * (u - k)
  }
}
/** A timetable's routes and shapes, fetched once and again when the server has a newer one. */
export class Lines {
  net?: Net; private shapes: Shape[] = []; private asked = 0
  agency: string; constructor(agency: string) { this.agency = agency }
  get(v: string): Net | undefined {
    if (this.net?.v === v) return this.net
    if (Date.now() - this.asked > 10000) { this.asked = Date.now(); fetch(`${base}/api/transit/${this.agency}`, { cache: 'no-store' }).then(r => r.ok ? r.json() : Promise.reject(Error(String(r.status)))).then((n: Net) => { this.net = n; this.shapes = [] }).catch(e => console.warn('timetable', this.agency, e)) }
  }
  shape(i: number) { return this.shapes[i] ??= new Shape(this.net!.shapes[i]) }
}
let base = ''
export const transitFrom = (b: string) => { base = b }
const lines = new Map<string, Lines>()
export const linesOf = (a: string) => { let l = lines.get(a); if (!l) lines.set(a, l = new Lines(a)); return l }
const late = (d = 0) => { const m = Math.round(Math.abs(d) / 60); return m ? `${m} min ${d > 0 ? 'late' : 'early'}` : 'on time' }
/** Says what kind of position this is, in every hover. */
export function describe(agency: string, n: Net, w: Row, q: Pos | null, m: Mode, d?: number): [title: string, sub: string] {
  const R = n.routes[w.r], to = n.heads[w.h], stop = q && n.stops[n.patterns[w.p][1][q.next]]
  const what = m === 's' ? 'Scheduled position, not live.' : m === 'e' ? `Estimated from live arrival predictions, not GPS; ${late(d)}.` : `Live: placed by its last GPS report, ${late(d)}, and moved by the timetable in between.`
  return [agency === 'bart' ? `To ${to}` : agency === 'caltrain' ? `Caltrain ${R[1]} to ${to}` : `${n.name} ${R[1]} to ${to}`, `${what} ${!q ? '' : q.eta ? `Next stop ${stop}, ${q.eta < 45 ? 'arriving' : Math.round(q.eta / 60) + ' min'}.` : `At ${stop}.`}${KIND[R[3]].cars > 1 ? ' Train length is typical, not reported.' : ''}`]
}
