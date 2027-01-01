// Place search and street-label files, both built by pipeline/names.py. Nothing here leaves this machine.
//   GET /api/search?q=mission st&at=lon,lat    up to 8 results, best first; `at` favours the nearer of similar matches
//   GET /api/names/{x}_{z}                     street labels of one 2048 m square
import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import { region, named, HOME } from './regions.mjs'
const home = region(HOME)
// Long and short spellings are the same word; every spelling stays searchable while it is being typed.
const FOLD = { street: 'st', saint: 'st', avenue: 'ave', av: 'ave', boulevard: 'blvd', drive: 'dr', road: 'rd', court: 'ct', place: 'pl', lane: 'ln', parkway: 'pkwy', highway: 'hwy', terrace: 'ter', circle: 'cir', square: 'sq', freeway: 'fwy', expressway: 'expy', mount: 'mt', mountain: 'mtn', fort: 'ft', junior: 'jr', doctor: 'dr', cal: 'california', theatre: 'theater', center: 'ctr', centre: 'ctr', heights: 'hts', international: 'intl', north: 'n', south: 's', east: 'e', west: 'w', northeast: 'ne', northwest: 'nw', southeast: 'se', southwest: 'sw',
  first: '1st', second: '2nd', third: '3rd', fourth: '4th', fifth: '5th', sixth: '6th', seventh: '7th', eighth: '8th', ninth: '9th', tenth: '10th' }
const SPELL = {}; for (const [k, v] of Object.entries(FOLD)) (SPELL[v] ??= [v]).push(k)
const SMALL = new Set(['the', 'of', 'at', 'in', 'and']), KIND = { Station: ['station', 'bart', 'caltrain', 'muni'], 'Ferry terminal': ['ferry', 'terminal'] }
export const words = s => (s.toLowerCase().normalize('NFKD').replace(/\p{M}|['’.]/gu, '').match(/[\p{L}\p{N}]+/gu) ?? []).map(w => Object.hasOwn(FOLD, w) ? FOLD[w] : w)
const TYPE = new Set(['st', 'ave', 'blvd', 'dr', 'rd', 'ct', 'pl', 'ln', 'pkwy', 'hwy', 'ter', 'cir', 'way'])      // people leave these off street names
const full = ws => { const k = ws.filter(w => !SMALL.has(w)); return k.length ? k : ws }

const dbs = new Map()
function load(r = home) {
  const FILE = path.join(r.data, 'search.json.gz'), t = fs.statSync(FILE, { throwIfNoEntry: false })?.mtimeMs ?? 0, old = dbs.get(r.id); if (old && t === old.stamp) return old
  if (!t) return null
  const rows = JSON.parse(zlib.gunzipSync(fs.readFileSync(FILE))), post = new Map(), seen = new Map(), ctxs = new Map(), same = w => seen.get(w) ?? (seen.set(w, w), w)
  const names = rows.map((r, i) => {
    const N = [r[0], ...r[9]].map(n => full(words(n)).map(same)), key = `${r[2]}|${r[3]}|${r[1]}`; let ctx = ctxs.get(key)
    if (!ctx) ctxs.set(key, ctx = new Set(['district', ...words(`${r[2]} ${r[3]} ${r[1]}`), ...(r[2] === 'San Francisco' ? ['sf'] : []), ...(KIND[r[1]] ?? [])]))
    const c = new Set(words(r[2])), short = N[0].filter(w => !c.has(w)); if (c.size && short.length && N[0].length - short.length === c.size) N.push(short); else if (r[2] === 'San Francisco' && N[0].length > 1 && N[0][0] === 'sf') N.push(N[0].slice(1))      // 'city hall' finds San Francisco City Hall
    for (const w of new Set(N.flat())) post.has(w) ? post.get(w).push(i) : post.set(w, [i])
    return { N, ctx, hoods: (r[10] ?? []).map(h => words(h[0])) }
  })
  const vocab = []; for (const w of post.keys()) for (const s of SPELL[w] ?? [w]) vocab.push([s, w])
  vocab.sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0); const db = { rows, names, post, vocab, stamp: t }; dbs.set(r.id, db); return db
}
setTimeout(() => load(), 500).unref()      // about a second of work, better now than at the first keystroke
/** Every indexed word that starts with p, in any of its spellings. */
function starts(vocab, p) {
  let a = 0, b = vocab.length; while (a < b) { const m = a + b >> 1; vocab[m][0] < p ? a = m + 1 : b = m }
  const out = new Set(); for (; a < vocab.length && vocab[a][0].startsWith(p); a++) out.add(vocab[a][1]); return out
}
const begins = (w, p) => (SPELL[w] ?? [w]).some(s => s.startsWith(p))
export function search(text, at, limit = 8, region = home) {
  const D = load(region), raw = text.toLowerCase().normalize('NFKD').replace(/\p{M}|['’.]/gu, '').match(/[\p{L}\p{N}]+/gu)?.slice(0, 8); if (!D || !raw) return []
  const Q = full(raw.map((r, i) => i).filter(i => raw.length === 1 || !SMALL.has(raw[i]) || i === raw.length - 1)).map(i => ({ p: raw[i], w: FOLD[raw[i]] ?? raw[i] }))
  // 0 no match, .8 the start of a word, 1 the whole word
  const fit = (w, q) => w === q.w ? 1 : begins(w, q.p) ? .8 : 0
  // Candidates hold a query word in a name. The rarest word is always tried, commoner ones only if they are cheap;
  // rows are heaviest first, so a one-letter query looks at the most important places only.
  const lists = Q.map(q => { const s = starts(D.vocab, q.p); if (D.post.has(q.w)) s.add(q.w); let n = 0; for (const w of s) n += D.post.get(w).length; return { s, n } }).filter(l => l.n).sort((a, b) => a.n - b.n)
  const best = [], cand = new Set(), add = w => { for (const i of D.post.get(w) ?? []) cand.add(i) }, wide = lists[0]?.n > 3000
  if (wide) { for (const q of Q) if (D.post.get(q.w)?.length < 3000) add(q.w); const s = lists[0].s; for (let i = 0, n = 0; i < D.rows.length && n < 1000; i++) if (D.names[i].N.some(N => N.some(w => s.has(w)))) { cand.add(i); n++ } }
  else lists.forEach((l, n) => { if (!n || l.n < 3000) for (const w of l.s) add(w) })
  for (const i of cand) {
    const r = D.rows[i], M = D.names[i]; let top = -1, anchor = -1
    for (let a = 0; a < M.N.length; a++) {
      const N = M.N[a], used = new Set(); let inName = 0, sum = 0, ok = true, order = 0, prev = -1, hood = -1
      for (const q of Q) {
        let f = 0, k = -1; for (let j = 0; j < N.length; j++) if (!used.has(j)) { const v = fit(N[j], q); if (v > f) { f = v; k = j } }
        if (k >= 0) { used.add(k); inName++; sum += f; if (k === prev + 1) order++; prev = k; continue }
        for (let h = 0; h < M.hoods.length && hood < 0; h++) if (M.hoods[h].some(w => fit(w, q))) hood = h
        if (hood >= 0 && M.hoods[hood].some(w => fit(w, q))) { sum += .5; continue }
        let c = 0; for (const w of M.ctx) c = Math.max(c, fit(w, q)); if (!c) { ok = false; break } sum += .5 * c
      }
      if (!ok || !inName) continue
      const len = N.length - (r[1] === 'Street' && N.length > 1 && TYPE.has(N.at(-1)) && !used.has(N.length - 1) ? 1 : 0)
      const s = 60 * inName / len + 40 * sum / Q.length + 10 * order / Q.length + (inName === len && inName === Q.length ? sum === Q.length ? 22 : 10 : 0) - (a ? 2 : 0)
      if (s > top) { top = s; anchor = hood }
    }
    if (top < 0) continue
    const [lon, lat] = anchor >= 0 ? r[10][anchor].slice(1) : [r[4], r[5]], km = at ? Math.hypot((lon - at[0]) * 88, (lat - at[1]) * 111) : 1e3
    best.push([top + r[8] * 1.3 + 12 / (1 + km / 8), i, anchor])
  }
  best.sort((a, b) => b[0] - a[0] || a[1] - b[1])
  return best.slice(0, limit).map(([score, i, h]) => { const r = D.rows[i], a = h >= 0 ? r[10][h] : null
    return { name: r[0], kind: r[1], city: r[2], area: a ? a[0] : r[3], lon: a ? a[1] : r[4], lat: a ? a[2] : r[5], y: a ? a[3] : r[6], dist: r[7], score: +score.toFixed(1) } })
}
/** Answers a request if it is one of ours. */
export function handle(u, r, region = home) {
  if (u.pathname === '/api/search') {
    const at = u.searchParams.get('at')?.split(',').map(Number), q = (u.searchParams.get('q') ?? '').slice(0, 80), body = JSON.stringify([...search(q, at?.length === 2 && at.every(Number.isFinite) ? at : null, 8, region), ...named(q, region)])
    r.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(body); return true
  }
  const m = /^\/api\/names\/(\d{1,3}_\d{1,3})$/.exec(u.pathname); if (!m) return false
  fs.readFile(path.join(region.data, 'names', `${m[1]}.json.gz`), (e, b) => r.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-cache', ...(!e && { 'Content-Encoding': 'gzip' }) }).end(e ? '[]' : b)); return true
}
