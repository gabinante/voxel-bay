// NOAA tides, tidal-current predictions and wave buoys.
import fs from 'node:fs'
const CACHE = new URL('../data/currents.json', import.meta.url)
const API = 'https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?time_zone=gmt&units=metric&format=json'
const WL = [9414290, 9414523, 9414750, 9414863, 9415102, 9415144]
const utc = s => Date.parse(s.replace(' ', 'T') + 'Z')
export async function tide(get) {
  const j = async u => (await get(u)).json()
  const [hilo, ...r] = await Promise.allSettled([j(`${API}&product=predictions&interval=hilo&range=36&begin_date=${ymd()}&station=9414290&datum=NAVD`), ...WL.map(s => j(`${API}&product=water_level&date=latest&station=${s}&datum=NAVD`))])
  const stations = r.flatMap(x => x.status === 'fulfilled' && x.value.data ? [{ p: [+x.value.metadata.lon, +x.value.metadata.lat], name: x.value.metadata.name, level: +x.value.data[0].v }] : [])
  if (!stations.length) throw Error('no tide stations')
  const next = hilo.status === 'fulfilled' ? (hilo.value.predictions ?? []).map(p => ({ at: utc(p.t), v: +p.v, type: p.type })).filter(p => p.at > Date.now()) : []
  return { stations, next: next[0] }
}
const ymd = () => new Date().toISOString().slice(0, 10).replaceAll('-', '')
let table
/** Interpolated surface current at every harmonic station: [{p:[lon,lat], u: east m/s, v: north m/s}] */
export async function currents(get, inside) {
  const day = ymd()
  if (table?.day !== day) { try { const c = JSON.parse(fs.readFileSync(CACHE)); if (c.day === day) table = c } catch {} }
  if (table?.day !== day) {
    const all = (await (await get('https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=currentpredictions')).json()).stations.filter(s => s.type === 'H' && inside(s.lng, s.lat))
    const top = new Map(); for (const s of all) if (!top.has(s.id) || (s.depth ?? 99) < (top.get(s.id).depth ?? 99)) top.set(s.id, s)   // shallowest bin
    const list = [...top.values()], rows = []
    await Promise.all(Array.from({ length: 4 }, async () => { for (let s; s = list.pop();) try {
      const d = (await (await get(`${API}&product=currents_predictions&station=${s.id}&bin=${s.currbin}&begin_date=${day}&range=30&interval=30&vel_type=speed_dir`)).json()).current_predictions?.cp
      if (d?.length) rows.push({ id: s.id, name: s.name, p: [s.lng, s.lat], t0: utc(d[0].Time), uv: d.map(c => { const a = c.Direction * Math.PI / 180, v = c.Speed / 100; return [+(Math.sin(a) * v).toFixed(3), +(Math.cos(a) * v).toFixed(3)] }) })
    } catch (e) { console.error('current', s.id, e.message) } }))
    if (!rows.length) throw Error('no current predictions'); table = { day, rows }; fs.writeFileSync(CACHE, JSON.stringify(table))
  }
  const now = Date.now()
  return table.rows.flatMap(r => { const x = (now - r.t0) / 18e5, i = Math.floor(x), f = x - i, a = r.uv[i], b = r.uv[i + 1]; return a && b ? [{ id: r.id, name: r.name, p: r.p, u: a[0] + (b[0] - a[0]) * f, v: a[1] + (b[1] - a[1]) * f }] : [] })
}
export async function ocean(get) {
  const rows = async id => (await (await get(`https://www.ndbc.noaa.gov/data/realtime2/${id}.txt`)).text()).split('\n').slice(2, 14).map(l => l.trim().split(/\s+/)), num = v => v === 'MM' || v === undefined ? null : +v
  const [bar, sf] = await Promise.allSettled([rows('46237'), rows('46026')]), first = (r, c) => r.status === 'fulfilled' ? num(r.value.find(x => x[c] !== 'MM')?.[c]) : null
  const o = { height: first(bar, 8), period: first(bar, 9), dir: first(bar, 11), temp: first(bar, 14), windDir: first(sf, 5), wind: first(sf, 6) }
  if (o.height == null && o.wind == null) throw Error('buoys silent'); return o
}
