// The globe: every region at its true place and size on a sphere, drawn from its own coarse tiles, over a wire skeleton of the rest.
import * as THREE from 'three'
import { World, type Index } from './world'
import { baseOf, type Place } from './region'
import coastUrl from './assets/coast.dat?url'
const $ = <T extends HTMLElement>(s: string) => document.querySelector<T>(s)!, R = 6378137, rad = Math.PI / 180
const ENTER = 60000, FAR = 2.4e7, LOADED = 12          // m: a region opens below the first, and the second is as far out as one can go; maps kept loaded at once
const canvas = $<HTMLCanvasElement>('#c'), G = new THREE.WebGLRenderer({ canvas, antialias: true, reversedDepthBuffer: true } as THREE.WebGLRendererParameters), scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(50, 1, 1e4, 1e8)
const resize = () => { G.setPixelRatio(Math.min(devicePixelRatio, 2)); G.setSize(innerWidth, innerHeight, false); cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix() }; addEventListener('resize', resize); resize(); G.setClearColor(0x0b1016)
const point = (lon: number, lat: number, r = R, o = new THREE.Vector3()) => o.set(Math.cos(lat * rad) * Math.sin(lon * rad), Math.sin(lat * rad), Math.cos(lat * rad) * Math.cos(lon * rad)).multiplyScalar(r)
const km = (a: number[], b: number[]) => point(a[0], a[1], 1).angleTo(point(b[0], b[1], 1)) * 6371.0088

/* ---- the skeleton, a little below sea level so that the regions cover it ---- */
const DEEP = R - 2500
function wire(p: number[], color: number, alpha: number) {
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3))
  // Lines on the far side show faintly through the empty globe.
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { uC: { value: new THREE.Color(color) }, uA: { value: alpha } }, vertexShader: 'varying float vF; void main(){ vF=dot(normalize(position),normalize(cameraPosition-position)); gl_Position=projectionMatrix*viewMatrix*vec4(position,1.); }',
    fragmentShader: 'uniform vec3 uC; uniform float uA; varying float vF; void main(){ gl_FragColor=vec4(uC,uA*(vF>0.?.35+.65*smoothstep(0.,.25,vF):.13)); }' })
  const l = new THREE.LineSegments(g, m); l.frustumCulled = false; scene.add(l); return l
}
let fine: ReturnType<typeof wire>      // every degree, from closer by
{ let p: number[] = []; const seg = (a: number, b: number, c: number, d: number) => p.push(...point(a, b, DEEP).toArray(), ...point(c, d, DEEP).toArray())
  for (let lo = -180; lo < 180; lo += 10) for (let la = lo % 90 ? -80 : -90; la < (lo % 90 ? 80 : 90); la++) seg(lo, la, lo, la + 1)
  for (let la = -80; la <= 80; la += 10) for (let lo = -180; lo < 180; lo++) seg(lo, la, lo + 1, la)
  wire(p, 0x9aa4ac, .6); p = []
  for (let lo = -180; lo < 180; lo++) if (lo % 10) for (let la = -80; la < 80; la += 2) seg(lo, la, lo, la + 2)
  for (let la = -79; la < 80; la++) if (la % 10) for (let lo = -180; lo < 180; lo += 2) seg(lo, la, lo + 2, la)
  fine = wire(p, 0x8b959d, .3) }
void fetch(coastUrl).then(r => r.arrayBuffer()).then(b => {
  const n = new DataView(b).getUint32(0, true), len = new Uint16Array(b, 4, n), q = new Int16Array(b, 4 + Math.ceil(n / 2) * 4), p: number[] = [], f = 180 / 32767, v = new THREE.Vector3(); let o = 0
  for (const l of len) { for (let i = 0; i + 1 < l; i++) for (const j of [o + i, o + i + 1]) { point(q[j * 2] * f, q[j * 2 + 1] * f, DEEP + 400, v); p.push(v.x, v.y, v.z) } o += l }
  wire(p, 0xaab4bb, .8) }).catch(e => console.warn('coastlines', e))

/* ---- camera: a point on the ground, and where it is seen from ---- */
const view = { lon: -121.5, lat: 38.4, dist: 9e5, head: 0, tilt: 42 }, spin = { lon: 0, lat: 0 }
const asked = new URLSearchParams(location.hash.slice(1)), LIGHT = asked.has('light') ? `&light=${encodeURIComponent(asked.get('light')!)}` : ''      // the light chosen on the map, handed back to the next one
{ const a = asked.get('at')?.split(',').map(Number); if (a?.length === 5 && a.every(Number.isFinite)) Object.assign(view, { lon: a[0], lat: a[1], dist: a[2], head: a[3], tilt: a[4] }) }
const wrap = (v: number) => ((v + 540) % 360 + 360) % 360 - 180, P = new THREE.Vector3(), up = new THREE.Vector3(), N = new THREE.Vector3(), E = new THREE.Vector3(), F = new THREE.Vector3()
function place() {
  view.lat = Math.min(85, Math.max(-85, view.lat)); view.lon = wrap(view.lon); view.dist = Math.min(FAR, Math.max(ENTER * .9, view.dist)); view.tilt = Math.min(75, Math.max(0, view.tilt))
  const t = view.tilt * rad * (1 - THREE.MathUtils.smoothstep(view.dist, 2.5e6, 9e6)), h = view.head * rad; point(view.lon, view.lat, 1, up); E.set(Math.cos(view.lon * rad), 0, -Math.sin(view.lon * rad)); N.crossVectors(up, E); F.copy(N).multiplyScalar(Math.cos(h)).addScaledVector(E, Math.sin(h))
  P.copy(up).multiplyScalar(R); cam.position.copy(P).addScaledVector(F, -Math.sin(t) * view.dist).addScaledVector(up, Math.cos(t) * view.dist); cam.up.copy(F).multiplyScalar(Math.cos(t)).addScaledVector(up, Math.sin(t)); cam.lookAt(P)
  cam.near = Math.max(2000, (cam.position.length() - R) * .2); cam.far = view.dist + 2.2 * R; cam.updateProjectionMatrix(); cam.updateMatrixWorld()
}
const lonlat = (v: THREE.Vector3): [number, number] => [Math.atan2(v.x, v.z) / rad, Math.asin(v.y / v.length()) / rad], ball = new THREE.Sphere(new THREE.Vector3(), R), ray = new THREE.Raycaster(), ndc = new THREE.Vector2()
/** The place on the globe under a point of the screen. */
const under = (x: number, y: number) => { ray.setFromCamera(ndc.set(x / innerWidth * 2 - 1, 1 - y / innerHeight * 2), cam); const p = ray.ray.intersectSphere(ball, new THREE.Vector3()); return p && lonlat(p) }
function zoom(f: number, x: number, y: number) {       // towards the pointer
  const a = under(x, y); view.dist *= f; place(); const b = a && under(x, y); if (a && b && view.dist < 6e6) { view.lon += wrap(a[0] - b[0]); view.lat += a[1] - b[1] } place()
}
const fingers = new Map<number, [number, number]>(); let flight = 0, turn = false
const stop = () => { cancelAnimationFrame(flight); flight = 0; spin.lon = spin.lat = 0 }
canvas.addEventListener('contextmenu', e => e.preventDefault())
canvas.addEventListener('pointerdown', e => { stop(); canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); turn = e.button === 2 || e.ctrlKey || e.metaKey || e.shiftKey })
for (const n of ['pointerup', 'pointercancel'] as const) canvas.addEventListener(n, e => fingers.delete(e.pointerId))
canvas.addEventListener('pointermove', e => {
  const o = fingers.get(e.pointerId); if (!o) return; const dx = e.clientX - o[0], dy = e.clientY - o[1]
  if (fingers.size === 2) { const [a, b] = [...fingers.values()], d0 = Math.hypot(a[0] - b[0], a[1] - b[1]); fingers.set(e.pointerId, [e.clientX, e.clientY]); const [c, d] = [...fingers.values()], d1 = Math.hypot(c[0] - d[0], c[1] - d[1]); if (d0 > 10 && d1 > 10) zoom(d0 / d1, (c[0] + d[0]) / 2, (c[1] + d[1]) / 2); return }
  fingers.set(e.pointerId, [e.clientX, e.clientY]); if (turn) { view.head += dx * .25; view.tilt -= dy * .25; return }
  const m = Math.min(2 * view.dist * Math.tan(25 * rad) / innerHeight, R * 2 / innerHeight) / R / rad, h = view.head * rad, x = -dx * m, y = dy * m, lo = (x * Math.cos(h) + y * Math.sin(h)) / Math.max(.15, Math.cos(view.lat * rad)), la = y * Math.cos(h) - x * Math.sin(h)
  view.lon += lo; view.lat += la; spin.lon = lo; spin.lat = la })
canvas.addEventListener('wheel', e => { e.preventDefault(); stop(); zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY * (e.deltaMode ? 16 : 1))) * .004), e.clientX, e.clientY) }, { passive: false })
window.addEventListener('keydown', e => { const s = view.dist / 9e6 * 4, k: Record<string, () => void> = { ArrowLeft: () => { view.lon -= s }, ArrowRight: () => { view.lon += s }, ArrowUp: () => { view.lat += s }, ArrowDown: () => { view.lat -= s }, '+': () => { view.dist *= .85 }, '=': () => { view.dist *= .85 }, '-': () => { view.dist /= .85 }, q: () => { view.head -= 6 }, e: () => { view.head += 6 }, r: () => { view.tilt -= 4 }, f: () => { view.tilt += 4 } }
  if (!e.metaKey && !e.ctrlKey && !e.altKey && k[e.key]) { stop(); e.preventDefault(); k[e.key]() } })
function fly(lon: number, lat: number, dist: number, then?: () => void) {
  stop(); const a = { ...view }, dl = wrap(lon - a.lon), far = km([a.lon, a.lat], [lon, lat]) * 1000, up = Math.max(0, Math.log(Math.min(1.2e7, far * 1.2) / Math.max(a.dist, dist))), T = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1100 + 260 * Math.log2(1 + far / 1e5), t0 = performance.now()
  const step = (t: number) => { const f = T ? Math.min(1, Math.max(0, (t - t0) / T)) : 1, e = f * f * (3 - 2 * f); Object.assign(view, { lon: a.lon + dl * e, lat: a.lat + (lat - a.lat) * e, dist: Math.exp(Math.log(a.dist) * (1 - e) + Math.log(dist) * e + up * Math.sin(Math.PI * e)), tilt: a.tilt + (50 - a.tilt) * e }); if (f < 1) flight = requestAnimationFrame(step); else { flight = 0; then?.() } }
  flight = requestAnimationFrame(step)
}

/* ---- regions ---- */
interface Spot extends Place { mid: [number, number]; w?: World; busy?: boolean; pin: HTMLButtonElement; row: HTMLButtonElement; top: THREE.Vector3; used: number; away: number }
const list = await fetch('/api/regions').then(r => r.json()) as Spot[]
let leaving = false
function enter(s: Spot) { if (leaving) return; leaving = true; keep(); location.href = `${baseOf(s.id)}/#at=${[view.lon.toFixed(6), view.lat.toFixed(6), Math.round(Math.min(view.dist, ENTER)), (((view.head % 360) + 360) % 360).toFixed(1), view.tilt.toFixed(1)].join()}${LIGHT}` }
for (const s of list) {
  const b = (on: HTMLElement) => { const e = document.createElement('button'); e.type = 'button'; e.textContent = s.name; e.onclick = () => fly(...s.mid, ENTER * .95, () => enter(s)); on.append(e); return e }
  s.pin = b($('#pins')); s.row = b($('#regions')); s.row.append(document.createElement('small')); s.top = point(...s.mid, R + 3000); s.used = 0
}
/** Whether another map may load. When all places are taken, the one out of sight for longest makes way. */
function room() {
  const on = list.filter(s => s.busy); if (on.length < LOADED) return true
  const o = on.filter(s => s.w && !s.w.group.visible).sort((a, b) => a.used - b.used)[0]; if (!o) return false
  scene.remove(o.w!.group); o.w!.dispose(); o.w = undefined; o.busy = false; return true
}
function regions(t: number) {
  const f = 1 - THREE.MathUtils.smoothstep(view.dist, 1.5e6, 4e6), put: [number, number, number][] = []; fine.visible = f > 0; fine.material.uniforms.uA.value = .3 * f
  const [lo, la] = lonlat(cam.position), h = cam.position.length() - R, v = new THREE.Vector3()
  for (const s of list) {
    const seen = s.top.dot(cam.position) > R * R * .995; v.copy(s.top).project(cam); const on = seen && Math.abs(v.x) < 1 && Math.abs(v.y) < 1
    s.pin.hidden = !on
    if (on) {      // labels that would cover each other are stacked
      const x = (v.x + 1) / 2 * innerWidth, w = s.pin.offsetWidth; let y = (1 - v.y) / 2 * innerHeight - 14; for (let i = 0; i < put.length; i++) { const [a, b, c] = put[i]; if (Math.abs(a - x) < (c + w) / 2 + 4 && Math.abs(b - y) < 32) { y = b - 32; i = -1 } }
      put.push([x, y, w]); s.pin.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-100%)`
    }
    if (seen) s.used = t; s.away = s.top.distanceTo(cam.position)
    if (s.w) { s.w.group.visible = seen; if (seen) { const [x, z] = s.w.xz(lo, la); s.w.update(v.set(x, h, z)) } }
    else if (seen && !s.busy && room()) {
      s.busy = true; const url = `${baseOf(s.id)}/tiles`; fetch(`${url}/root.json`).then(r => r.ok ? r.json() : Promise.reject(Error(String(r.status)))).then((ix: Index) => { s.w = new World(ix, { url, globe: true }); s.w.detail = 9; scene.add(s.w.group) }).catch(e => console.warn('region', s.id, e)) }
  }
  if (!flight && view.dist < ENTER) { const s = list.find(({ box: b }) => view.lon > b[0] && view.lon < b[2] && view.lat > b[1] && view.lat < b[3]); if (s) enter(s) }
}
const miles = (d: number) => `${Math.round(d).toLocaleString('en-US')} km (${Math.round(d * .621371).toLocaleString('en-US')} mi)`
function panel() {
  const o = [...list].sort((a, b) => km(a.mid, [view.lon, view.lat]) - km(b.mid, [view.lon, view.lat])), c = o[0]; if (!c) return
  for (const s of o) { const t = s === c ? s.place === s.name ? 'Nearest to the view' : s.place : `${miles(km(s.mid, c.mid))} from ${c.name}`, e = s.row.querySelector('small')!; if (e.textContent !== t) e.textContent = t; }
  const box = $('#regions'); if (!box.contains(document.activeElement) && o.some((s, i) => box.children[i] !== s.row)) box.append(...o.map(s => s.row))
  $('#where').textContent = `${Math.abs(view.lat).toFixed(1)}° ${view.lat < 0 ? 'S' : 'N'}, ${Math.abs(view.lon).toFixed(1)}° ${view.lon < 0 ? 'W' : 'E'}`
}
const settled = () => list.every(s => !s.w ? s.pin.hidden : !s.w.group.visible || s.w.settled)
const keep = () => history.replaceState(null, '', `#at=${[view.lon.toFixed(5), view.lat.toFixed(5), Math.round(view.dist), (((view.head % 360) + 360) % 360).toFixed(1), view.tilt.toFixed(1)].join()}${LIGHT}`)
let acc = 0
G.setAnimationLoop(t => { if (!fingers.size && !flight) { view.lon += spin.lon; view.lat += spin.lat; spin.lon *= .92; spin.lat *= .92; if (Math.abs(spin.lon) + Math.abs(spin.lat) < 1e-7) spin.lon = spin.lat = 0 }
  place(); regions(t); if (t - acc > 400) { acc = t; panel(); if (!leaving) keep() } G.render(scene, cam) })
window.addEventListener('pageshow', e => { if (e.persisted) { leaving = false; view.dist = Math.max(view.dist, ENTER * 1.5) } })
addEventListener('pagehide', () => { try { G.render(scene, cam); sessionStorage.setItem('last', canvas.toDataURL('image/jpeg', .85)) } catch { sessionStorage.removeItem('last') } })
{ const i = $<HTMLImageElement>('#last'), t0 = performance.now(), look = () => { if (i.hidden) return; if (settled() || performance.now() - t0 > 4000) { i.style.opacity = '0'; setTimeout(() => { i.hidden = true }, 400) } else requestAnimationFrame(look) }; requestAnimationFrame(look) }
Object.assign(window, { __g: { view, list, cam, under, km, settled } })
