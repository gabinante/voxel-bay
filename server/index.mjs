// Serves the page and tiles, polls every live dataset once on behalf of all viewers, and
// pushes updates over Server-Sent Events. Polling stops when nobody is watching.
import http from 'node:http'
import net from 'node:net'
import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import { netFile, onMap } from './transit.mjs'
import { datasetsOf, get } from './sources.mjs'
import { ROOT, HOME, built, made, near, region, route } from './regions.mjs'
import { handle as names } from './search.mjs'
net.setDefaultAutoSelectFamilyAttemptTimeout(2500)      // the 250 ms default gives up on a congested link
try { process.loadEnvFile(path.join(ROOT, '.env')) } catch {}
const PORT = +(process.env.PORT ?? 8787), CONFIG = path.join(ROOT, 'data/config.json')
fs.mkdirSync(path.join(ROOT, 'data'), { recursive: true })
let config = { providers: {} }
try { config = { ...config, ...JSON.parse(fs.readFileSync(CONFIG, 'utf8')) } } catch {}
const scrub = m => Object.entries(process.env).filter(([k, v]) => k.startsWith('KEY_') && v).reduce((s, [, v]) => s.replaceAll(v, '***'), m)
const ready = p => !p.env || !!process.env[p.env], onlyOk = (P, test) => Object.keys(P).find(id => ready(P[id]) && test(id))
const write = (c, ev, d) => c.write(`event: ${ev}\ndata: ${JSON.stringify(d)}\n\n`)
/** The live feeds of one region: polled while somebody is looking at it, and shared by everybody who is. */
class Feeds {
  clients = new Set(); state = {}; run = {}; rest = {}
  constructor(r) { this.r = r; this.sets = datasetsOf(r); this.picks = r.id === HOME ? config.providers : (config.regions ??= {})[r.id] ??= {} }
  active(n) { const P = this.sets[n].providers, c = this.picks[n]; return Object.hasOwn(P, c ?? '') && ready(P[c]) ? c : onlyOk(P, () => true) ?? Object.keys(P)[0] }
  // A failing provider rests for 1, 2, 4... up to 30 minutes; meanwhile the next healthy one fills in.
  resting(n, id) { return (this.rest[n + id]?.until ?? 0) > Date.now() }
  using(n) { const a = this.active(n); return this.resting(n, a) ? onlyOk(this.sets[n].providers, id => !this.resting(n, id)) ?? null : a }
  describe() { const { state } = this; return Object.entries(this.sets).map(([id, d]) => ({ id, label: d.label, what: d.what, active: this.active(id), using: this.using(id), ok: state[id]?.ok ?? null, t: state[id]?.t ?? null, err: state[id]?.err ?? null, count: Array.isArray(state[id]?.data) ? onMap(state[id].data) : null,
    providers: Object.entries(d.providers).map(([pid, p]) => ({ id: pid, name: p.name, url: p.url, every: p.every, note: p.note ?? null, needs: ready(p) ? null : p.env })) })) }
  async tick(name) {
    const { rest, state } = this, id = this.using(name), p = this.sets[name].providers[id], r = this.run[name] ??= {}, chosen = this.active(name)
    if (!p || r.busy === id || !ready(p)) return
    r.busy = id; r.due = Date.now() + p.every * 1000; let next
    try { next = { ok: true, src: p.name, t: Date.now(), data: await p.run(process.env[p.env]) }; delete rest[name + id] }
    catch (e) { const m = scrub(e.message); console.error(this.r.id, name, id, m); next = { ...(state[name] ?? { data: null }), src: p.name, ok: false, err: m }; r.due = Math.min(r.due, Date.now() + 60e3)
      // single-provider feeds retry within a minute unless they ask us to slow down
      if (Object.keys(this.sets[name].providers).length > 1 || /HTTP 429/.test(m)) { const n = (rest[name + id]?.n ?? 0) + 1; rest[name + id] = { n, until: Date.now() + Math.min(1800, 60 * 2 ** (n - 1)) * 1000 }; r.due = 0 } }
    if (r.busy === id) r.busy = null
    if (this.active(name) !== chosen) return           // provider was switched while this was in flight
    state[name] = next; for (const c of this.clients) write(c, name, next)
  }
  poll() { if (this.clients.size) for (const n in this.sets) if (Date.now() >= (this.run[n]?.due ?? 0)) this.tick(n) }
}
const feeds = new Map(), feedsOf = r => { let f = feeds.get(r.id); if (f?.r !== r) { const old = f?.clients; feeds.set(r.id, f = new Feeds(r)); if (old) f.clients = old } return f }
setInterval(() => { for (const f of feeds.values()) f.poll() }, 1000)

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }
const zipped = new Map(), version = st => `${Math.round(st.mtimeMs).toString(36)}-${st.size.toString(36)}`
/** What the page needs to know of its region and of the others. */
const about = r => { const f = feedsOf(r); return { id: r.id, name: r.name, place: r.place, tz: r.tz, sea: r.sea !== false, views: r.views, sources: made(r),
  layers: Object.entries(f.sets).map(([id, d]) => ({ id, label: d.label, ...d.layer })), regions: near(r).map(o => ({ id: o.id, name: o.name, place: o.place, box: o.box.map(v => +v.toFixed(4)), view: Object.values(o.views ?? {}).at(-1) })) } }
const reply = (r, code, d) => r.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(JSON.stringify(d))
http.createServer(async (q, r) => {
  const u = new URL(q.url, 'http://x'), [R, at] = route(u.pathname); if (!R) return r.writeHead(404).end('No such region')
  if (u.pathname === `/r/${R.id}`) return r.writeHead(308, { Location: `/r/${R.id}/` }).end()
  u.pathname = at; const F = at.startsWith('/api/') ? feedsOf(R) : null
  if (u.pathname === '/globe') u.pathname = '/globe.html'
  if (u.pathname === '/api/regions') return reply(r, 200, built().map(o => ({ id: o.id, name: o.name, place: o.place, box: o.box, mid: o.mid })))
  if (at === '/api/region') return reply(r, 200, about(R))
  if (u.pathname === '/api/stream') {
    r.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' }); r.write('retry: 3000\n\n')
    F.clients.add(r); q.on('close', () => { F.clients.delete(r); feeds.get(R.id)?.clients.delete(r) }); for (const n in F.state) write(r, n, F.state[n]); F.poll(); return
  }
  if (names(u, r, R)) return
  if (u.pathname === '/api/sources') {
    if (q.method !== 'POST') return reply(r, 200, F.describe())
    // Requiring JSON makes browsers preflight cross-site requests, which this server never approves.
    if (!q.headers['content-type']?.startsWith('application/json')) return reply(r, 415, { error: 'JSON only' })
    let b = ''; for await (const c of q) { b += c; if (b.length > 2000) return reply(r, 413, { error: 'Too large' }) }
    let m; try { m = JSON.parse(b) } catch { return reply(r, 400, { error: 'Bad JSON' }) }
    const d = Object.hasOwn(F.sets, m?.dataset ?? '') && F.sets[m.dataset], p = d && Object.hasOwn(d.providers, m.provider ?? '') && d.providers[m.provider]
    if (!p) return reply(r, 400, { error: 'Unknown dataset or provider' })
    if (!ready(p)) return reply(r, 409, { error: `Set ${p.env} in .env first` })
    F.picks[m.dataset] = m.provider; delete F.rest[m.dataset + m.provider]; fs.writeFileSync(CONFIG, JSON.stringify(config, null, 2)); await F.tick(m.dataset); return reply(r, 200, F.describe())
  }
  if (u.pathname.startsWith('/api/transit/')) { const b = netFile(u.pathname.slice(13), R); return b ? r.writeHead(200, { 'Content-Type': 'application/json', 'Content-Encoding': 'gzip', 'Cache-Control': 'no-cache' }).end(b) : r.writeHead(404).end() }
  if (u.pathname.startsWith('/api/cam/')) {        // proxied only for known cameras, so this is not an open proxy
    const c = F.state.cams?.data?.find(c => c.id === u.pathname.slice(9)); if (!c) return r.writeHead(404).end()
    return get(c.img).then(async i => r.writeHead(200, { 'Content-Type': 'image/jpeg', 'Cache-Control': 'max-age=30' }).end(Buffer.from(await i.arrayBuffer())), () => r.writeHead(502).end())
  }
  const tile = u.pathname.startsWith('/tiles/'), night = /^\/api\/(night\.(?:bin|json))$/.exec(u.pathname), base = night ? R.data : tile ? R.tiles : path.join(ROOT, 'dist'), f = path.join(base, night ? night[1] : u.pathname === '/' ? 'index.html' : path.normalize(tile ? u.pathname.slice(7) : u.pathname))
  if (!f.startsWith(base + path.sep)) return r.writeHead(403).end()
  fs.stat(f, (e, st) => { if (e || !st.isFile()) return r.writeHead(404).end()
    // Built scripts have their hash in their name, and tiles are asked for with the version their index gives them: both are kept
    // for good. The rest is kept too, but checked on each load, which costs a 304 instead of the file.
    const x = path.extname(f), tag = version(st), keep = u.pathname.startsWith('/assets/') || (tile && u.searchParams.has('v'))
    const h = { ETag: `"${tag}"`, 'Cache-Control': keep ? 'max-age=31536000, immutable' : 'no-cache' }
    if (q.headers['if-none-match'] === h.ETag) return r.writeHead(304, h).end()
    const send = b => r.writeHead(200, { ...h, 'Content-Type': MIME[x] ?? 'application/octet-stream', ...((x === '.bin' || x === '.json') && { 'Content-Encoding': 'gzip' }) }).end(b)
    if (x === '.html') return fs.readFile(f, 'utf8', (e, b) => e ? r.writeHead(404).end() : send(R.id === HOME ? b : b.replaceAll('"/tiles/', `"/r/${R.id}/tiles/`).replaceAll('"/api/', `"/r/${R.id}/api/`).replaceAll('Voxel Bay', R.name)))
    if (x === '.json' && zipped.get(f)?.tag === tag) return send(zipped.get(f).b)
    fs.readFile(f, (e, b) => { if (e) return r.writeHead(404).end(); if (x !== '.json') return send(b)
      zlib.gzip(b, (e, z) => { if (e) return r.writeHead(500).end(); if (zipped.size > 400) zipped.delete(zipped.keys().next().value); zipped.set(f, { tag, b: z }); send(z) }) }) })
}).listen(PORT, '127.0.0.1', () => console.log(`http://localhost:${PORT}`))
