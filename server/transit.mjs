// Vehicles on their published timetables (packed by pipeline/fetch_transit.py), shifted by live delays where given.
// A block is one vehicle's day, its trips back to back. Viewers get each vehicle's stop times for the next few
// minutes and move it themselves (src/transit.ts), so nothing is streamed while a vehicle keeps to its plan.
// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT
import fs from 'node:fs'
import zlib from 'node:zlib'
import crypto from 'node:crypto'
import path from 'node:path'
import { region, HOME } from './regions.mjs'
export const TZ = 'America/Los_Angeles', BACK = 40, AHEAD = 270, LIVE_BACK = 300
const LAYOVER = 3600, NEAR = 300, GLIDE = 80, PRE = 45, POST = 30
const DIR = process.env.TRANSIT_DIR, home = region(HOME)

/* ---- service days: GTFS counts from noon minus 12 h, which is not midnight on the days the clocks change ---- */
const walls = new Map(), wall = tz => walls.get(tz) ?? walls.set(tz, new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })).get(tz)
const local = (ms, tz) => Object.fromEntries(wall(tz).formatToParts(ms).map(p => [p.type, p.value]))
export const dayOf = (now, tz = TZ) => { const p = local(now * 1000, tz); return p.year + p.month + p.day }
const utc = d => Date.UTC(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6), 20)
export const dayStart = (d, tz = TZ) => { const noon = Date.UTC(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6), 12), p = local(noon, tz); return (noon - (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - noon)) / 1000 - 43200 }
export const shiftDay = (d, n) => new Date(utc(d) + n * 864e5).toISOString().slice(0, 10).replaceAll('-', '')
export function servicesOn(net, d) {
  const f = net.feeds.find(f => f.from <= d && d <= f.to); if (!f) return new Set()
  const wd = (new Date(utc(d)).getUTCDay() + 6) % 7, on = new Set(f.cal.filter(c => c[1][wd] === '1' && c[2] <= d && d <= c[3]).map(c => c[0]))
  for (const [s, t] of f.exc[d] ?? []) t === 1 ? on.add(s) : on.delete(s)
  return on
}

/* ---- loading ---- */
/** Points of a shape in world metres, with distance along it. */
export function decode(sh) {
  const n = sh.v.length / 2, x = new Float64Array(n), z = new Float64Array(n), s = new Float64Array(n); let a = 0, b = 0
  for (let i = 0; i < n; i++) { a += sh.v[2 * i]; b += sh.v[2 * i + 1]; x[i] = a / 10; z[i] = b / 10; if (i) s[i] = s[i - 1] + Math.hypot(x[i] - x[i - 1], z[i] - z[i - 1]) }
  return { x, z, s }
}
export function at(sh, s) {
  let lo = 0, hi = sh.s.length - 1; s = Math.max(0, Math.min(sh.s[hi], s))
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (sh.s[m] <= s) lo = m; else hi = m }
  const u = (s - sh.s[lo]) / (sh.s[hi] - sh.s[lo] || 1); return [sh.x[lo] + (sh.x[hi] - sh.x[lo]) * u, sh.z[lo] + (sh.z[hi] - sh.z[lo]) * u]
}
export function prepare(raw) {
  const net = { ...raw, geo: [], days: new Map(), byId: new Map(raw.trips.map((t, i) => [t[0], i])) }, heads = new Map()
  net.heads = []; net.headOf = raw.trips.map(t => { if (!heads.has(t[6])) { heads.set(t[6], net.heads.length); net.heads.push(t[6]) } return heads.get(t[6]) })
  net.shape = i => net.geo[i] ??= decode(raw.shapes[i]); net.end = p => { const [si, , s] = net.patterns[p]; return at(net.shape(si), s.at(-1)) }; net.begin = p => { const [si, , s] = net.patterns[p]; return at(net.shape(si), s[0]) }
  net.v = crypto.createHash('sha1').update(JSON.stringify([raw.shapes.length, raw.patterns, net.heads, raw.shapes])).digest('base64url').slice(0, 5)
  return net
}
/** World metres, as pipeline/geo.py. */
export const xz = (lon, lat, r = home) => r.xz(lon, lat)
const nets = new Map()
export function load(agency, r = home) {
  const f = path.join(DIR ?? path.join(r.data, 'transit'), `${agency}.json`); let m; try { m = fs.statSync(f).mtimeMs } catch { throw Error(`no timetable yet: run pipeline/fetch_transit.py for ${agency}`) }
  if (nets.get(f)?.m !== m) { const net = prepare(JSON.parse(fs.readFileSync(f, 'utf8'))); nets.set(f, { m, net }) }
  return nets.get(f).net
}
/** What a viewer needs once: routes, shapes, stop patterns. Gzipped JSON, or null. */
export function netFile(agency, r = home) {
  if (!/^[a-z][a-z0-9-]*$/.test(agency)) return null
  try { const n = load(agency, r); return n.gz ??= zlib.gzipSync(JSON.stringify({ v: n.v, name: n.name, routes: n.routes, shapes: n.shapes, stops: n.stops, patterns: n.patterns, heads: n.heads })) } catch { return null }
}

/* ---- one day's vehicles ---- */
const chain = trips => ({ id: trips[0].block, trips })
export function buildDay(net, d) {
  if (net.days.has(d)) return net.days.get(d)
  const on = servicesOn(net, d), t0 = dayStart(d, net.tz), groups = new Map(), blocks = []
  net.trips.forEach(([id, r, p, tm, svc, block, , start], i) => {
    if (!on.has(svc)) return
    let a = t0 + start; const T = Float64Array.from(net.timings[tm], v => a += v), k = block ? 'b' + block : 't' + id
    if (!groups.has(k)) groups.set(k, []); groups.get(k).push({ id, r, p, T, i, block: `${d.slice(6)}${k}` })
  })
  for (const list of groups.values()) {              // trips that overlap can't be one vehicle
    list.sort((a, b) => a.T[0] - b.T[0]); const lanes = []
    for (const t of list) { const l = lanes.find(l => l.at(-1).T.at(-1) <= t.T[0]); if (l) l.push(t); else lanes.push([t]) }
    lanes.forEach((l, i) => { if (i) l[0].block += '.' + i; blocks.push(chain(l)) })
  }
  const out = net.trips.some(t => t[5]) ? blocks : link(net, blocks)
  net.days.set(d, out); if (net.days.size > 4) net.days.delete(net.days.keys().next().value); return out
}
/** BART publishes no blocks: a train reaching a terminus is taken to make that line's next departure from there. */
function link(net, blocks) {
  const line = t => net.routes[t.r][3] + net.routes[t.r][4], ends = blocks.map(b => b.trips[0]).sort((a, b) => a.T.at(-1) - b.T.at(-1)), used = new Set(), next = new Map(), starts = [...ends].sort((a, b) => a.T[0] - b.T[0])
  for (const a of ends) { const e = a.T.at(-1), [x, z] = net.end(a.p), b = starts.find(b => !used.has(b) && b.T[0] >= e + 180 && b.T[0] <= e + 2400 && line(a) === line(b) && Math.hypot(net.begin(b.p)[0] - x, net.begin(b.p)[1] - z) < NEAR); if (b) { used.add(b); next.set(a, b) } }
  return starts.filter(t => !used.has(t)).map(t => { const l = [t]; while (next.has(l.at(-1))) l.push(next.get(l.at(-1))); return chain(l) })
}

/* ---- the next few minutes ---- */
/** Every vehicle out between now-BACK and now+AHEAD. `live(trip, block)` may return {T, m, d}: its own stop times, mode
 *  ('e' estimated from live predictions, 'l' live GPS) and delay in seconds, or null to leave the trip out. */
export function vehicles(net, now, live) {
  const today = dayOf(now, net.tz), out = [], a = now - (live ? LIVE_BACK : BACK), b = now + AHEAD; let blocks = [...buildDay(net, shiftDay(today, -1)), ...buildDay(net, today)]
  // a plan reaching past midnight belongs to tomorrow's service
  if (dayOf(b + 600, net.tz) !== today) blocks = blocks.concat(buildDay(net, shiftDay(today, 1)))
  for (const bl of blocks) {
    if (bl.trips[0].T[0] - 3600 > b || bl.trips.at(-1).T.at(-1) + 5400 < a) continue
    const v = plan(net, bl, a, b, now, live); if (v) out.push(v)
  }
  if (!net.feeds.some(f => f.from <= today && today <= f.to)) throw Error(`timetable ended ${net.feeds.at(-1).to}: run pipeline/fetch_transit.py ${net.agency}`)
  return out
}
export function plan(net, bl, a, b, now, live) {
  const g = []; let m = 's', d = null, prev
  const L = bl.trips.map(t => { const o = live ? live(t, bl) : undefined; return o === null ? null : { t, T: o?.T ?? t.T, m: o?.m ?? 's', d: o?.d } }).filter(Boolean)
  for (let i = 0; i < L.length; i++) {
    const { t, T } = L[i], nx = L[i + 1], K = [...T], n = K.length; for (let k = 1; k < n; k++) if (K[k] < K[k - 1]) K[k] = K[k - 1]
    if (prev && prev.end > K[0]) { K[0] = prev.end; for (let k = 1; k < n && K[k] < K[k - 1]; k++) K[k] = K[k - 1] }     // running late off its last trip
    let stay = POST, join = false
    if (nx) { const gap = nx.T[0] - K[n - 1], [x, z] = net.end(t.p), [u, w] = net.begin(nx.t.p), far = Math.hypot(x - u, z - w)
      if (gap <= LAYOVER && far < NEAR) { join = far <= GLIDE; const move = join ? Math.min(20, Math.max(3, far / 4)) : Math.max(PRE, far / 4); stay = join ? Math.max(0, gap - move) : Math.max(0, Math.min(gap - PRE - 41, gap - move)) } }
    if (!prev?.join) K[0] -= PRE
    K[n - 1] += stay; prev = { end: K[n - 1], join }
    if (K[0] > b) break; if (K[n - 1] < a) continue
    let i0 = 0, i1 = n / 2 - 1; while (i0 < i1 && K[2 * i0 + 3] < a) i0++; while (i1 > i0 + 1 && K[2 * i1 - 2] > b) i1--
    const row = [t.p, t.r, net.headOf[t.i], i0]; for (let k = 2 * i0, p = 0; k <= 2 * i1 + 1; k++) { const v = Math.round(K[k]); row.push(v - p); p = v }
    if (!g.length || K[0] <= now) { m = L[i].m; d = L[i].d ?? null } g.push(row)
  }
  return g.length ? { id: bl.id, v: net.v, m, ...(d != null && { d: Math.round(d) }), g } : null
}

/** How many of these are out at this moment (plans include vehicles about to start). Works on any list of items. */
export const onMap = (list, now = Date.now() / 1000) => list.reduce((n, v) => n + (!v.g || v.g[0][4] <= now && v.g.some(r => r.slice(4).reduce((a, b) => a + b) >= now)), 0)

/* ---- live positions on the timetable ---- */
/** When the timetable puts trip t at distance s: the times it arrives and leaves. */
export function timesAt(net, t, s) {
  const S = net.patterns[t.p][2], T = t.T; if (s <= S[0] + 25) return [-Infinity, T[1]]; if (s >= S.at(-1) - 25) return [T.at(-2), Infinity]
  let i = 0; while (S[i + 1] <= s) i++
  if (s - S[i] < 20 && i) return [T[2 * i], T[2 * i + 1]]
  const v = T[2 * i + 1] + (T[2 * i + 2] - T[2 * i + 1]) * (s - S[i]) / (S[i + 1] - S[i]); return [v, v]
}
/** Delay of trip t (seconds, late is positive) for a vehicle seen at x, z; undefined if it isn't on its route. */
export function delayOf(net, t, x, z, seen) {
  const { x: X, z: Z, s: S } = net.shape(net.patterns[t.p][0]); let best, bd = Infinity
  for (let i = 0; i < X.length - 1; i++) {
    const dx = X[i + 1] - X[i], dz = Z[i + 1] - Z[i], u = Math.max(0, Math.min(1, ((x - X[i]) * dx + (z - Z[i]) * dz) / (dx * dx + dz * dz || 1))), e = Math.hypot(X[i] + dx * u - x, Z[i] + dz * u - z); if (e > 80) continue
    const [a, b] = timesAt(net, t, S[i] + (S[i + 1] - S[i]) * u), late = seen < a ? seen - a : seen > b ? seen - b : 0, c = e + Math.abs(late) / 10      // a route that crosses itself: the likelier pass
    if (c < bd) { bd = c; best = late }
  }
  return Math.abs(best) < 3600 ? best : undefined
}
const bare = id => id.replace(/^.*:/, '').replace(/[_-].*$/, '')
/** Merges GPS reports [{id, p, trip, line, trk, gs, at, x, z}] into the timetable. Reports that match no trip are returned as they are. */
export function merge(net, now, seen) {
  const today = dayOf(now, net.tz), trips = new Map(), lines = new Set(), raw = [], off = new Map()
  for (const d of [shiftDay(today, -1), today]) for (const bl of buildDay(net, d)) for (const t of bl.trips) if (t.T[0] < now + 3600 && t.T.at(-1) > now - 3600) trips.set(t.id, [t, bl])
  for (const v of seen) { const h = v.trip && (trips.get(v.trip) ?? trips.get(bare(v.trip))), late = h && now - v.at < 600 ? delayOf(net, h[0], v.x, v.z, v.at) : undefined
    if (late === undefined || off.has(h[1].id)) { if (late === undefined) { raw.push({ id: v.id, p: v.p, trk: v.trk, gs: v.gs, line: v.line }); if (v.line) lines.add(v.line) } } else off.set(h[1].id, { d: late, from: h[0].T[0] }) }
  const shifted = vehicles(net, now, (t, bl) => { const o = off.get(bl.id)
    if (!o) return lines.has(net.routes[t.r][0]) ? null : undefined       // some of this line can't be matched, so an unreported trip may be one of those
    const d = t.T[0] < o.from ? 0 : t.T[0] === o.from ? o.d : Math.max(0, o.d - Math.max(0, t.T[0] - o.from) * .1); return { T: t.T.map(v => v + d), m: 'l', d } })
  return [...shifted, ...raw]
}
