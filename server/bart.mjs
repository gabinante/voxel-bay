// BART publishes predicted arrivals, not GPS. Train positions are estimated by placing each
// train along its route shape between the previous and next stop using those predictions.
import fs from 'node:fs'
import gtfs from 'gtfs-realtime-bindings'
const DIR = new URL('../data/gtfs/bart/', import.meta.url)
const csv = f => {
  const rows = []
  for (const line of fs.readFileSync(new URL(f, DIR), 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/)) {
    if (!line) continue
    const out = []; let q = false, cur = ''
    for (const c of line) { if (c === '"') q = !q; else if (c === ',' && !q) { out.push(cur); cur = '' } else cur += c }
    out.push(cur); rows.push(out)
  }
  const h = rows.shift().map(s => s.trim()); return rows.map(r => Object.fromEntries(h.map((k, i) => [k, r[i]?.trim()])))
}
const sec = t => { const [h, m, s] = t.split(':').map(Number); return h * 3600 + m * 60 + s }
let S
function load() {
  const stops = Object.fromEntries(csv('stops.txt').map(s => [s.stop_id, { name: s.stop_name, p: [+s.stop_lon, +s.stop_lat] }]))
  const routes = Object.fromEntries(csv('routes.txt').map(r => [r.route_id, { name: r.route_long_name || r.route_short_name, color: '#' + (r.route_color || 'ffffff') }]))
  const shapes = {}
  for (const r of csv('shapes.txt')) (shapes[r.shape_id] ??= []).push([+r.shape_pt_sequence, +r.shape_pt_lon, +r.shape_pt_lat])
  for (const k in shapes) shapes[k] = shapes[k].sort((a, b) => a[0] - b[0]).map(p => [p[1], p[2]])
  const trips = Object.fromEntries(csv('trips.txt').map(t => [t.trip_id, { route: t.route_id, shape: t.shape_id, head: t.trip_headsign, st: [] }]))
  for (const r of csv('stop_times.txt')) trips[r.trip_id]?.st.push({ seq: +r.stop_sequence, id: r.stop_id, arr: sec(r.arrival_time), dep: sec(r.departure_time) })
  for (const k in trips) trips[k].st.sort((a, b) => a.seq - b.seq)
  // Realtime trip ids only match while the published schedule is the active one, so also index
  // scheduled trips by the stops they still have ahead of them.
  const bySuffix = new Map()
  // by station rather than platform, with and without the terminal, which the live feed often omits.
  const add = (k, v) => { if (!bySuffix.has(k)) bySuffix.set(k, []); bySuffix.get(k).push(v) }
  for (const id in trips) { let k = ''; const st = trips[id].st, end = st.length - 1
    for (let i = end; i >= 0; i--) { if (i < end) add(sta(st[i].id) + '>' + k.slice(0, k.length - sta(st[end].id).length - 1), [id, st[i].arr]); k = sta(st[i].id) + '>' + k; add(k, [id, st[i].arr]) } }
  S = { stops, routes, shapes, trips, bySuffix }
}
const sta = id => id.split('-')[0]
const near = (sh, p) => { let b = 0, d = 1e9; sh.forEach((q, i) => { const e = (q[0] - p[0]) ** 2 * .625 + (q[1] - p[1]) ** 2; if (e < d) { d = e; b = i } }); return b }
const cache = new Map()
function segment(shape, a, b) {
  const key = `${shape}|${a}|${b}`
  if (!cache.has(key)) {
    const sh = S.shapes[shape], A = S.stops[a].p, B = S.stops[b].p
    let pts = [A, B]
    if (sh) { const i = near(sh, A), j = near(sh, B); if (i !== j) pts = i < j ? sh.slice(i, j + 1) : sh.slice(j, i + 1).reverse() }
    cache.set(key, pts)
  }
  return cache.get(key)
}
const pacific = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/Los_Angeles', hour: '2-digit', minute: '2-digit', second: '2-digit' })
const matched = new Map()
function match(u) {
  const id = u.trip.tripId; if (S.trips[id]) return S.trips[id]
  if (matched.has(id)) return S.trips[matched.get(id)]
  const c = S.bySuffix.get(u.stopTimeUpdate.map(s => sta(s.stopId) + '>').join('')); if (!c) return
  const s0 = u.stopTimeUpdate[0], at = sec(pacific.format(new Date(Number(s0.arrival?.time ?? s0.departure?.time) * 1000)))
  let best, bd = 1e9
  for (const [t, a] of c) { const d = Math.abs(((a - at) % 86400 + 129600) % 86400 - 43200); if (d < bd) { bd = d; best = t } }
  if (matched.size > 5000) matched.clear()
  matched.set(id, best); return S.trips[best]
}
// Stations in subway or tube; a leg between two of them (or into the Transbay Tube) runs underground.
const UG = new Set(['M16', 'M20', 'M30', 'M40', 'M50', 'M60', 'K10', 'K20', 'A10', 'R10', 'R20', 'R30'])
let live = []
export async function pollBart(get) {
  if (!S) load()
  const f = gtfs.transit_realtime.FeedMessage.decode(new Uint8Array(await (await get('https://api.bart.gov/gtfsrt/tripupdate.aspx')).arrayBuffer()))
  live = f.entity.filter(e => e.tripUpdate).map(e => e.tripUpdate)
  return bartTrains()
}
export function bartTrains(now = Date.now() / 1000) {
  if (!S) return []
  const out = []
  for (const u of live) {
    const id = u.trip.tripId, t = match(u); if (!t) continue
    const up = u.stopTimeUpdate.map(s => ({ id: s.stopId, arr: Number(s.arrival?.time ?? s.departure?.time ?? 0), dep: Number(s.departure?.time ?? s.arrival?.time ?? 0) })).filter(s => s.arr)
    const n = up.findIndex(s => s.dep >= now); if (n < 0) continue
    const k = t.st.findIndex(s => sta(s.id) === sta(up[n].id)); if (k < 0) continue
    const next = up[n]; let path, f = 1, dur = 0, under = 0
    if (k === 0) { if (next.dep - now > 120) continue; path = [S.stops[next.id].p]; }
    else {
      const prev = t.st[k - 1]; dur = Math.max(30, t.st[k].arr - prev.dep)
      if (next.arr - now > dur + 300) continue       // has not left yet
      f = Math.min(1, Math.max(0, 1 - (next.arr - now) / dur)); path = segment(t.shape, prev.id, next.id)
      const a = sta(prev.id), b = sta(next.id); under = (a === 'M10' && b === 'M16') || (a === 'M16' && b === 'M10') ? 2 : UG.has(a) && UG.has(b) ? 1 : 0
    }
    const r = S.routes[t.route] ?? {}
    out.push({ id, under, path, f, dur, color: r.color, line: r.name, head: t.head, next: S.stops[next.id].name, eta: Math.max(0, Math.round(next.arr - now)) })
  }
  return out
}
