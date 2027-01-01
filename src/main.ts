import * as THREE from 'three'
import { MapControls } from 'three/addons/controls/MapControls.js'
import { CameraTool } from './camera'
import { World, U, type Index } from './world'
import { Sky } from './sky'
import { Layer, planned, type Item } from './layers'
import { aircraftModel, airline, muniModel, vehicleNight, vehicleTime } from './vehicles'
import { Flow, Rain } from './ocean'
import { sourcesPanel } from './sources'
import { Streets } from './streets'
import { searchBox } from './search'
import { Night } from './night'
import type { Vehicle } from './transit'
import { Resolution } from './resolution'
import { BASE, baseOf, type Region, type View } from './region'
import { transitFrom } from './transit'
const $ = <T extends HTMLElement>(s: string) => document.querySelector<T>(s)!, esc = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const canvas = $<HTMLCanvasElement>('#c'), R = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', reversedDepthBuffer: true } as THREE.WebGLRendererParameters)
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(50, 1, 2, 250000), ctl = new MapControls(cam, canvas)
Object.assign(ctl, { enableDamping: true, dampingFactor: .08, maxPolarAngle: 1.52, minDistance: 60, maxDistance: 110000, zoomToCursor: true, zoomSpeed: 1.4 })
const [res, about] = await Promise.all([fetch(`${BASE}/tiles/root.json`), fetch(`${BASE}/api/region`)]); if (!res.ok || !about.ok) { $('#wx').textContent = 'Voxel tiles have not been built yet. See README.md.'; throw Error('no tiles') }
const ix = await res.json() as Index, region = await about.json() as Region, TZ = region.tz; transitFrom(BASE)
const world = new World(ix, { url: `${BASE}/tiles` }), sky = new Sky(), flow = new Flow(world), rain = new Rain(), night = new Night()
const hemi = new THREE.HemisphereLight(0xffffff, 0x777777, 1.2), sunL = new THREE.DirectionalLight(0xffffff, 1.5); scene.add(sky.dome, world.group, sky.clouds, flow.mesh, rain.mesh, hemi, sunL)
const resize = () => { R.setSize(innerWidth, innerHeight, false); cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix() }; addEventListener('resize', resize); resize()
const scaler = new Resolution(v => { R.setPixelRatio(v); resize() }, v => { world.detail = v }, () => Math.min(devicePixelRatio, 1.5))

const camera = new CameraTool($('#camera'), cam, ctl, canvas)
const PLACES = region.views
function go(v: View, y?: number) { const [lo, la, d, h, t] = v, [x, z] = world.xz(lo, la); y ??= v[5] ?? Math.max(20, world.floor(x, z)); const a = h * Math.PI / 180, p = t * Math.PI / 180; ctl.target.set(x, y, z); cam.position.set(x - Math.sin(a) * Math.sin(p) * d, y + Math.cos(p) * d, z + Math.cos(a) * Math.sin(p) * d); ctl.update() }
const q = new URLSearchParams(location.hash.slice(1)), at = q.get('at')?.split(',').map(Number); go(at?.length === 5 && at.every(Number.isFinite) ? at as View : PLACES[q.get('place') ?? ''] ?? Object.values(PLACES)[0], q.has('y') ? Number(q.get('y')) || 0 : undefined)

/* ---- live layers ---- */
const KT = 1.94384, FT = 3.28084
const known = {
  aircraft: new Layer('aircraft', 'Aircraft', '#ffd24a', 1500, { stem: true }), bart: new Layer('bart', 'BART', '#37a7ff', 1800, { cap: 3 }), muni: new Layer('muni', 'Muni', '#ff4f6d', 700, { max: 1200, cap: 3 }), caltrain: new Layer('caltrain', 'Caltrain', '#e0484f', 1800, { cap: 3 }), vta: new Layer('vta', 'VTA', '#4aa3e8', 700, { max: 900, cap: 3 }),
  bikes: new Layer('bikes', 'Bike docks', '#ff86d0', 6500, { cap: 3, off: true }), calls: new Layer('calls', '911 calls, last hour', '#7f8cff', 3500, { off: true }), chp: new Layer('chp', 'Highway incidents', '#ff7a2f', 1800, { off: true }),
  quakes: new Layer('quakes', 'Earthquakes, 7 days', '#ff3b30', 2200, { off: true }), cams: new Layer('cams', 'Traffic cameras', '#7ce0b8', 2200, { off: true }),
} satisfies Record<string, Layer>
const L: Record<string, Layer> = Object.fromEntries(region.layers.flatMap(l => { const k = (known as Record<string, Layer>)[l.id] ?? (l.kind === 'transit' ? new Layer(l.id, l.label, l.color ?? '#4aa3e8', 700, { max: 900, cap: 3 }) : null); return k ? [[l.id, k]] : [] }))
const all = Object.values(L); for (const l of all) scene.add(l.group)
const mins = (t: string | number) => { const m = Math.round((Date.now() - +new Date(t)) / 6e4); return m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago` }
type D = Record<string, any>
/** DataSF timestamps are Pacific wall time with no offset; resolves both PST and PDT. */
const pacificMs = (s: string) => { const u = Date.parse(s.slice(0, 19) + 'Z'); const p = Date.parse(new Date(u).toLocaleString('sv', { timeZone: 'America/Los_Angeles' }).replace(' ', 'T') + 'Z'); return u + (u - p) }
const conv: Record<string, (d: D, t: number) => Item> = {
  aircraft: (a, t) => { const [x, z] = world.xz(...a.p as [number, number]), r = a.trk * Math.PI / 180; return { id: a.id, x, z, y: a.ground ? undefined : a.alt, vx: Math.sin(r) * a.gs, vz: -Math.cos(r) * a.gs, vy: a.vs, yaw: -r, roll: a.roll == null ? undefined : -a.roll * Math.PI / 180, t0: t - a.age * 1000, model: aircraftModel(a.type, a.cat), color: airline(a.call)?.tail ?? '#6d7a86', body: airline(a.call)?.body ?? '#f4f6f7', title: airline(a.call) ? `${airline(a.call)!.name} ${a.call.slice(3)}` : a.call, sub: `${a.type ?? 'Unknown type'}, ${a.ground ? 'on the ground' : Math.round(a.alt * FT).toLocaleString() + ' ft'}, ${Math.round(a.gs * KT)} kt` } },
  bart: b => planned('bart', b as Vehicle), caltrain: b => planned('caltrain', b as Vehicle), vta: b => planned('vta', b as Vehicle),
  muni: (b, t) => { if (b.g) return planned('muni', b as Vehicle); const [x, z] = world.xz(...b.p as [number, number]); return { id: b.id, x, z, yaw: -b.trk * Math.PI / 180, t0: t, model: muniModel(b.line), color: '#c9b26a', body: '#eceff1', title: `Muni ${b.line || '(not in service)'}`, sub: `Live GPS position. ${Math.round(b.gs * 2.237)} mph` } },
  bikes: b => { const [x, z] = world.xz(...b.p as [number, number]); return { id: b.id, x, z, size: [9, 3 + b.bikes * 3, 9], color: b.bikes ? '#ff86d0' : '#6b5563', title: b.name, sub: `${b.bikes} bikes (${b.e} electric), ${b.docks} open docks` } },
  calls: c => { const [x, z] = world.xz(...c.p as [number, number]); return { id: c.id, x, z, size: [6, c.pri === 'A' ? 40 : 18, 6], color: c.agency === 'Fire' ? '#ff5a36' : '#7f8cff', title: c.type, sub: `${c.agency}, near ${c.where ?? 'unknown'}, ${mins(pacificMs(c.at))}` } },
  chp: c => { const [x, z] = world.xz(...c.p as [number, number]); return { id: c.id, x, z, size: [16, 45, 16], color: '#ff7a2f', title: c.type, sub: `${c.where}, logged ${c.at}` } },
  quakes: c => { const [x, z] = world.xz(...c.p as [number, number]), s = 14 + Math.max(0, c.mag) * 14; return { id: c.id, x, z, size: [s, s / 2, s], color: '#ff3b30', title: `Magnitude ${c.mag?.toFixed(1)}`, sub: `${c.place}, ${c.depth.toFixed(0)} km deep, ${mins(c.at)}` } },
  cams: c => { const [x, z] = world.xz(...c.p as [number, number]); return { id: c.id, x, z, size: [14, 26, 14], color: '#7ce0b8', title: c.name, sub: 'Click to view', cam: c.id } },
}
const rows: Record<string, HTMLElement> = {}
for (const l of region.layers) if (l.kind === 'transit') conv[l.id] = b => planned(l.id, b as Vehicle)
const shown: Record<string, boolean> = (() => { try { return JSON.parse(localStorage.getItem('layers') ?? '{}') } catch { return {} } })()      // layers switched by hand
for (const l of all) l.on = shown[l.name] ?? l.on
for (const l of all) { const e = document.createElement('label'); e.className = 'layer'; e.innerHTML = `<input type="checkbox" ${l.on ? 'checked' : ''}><i class="sw" style="background:${l.color}"></i><span>${l.label}</span><span class="n">…</span>`; e.querySelector('input')!.onchange = v => { l.on = shown[l.name] = (v.target as HTMLInputElement).checked; localStorage.setItem('layers', JSON.stringify(shown)) }; $('#layers').append(e); rows[l.name] = e }
{ const e = document.createElement('label'); e.className = 'layer'; e.innerHTML = '<input type="checkbox" checked><i class="sw" style="background:#cfd8de"></i><span>Clouds</span><span class="n"></span>'; e.querySelector('input')!.onchange = v => { sky.clouds.visible = (v.target as HTMLInputElement).checked }; $('#layers').append(e); rows.clouds = e }
const TRANSIT = new Set(['bart', 'muni', 'caltrain', 'vta', ...region.layers.filter(l => l.kind === 'transit').map(l => l.id)]), count = (l: Layer) => { if (!TRANSIT.has(l.name)) return String(l.items.size); const m = l.modes(), g = m.l + m.gps; const a = [g && `${g} live`, m.e && `${m.e} estimated`, m.s && `${m.s} scheduled`].filter(Boolean).join(', ') || '0'; return a.includes(',') ? a.replace('estimated', 'est.').replace('scheduled', 'sched.') : a }
const label = (l: Layer) => { const n = rows[l.name].querySelector('.n')!, s = l.status; rows[l.name].classList.toggle('bad', !!s.err); n.textContent = s.t ? s.err ? 'stale' : count(l) : s.err ? 'offline' : '…'; rows[l.name].title = s.src ? `${s.src}${s.t ? ', updated ' + new Date(s.t).toLocaleTimeString() : ''}${s.err ? ', ' + s.err : ''}` : '' }
{ const e = document.createElement('label'); e.className = 'layer'; e.innerHTML = '<input type="checkbox" checked><i class="sw" style="background:#7fd0e0"></i><span>Tidal currents</span><span class="n">…</span>'; e.title = 'Streaks follow the predicted current. Motion is sped up so it can be seen.'; e.querySelector('input')!.onchange = v => { flow.on = (v.target as HTMLInputElement).checked }; if (region.layers.some(l => l.id === 'currents')) $('#layers').append(e); rows.flow = e }
const streets = new Streets(world, R.capabilities.getMaxAnisotropy(), $('#layers')); scene.add(streets.group); searchBox($<HTMLFormElement>('#search'), canvas, { world, target: ctl.target, eye: cam.position, go, views: PLACES, others: region.regions.filter(r => r.id !== region.id) })
let wx: D[] = []
const es = new EventSource(`${BASE}/api/stream`)
for (const l of all) { label(l); es.addEventListener(l.name, e => { const m = JSON.parse((e as MessageEvent).data); l.status = m; if (m.data) l.set(m.data.filter((d: D) => l.name !== 'calls' || Date.now() - pacificMs(d.at) < 36e5).map((d: D) => conv[l.name](d, m.t))); label(l) }) }
let tides: { x: number; z: number; name: string; level: number }[] = [], nextTide: D | undefined, sea: D | undefined
const on = (n: string, f: (d: any) => void) => es.addEventListener(n, e => { const m = JSON.parse((e as MessageEvent).data); if (m.data) f(m.data) })
on('tide', d => { tides = d.stations.map((s: D) => { const [x, z] = world.xz(...s.p as [number, number]); return { ...s, x, z } }); nextTide = d.next })
on('currents', d => { flow.stations = d.map((s: D) => { const [x, z] = world.xz(...s.p as [number, number]); return { x, z, u: s.u, v: s.v, name: s.name } }); rows.flow.querySelector('.n')!.textContent = String(d.length) })
on('ocean', d => { sea = d; const T = d.period ?? 10, a = ((d.dir ?? 290) + 180) * Math.PI / 180; U.uSwell.value.set(Math.sin(a), -Math.cos(a), (d.height ?? 1) / 2, 2 * Math.PI / (1.56 * T * T)); U.uSwellW.value = 2 * Math.PI / T })
U.uGate.value = region.id === 'bay' ? world.xz(-122.478, 37.82)[0] : -1e6
es.addEventListener('weather', e => { const m = JSON.parse((e as MessageEvent).data); if (m.data) wx = m.data; rows.clouds.querySelector('.n')!.textContent = m.ok ? '' : 'stale' })
const AMT: Record<string, number> = { FEW: .25, SCT: .42, BKN: .68, OVC: 1, VV: 1 }
let cur: D | undefined
function weather() {      // use the station nearest the point being viewed
  let bd = 1e12; for (const s of wx) { const [x, z] = world.xz(...s.p as [number, number]), d = Math.hypot(x - ctl.target.x, z - ctl.target.z); if (d < bd) { bd = d; cur = s } }
  let td: typeof tides[0] | undefined; bd = 1e12; for (const s of tides) { const d = Math.hypot(s.x - ctl.target.x, s.z - ctl.target.z); if (d < bd) { bd = d; td = s } }
  if (td) tideTo = td.level
  const lines: string[] = []
  if (cur) {
    const c = [...cur.clouds].sort((a: D, b: D) => (AMT[b.amt] ?? 0) - (AMT[a.amt] ?? 0))[0]; sky.cover = AMT[c?.amt] ?? 0; sky.base = Math.max(120, c?.base ?? 600) + Math.max(0, world.floor(...world.xz(...cur.p as [number, number])));      // reported above the station
     sky.vis = cur.vis ?? 16000
    // Airports often omit calm or missing wind; fall back to the offshore buoy for the water.
    const v = cur.wind != null ? cur.wind / 3.6 : sea?.wind ?? 2, a = ((cur.wind != null ? cur.dir : sea?.windDir) ?? 270) * Math.PI / 180; sky.wind.set(-Math.sin(a) * v, Math.cos(a) * v); U.uWind.value.copy(sky.wind)
    const k = cur.wx.filter((w: D) => /rain|drizzle|thunder|shower/.test(w.kind ?? '')), how = k[0]?.how; rain.amount = !k.length ? 0 : how === 'heavy' ? 1 : how === 'light' || /drizzle/.test(k[0].kind) ? .35 : .65
    lines.push(`${cur.id}: ${cur.temp == null ? '' : `${Math.round(cur.temp * 1.8 + 32)}°F, `}${(cur.text || 'no sky report').toLowerCase()}${cur.wind == null ? '' : `, wind ${Math.round(cur.wind * .621)} mph`}`)
  }
  if (td) lines.push(`Tide ${(td.level * FT).toFixed(1)} ft at ${td.name}${nextTide ? `, ${nextTide.type === 'H' ? 'rising to' : 'falling to'} ${(nextTide.v * FT).toFixed(1)} ft at ${new Date(nextTide.at).toLocaleTimeString('en-US', { timeZone: TZ, hour: 'numeric', minute: '2-digit' })}` : ''}`)
  if (sea?.height != null) lines.push(`Ocean swell ${(sea.height * FT).toFixed(0)} ft every ${sea.period} s`)
  $('#wx').innerHTML = lines.map(l => `<span>${esc(l)}</span>`).join('')
}
let tideTo = 0
/* ---- light, picking ---- */
let light = q.get('light') ?? 'live'
const setLight = (v: string) => { light = v; q.set('light', v); for (const b of $('#light').children as unknown as HTMLElement[]) b.setAttribute('aria-pressed', String(b.dataset.v === v)) }; setLight(light)
$('#light').onclick = e => { const v = (e.target as HTMLElement).dataset.v; if (v) setLight(v) }
// Midday, sunset and night of today's date here, by the sun rather than the clock.
const [LON, LAT] = world.lonlat(0, 0), SOLAR = LON / 15
const lightTime = () => { if (light === 'live') return Date.now(); const D = 864e5, H = 36e5, d = Math.floor((Date.now() + SOLAR * H) / D) * D - SOLAR * H; if (light !== 'dusk') return d + (light === 'day' ? 12.8 : 21.8) * H
  const n = (d - Date.UTC(new Date(d).getUTCFullYear(), 0, 1)) / D, dec = -.4093 * Math.cos(2 * Math.PI * (n + 10) / 365), la = LAT * Math.PI / 180, g = 2 * Math.PI * (n - 80) / 365, eot = (9.87 * Math.sin(2 * g) - 7.53 * Math.cos(g) - 1.5 * Math.sin(g)) / 60
  return d + (12 - eot + Math.acos(Math.max(-1, Math.min(1, (.02 - Math.sin(la) * Math.sin(dec)) / (Math.cos(la) * Math.cos(dec))))) * 12 / Math.PI) * H }
const tip = $('#tip'), card = $('#card'); let mx = -1, my = -1, hit: Item | undefined, down = [0, 0]
canvas.addEventListener('pointermove', e => { mx = e.clientX; my = e.clientY }); canvas.addEventListener('pointerleave', () => { mx = -1 }); canvas.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; mx = e.clientX; my = e.clientY; pick() })
canvas.addEventListener('click', e => { if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5 || !hit) return; card.hidden = false; card.innerHTML = `<button aria-label="Close">✕</button><b>${esc(hit.title)}</b><small>${esc(hit.cam ? 'Caltrans camera' : hit.sub)}</small>${hit.cam ? `<img alt="Latest camera image" src="${BASE}/api/cam/${encodeURIComponent(hit.cam)}?t=${Date.now()}">` : ''}`; card.querySelector('button')!.onclick = () => { card.hidden = true } })
function pick() { hit = undefined; let b = 16; if (mx >= 0) for (const l of all) if (l.on) for (const i of l.items.values()) { const d = Math.hypot((i.sx! + 1) / 2 * innerWidth - mx, (1 - i.sy!) / 2 * innerHeight - my); if (d < b) { b = d; hit = i } }
  tip.hidden = !hit; canvas.style.cursor = hit ? 'pointer' : ''; if (hit) { tip.innerHTML = `<b>${esc(hit.title)}</b><small>${esc(hit.sub)}</small>`; tip.style.left = Math.min(mx + 14, innerWidth - 310) + 'px'; tip.style.top = Math.min(my + 14, innerHeight - 80) + 'px' } }
/* ---- the regions next door, on the horizon, and the way over to them ---- */
const next: { r: Region['regions'][number]; w?: World; s: number; x: number; z: number; busy?: boolean }[] = region.regions.filter(r => r.id !== region.id).map(r => ({ r, s: 1, x: 0, z: 0 }))
const eye = new THREE.Vector3()
function around() {
  for (const n of next) { const [x0, z1] = world.xz(n.r.box[0], n.r.box[1]), [x1, z0] = world.xz(n.r.box[2], n.r.box[3]), c = cam.position, d = Math.hypot(Math.max(x0 - c.x, 0, c.x - x1), Math.max(z0 - c.z, 0, c.z - z1)), near = d < 60000 + Math.min(c.y * 2, 120000)
    if (n.w) { n.w.group.visible = near; if (near) n.w.update(eye.set((c.x - n.x) / n.s, c.y, (c.z - n.z) / n.s)); continue }
    if (!near || n.busy || !world.settled) continue
    n.busy = true; const url = `${baseOf(n.r.id)}/tiles`; fetch(`${url}/root.json`).then(r => r.json()).then((ix: Index) => { const w = new World(ix, { url, far: true }); n.s = world.ix.k / ix.k; n.x = (ix.cmx - world.ix.cmx) * world.ix.k; n.z = -(ix.cmy - world.ix.cmy) * world.ix.k
      w.group.position.set(n.x, (ix.base ?? 0) - (world.ix.base ?? 0) - 25, n.z); w.group.scale.set(n.s, 1, n.s); scene.add(w.group); n.w = w }).catch(e => console.warn('region', n.r.id, e)) }      // a little lower, so it is hidden where the two overlap
}
const surface = (x: number, z: number) => { const H = world.ix.half; if (Math.abs(x) < H && Math.abs(z) < H) return world.height(x, z); for (const n of next) if (n.w) { const u = (x - n.x) / n.s, v = (z - n.z) / n.s; if (Math.abs(u) < H && Math.abs(v) < H) return n.w.height(u, v) } return 0 }
/** Once the view is well inside a neighbour, its own page takes over, from the same spot. */
function crossing() {
  const o = ctl.target, H = world.ix.half; if (Math.abs(o.x) < H + 800 && Math.abs(o.z) < H + 800) return
  const [lo, la] = world.lonlat(o.x, o.z), n = next.find(({ r: { box: b } }) => lo > b[0] && lo < b[2] && la > b[1] && la < b[3]); if (n) { keepView(); location.href = `${baseOf(n.r.id)}/${location.hash}` }
}
/* ---- the globe: beyond the furthest zoom, or by its button ---- */
const globe = (min = 0) => { keepView(); const a = q.get('at')!.split(','); a[2] = String(Math.max(+a[2], min)); location.href = `/globe#at=${a.join()}${q.has('light') ? `&light=${q.get('light')}` : ''}` }
canvas.addEventListener('wheel', e => { if (e.deltaY > 0 && cam.position.distanceTo(ctl.target) > ctl.maxDistance * .98) globe() }, { passive: true })
{ const b = document.createElement('button'); b.id = 'globe'; b.type = 'button'; b.title = b.ariaLabel = 'Show on the globe'; b.innerHTML = '<svg viewBox="-9 -9 18 18" fill="none" stroke="currentColor" aria-hidden="true"><circle r="7"/><ellipse rx="3" ry="7"/><path d="M-7 0H7"/></svg>'; b.onclick = () => globe(900000); $('#camera').prepend(b) }
/* ---- loop ---- */
let last = performance.now(), acc = 1, ema = 16
const clock = new Intl.DateTimeFormat('en-US', { timeZone: TZ, weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit' })
R.setAnimationLoop(t => {
  const raw = t - last, dt = Math.min(.1, raw / 1000); last = t; acc += dt; ema += (Math.min(raw, 200) - ema) * .05; if (!document.hidden) scaler.frame(raw, t, world); camera.update(dt); ctl.update()
  const g = surface(cam.position.x, cam.position.z) + 6; if (cam.position.y < g) cam.position.y = g
  cam.near = Math.max(1, (cam.position.y - g) * .08); cam.updateProjectionMatrix(); cam.updateMatrixWorld()
  U.uTime.value = t / 1000 % 3600; world.update(cam.position); around(); streets.update(cam); sky.update(dt, cam.position); U.uTide.value += (tideTo - U.uTide.value) * Math.min(1, dt); vehicleTime.value = t / 1000 % 60; vehicleNight.value = U.uNight.value; flow.update(dt, cam.position, ctl.target); rain.update(cam.position, sky.wind, sky.base + 150); const now = Date.now(); for (const l of all) l.update(now, dt, cam, world); pick()
  if (acc > .5) { acc = 0; weather(); for (const l of all) if (l.on && TRANSIT.has(l.name)) label(l); sky.light(lightTime(), LON, LAT); night.update(R, U.uNight.value, lightTime(), ctl.target.x, ctl.target.z, cam.position.distanceTo(ctl.target)); sunL.position.copy(U.uSun.value); sunL.intensity = Math.max(0, U.uSun.value.y) * 3.2 * (1 - sky.cover * .7); hemi.intensity = 2.4 - U.uNight.value * 1.9; $('#clock').textContent = clock.format(now)
    $('#stat').textContent = `${(world.quads / 1e6).toFixed(1)}M voxel faces, ${Math.round(1000 / ema)} fps${world.pending ? `, loading ${world.pending}` : ''}` }
  world.shadows(R, ctl.target, cam.position.distanceTo(ctl.target), t); R.render(scene, cam)
})
/* ---- refreshing: the address keeps the view, and its last picture stands in until the map has loaded ---- */
const keepView = () => { const c = cam.position, o = ctl.target, d = c.distanceTo(o), [lo, la] = world.lonlat(o.x, o.z), h = (Math.atan2(o.x - c.x, c.z - o.z) * 180 / Math.PI + 360) % 360
  q.delete('place'); q.set('at', [lo.toFixed(6), la.toFixed(6), Math.round(d), h.toFixed(1), (Math.acos((c.y - o.y) / d) * 180 / Math.PI).toFixed(1)].join()); q.set('y', o.y.toFixed(0)); const s = '#' + q.toString().replaceAll('%2C', ','); if (s !== location.hash) history.replaceState(null, '', s) }
setInterval(() => { keepView(); crossing() }, 1500)
addEventListener('pagehide', () => { keepView()
  try { if (!world.settled) return; R.render(scene, cam); const k = Math.min(1, 1600 / canvas.width), p = document.createElement('canvas'); p.width = canvas.width * k; p.height = canvas.height * k; p.getContext('2d')!.drawImage(canvas, 0, 0, p.width, p.height); sessionStorage.setItem('last', p.toDataURL('image/jpeg', .85)) } catch { sessionStorage.removeItem('last') } })
{ const still = $<HTMLImageElement>('#last'), t0 = performance.now(), end = () => { if (still.hidden) return; still.style.opacity = '0'; setTimeout(() => { still.hidden = true; still.removeAttribute('src') }, 400) }
  const look = () => { if (still.hidden) return; if (world.settled || performance.now() - t0 > 5000) end(); else requestAnimationFrame(look) }; look()
  for (const e of ['pointerdown', 'wheel', 'keydown']) addEventListener(e, end, { once: true, passive: true }) }
sourcesPanel($('#sources'), $<HTMLDialogElement>('#srcdlg'), region.sources ?? undefined)
Object.assign(window, { __v: { next, region, world, streets, night, flow, rain, cam, ctl, sky, L, go, PLACES, R, U, scaler } })
