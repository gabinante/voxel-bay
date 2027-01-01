import * as THREE from 'three'
import type { World } from './world'
import { model, vehicleMaterial, halfHeight } from './vehicles'
import { BRIDGE, KIND, STEP, describe, ease, linesOf, locate, rowsOf, when, type Mode, type Net, type Pt, type Row, type Shape, type Vehicle } from './transit'
export interface Item { id: string; x: number; z: number; y?: number; vx?: number; vz?: number; vy?: number; yaw?: number; roll?: number; size?: [number, number, number]; color: string; title: string; sub: string; cam?: string
  model?: string; body?: string; t0?: number; plan?: Plan
  cx?: number; cz?: number; cy?: number; gy?: number; cyaw?: number; croll?: number; sx?: number; sy?: number; live?: Mode }
/** A vehicle on a timetable: its next stop times, and how far (seconds) it is from them while it catches up. */
export interface Plan { agency: string; v: string; rows: Row[]; m: Mode; d?: number; off: number; at: number; p: number; s: number; out: boolean; far?: number; glide?: boolean }
export function planned(agency: string, d: Vehicle): Item {
  const plan: Plan = { agency, v: d.v, rows: rowsOf(d.g), m: d.m, d: d.d, off: 0, at: 0, p: -1, s: 0, out: false }
  const text = (k: 0 | 1) => { const n = linesOf(agency).get(d.v); if (!n) return ''; const q = locate(n, plan.rows, Date.now() / 1000 + plan.off); return describe(agency, n, plan.rows[q?.row ?? 0], q, plan.m, plan.d)[k] }
  return { id: d.id, x: 0, z: 0, color: '#ffffff', live: d.m, plan, get title() { return text(0) }, get sub() { return text(1) } }
}
const CUBE = new THREE.BoxGeometry(1, 1, 1).translate(0, .5, 0)
interface Opt { stem?: boolean; max?: number; cap?: number; off?: boolean }
interface Fleet { mesh: THREE.InstancedMesh; ghost?: THREE.InstancedMesh; liv: THREE.InstancedBufferAttribute; bod: THREE.InstancedBufferAttribute; n: number }
const rgbs = new Map<string, [number, number, number]>(), rgb = (c: string) => { let v = rgbs.get(c); if (!v) rgbs.set(c, v = new THREE.Color(c).toArray() as [number, number, number]); return v }
const turn = (a: number, b: number) => Math.atan2(Math.sin(b - a), Math.cos(b - a))
export class Layer {
  group = new THREE.Group(); items = new Map<string, Item>(); on = true; status: { ok: boolean | null; t?: number; src?: string; err?: string } = { ok: null }
  private cubes?: THREE.InstancedMesh; private stems?: THREE.InstancedMesh; private fleets = new Map<string, Fleet>(); private max: number
  private m = new THREE.Matrix4(); private q = new THREE.Quaternion(); private e = new THREE.Euler(0, 0, 0, 'YXZ'); private p = new THREE.Vector3(); private s = new THREE.Vector3(); private hv = -1; private col = new THREE.Color()
  /** near: distance (m) at which icons start growing to stay visible. */
  constructor(public name: string, public label: string, public color: string, private near: number, private opt: Opt = {}) {
    this.max = opt.max ?? 700; this.on = !opt.off
    const mk = (o: number) => { const mat = new THREE.MeshLambertMaterial({ transparent: o < 1, opacity: o })
      mat.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', 'outgoingLight = max(outgoingLight, diffuseColor.rgb*.75);\n#include <opaque_fragment>') }
      const i = new THREE.InstancedMesh(CUBE, mat, this.max); i.frustumCulled = false; i.count = 0; i.renderOrder = 1; this.group.add(i); return i }
    this.cubes = mk(1); if (opt.stem) this.stems = mk(.35)
  }
  private fleet(k: string, ghost: boolean) {
    const key = ghost ? k + '~' : k; let f = this.fleets.get(key); if (f) return f
    const n = this.max, g = model(k).clone(), liv = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3), bod = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3); g.setAttribute('liv', liv); g.setAttribute('bod', bod)
    const mk = (seen: boolean) => { const mat = vehicleMaterial(seen), i = new THREE.InstancedMesh(g, mat, n); i.frustumCulled = false; i.renderOrder = seen ? 3 : ghost ? 4 : 1
      // Underground vehicles show faintly through whatever covers them; the solid one is there for open cuts and portals.
      if (ghost) mat.transparent = true; this.group.add(i); return i }
    f = { mesh: mk(false), liv, bod, n: 0 }; if (ghost) { f.ghost = mk(true); f.ghost.instanceMatrix = f.mesh.instanceMatrix } this.fleets.set(key, f); return f
  }
  private put(k: string, i: Item, under = false) { const f = this.fleet(k, under); if (f.n >= this.max) return; f.mesh.setMatrixAt(f.n, this.m); f.liv.array.set(rgb(i.color), f.n * 3); f.bod.array.set(rgb(i.body ?? '#eef1f3'), f.n * 3); f.n++ }
  set(list: Item[]) {
    const nx = new Map<string, Item>()
    for (const i of list.slice(0, this.max)) { const o = this.items.get(i.id)
      if (o) { i.cx = o.cx; i.cz = o.cz; i.cy = o.cy; i.gy = o.gy; i.cyaw = o.cyaw; i.croll = o.croll
        if (i.roll === undefined && i.yaw !== undefined && o.yaw !== undefined && i.t0! > o.t0! + 500) i.roll = THREE.MathUtils.clamp(Math.atan(Math.hypot(i.vx ?? 0, i.vz ?? 0) * turn(o.yaw, i.yaw) / ((i.t0! - o.t0!) / 1000) / 9.81), -.6, .6)
        if (i.plan && o.plan) this.follow(i.plan, o.plan) }
      nx.set(i.id, i) }
    this.items = nx; this.hv = -1
  }
  /** Carries a vehicle over to its new plan from where it is drawn now. */
  private follow(a: Plan, b: Plan) {
    const n = linesOf(a.agency).get(a.v), now = Date.now() / 1000; if (!n || a.v !== b.v || !b.out) return
    const t = b.glide ? now + b.off : when(n, a.rows, b.p, b.s, now + b.off); if (t !== null) { a.off = t - now; a.at = now } a.p = b.p; a.s = b.s
  }
  private budget = 0; private A: Pt = { x: 0, z: 0, dx: 0, dz: 0 }; private B: Pt = { x: 0, z: 0, dx: 0, dz: 0 }
  /** Drawn surface under a line. Rails ride the median along the track, over odd voxels; streets take the lowest point across, under trees, and never climb an overpass. */
  private level(w: World, sh: Shape, k: number, rail: number) {
    if (sh.stamp[k] === w.version || sh.kind[k] === 1 || sh.kind[k] === 2 || (sh.stamp[k] >= 0 && this.budget <= 0)) return
    this.budget--; sh.stamp[k] = w.version; const s = k * STEP, P = this.A, wide = rail >= 40, deck = sh.kind[k] === BRIDGE, h: number[] = []
    if (sh.sure[k]) { sh.at(s, P); sh.y[k] = THREE.MathUtils.clamp(w.height(P.x, P.z), sh.base[k], sh.base[k] + 1); return }   // surveyed: at most lifted onto its voxel
    for (const o of wide ? [-rail, -rail / 2, 0, rail / 2, rail] : [-10, 0, 10]) { sh.at(s + o, P); let y = deck ? w.deck(P.x, P.z, P.dx, P.dz) : wide ? w.ground(P.x, P.z) : w.height(P.x, P.z); if (!wide && !deck) for (const c of [-6, -3, 3, 6]) y = Math.min(y, w.height(P.x - P.dz * c, P.z + P.dx * c)); h.push(y) }
    const y = h.sort((a, b) => a - b)[h.length >> 1]; sh.y[k] = deck || wide ? y : y > sh.base[k] + 6 ? sh.base[k] : Math.max(y, sh.base[k] - 6)
  }
  /** Draws a timetabled vehicle; false when it is not out. Its distance along the line is that of its middle, so it can turn back where it stands. */
  private ride(i: Item, now: number, cam: THREE.Camera, w: World) {
    const p = i.plan!; if (p.far && --p.far && p.out) return true      // out of sight: look again in a few frames
    const L = linesOf(p.agency), n: Net | undefined = L.get(p.v), t = now / 1000; p.out = false; if (!n) return false
    p.off = ease(p.off, p.at ? t - p.at : 0); p.at = t; const q = locate(n, p.rows, t + p.off); if (!q) return false
    const r = p.rows[q.row], R = n.routes[r.r], K = KIND[R[3]], sh = L.shape(n.patterns[q.p][0]), A = this.A, B = this.B, y = (s: number) => sh.height(s, k => this.level(w, sh, k, K.rail)); sh.at(q.s, A); p.p = q.p; p.s = q.s; p.glide = !!q.glide; p.out = true
    let gx = 0, gz = 0; if (q.glide) { const x = p.rows[q.row + 1]; L.shape(n.patterns[x.p][0]).at(n.patterns[x.p][2][0], B); gx = (B.x - A.x) * q.glide; gz = (B.z - A.z) * q.glide }
    i.x = i.cx = A.x + gx; i.z = i.cz = A.z + gz; const H = w.ix.half; if (Math.abs(i.x) > H || Math.abs(i.z) > H) return p.out = false
    i.cy = y(q.s); i.color = R[4]; i.model = R[3]; const d = Math.hypot(i.x - cam.position.x, i.cy - cam.position.y, i.z - cam.position.z)
    if (d > K.far) { p.far = 4 + (Math.random() * 5 | 0); return true }
    p.far = 0
    const g = this.near ? Math.min(this.opt.cap ?? 1e9, Math.max(1, d / this.near)) : 1, pitch = (K.len + K.gap) * g, half = K.len * g * .4
    for (let c = 0; c < K.cars; c++) {
      const s = q.s + ((K.cars - 1) / 2 - c) * pitch; sh.at(s + half, A); sh.at(s - half, B); const dx = A.x - B.x, dz = A.z - B.z, l = Math.hypot(dx, dz) || 1, side = K.side * g, ya = y(s + half), yb = y(s - half)
      // keep right, so vehicles in opposite directions pass each other
      this.p.set((A.x + B.x) / 2 - dz / l * side + gx, (ya + yb) / 2, (A.z + B.z) / 2 + dx / l * side + gz); this.q.setFromEuler(this.e.set(THREE.MathUtils.clamp(Math.atan2(ya - yb, l), -.3, .3), Math.atan2(-dx, -dz), 0)); this.m.compose(this.p, this.q, this.s.setScalar(g)); this.put(R[3], i, sh.under(s))
    }
    return true
  }
  /** Vehicles out now, by how their position is known. */
  modes() { const c = { s: 0, e: 0, l: 0, gps: 0 }; for (const i of this.items.values()) if (!i.plan) c.gps++; else if (i.plan.out) c[i.plan.m]++; return c }
  update(now: number, dt: number, cam: THREE.Camera, w: World) {
    this.group.visible = this.on; if (!this.on) return; this.budget = 80
    const reground = this.hv !== w.version; this.hv = w.version; let n = 0, ns = 0; for (const f of this.fleets.values()) f.n = 0
    const grow = (d: number) => this.near ? Math.min(this.opt.cap ?? 1e9, Math.max(1, d / this.near)) : 1
    for (const i of this.items.values()) {
      const age = Math.min(60, (now - (i.t0 ?? now)) / 1000); let top = 4
      if (i.plan) { if (!this.ride(i, now, cam, w) || i.plan.far) { i.sx = 9; continue }
      } else {
        const x = i.x + (i.vx ?? 0) * age, z = i.z + (i.vz ?? 0) * age, e = i.cx === undefined || Math.hypot(i.cx - x, i.cz! - z) > 4000 ? 1 : 1 - Math.exp(-dt * 1.5)
        i.cx = (i.cx ?? x) + (x - (i.cx ?? x)) * e; i.cz = (i.cz ?? z) + (z - (i.cz ?? z)) * e; i.cyaw = (i.cyaw ?? i.yaw ?? 0) + turn(i.cyaw ?? i.yaw ?? 0, i.yaw ?? 0) * e; i.croll = (i.croll ?? 0) + ((i.roll ?? 0) - (i.croll ?? 0)) * Math.min(1, dt)
        if (i.gy === undefined || reground || ((i.vx || i.vz) && Math.random() < .1)) i.gy = i.model ? w.ground(i.cx, i.cz) : w.height(i.cx, i.cz)
        const air = i.y !== undefined, lift = this.name === 'aircraft' ? halfHeight(i.model!) : 0, y = air ? Math.max(i.gy + lift, i.y! + (i.vy ?? 0) * age) : i.gy + lift; i.cy = (i.cy ?? y) + (y - (i.cy ?? y)) * e
        this.p.set(i.cx, i.cy, i.cz); const d = this.p.distanceTo(cam.position), g = grow(d)
        if (i.model) { const v = Math.hypot(i.vx ?? 0, i.vz ?? 0); this.e.set(air && v > 20 ? THREE.MathUtils.clamp(Math.atan2(i.vy ?? 0, v), -.2, .25) + .035 : 0, i.cyaw, air ? i.croll : 0); if (!air) this.p.y += lift * (g - 1)
          this.m.compose(this.p, this.q.setFromEuler(this.e), this.s.setScalar(g)); this.put(i.model, i) }
        else { const z3 = i.size ?? [1, 1, 1]; top = z3[1]; this.m.compose(this.p, this.q.identity(), this.s.set(z3[0] * g, z3[1] * g, z3[2] * g)); this.cubes!.setMatrixAt(n, this.m); this.cubes!.setColorAt(n++, this.col.set(i.color)) }
        top *= g
        if (this.stems && air) { const t = Math.max(.6, d / 1400); this.m.makeScale(t, Math.max(.1, i.cy - i.gy), t).setPosition(i.cx, i.gy, i.cz); this.stems.setMatrixAt(ns, this.m); this.stems.setColorAt(ns++, this.col.set(this.color)) }
      }
      const v = this.p.set(i.cx!, i.cy! + (i.model || i.plan ? 0 : top * .5), i.cz!).project(cam); i.sx = v.z < 1 && v.z > -1 ? v.x : 9; i.sy = v.y
    }
    for (const [m, c] of [[this.cubes, n], [this.stems, ns]] as const) if (m) { m.count = c; m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true }
    for (const f of this.fleets.values()) { f.mesh.count = f.n; if (f.ghost) f.ghost.count = f.n; for (const a of [f.mesh.instanceMatrix, f.liv, f.bod]) { a.clearUpdateRanges(); if (f.n) { a.addUpdateRange(0, f.n * a.itemSize); a.needsUpdate = true } } }
  }
}
