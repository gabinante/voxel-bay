import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
// Procedural models at real dimensions in metres, nose towards -Z.
// mask: 0 keeps the part colour, 1 takes the instance livery colour, 2 the instance body colour.
type Fx = { mask?: number; glow?: number; spin?: number }
function part(g: THREE.BufferGeometry, color: string, { mask = 0, glow = 0, spin = 0 }: Fx = {}) {
  const o = g.index ? g.toNonIndexed() : g, n = o.attributes.position.count, c = new THREE.Color(color), col = new Float32Array(n * 3), fx = new Float32Array(n * 3)
  for (let i = 0; i < n; i++) { c.toArray(col, i * 3); fx.set([mask, glow, spin], i * 3) }
  if (!o.attributes.normal) o.computeVertexNormals(); o.deleteAttribute('uv'); o.setAttribute('pcol', new THREE.BufferAttribute(col, 3)); o.setAttribute('fx', new THREE.BufferAttribute(fx, 3)); return o
}
const box = (w: number, h: number, d: number, x = 0, y = 0, z = 0) => new THREE.BoxGeometry(w, h, d).translate(x, y, z)
/** Tube through cross-sections [z, radiusX, radiusY, yCentre]. */
function loft(S: number[][], seg = 18) {
  const v: number[] = [], ix: number[] = []
  for (const [z, rx, ry, y] of S) for (let i = 0; i < seg; i++) { const a = i / seg * Math.PI * 2; v.push(Math.cos(a) * rx, Math.sin(a) * ry + y, z) }
  for (let s = 0; s < S.length - 1; s++) for (let i = 0; i < seg; i++) { const a = s * seg + i, b = s * seg + (i + 1) % seg; ix.push(a, b, a + seg, b, b + seg, a + seg) }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setIndex(ix); g.computeVertexNormals(); return g
}
/** Tapered slab between two chords, each [x, y, zLeadingEdge, chord, thickness]; vertical makes thickness run along X. */
function wing(a: number[], b: number[], vertical = false) {
  const p: number[][] = []
  for (const [x, y, z, c, t] of [a, b]) for (const [dz, dt] of [[0, 0], [c * .3, t / 2], [c, 0], [c * .3, -t / 2]]) p.push(vertical ? [x + dt, y, z + dz] : [x, y + dt, z + dz])
  const v: number[] = [], q = (i: number, j: number, k: number, l: number) => { for (const m of [i, j, k, i, k, l]) v.push(...p[m]) }
  for (let i = 0; i < 4; i++) q(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i); q(4, 5, 6, 7)
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.computeVertexNormals(); return g
}
const both = (f: (s: number) => THREE.BufferGeometry[]) => [...f(1), ...f(-1)]
const lights = (span: number, y: number, z: number, tz: number) => [part(box(.5, .4, .8, span / 2, y, z), '#20ff60', { glow: 1 }), part(box(.5, .4, .8, -span / 2, y, z), '#ff2020', { glow: 1 }), part(box(.4, .4, .4, 0, y + .5, tz), '#ffffff', { glow: 1 })]

interface Jet { L: number; span: number; d: number; eng?: number; er?: number; tail?: 'low' | 'T'; rear?: boolean; hump?: boolean; winglet?: boolean; cabin?: boolean }
function jet({ L, span, d, eng = 2, er = d * .3, tail = 'low', rear = false, hump = false, winglet = true, cabin = true }: Jet) {
  const r = d / 2, n = -L / 2, t = L / 2, W = span / 2, root = L * .19, zR = -L * .1, sweep = W * .5, tip = root * .24, dih = W * .09, wy = -r * .55, out: THREE.BufferGeometry[] = []
  out.push(part(loft([[n, .05, .05, -r * .25], [n + d * .25, r * .5, r * .48, -r * .18], [n + d * .7, r * .82, r * .82, -r * .06], [n + d * 1.4, r, r, 0], [t - L * .3, r, r, 0], [t - L * .14, r * .72, r * .7, r * .24], [t - L * .04, r * .3, r * .3, r * .5], [t, r * .1, r * .1, r * .58]]), '#ffffff', { mask: 2 }))
  if (hump) out.push(part(loft([[n + d * .8, .1, .1, r * .7], [n + d * 1.5, r * .72, r * .8, r * .72], [n + L * .3, r * .72, r * .8, r * .72], [n + L * .42, .3, .3, r * .6]]), '#ffffff', { mask: 2 }))
  out.push(part(box(r * 1.25, r * .3, d * .3, 0, r * .42, n + d * .62), '#141a22'))
  if (cabin) out.push(...both(s => [part(box(.06, d * .075, L * .56, s * r * .985, r * .2, -L * .03), '#1c2733', { glow: .5 })]))
  out.push(...both(s => {
    const o = [part(wing([s * r * .5, wy, zR, root, r * .4], [s * W, wy + dih, zR + sweep, tip, r * .08]), '#b9c0c7')]
    if (winglet) o.push(part(wing([s * W, wy + dih, zR + sweep, tip, .12], [s * (W + .5), wy + dih + W * .13, zR + sweep + tip * .75, tip * .45, .08], true), '#ffffff', { mask: 1 }))
    const H = tail === 'T' ? r + L * .155 : r * .42, hs = span * (tail === 'T' ? .15 : .185), hc = L * .085
    o.push(part(wing([s * r * .15, H, t - L * .115, hc, r * .16], [s * hs, H + hs * .06, t - L * .06, hc * .45, .1]), '#c8ced4'))
    const N = (x: number, y: number, z: number) => { const l = er * 3.6; o.push(part(loft([[z, er * .92, er * .92, 0], [z + l * .25, er, er, 0], [z + l * .7, er * .85, er * .85, 0], [z + l, er * .5, er * .5, 0]], 14).translate(x, y, 0), '#e4e8eb', { mask: 2 }), part(new THREE.CircleGeometry(er * .84, 14).translate(x, y, z + .05), '#12161b')) }
    if (rear) N(s * (r + er * 1.15), r * .35, t - L * .3)
    else { const at = eng === 4 ? [.36, .66] : [.33]; for (const k of at) { const x = r * .5 + (W - r * .5) * k; N(s * x, wy + dih * k - er * 1.15, zR + sweep * k - er * 1.7); o.push(part(box(er * .3, er * .9, er * 2, s * x, wy + dih * k - er * .3, zR + sweep * k + er * .6), '#b9c0c7')) } }
    return o
  }))
  out.push(part(wing([0, r * .55, t - L * .175, L * .145, r * .26], [0, r + L * .155, t - L * .06, L * .055, r * .1], true), '#ffffff', { mask: 1 }))
  return mergeGeometries([...out, ...lights(span, wy + dih, zR + sweep + tip * .4, t)])
}
function prop({ L, span, d, high = true, twin = false }: { L: number; span: number; d: number; high?: boolean; twin?: boolean }) {
  const r = d / 2, n = -L / 2, t = L / 2, wy = high ? r * .95 : -r * .6, c = span * .14, out = [part(loft([[n, .15, .15, 0], [n + L * .05, r * .6, r * .55, 0], [n + L * .22, r, r * .95, 0], [n + L * .5, r, r, 0], [n + L * .72, r * .5, r * .5, r * .2], [t, .12, .15, r * .35]], 14), '#ffffff', { mask: 2 }),
    part(box(r * 1.7, r * .6, L * .16, 0, r * .55, n + L * .32), '#1a2430'), part(wing([0, r * .3, t - L * .16, L * .13, .14], [0, r + L * .15, t - L * .06, L * .07, .08], true), '#ffffff', { mask: 1 })]
  out.push(...both(s => [part(wing([0, wy, n + L * .27, c, r * .26], [s * span / 2, wy + span * .02, n + L * .29, c * .7, .08]), '#ffffff', { mask: 2 }), part(wing([0, r * .35, t - L * .11, L * .1, .1], [s * span * .16, r * .35, t - L * .09, L * .07, .06]), '#ffffff', { mask: 2 })]))
  for (const x of twin ? [-span * .18, span * .18] : [0]) { if (twin) out.push(part(loft([[n + L * .16, .3, .3, wy], [n + L * .24, r * .45, r * .45, wy], [n + L * .48, .2, .2, wy]], 10).translate(x, 0, 0), '#ffffff', { mask: 2 }))
    out.push(part(box(L * (twin ? .2 : .24), .16, .06, x, twin ? wy : 0, twin ? n + L * .15 : n - .05), '#22262b'), part(box(.16, L * (twin ? .2 : .24), .06, x, twin ? wy : 0, twin ? n + L * .15 : n - .05), '#22262b')) }
  return mergeGeometries([...out, ...lights(span, wy + .1, n + L * .33, t)])
}
function heli() {
  return mergeGeometries([part(loft([[-3.6, .1, .1, -.3], [-3, .8, .75, -.15], [-1.6, 1.1, 1.15, 0], [.6, 1.1, 1.2, .1], [1.9, .45, .5, .45], [6.4, .16, .18, .75]], 14), '#ffffff', { mask: 1 }), part(box(1.7, .9, 1.3, 0, .35, -2.35), '#16202b'),
    part(wing([0, .6, 5.7, 1.1, .12], [0, 2.3, 6.3, .6, .08], true), '#ffffff', { mask: 1 }), ...[-1, 1].flatMap(s => [part(box(.12, .12, 4.2, s * 1.1, -1.75, -.6), '#30353b'), part(box(.1, .8, .1, s * 1, -1.4, -1.4), '#30353b'), part(box(.1, .8, .1, s * 1, -1.4, .3), '#30353b')]),
    part(box(.4, .8, .7, 0, 1.4, 0), '#3a4046'), part(box(10.7, .06, .32, 0, 1.9, 0), '#22262b', { spin: 1 }), part(box(.32, .06, 10.7, 0, 1.9, 0), '#22262b', { spin: 1 }), part(box(.06, 1.8, .16, .25, 1, 6.4), '#22262b'), ...lights(2.4, -.2, 0, 6.6)])
}
/** Rail car or bus body: extruded profile, continuous glazing, doors, dark ends, skirt. */
function coach({ L, w, h, y0, stripe, roof = '#d6dade', glassH = .9, glassY = .62, doors = 3, bogies = true, round = .3 }: { L: number; w: number; h: number; y0: number; stripe: [number, number, string, number][]; roof?: string; glassH?: number; glassY?: number; doors?: number; bogies?: boolean; round?: number }) {
  const s = new THREE.Shape(), a = w / 2, q = round; s.moveTo(-a, 0).lineTo(a, 0).lineTo(a, h - q).quadraticCurveTo(a, h, a - q * 1.6, h).lineTo(-a + q * 1.6, h).quadraticCurveTo(-a, h, -a, h - q).lineTo(-a, 0)
  const o = [part(new THREE.ExtrudeGeometry(s, { depth: L, bevelEnabled: false, curveSegments: 5 }).translate(0, y0, -L / 2), '#ffffff', { mask: 2 }), part(box(w * .7, .16, L * .9, 0, y0 + h, 0), roof), part(box(w * .9, .5, L * .88, 0, y0 - .2, 0), '#2a2e33')]
  const gy = y0 + h * glassY
  o.push(part(box(w + .05, glassH, L * .95, 0, gy, 0), '#17212b', { glow: .8 }))
  for (const [y, t, c, m] of stripe) o.push(part(box(w + .07, t, L * .998, 0, y0 + y, 0), c, { mask: m }))
  for (let i = 0; i < doors; i++) { const z = (i + .5) / doors * L * .9 - L * .45; o.push(part(box(w + .09, h * .68, 1.35, 0, y0 + h * .42, z), '#aeb6bd'), part(box(w + .11, glassH * .95, .95, 0, gy, z), '#1d2a36', { glow: .7 })) }
  o.push(part(box(w * .82, h * .4, .12, 0, y0 + h * .66, -L / 2 - .02), '#0f151b'), part(box(w * .82, h * .4, .12, 0, y0 + h * .66, L / 2 + .02), '#0f151b'))
  for (const x of [-1, 1]) o.push(part(box(.3, .2, .1, x * w * .34, y0 + h * .2, -L / 2 - .05), '#fff6dc', { glow: 1 }), part(box(.25, .2, .1, x * w * .36, y0 + h * .2, L / 2 + .05), '#ff1818', { glow: 1 }))
  const wheel = (x: number, z: number, r: number) => part(new THREE.CylinderGeometry(r, r, .3, 12).rotateZ(Math.PI / 2).translate(x, r, z), '#17191c')
  for (const z of bogies ? [-L * .36, -L * .27, L * .27, L * .36] : [-L * .32, L * .28]) for (const x of [-1, 1]) o.push(wheel(x * w * .42, z, bogies ? .42 : .5))
  return mergeGeometries(o)
}
const J: Record<string, Jet> = {
  B737: { L: 33.6, span: 35.8, d: 3.9 }, B738: { L: 39.5, span: 35.8, d: 3.9 }, B739: { L: 42.1, span: 35.8, d: 3.9 }, B38M: { L: 39.5, span: 35.9, d: 3.9, er: 1.3 }, B39M: { L: 42.2, span: 35.9, d: 3.9, er: 1.3 }, B752: { L: 47.3, span: 38, d: 3.9, er: 1.35 },
  A319: { L: 33.8, span: 35.8, d: 4 }, A320: { L: 37.6, span: 35.8, d: 4 }, A20N: { L: 37.6, span: 35.8, d: 4, er: 1.35 }, A321: { L: 44.5, span: 35.8, d: 4 }, A21N: { L: 44.5, span: 35.8, d: 4, er: 1.35 }, BCS3: { L: 38.7, span: 35.1, d: 3.6 }, BCS1: { L: 35, span: 35.1, d: 3.6 },
  E75L: { L: 31.7, span: 28.7, d: 3.1 }, E190: { L: 36.2, span: 28.7, d: 3.1 }, CRJ2: { L: 26.8, span: 21.2, d: 2.7, rear: true, tail: 'T' }, CRJ7: { L: 32.5, span: 23.2, d: 2.7, rear: true, tail: 'T' }, CRJ9: { L: 36.4, span: 24.9, d: 2.7, rear: true, tail: 'T' },
  A332: { L: 58.8, span: 60.3, d: 5.6 }, A333: { L: 63.7, span: 60.3, d: 5.6 }, A339: { L: 63.7, span: 64, d: 5.6 }, A359: { L: 66.8, span: 64.8, d: 6 }, A35K: { L: 73.8, span: 64.8, d: 6 }, B763: { L: 54.9, span: 47.6, d: 5 }, B772: { L: 63.7, span: 60.9, d: 6.2, winglet: false }, B77W: { L: 73.9, span: 64.8, d: 6.2, winglet: false, er: 2 }, B77L: { L: 63.7, span: 64.8, d: 6.2, winglet: false },
  B788: { L: 56.7, span: 60.1, d: 5.8, winglet: false }, B789: { L: 62.8, span: 60.1, d: 5.8, winglet: false }, B78X: { L: 68.3, span: 60.1, d: 5.8, winglet: false }, B744: { L: 70.7, span: 64.4, d: 6.5, eng: 4, hump: true, er: 1.4 }, B748: { L: 76.3, span: 68.4, d: 6.5, eng: 4, hump: true, er: 1.5, winglet: false }, A388: { L: 72.7, span: 79.8, d: 7.8, eng: 4, er: 1.7 }, MD11: { L: 61.6, span: 51.7, d: 6 },
  BIZ: { L: 20, span: 19.5, d: 2.3, rear: true, tail: 'T', er: .6, cabin: false }, C25B: { L: 15.6, span: 16.3, d: 1.7, rear: true, tail: 'T', er: .45, cabin: false }, GLF: { L: 28, span: 26, d: 2.6, rear: true, tail: 'T', er: .75, cabin: false },
}
const P: Record<string, Parameters<typeof prop>[0]> = { C172: { L: 8.3, span: 11, d: 1.4 }, LOW: { L: 8, span: 11.5, d: 1.3, high: false }, PC12: { L: 14.4, span: 16.3, d: 1.8, high: false }, C208: { L: 11.5, span: 15.9, d: 1.8 }, TWIN: { L: 9, span: 12, d: 1.4, high: false, twin: true }, DH8D: { L: 32.8, span: 28.4, d: 2.7, twin: true }, B350: { L: 14.2, span: 17.7, d: 1.6, high: false, twin: true } }
const EXTRA: Record<string, () => THREE.BufferGeometry> = {
  HELI: heli, TRUCK: () => mergeGeometries([part(box(2.5, 2.4, 6, 0, 1.8, .8), '#e8c227'), part(box(2.4, 1.8, 1.8, 0, 1.5, -3), '#e8c227'), part(box(2.2, .8, .1, 0, 1.9, -3.95), '#141a22'), part(box(1, .3, .4, 0, 3.2, -2), '#ffb000', { glow: 1 })]),
  // BART "Fleet of the Future" car: 21.3 x 3.2 m; the thin roofline stripe carries the line colour.
  BART: () => coach({ L: 21.3, w: 3.2, h: 2.75, y0: .75, stripe: [[.35, .5, '#1f6fb8', 0], [2.45, .22, '#ffffff', 1]], doors: 3 }),
  LRV: () => coach({ L: 22.9, w: 2.65, h: 2.9, y0: .6, stripe: [[.3, .55, '#c8102e', 0], [2.6, .2, '#c8102e', 0]], doors: 4 }),
  BUS: () => coach({ L: 12.2, w: 2.55, h: 2.75, y0: .4, stripe: [[.35, .5, '#c8102e', 0]], doors: 2, bogies: false, round: .15 }),
  VBUS: () => coach({ L: 12.2, w: 2.55, h: 2.75, y0: .4, stripe: [[.35, .5, '#1d5fa8', 0], [2.45, .18, '#ffffff', 1]], doors: 2, bogies: false, round: .15 }),
  VLRV: () => coach({ L: 27.4, w: 2.65, h: 2.9, y0: .5, stripe: [[.3, .55, '#1d5fa8', 0], [2.6, .2, '#ffffff', 1]], doors: 4 }),
  EBART: () => coach({ L: 20.4, w: 2.95, h: 3, y0: .7, stripe: [[.35, .5, '#1f6fb8', 0], [2.7, .22, '#ffffff', 1]], doors: 2 }),
  OAC: () => coach({ L: 9, w: 2.8, h: 2.7, y0: .6, stripe: [[.35, .5, '#1f6fb8', 0]], doors: 1 }),
  CALTRAIN: () => coach({ L: 24.6, w: 3, h: 4.3, y0: .5, stripe: [[.4, .9, '#c8202f', 0], [4, .25, '#c8202f', 0]], doors: 2, glassH: 1.7, glassY: .6 }),
  PCC: () => coach({ L: 14.2, w: 2.7, h: 2.6, y0: .6, stripe: [[.4, .8, '#ffffff', 1]], doors: 2, round: .6 }),
  CABLE: () => mergeGeometries([part(box(2.4, .5, 8.4, 0, .9, 0), '#5c1a1f'), part(box(2.3, 1.9, 4.2, 0, 2.05, 1.9), '#7a1f28'), part(box(2.34, .8, 3.8, 0, 2.3, 1.9), '#f0d9a0', { glow: .8 }), part(box(2.6, .25, 8.6, 0, 3.15, 0), '#e9dcc0'), part(box(1.2, .3, 7, 0, 3.4, 0), '#7a1f28'), ...[-1, 1].flatMap(s => [-3.9, -2.2, -.4].map(z => part(box(.1, 2, .1, s * 1.1, 2.1, z), '#c9a24a')))]),
}
const cache = new Map<string, THREE.BufferGeometry>()
export const model = (k: string) => { let g = cache.get(k); if (!g) { g = J[k] ? jet(J[k]) : P[k] ? prop(P[k]) : EXTRA[k](); cache.set(k, g) } return g }
const ALIAS: Record<string, string> = { B734: 'B737', B735: 'B737', B736: 'B737', B753: 'B752', A319: 'A319', A19N: 'A319', E75S: 'E75L', E170: 'E75L', E195: 'E190', E290: 'E190', E295: 'E190', B762: 'B763', B764: 'B763', B773: 'B77W', A306: 'B763', B742: 'B744', C182: 'C172', C152: 'C172', C150: 'C172', C206: 'C172', C72R: 'C172', DH8C: 'DH8D', AT76: 'DH8D', AT72: 'DH8D', BE20: 'B350', BE9L: 'B350', PA34: 'TWIN', PA44: 'TWIN', DA42: 'TWIN', BE58: 'TWIN', C310: 'TWIN', PC24: 'C25B' }
/** Chooses the closest model for an ICAO type code, falling back to the broadcast size category. */
export function aircraftModel(type?: string, cat?: string): string {
  const t = type ? ALIAS[type] ?? type : ''; if (J[t] || P[t]) return t
  if (cat?.startsWith('C')) return 'TRUCK'
  if (cat === 'A7' || /^(R22|R44|R66|EC\d|AS\d|A139|B06|B407|B429|H60|S76|B412|H500)/.test(t)) return 'HELI'
  if (/^(GL|GLF|FA|F900|F2TH)/.test(t)) return 'GLF'
  if (/^(C25|C5|C501|E50P|E55P|BE40|PRM1|SF50|H25)/.test(t)) return 'C25B'
  if (cat === 'A1' || cat === 'B1' || cat === 'B4') return 'LOW'
  if (cat === 'A5') return 'B789'
  return cat === 'A2' || /^(C|LJ|E5|CL|G)/.test(t) ? 'BIZ' : 'B738'
}
export const halfHeight = (k: string) => (J[k]?.d ?? P[k]?.d ?? 2) * .5 + (J[k]?.rear || P[k] ? 1 : J[k] ? J[k].d * .42 : .9)
const AIR: Record<string, [string, string, string?]> = {
  SWA: ['Southwest', '#f9b612', '#2b3f9e'], UAL: ['United', '#0b2f7d'], SKW: ['SkyWest', '#0b2f7d'], ASA: ['Alaska', '#01426a'], QXE: ['Horizon', '#01426a'], AAL: ['American', '#9b1c2c', '#d3d8dc'], DAL: ['Delta', '#b3122d'], JBU: ['JetBlue', '#0b3a8f'], HAL: ['Hawaiian', '#5b2b82'], FFT: ['Frontier', '#0a6b45'], NKS: ['Spirit', '#ffe600', '#ffe600'], AAY: ['Allegiant', '#f7941d'],
  UPS: ['UPS', '#4b2a12'], FDX: ['FedEx', '#4d148c'], GTI: ['Atlas Air', '#1b365d'], CKS: ['Kalitta', '#b3122d'], SIA: ['Singapore', '#1a2a5c'], VOI: ['Volaris', '#7a1f7a'], AMX: ['Aeromexico', '#0b2343'], ACA: ['Air Canada', '#d22630'], WJA: ['WestJet', '#00857c'], BAW: ['British Airways', '#1d3a7a'], AFR: ['Air France', '#1a2f6b'], DLH: ['Lufthansa', '#0a1d3d'], KLM: ['KLM', '#00a1de', '#5fc3ea'], VIR: ['Virgin Atlantic', '#c8102e'], UAE: ['Emirates', '#c60c30'], QTR: ['Qatar', '#5c0632'], THY: ['Turkish', '#c8102e'], ANA: ['ANA', '#13448f'], JAL: ['JAL', '#c8102e'], KAL: ['Korean Air', '#0b4da2', '#9cc8e8'], AAR: ['Asiana', '#8b7355'], CPA: ['Cathay Pacific', '#005d63'], EVA: ['EVA Air', '#00693e'], CAL: ['China Airlines', '#c25b8a'], CCA: ['Air China', '#c8102e'], CES: ['China Eastern', '#1a3a7a'], CSN: ['China Southern', '#0082c8'], QFA: ['Qantas', '#e0001a'], ANZ: ['Air New Zealand', '#111111'], PAL: ['Philippine', '#0b3a8f'], AIC: ['Air India', '#b3122d'], EJA: ['NetJets', '#5a6470'],
}
export const airline = (call: string) => { const a = /^[A-Z]{3}\d/.test(call) ? AIR[call.slice(0, 3)] : undefined; return a ? { name: a[0], tail: a[1], body: a[2] ?? '#f4f6f7' } : undefined }
export function muniModel(line: string) {
  const l = line.toUpperCase(); if (/^(PH|PM|CA|C$|59|60|61)/.test(l)) return 'CABLE'
  return l === 'F' ? 'PCC' : /^(J|K|L|M|N|S|T|KT|LK)$/.test(l) ? 'LRV' : 'BUS'
}
export const vehicleTime = { value: 0 }, vehicleNight = { value: 0 }
export function vehicleMaterial(ghost = false) {
  const m = ghost ? new THREE.MeshLambertMaterial({ transparent: true, opacity: .3, depthWrite: false, depthFunc: THREE.GreaterDepth }) : new THREE.MeshLambertMaterial({ side: THREE.DoubleSide })
  m.onBeforeCompile = s => {
    s.uniforms.uT = vehicleTime; s.uniforms.uN = vehicleNight
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec3 pcol, fx, liv, bod; varying vec3 vP; varying float vG; uniform float uT;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nif(fx.z>.5){ float a=uT*31.; transformed.xz=mat2(cos(a),sin(a),-sin(a),cos(a))*transformed.xz; } vP=fx.x<.5?pcol:(fx.x<1.5?liv:bod); vG=fx.y;')
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vP; varying float vG; uniform float uN;')
      .replace('#include <color_fragment>', 'diffuseColor.rgb = vP;').replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance += vG>.99 ? vP*1.2 : vec3(1.,.82,.55)*vG*uN;')
  }
  return m
}
