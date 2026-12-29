// Serves the page and tiles, polls every live dataset once on behalf of all viewers, and
// pushes updates over Server-Sent Events. Polling stops when nobody is watching.
import http from 'node:http'
import net from 'node:net'
import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { netFile, onMap } from './transit.mjs'
import { DATASETS, get } from './sources.mjs'
import { handle as names } from './search.mjs'
net.setDefaultAutoSelectFamilyAttemptTimeout(2500)      // the 250 ms default gives up on a congested link
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
try { process.loadEnvFile(path.join(ROOT, '.env')) } catch {}
const PORT = +(process.env.PORT ?? 8787), CONFIG = path.join(ROOT, 'data/config.json')
fs.mkdirSync(path.join(ROOT, 'data'), { recursive: true })
let config = { providers: {} }
try { config = { ...config, ...JSON.parse(fs.readFileSync(CONFIG, 'utf8')) } } catch {}
const secrets = Object.values(DATASETS).flatMap(d => Object.values(d.providers)).map(p => p.env && process.env[p.env]).filter(Boolean)
const scrub = m => secrets.reduce((s, k) => s.replaceAll(k, '***'), m)
const ready = p => !p.env || !!process.env[p.env]
const activeId = n => { const P = DATASETS[n].providers, c = config.providers[n]; return Object.hasOwn(P, c ?? '') && ready(P[c]) ? c : Object.keys(P).find(id => ready(P[id])) ?? Object.keys(P)[0] }

const clients = new Set(), state = {}, run = {}
const write = (c, ev, d) => c.write(`event: ${ev}\ndata: ${JSON.stringify(d)}\n\n`)
// A failing provider rests for 1, 2, 4... up to 30 minutes; meanwhile the next healthy one fills in.
const rest = {}, resting = (n, id) => (rest[n + id]?.until ?? 0) > Date.now()
const usingId = n => { const a = activeId(n), P = DATASETS[n].providers; return resting(n, a) ? Object.keys(P).find(id => ready(P[id]) && !resting(n, id)) ?? null : a }
const describe = () => Object.entries(DATASETS).map(([id, d]) => ({ id, label: d.label, what: d.what, active: activeId(id), using: usingId(id), ok: state[id]?.ok ?? null, t: state[id]?.t ?? null, err: state[id]?.err ?? null, count: Array.isArray(state[id]?.data) ? onMap(state[id].data) : null,
  providers: Object.entries(d.providers).map(([pid, p]) => ({ id: pid, name: p.name, url: p.url, every: p.every, note: p.note ?? null, needs: ready(p) ? null : p.env })) }))
async function tick(name) {
  const id = usingId(name), p = DATASETS[name].providers[id], r = run[name] ??= {}, chosen = activeId(name)
  if (!p || r.busy === id || !ready(p)) return
  r.busy = id; r.due = Date.now() + p.every * 1000; let next
  try { next = { ok: true, src: p.name, t: Date.now(), data: await p.run(process.env[p.env]) }; delete rest[name + id] }
  catch (e) { const m = scrub(e.message); console.error(name, id, m); next = { ...(state[name] ?? { data: null }), src: p.name, ok: false, err: m }; r.due = Math.min(r.due, Date.now() + 60e3)
    // single-provider feeds retry within a minute unless they ask us to slow down
    if (Object.keys(DATASETS[name].providers).length > 1 || /HTTP 429/.test(m)) { const n = (rest[name + id]?.n ?? 0) + 1; rest[name + id] = { n, until: Date.now() + Math.min(1800, 60 * 2 ** (n - 1)) * 1000 }; r.due = 0 } }
  if (r.busy === id) r.busy = null
  if (activeId(name) !== chosen) return           // provider was switched while this was in flight
  state[name] = next; for (const c of clients) write(c, name, next)
}
setInterval(() => { if (clients.size) for (const n in DATASETS) if (Date.now() >= (run[n]?.due ?? 0)) tick(n) }, 1000)

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }
const zipped = new Map(), version = st => `${Math.round(st.mtimeMs).toString(36)}-${st.size.toString(36)}`
const tilesNow = () => { try { return version(fs.statSync(path.join(ROOT, 'public/tiles/index.json'))) } catch { return null } }
const reply = (r, code, d) => r.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(JSON.stringify(d))
http.createServer(async (q, r) => {
  const u = new URL(q.url, 'http://x')
  if (u.pathname === '/api/stream') {
    r.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' }); r.write('retry: 3000\n\n')
    clients.add(r); q.on('close', () => clients.delete(r)); for (const n in state) write(r, n, state[n]); return
  }
  if (names(u, r)) return
  if (u.pathname === '/api/sources') {
    if (q.method !== 'POST') return reply(r, 200, describe())
    // Requiring JSON makes browsers preflight cross-site requests, which this server never approves.
    if (!q.headers['content-type']?.startsWith('application/json')) return reply(r, 415, { error: 'JSON only' })
    let b = ''; for await (const c of q) { b += c; if (b.length > 2000) return reply(r, 413, { error: 'Too large' }) }
    let m; try { m = JSON.parse(b) } catch { return reply(r, 400, { error: 'Bad JSON' }) }
    const d = Object.hasOwn(DATASETS, m?.dataset ?? '') && DATASETS[m.dataset], p = d && Object.hasOwn(d.providers, m.provider ?? '') && d.providers[m.provider]
    if (!p) return reply(r, 400, { error: 'Unknown dataset or provider' })
    if (!ready(p)) return reply(r, 409, { error: `Set ${p.env} in .env first` })
    config.providers[m.dataset] = m.provider; delete rest[m.dataset + m.provider]; fs.writeFileSync(CONFIG, JSON.stringify(config, null, 2)); await tick(m.dataset); return reply(r, 200, describe())
  }
  if (u.pathname.startsWith('/api/transit/')) { const b = netFile(u.pathname.slice(13)); return b ? r.writeHead(200, { 'Content-Type': 'application/json', 'Content-Encoding': 'gzip', 'Cache-Control': 'no-cache' }).end(b) : r.writeHead(404).end() }
  if (u.pathname.startsWith('/api/cam/')) {        // proxied only for known cameras, so this is not an open proxy
    const c = state.cams?.data?.find(c => c.id === u.pathname.slice(9)); if (!c) return r.writeHead(404).end()
    return get(c.img).then(async i => r.writeHead(200, { 'Content-Type': 'image/jpeg', 'Cache-Control': 'max-age=30' }).end(Buffer.from(await i.arrayBuffer())), () => r.writeHead(502).end())
  }
  const tile = u.pathname.startsWith('/tiles/'), night = /^\/api\/(night\.(?:bin|json))$/.exec(u.pathname), base = path.join(ROOT, night ? 'data' : tile ? 'public' : 'dist'), f = path.join(base, night ? night[1] : u.pathname === '/' ? 'index.html' : path.normalize(u.pathname))
  if (!f.startsWith(base + path.sep)) return r.writeHead(403).end()
  fs.stat(f, (e, st) => { if (e || !st.isFile()) return r.writeHead(404).end()
    // Built scripts have their hash in their name, and tiles are asked for with the version of the index: both are kept
    // for good. The rest is kept too, but checked on each load, which costs a 304 instead of the file.
    const x = path.extname(f), tag = version(st), keep = u.pathname.startsWith('/assets/') || (tile && x === '.bin' && u.searchParams.get('v') === tilesNow())
    const h = { ETag: `"${tag}"`, 'Cache-Control': keep ? 'max-age=31536000, immutable' : 'no-cache' }
    if (q.headers['if-none-match'] === h.ETag) return r.writeHead(304, h).end()
    const send = b => r.writeHead(200, { ...h, 'Content-Type': MIME[x] ?? 'application/octet-stream', ...((x === '.bin' || x === '.json') && { 'Content-Encoding': 'gzip' }) }).end(b)
    if (x === '.json' && zipped.get(f)?.tag === tag) return send(zipped.get(f).b)
    fs.readFile(f, (e, b) => { if (e) return r.writeHead(404).end(); if (x !== '.json') return send(b)
      zlib.gzip(b, (e, z) => { if (e) return r.writeHead(500).end(); zipped.set(f, { tag, b: z }); send(z) }) }) })
}).listen(PORT, '127.0.0.1', () => console.log(`http://localhost:${PORT}`))
