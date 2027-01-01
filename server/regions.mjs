// The regions on this machine: regions/<id>.json, and where each keeps its data and tiles (as pipeline/geo.py).
// A region's pages live under /r/<id>/; the address without that prefix is the Bay Area.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), HOME = 'bay', HALF = 65536, R = 6378137
const STORE = process.env.VOXEL_DATA ?? path.join(ROOT, 'data'), PUB = process.env.VOXEL_TILES ?? path.join(ROOT, 'public'), DIR = path.join(ROOT, 'regions')
const rad = Math.PI / 180, all = new Map()
function read(id) {
  const s = JSON.parse(fs.readFileSync(path.join(DIR, `${id}.json`), 'utf8')), home = s.stored === 'root', k = Math.cos(s.lat0 * rad), lon = x => x / R / rad, lat = y => (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) / rad
  const box = [lon(s.cmx - HALF / k), lat(s.cmy - HALF / k), lon(s.cmx + HALF / k), lat(s.cmy + HALF / k)]
  return { ...s, id, k, box, mid: [lon(s.cmx), lat(s.cmy)], data: home ? STORE : path.join(STORE, 'regions', id), tiles: home ? path.join(PUB, 'tiles') : path.join(PUB, 'regions', id, 'tiles'),
    inside: (lo, la) => lo > box[0] && lo < box[2] && la > box[1] && la < box[3], xz: (lo, la) => [(lo * rad * R - s.cmx) * k, -(Math.log(Math.tan(Math.PI / 4 + la * rad / 2)) * R - s.cmy) * k] }
}
/** A region by its id, or undefined. Read again when its file changes. */
export function region(id) {
  if (!/^[a-z][a-z0-9-]{1,30}$/.test(id)) return
  const t = fs.statSync(path.join(DIR, `${id}.json`), { throwIfNoEntry: false })?.mtimeMs; if (!t) { all.delete(id); return }
  if (all.get(id)?.t !== t) all.set(id, { t, r: read(id) }); return all.get(id).r
}
/** Regions that have tiles to show. */
export const built = () => fs.readdirSync(DIR).filter(f => f.endsWith('.json')).map(f => region(f.slice(0, -5))).filter(r => r && fs.existsSync(path.join(r.tiles, 'root.json')))
/** What the map itself was made from, for the Data sources panel: [what, source, link, scale]. The Bay Area's list is the client's own. */
export function made(r) {
  if (r.sources || r.id === HOME) return r.sources ?? null
  const USGS = 'https://www.usgs.gov/3d-elevation-program', us = r.elevation === '3dep', y = (r.lidar ?? []).map(n => +(/(?<!\d)20[0-3]\d(?!\d)/.exec(n)?.[0] ?? 2000 + +(/_[A-E](\d\d)(?!\d)/.exec(n)?.[1] ?? 0))).filter(v => v > 2003), half = r.detail?.half && r.lidar?.length
  return [
    ...(r.lidar?.length ? [['Shapes of ground, buildings and trees', `USGS lidar surveys, ${Math.min(...y)} to ${Math.max(...y)}`, USGS, half ? '1 m, 0.5 m in towns' : '1 m']] : []),
    ['Buildings' + (r.lidar?.length ? ' newer than the lidar or outside it' : ''), 'Overture Maps outlines and heights, some heights guessed', 'https://overturemaps.org', 'Map outlines'],
    us ? ['Ground elsewhere', 'USGS 3D Elevation Program', USGS, '8 m'] : ['Ground', 'Copernicus DEM GLO-30, roofs and trees taken out approximately', 'https://dataspace.copernicus.eu', '30 m'],
    ...(r.canopy ? [['Trees' + (r.lidar?.length ? ' outside the lidar' : ''), 'Meta and World Resources Institute canopy heights', 'https://registry.opendata.aws/dataforgood-fb-forests/', '1 m, estimated']] : []),
    r.imagery === 'satellite' ? ['Colour', 'ESA WorldCover, Sentinel-2 satellite, 2021', 'https://esa-worldcover.org', '10 m'] : ['Colour', 'USGS National Map' + (half ? ' and USDA NAIP aerial photos' : ' aerial photos'), 'https://www.usgs.gov/programs/national-geospatial-program/national-map', half ? '1 m, 0.5 m in towns' : '1 m'],
    ['Roads, water and names', 'Overture Maps and OpenStreetMap contributors', 'https://www.openstreetmap.org/copyright', 'Map lines'],
  ]
}
const far = (a, b) => Math.hypot((a.mid[0] - b.mid[0]) * Math.cos(a.mid[1] * rad), a.mid[1] - b.mid[1])
/** The built regions nearest to one, which is all its page needs to hear of, however many there are. */
export const near = (r, n = 16) => built().filter(o => o.id !== r.id).sort((a, b) => far(r, a) - far(r, b)).slice(0, n)
/** Other regions whose name or place starts with, or has a word starting with, what was typed. */
export function named(q, r, n = 4) {
  const fold = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(), w = fold(q).trim(); if (w.length < 2) return []
  return built().filter(o => o.id !== r.id && [o.name, o.place].some(v => (' ' + fold(v ?? '')).includes(' ' + w))).sort((a, b) => far(r, a) - far(r, b)).slice(0, n).map(o => ({ name: o.name, kind: 'Map', city: o.place === o.name ? '' : o.place, area: '', lon: 0, lat: 0, y: 0, dist: 0, to: o.id === HOME ? '/' : `/r/${o.id}/` }))
}
/** Splits /r/<id>/rest into its region and /rest. */
export function route(p) { const m = /^\/r\/([^/]+)(\/.*)?$/.exec(p); return m ? [region(m[1]), m[2] ?? '/'] : [region(HOME), p] }
