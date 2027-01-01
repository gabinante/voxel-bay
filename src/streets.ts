// Street names painted on the roads (placed by pipeline/names.py). Every letter is a quad lying on the street and
// following its curve and slope. Heights come from the 1 m tiles on screen, so a label always matches the ground drawn.
// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT
import { BASE } from './region'
import * as THREE from 'three'
import { FOG, U, type World } from './world'
const HEIGHT = [9, 7, 6, 5, 3.8, 3], CHUNK = 2048, STRIDE = 22      // cap height (m) by road class, as in names.py
const PX = 64, PAD = 9, TRACK = .05, FONT = `700 ${PX}px "Avenir Next",Avenir,"Segoe UI",system-ui,sans-serif`
const vert = `attribute vec3 aPosF,aDirF,aPosR,aDirR,aChord,aSize; attribute vec4 aUV; uniform float uFocal,uReach; ${FOG}
varying vec2 vUv; varying float vA;
void main(){
  // left to right, and steeper than 60 degrees on screen bottom to top, as maps print it
  vec3 cv=(viewMatrix*vec4(aChord,0.)).xyz; bool flip=cv.x+.58*cv.y<0.; vec3 p=flip?aPosR:aPosF, t=flip?aDirR:aDirF;
  vec3 w=p+t*position.x*aSize.x+normalize(cross(vec3(0.,1.,0.),t))*position.y*aSize.y, c=cameraPosition-w; float d=length(c), slant=c.y/d;
  float px=aSize.z*uFocal/d*max(slant,.15);
  vA=smoothstep(5.5,8.5,px)*smoothstep(.04,.2,slant)*(1.-smoothstep(.8,1.,length(vec3(c.x,max(c.y-100.,0.),c.z))/uReach));
  vA*=fogged(vec3(1.),w).r-fogged(vec3(0.),w).r;
  w+=c/d*(.5+.008*d);      // towards the viewer, so kerbs and voxel steps do not cut the letters
  gl_Position=vA>.004?projectionMatrix*viewMatrix*vec4(w,1.):vec4(2.,2.,2.,1.); vUv=mix(aUV.xy,aUV.zw,position.xy+.5); }`
const frag = `uniform sampler2D uAtlas; uniform float uPass,uNight; varying vec2 vUv; varying float vA;
void main(){ vec4 s=texture2D(uAtlas,vUv); float a=(uPass<.5?s.g*.7:s.r)*vA; if(a<.01) discard;
  gl_FragColor=vec4(uPass<.5?vec3(.015,.018,.024):vec3(mix(.95,.72,uNight)),a); }`

interface Label { text: string; cls: number; path: number[]; mid: [number, number]; src?: object; rows?: Float32Array | null }
interface Glyph { u0: number; v0: number; u1: number; v1: number; w: number; adv: number }
const meas = document.createElement('canvas').getContext('2d')!
let CAP = .7 * PX
/** One texture for all letters: red is the letter, green the letter with its halo. */
function atlas(aniso: number) {
  meas.font = FONT; CAP = meas.measureText('H').actualBoundingBoxAscent
  const W = 1024, half = Math.ceil(CAP * .92), cell = 2 * (half + PAD), at: [string, number, number, number, number][] = []; let x = 0, y = 0
  for (let c = 33; c < 0x180; c++) { if (c > 126 && c < 0xc0) continue
    const ch = String.fromCharCode(c), adv = meas.measureText(ch).width, w = Math.ceil(adv + 2 * PAD); if (x + w > W) { x = 0; y += cell } at.push([ch, x, y, w, adv]); x += w }
  const H = y + cell, draw = (halo: boolean) => {
    const g = Object.assign(document.createElement('canvas'), { width: W, height: H }).getContext('2d')!
    Object.assign(g, { font: FONT, fillStyle: '#fff', strokeStyle: '#fff', lineJoin: 'round', lineWidth: 12 })
    for (const [ch, x, y] of at) { const by = y + PAD + half + CAP / 2; if (halo) g.strokeText(ch, x + PAD, by); g.fillText(ch, x + PAD, by) }
    return g.getImageData(0, 0, W, H).data }
  const f = draw(false), h = draw(true), data = new Uint8Array(W * H * 2); for (let i = 0; i < W * H; i++) { data[i * 2] = f[i * 4 + 3]; data[i * 2 + 1] = h[i * 4 + 3] }
  const tex = new THREE.DataTexture(data, W, H, THREE.RGFormat); Object.assign(tex, { generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, anisotropy: aniso, needsUpdate: true })
  return { tex, cell, glyphs: new Map<string, Glyph>(at.map(([ch, x, y, w, adv]) => [ch, { u0: x / W, v0: (y + cell) / H, u1: (x + w) / W, v1: y / H, w, adv }])) }
}

export class Streets {
  on = true; group = new THREE.Group(); shown = 0; dropped = 0
  private atlas: ReturnType<typeof atlas>; private chunks = new Map<string, Map<string, Label[]> | null>(); private cur: Label[] = []; private frame = 0
  private u = { uAtlas: { value: null as THREE.Texture | null }, uFocal: { value: 1000 }, uReach: { value: 512 }, uFog: U.uFog, uFogD: U.uFogD, uFogH: U.uFogH, uNight: U.uNight }
  private geo = new THREE.InstancedBufferGeometry(); private buf = new Float32Array(0)
  constructor(private world: World, aniso: number, panel?: HTMLElement) {
    this.atlas = atlas(aniso); this.u.uAtlas.value = this.atlas.tex
    const quad = new THREE.PlaneGeometry(1, 1); this.geo.setIndex(quad.index); this.geo.setAttribute('position', quad.getAttribute('position')); this.geo.instanceCount = 0
    for (const pass of [0, 1]) {      // every halo before any letter, so a halo never covers its neighbour
      const m = new THREE.Mesh(this.geo, new THREE.ShaderMaterial({ vertexShader: vert, fragmentShader: frag, transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { ...this.u, uPass: { value: pass } } }))
      m.frustumCulled = false; m.renderOrder = 10 + pass; this.group.add(m)
    }
    if (panel) { const e = document.createElement('label'); e.className = 'layer'; e.innerHTML = '<input type="checkbox" checked><i class="sw" style="background:#eef2f4"></i><span>Street names</span><span class="n"></span>'; e.title = 'Shown up close, where the ground is drawn in 1 m voxels.'; e.querySelector('input')!.onchange = v => { this.on = (v.target as HTMLInputElement).checked }; panel.append(e) }
  }
  private tile(x: number, z: number) { const H = this.world.ix.half; return this.world.tiles.get(`0/${Math.floor((x + H) / 128)}_${Math.floor((z + H) / 128)}`) }
  /** Whether a 1 m tile is on screen, itself or as the 0.5 m tiles that replace it. */
  private drawn(key: string) {
    if (this.world.tiles.get(key)?.mesh?.visible) return true
    const [x, z] = key.slice(2).split('_').map(Number); return [0, 1, 2, 3].some(q => this.world.tiles.get(`-1/${2 * x + (q & 1)}_${2 * z + (q >> 1)}`)?.mesh?.visible)
  }
  private async load(key: string) {
    this.chunks.set(key, null)
    try {
      const r = await fetch(`${BASE}/api/names/${key}`); if (!r.ok) throw Error(String(r.status))
      const [cx, cz] = key.split('_').map(Number), H = this.world.ix.half, by = new Map<string, Label[]>()
      for (const [text, cls, q] of await r.json() as [string, number, number[]][]) {
        const path = q.map((v, i) => v / 10 + (i & 1 ? cz : cx) * CHUNK - H), n = path.length >> 2 << 1, two = path.length === 4
        const mid: [number, number] = two ? [(path[0] + path[2]) / 2, (path[1] + path[3]) / 2] : [path[n], path[n + 1]], k = `0/${Math.floor((mid[0] + H) / 128)}_${Math.floor((mid[1] + H) / 128)}`
        by.has(k) || by.set(k, []); by.get(k)!.push({ text, cls, path, mid })
      }
      this.chunks.set(key, by)
    } catch (e) { console.warn('street names', key, e); setTimeout(() => this.chunks.delete(key), 15000) }
  }
  /** Lays one label on the drawn ground. undefined: a 1 m tile under it is still missing; null: no clear road there. */
  private lay(l: Label): Float32Array | null | undefined {
    const P = l.path, n = P.length / 2, cum = [0]; for (let i = 1; i < n; i++) cum.push(cum[i - 1] + Math.hypot(P[i * 2] - P[i * 2 - 2], P[i * 2 + 1] - P[i * 2 - 1]))
    const len = cum[n - 1], h = HEIGHT[l.cls] ?? 3, k = h / CAP, xz = (s: number): [number, number] => { let i = 1; while (i < n - 1 && cum[i] < s) i++; const f = (s - cum[i - 1]) / (cum[i] - cum[i - 1] || 1), o = i * 2; return [P[o - 2] + (P[o] - P[o - 2]) * f, P[o - 1] + (P[o + 1] - P[o - 1]) * f] }
    const N = Math.ceil(len) + 1, raw = new Float32Array(N).fill(NaN); let open = 0
    for (let i = 0; i < N; i++) {
      const [x, z] = xz(i), [a, b] = xz(i - 1), [c, d] = xz(i + 1), m = Math.hypot(c - a, d - b) || 1, hs: number[] = []
      for (let q = -2; q <= 2; q++) {
        const X = x - (d - b) / m * q * h / 4, Z = z + (c - a) / m * q * h / 4, t = this.tile(X, Z); if (!t?.top) return undefined
        const H = this.world.ix.half, j = (Math.floor((Z + H) % 128) + 1) * 130 + Math.floor((X + H) % 128) + 1
        if (t.kind![j] === 0) hs.push(Math.max(1, Math.round(t.top[j] / 10)))
      }
      if (hs.length > 2) { raw[i] = hs.sort((a, b) => a - b)[hs.length >> 1]; open++ }
    }
    if (open < N * .55) return null
    // The median along the road ignores parked cars; the mean after it turns voxel steps back into a slope.
    const run = (v: Float32Array, r: number, f: (w: number[]) => number) => v.map((_, i) => { const w: number[] = []; for (let j = Math.max(0, i - r); j <= Math.min(N - 1, i + r); j++) if (v[j] === v[j]) w.push(v[j]); return w.length ? f(w) : NaN })
    let y = run(raw, 5, w => w.sort((a, b) => a - b)[w.length >> 1]); y = run(y, 5, w => w.reduce((a, b) => a + b) / w.length)
    for (let i = 0; i < N; i++) if (y[i] !== y[i] || (i && Math.abs(y[i] - y[i - 1]) > .5)) return null
    const at = (s: number) => { const i = Math.max(0, Math.min(N - 2, Math.floor(s))), [x, z] = xz(s); return new THREE.Vector3(x, y[i] + (y[i + 1] - y[i]) * (s - i) + .6, z) }
    const dir = (s: number, r: number) => at(s + r).sub(at(s - r)).normalize(), { glyphs, cell } = this.atlas, T = [...l.text]
    meas.font = FONT; const total = (meas.measureText(l.text).width + TRACK * PX * (T.length - 1)) * k, s0 = (len - total) / 2, chord = at(len).sub(at(0)).normalize(), out: number[] = []
    T.forEach((ch, i) => { const g = glyphs.get(ch); if (!g) return
      const sf = s0 + (meas.measureText(T.slice(0, i).join('')).width + TRACK * PX * i + g.adv / 2) * k, sr = len - sf, r = Math.max(g.adv * k * .6, 2)
      out.push(...at(sf), ...dir(sf, r), ...at(sr), ...dir(sr, r).negate(), ...chord, g.w * k, cell * k, h, g.u0, g.v0, g.u1, g.v1) })
    return new Float32Array(out)
  }
  update(cam: THREE.PerspectiveCamera) {
    const p = cam.position, w = this.world, reach = 128 * w.detail; this.group.visible = this.on && p.y < reach + 1500; if (!this.group.visible) return
    this.u.uFocal.value = innerHeight / 2 / Math.tan(cam.fov * Math.PI / 360); this.u.uReach.value = reach
    if (this.frame++ % 6) return
    const c = (v: number) => Math.floor((v + w.ix.half) / CHUNK), next: Label[] = [], stop = performance.now() + 2
    const need = new Set<string>(); for (let i = c(p.x - reach); i <= c(p.x + reach); i++) for (let j = c(p.z - reach); j <= c(p.z + reach); j++) need.add(`${i}_${j}`)
    for (const k of need) { const by = this.chunks.get(k); if (by === undefined) { void this.load(k); continue } if (!by) continue
      for (const [key, ls] of by) { const t = w.tiles.get(key); if (!t?.top || !this.drawn(key)) continue
        for (const l of ls) { if (l.src !== t) { l.src = t; l.rows = undefined }
          if (l.rows === undefined && performance.now() < stop) { l.rows = this.lay(l); if (l.rows === null) this.dropped++ }
          if (l.rows) next.push(l) } } }
    if (this.chunks.size > 40) for (const k of this.chunks.keys()) if (!need.has(k) && this.chunks.get(k)) this.chunks.delete(k)
    if (next.length === this.cur.length && next.every((l, i) => l === this.cur[i])) return
    this.cur = next; this.shown = next.length; const n = next.reduce((s, l) => s + l.rows!.length, 0)
    if (n > this.buf.length) {
      this.geo.dispose(); this.buf = new Float32Array(Math.ceil(n * 1.5 / STRIDE) * STRIDE); const b = new THREE.InstancedInterleavedBuffer(this.buf, STRIDE).setUsage(THREE.DynamicDrawUsage)
      let o = 0; for (const [name, size] of [['aPosF', 3], ['aDirF', 3], ['aPosR', 3], ['aDirR', 3], ['aChord', 3], ['aSize', 3], ['aUV', 4]] as const) { this.geo.setAttribute(name, new THREE.InterleavedBufferAttribute(b, size, o)); o += size }
    }
    let o = 0; for (const l of next) { this.buf.set(l.rows!, o); o += l.rows!.length }
    const b = (this.geo.getAttribute('aPosF') as THREE.InterleavedBufferAttribute | undefined)?.data; if (b) { b.clearUpdateRanges(); b.addUpdateRange(0, n); b.needsUpdate = true }
    this.geo.instanceCount = n / STRIDE
  }
}
