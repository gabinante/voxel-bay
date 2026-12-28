import * as THREE from 'three'
import type { World } from './world'
import { model, vehicleMaterial, halfHeight } from './vehicles'
export interface Item { id: string; x: number; z: number; y?: number; vx?: number; vz?: number; vy?: number; yaw?: number; roll?: number; size?: [number, number, number]; color: string; title: string; sub: string; cam?: string
  model?: string; body?: string; cars?: number; under?: number; path?: [number, number][]; f?: number; dur?: number; t0?: number
  cx?: number; cz?: number; cy?: number; gy?: number; cyaw?: number; croll?: number; sx?: number; sy?: number; len?: number; s?: number; y0?: number; y1?: number }
const CUBE = new THREE.BoxGeometry(1, 1, 1).translate(0, .5, 0)
interface Opt { stem?: boolean; max?: number; cap?: number; ghost?: boolean }
interface Fleet { mesh: THREE.InstancedMesh; ghost?: THREE.InstancedMesh; liv: THREE.InstancedBufferAttribute; bod: THREE.InstancedBufferAttribute; n: number }
const turn = (a: number, b: number) => Math.atan2(Math.sin(b - a), Math.cos(b - a))
export class Layer {
  group = new THREE.Group(); items = new Map<string, Item>(); on = true; status: { ok: boolean | null; t?: number; src?: string; err?: string } = { ok: null }
  private cubes?: THREE.InstancedMesh; private stems?: THREE.InstancedMesh; private fleets = new Map<string, Fleet>(); private max: number
  private m = new THREE.Matrix4(); private q = new THREE.Quaternion(); private e = new THREE.Euler(0, 0, 0, 'YXZ'); private p = new THREE.Vector3(); private s = new THREE.Vector3(); private hv = -1; private col = new THREE.Color()
  /** near: distance (m) at which icons start growing to stay visible. */
  constructor(public name: string, public label: string, public color: string, private near: number, private opt: Opt = {}) {
    this.max = opt.max ?? 700
    const mk = (o: number) => { const mat = new THREE.MeshLambertMaterial({ transparent: o < 1, opacity: o })
      mat.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', 'outgoingLight = max(outgoingLight, diffuseColor.rgb*.75);\n#include <opaque_fragment>') }
      const i = new THREE.InstancedMesh(CUBE, mat, this.max); i.frustumCulled = false; i.count = 0; i.renderOrder = 1; this.group.add(i); return i }
    this.cubes = mk(1); if (opt.stem) this.stems = mk(.35)
  }
  private fleet(k: string) {
    let f = this.fleets.get(k); if (f) return f
    const n = this.max, g = model(k).clone(), liv = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3), bod = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3); g.setAttribute('liv', liv); g.setAttribute('bod', bod)
    const mk = (ghost: boolean) => { const mat = vehicleMaterial(ghost), i = new THREE.InstancedMesh(g, mat, n); i.frustumCulled = false; i.renderOrder = ghost ? 3 : this.opt.ghost ? 4 : 1
      // Draw the ghost before its own vehicle, so it is only ever hidden by terrain and buildings.
      if (this.opt.ghost) mat.transparent = true; this.group.add(i); return i }
    f = { mesh: mk(false), liv, bod, n: 0 }; if (this.opt.ghost) { f.ghost = mk(true); f.ghost.instanceMatrix = f.mesh.instanceMatrix } this.fleets.set(k, f); return f
  }
  private put(k: string, i: Item) { const f = this.fleet(k); if (f.n >= this.max) return; f.mesh.setMatrixAt(f.n, this.m); this.col.set(i.color).toArray(f.liv.array, f.n * 3); this.col.set(i.body ?? '#eef1f3').toArray(f.bod.array, f.n * 3); f.n++ }
  set(list: Item[]) {
    const nx = new Map<string, Item>()
    for (const i of list.slice(0, this.max)) { const o = this.items.get(i.id)
      if (o) { i.cx = o.cx; i.cz = o.cz; i.cy = o.cy; i.gy = o.gy; i.cyaw = o.cyaw; i.croll = o.croll
        if (i.roll === undefined && i.yaw !== undefined && o.yaw !== undefined && i.t0! > o.t0! + 500) i.roll = THREE.MathUtils.clamp(Math.atan(Math.hypot(i.vx ?? 0, i.vz ?? 0) * turn(o.yaw, i.yaw) / ((i.t0! - o.t0!) / 1000) / 9.81), -.6, .6)
        if (i.path && o.path && o.path.length === i.path.length && o.path[0][0] === i.path[0][0]) { i.s = o.s; i.len = o.len; i.y0 = o.y0; i.y1 = o.y1 } }
      nx.set(i.id, i) }
    this.items = nx; this.hv = -1
  }
  /** Point and heading at arc length s along a path; extends straight past either end. */
  private along(P: [number, number][], s: number): [number, number, number] {
    if (P.length < 2) return [P[0][0], P[0][1] - s, 0]
    let k = 0, l = Math.hypot(P[1][0] - P[0][0], P[1][1] - P[0][1]); while (k < P.length - 2 && s > l) { s -= l; k++; l = Math.hypot(P[k + 1][0] - P[k][0], P[k + 1][1] - P[k][1]) }
    const dx = P[k + 1][0] - P[k][0], dz = P[k + 1][1] - P[k][1], u = s / (l || 1); return [P[k][0] + dx * u, P[k][1] + dz * u, Math.atan2(-dx, -dz)]
  }
  /** Track height: the median along the line, so trains glide over single tall or missing voxels. */
  private level(w: World, P: [number, number][], s: number) { return [-60, -30, 0, 30, 60].map(o => { const [x, z] = this.along(P, s + o); return w.ground(x, z) }).sort((a, b) => a - b)[2] }
  update(now: number, dt: number, cam: THREE.Camera, w: World) {
    this.group.visible = this.on; if (!this.on) return
    const reground = this.hv !== w.version; this.hv = w.version; let n = 0, ns = 0; for (const f of this.fleets.values()) f.n = 0
    const grow = (d: number) => this.near ? Math.min(this.opt.cap ?? 1e9, Math.max(1, d / this.near)) : 1
    for (const i of this.items.values()) {
      const age = Math.min(60, (now - (i.t0 ?? now)) / 1000); let top = 4
      if (i.path) {
        i.len ??= i.path.slice(1).reduce((a, b, k) => a + Math.hypot(b[0] - i.path![k][0], b[1] - i.path![k][1]), 0)
        const to = Math.min(1, i.f! + (i.dur ? age / i.dur : 0)) * i.len; i.s = i.s === undefined || Math.abs(i.s - to) > 3000 ? to : i.s + (to - i.s) * (1 - Math.exp(-dt * 1.2))
        const E = i.path[i.path.length - 1]; if (i.y0 === undefined || reground) { i.y0 = w.height(...i.path[0]); i.y1 = w.height(...E) }
        const [hx, hz] = this.along(i.path, i.s), d = Math.hypot(hx - cam.position.x, cam.position.y, hz - cam.position.z), g = grow(d), pitch = 21.9 * g
        for (let c = 0; c < (i.cars ?? 1); c++) {
          const s = i.s - (c + .5) * pitch, [x, z, yaw] = this.along(i.path, s), grade = i.y0! + (i.y1! - i.y0!) * THREE.MathUtils.clamp(s / (i.len || 1), 0, 1)
          // hills are tunnelled through, not climbed; subways and the Transbay Tube run below ground
          const y = i.under === 2 ? Math.min(-14, grade - 14) : i.under ? grade - 15 : Math.min(this.level(w, i.path, s), grade + 14)
          // keep right, so trains in opposite directions pass each other
          const side = 2.4 * g; this.m.compose(this.p.set(x + Math.cos(yaw) * side, y, z - Math.sin(yaw) * side), this.q.setFromAxisAngle(THREE.Object3D.DEFAULT_UP, yaw), this.s.setScalar(g)); this.put(i.model!, i); if (c === 0) { i.cx = x; i.cz = z; i.cy = y }
        }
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
      const v = this.p.set(i.cx!, i.cy! + (i.model ? 0 : top * .5), i.cz!).project(cam); i.sx = v.z < 1 && v.z > -1 ? v.x : 9; i.sy = v.y
    }
    for (const [m, c] of [[this.cubes, n], [this.stems, ns]] as const) if (m) { m.count = c; m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true }
    for (const f of this.fleets.values()) { f.mesh.count = f.n; if (f.ghost) f.ghost.count = f.n; f.mesh.instanceMatrix.needsUpdate = f.liv.needsUpdate = f.bod.needsUpdate = true }
  }
}
