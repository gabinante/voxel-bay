import * as THREE from 'three'
import { U, FOG, type World } from './world'
export interface Current { x: number; z: number; u: number; v: number; name: string }
const N = 2600
/** Streaks that drift with NOAA's predicted tidal currents. Direction and relative speed are real; motion is sped up to be visible. */
export class Flow {
  mesh: THREE.Mesh; stations: Current[] = []; on = true
  private a = new Float32Array(N * 4); private b = new Float32Array(N * 2); private life = new Float32Array(N); private g = new THREE.InstancedBufferGeometry(); private A: THREE.InstancedBufferAttribute; private B: THREE.InstancedBufferAttribute; private R = 0
  constructor(private w: World) {
    this.g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0]), 3)); this.g.setIndex([0, 1, 2, 0, 2, 3])
    this.g.setAttribute('ia', this.A = new THREE.InstancedBufferAttribute(this.a, 4)); this.g.setAttribute('ib', this.B = new THREE.InstancedBufferAttribute(this.b, 2)); this.g.instanceCount = N
    this.mesh = new THREE.Mesh(this.g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { ...U, uW: { value: 1 } },
      vertexShader: `attribute vec4 ia; attribute vec2 ib; uniform float uTide,uW; varying float a,s; varying vec3 w; void main(){ float L=length(ia.zw)+1e-6; vec2 d=ia.zw/L, n=vec2(-d.y,d.x); vec2 p=ia.xy+d*(position.y-1.)*L+n*position.x*uW*.5*position.y;
        w=vec3(p.x,uTide+.7+uW*.25,p.y); a=ib.x*position.y; s=ib.y; gl_Position=projectionMatrix*viewMatrix*vec4(w,1.); }`,
      fragmentShader: `${FOG} uniform float uNight; varying float a,s; varying vec3 w; void main(){ vec3 c=mix(vec3(.25,.6,.75),vec3(1.,.95,.8),smoothstep(.2,1.6,s)); gl_FragColor=vec4(tone(fogged(c*(1.-uNight*.6),w)),a*.6); }` }))
    this.mesh.frustumCulled = false; this.mesh.renderOrder = 2
  }
  /** Inverse-distance blend of nearby stations; null when none is close enough to speak for this water. */
  at(x: number, z: number): [number, number] | null {
    let su = 0, sv = 0, sw = 0, near = 1e18; for (const s of this.stations) { const d = (s.x - x) ** 2 + (s.z - z) ** 2; near = Math.min(near, d); const k = 1 / (d + 9e4) ** 1.5; su += s.u * k; sv += s.v * k; sw += k }
    return sw && near < 1e8 ? [su / sw, sv / sw] : null
  }
  update(dt: number, cam: THREE.Vector3, target: THREE.Vector3) {
    this.mesh.visible = this.on && this.stations.length > 0; if (!this.mesh.visible) return
    const dist = cam.distanceTo(target), R = Math.min(45000, Math.max(700, dist * 1.3)), k = R / 60, jump = this.R && Math.abs(Math.log2(R / this.R)) > .5; if (!this.R || jump) this.R = R
    ;(this.mesh.material as THREE.ShaderMaterial).uniforms.uW.value = dist * .0022; let tries = 500
    for (let i = 0; i < N; i++) {
      const o = i * 4; this.life[i] -= dt; let x = this.a[o], z = this.a[o + 1]
      if (this.life[i] <= 0 || jump || Math.hypot(x - target.x, z - target.z) > R * 1.2) {
        this.b[i * 2] = 0; this.life[i] = 0; if (tries-- <= 0) continue
        const r = R * Math.sqrt(Math.random()), t = Math.random() * 6.283; x = target.x + Math.cos(t) * r; z = target.z + Math.sin(t) * r; if (!this.w.isWater(x, z)) continue; this.life[i] = 2 + Math.random() * 4; this.a[o] = x; this.a[o + 1] = z
      }
      const c = this.at(x, z); if (!c || !this.w.isWater(x, z)) { this.life[i] = 0; this.b[i * 2] = 0; continue }
      const s = Math.hypot(c[0], c[1]); this.a[o] = x + c[0] * k * dt; this.a[o + 1] = z - c[1] * k * dt; this.a[o + 2] = c[0] * k * 1.3; this.a[o + 3] = -c[1] * k * 1.3
      this.b[i * 2] += (Math.min(1, this.life[i]) * Math.min(1, .25 + s) - this.b[i * 2]) * Math.min(1, dt * 3); this.b[i * 2 + 1] = s
    }
    this.A.needsUpdate = this.B.needsUpdate = true
  }
}
export class Rain {
  mesh: THREE.LineSegments; amount = 0; private u = { uC: { value: new THREE.Vector3() }, uA: { value: 0 }, uWd: { value: new THREE.Vector2() } }
  constructor() {
    const n = 9000, p = new Float32Array(n * 6), e = new Float32Array(n * 2); for (let i = 0; i < n; i++) { const r = [Math.random(), Math.random(), Math.random()]; p.set([...r, ...r], i * 6); e[i * 2 + 1] = 1 }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('e', new THREE.BufferAttribute(e, 1))
    this.mesh = new THREE.LineSegments(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { ...U, ...this.u },
      vertexShader: `attribute float e; uniform vec3 uC; uniform vec2 uWd; uniform float uTime; varying float a; void main(){ vec3 B=vec3(160.,110.,160.), v=vec3(uWd.x,-9.5,uWd.y); vec3 q=mod(position*B+v*uTime*(.9+position.x*.2)-uC,B)-B*.5+uC; q-=v*.11*e; a=1.-smoothstep(40.,80.,length(q-uC)); gl_Position=projectionMatrix*viewMatrix*vec4(q,1.); }`,
      fragmentShader: `uniform float uA,uNight; varying float a; void main(){ gl_FragColor=vec4(vec3(.78,.84,.9)*(1.-uNight*.55),a*uA); }` }))
    this.mesh.frustumCulled = false; this.mesh.renderOrder = 7; this.mesh.visible = false
  }
  update(cam: THREE.Vector3, wind: THREE.Vector2, ceiling: number) { this.mesh.visible = this.amount > 0 && cam.y < ceiling; this.u.uC.value.copy(cam); this.u.uWd.value.copy(wind); this.u.uA.value = .18 + this.amount * .3; this.mesh.geometry.setDrawRange(0, Math.floor(9000 * this.amount) * 2) }
}
