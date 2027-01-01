// Registry of live datasets. Each has one or more interchangeable providers returning the same
// shape, so adding an alternative means adding one entry under `providers`.
import gtfs from 'gtfs-realtime-bindings'
import { pollBart } from './bart.mjs'
import { load, merge, vehicles, xz } from './transit.mjs'
import { tide, currents, ocean } from './ocean.mjs'
export const get = async (u, tries = 3) => {
  try { const r = await fetch(u, { signal: AbortSignal.timeout(20000), headers: { 'User-Agent': 'Mozilla/5.0 (compatible; live-map)' } }); if (r.ok) return r; throw Object.assign(Error(`HTTP ${r.status}`), { final: r.status < 500 }) }
  catch (e) { if (e.final || tries <= 1) throw e.cause ? Error(`${e.message} (${e.cause.code ?? e.cause.message})`) : e; await new Promise(r => setTimeout(r, 800)); return get(u, tries - 1) }
}
const json = async u => (await get(u)).json()
// alt_geom is height above the WGS84 ellipsoid; `geoid` is how far sea level lies above that (negative: below it, as in most of the US).
const readsb = (list, { inside, geoid = -32 }) => list.filter(a => a.lat && inside(a.lon, a.lat)).map(a => ({
  id: a.hex, p: [a.lon, a.lat], alt: a.alt_baro === 'ground' ? 0 : a.alt_geom != null ? a.alt_geom * .3048 - geoid : (a.alt_baro ?? 0) * .3048, ground: a.alt_baro === 'ground', gs: (a.gs ?? 0) * .5144, trk: a.track ?? a.true_heading ?? 0,
  vs: (a.baro_rate ?? 0) * .00508, call: a.flight?.trim() || a.r || a.hex, type: a.t, cat: a.category, roll: a.roll, age: a.seen_pos ?? 0 }))
export const muniLive = (bytes, now, net = load('muni')) => merge(net, now, gtfs.transit_realtime.FeedMessage.decode(new Uint8Array(bytes)).entity.filter(e => e.vehicle?.position).map(({ id, vehicle: v }) => { const p = [v.position.longitude, v.position.latitude], [x, z] = xz(...p)
  return { id, p, x, z, trk: v.position.bearing ?? 0, gs: v.position.speed ?? 0, line: v.trip?.routeId ?? '', trip: v.trip?.tripId, at: Number(v.timestamp ?? 0) || now } }))
const muni = async key => muniLive(await (await get(`https://api.511.org/transit/vehiclepositions?agency=SF&api_key=${key}`)).arrayBuffer(), Date.now() / 1000)
const timetable = (a, r) => async () => vehicles(load(a, r), Date.now() / 1000), PLAN = 'Scheduled positions from the published timetable, not live'
const nws = st => async () => {
  const r = await Promise.allSettled(st.map(s => json(`https://api.weather.gov/stations/${s}/observations/latest`)))
  const out = r.flatMap((x, i) => x.status !== 'fulfilled' ? [] : [(({ properties: o, geometry: g }) => ({ id: st[i].slice(1), p: g.coordinates, text: o.textDescription, temp: o.temperature.value, wind: o.windSpeed.value, dir: o.windDirection.value,
    vis: o.visibility.value, clouds: o.cloudLayers?.map(c => ({ base: c.base.value, amt: c.amount })) ?? [], wx: (o.presentWeather ?? []).map(w => ({ kind: w.weather, how: w.intensity })), at: o.timestamp }))(x.value)])
  if (!out.length) throw Error('no stations answered'); return out
}
const WMO = c => c >= 95 ? 'Thunderstorm' : c >= 80 ? 'Rain showers' : c >= 71 ? 'Snow' : c >= 61 ? 'Rain' : c >= 51 ? 'Drizzle' : c >= 45 ? 'Fog' : c === 3 ? 'Overcast' : c === 2 ? 'Partly cloudy' : c === 1 ? 'Mostly clear' : 'Clear'
const openMeteo = P => async () => {
  const r = await json(`https://api.open-meteo.com/v1/forecast?latitude=${P.map(p => p[1])}&longitude=${P.map(p => p[2])}&current=temperature_2m,weather_code,cloud_cover,cloud_cover_low,wind_speed_10m,wind_direction_10m,precipitation,visibility`)
  return r.map((x, i) => { const c = x.current, k = c.cloud_cover, rain = c.precipitation; return { id: P[i][0], p: [P[i][2], P[i][1]], text: WMO(c.weather_code), temp: c.temperature_2m, wind: c.wind_speed_10m, dir: c.wind_direction_10m, vis: c.visibility ?? null,
    clouds: k < 12 ? [] : [{ base: c.cloud_cover_low > 40 ? 500 : 1800, amt: k > 90 ? 'OVC' : k > 55 ? 'BKN' : k > 30 ? 'SCT' : 'FEW' }], wx: rain > 0 ? [{ kind: 'rain', how: rain > 4 ? 'heavy' : rain > 1 ? 'moderate' : 'light' }] : [], at: c.time + 'Z' } })
}
const points = r => r.weather?.points ?? Object.entries(r.views ?? {}).slice(0, 10).map(([n, v]) => [n, v[1], v[0]])
/** The live datasets of a region. Aircraft, weather and earthquakes work anywhere; the rest is listed in the region's file. */
export function datasetsOf(r) {
  const [lon, lat] = r.mid.map(v => +v.toFixed(2)), { inside } = r, BB = { lo0: r.box[0], la0: r.box[1], lo1: r.box[2], la1: r.box[3] }; let stations
  const every = all(r, lon, lat, inside, BB, () => stations, v => { stations = v }), want = new Set(['aircraft', 'weather', 'quakes', ...(r.live ?? [])]), out = Object.fromEntries(Object.entries(every).filter(([k]) => want.has(k)))
  for (const [id, t] of Object.entries(r.transit ?? {})) out[id] = { label: t.name, what: t.what ?? 'Buses and trains', layer: { kind: 'transit', color: t.color ?? '#4aa3e8' }, providers: { timetable: { name: `${t.name} timetable`, url: t.page ?? t.url, every: 60, note: PLAN, run: timetable(id, r) } } }
  return out
}
const all = (r, lon, lat, inside, BB, got, keep) => ({
  aircraft: { label: 'Aircraft', what: 'Position, altitude, heading and type of every plane broadcasting ADS-B', providers: {
    adsblol: { name: 'adsb.lol', url: 'https://adsb.lol', every: 8, run: async () => readsb((await json(`https://api.adsb.lol/v2/point/${lat}/${lon}/50`)).ac, r) },
    adsbfi: { name: 'adsb.fi', url: 'https://adsb.fi', every: 8, run: async () => readsb((await json(`https://opendata.adsb.fi/api/v2/lat/${lat}/lon/${lon}/dist/50`)).aircraft, r) },
    opensky: { name: 'OpenSky Network', url: 'https://opensky-network.org', every: 240, note: 'Free tier allows about one update every 4 minutes, and has no aircraft types', run: async () => ((await json(`https://opensky-network.org/api/states/all?lamin=${BB.la0}&lomin=${BB.lo0}&lamax=${BB.la1}&lomax=${BB.lo1}`)).states ?? []).filter(s => s[6]).map(s => ({
      id: s[0], p: [s[5], s[6]], alt: s[8] ? 0 : s[13] != null ? s[13] - (r.geoid ?? -32) : s[7] ?? 0, ground: s[8], gs: s[9] ?? 0, trk: s[10] ?? 0, vs: s[11] ?? 0, call: s[1]?.trim() || s[0], age: Math.max(0, Date.now() / 1000 - (s[3] ?? s[4])) })) } } },
  bart: { label: 'BART trains', what: 'Where each train should be, by its predicted arrivals or its timetable', providers: {
    bart: { name: 'BART GTFS-Realtime', url: 'https://www.bart.gov/schedules/developers/gtfs-realtime', every: 20, note: 'Positions are estimated from predicted arrivals; BART publishes no train GPS. The Oakland Airport shuttle is scheduled only', run: () => pollBart(get) },
    timetable: { name: 'BART timetable', url: 'https://www.bart.gov/schedules/developers/gtfs', every: 60, note: PLAN, run: timetable('bart', r) } } },
  muni: { label: 'Muni', what: 'Every bus, light rail train, streetcar and cable car', providers: {
    sf511: { name: '511 SF Bay (live)', url: 'https://511.org/open-data/token', every: 90, env: 'KEY_511', note: 'Placed by GPS, then moved by the timetable until the next report. Vehicles with no report are scheduled', run: muni },
    timetable: { name: 'SFMTA timetable', url: 'https://www.sfmta.com/reports/gtfs-transit-data', every: 60, note: PLAN + '. Reproduced with permission granted by the City and County of San Francisco', run: timetable('muni', r) } } },
  caltrain: { label: 'Caltrain', what: 'Every train between San Francisco, San Jose and Gilroy', providers: { timetable: { name: 'Caltrain timetable', url: 'https://www.caltrain.com/developer-resources', every: 60, note: PLAN, run: timetable('caltrain', r) } } },
  vta: { label: 'VTA', what: 'Buses and light rail in Santa Clara County', providers: { timetable: { name: 'VTA timetable', url: 'https://gtfs.vta.org', every: 60, note: PLAN, run: timetable('vta', r) } } },
  bikes: { label: 'Bike docks', what: 'Bikes and open docks at each station', providers: { lyft: { name: 'Bay Wheels GBFS', url: 'https://www.lyft.com/bikes/bay-wheels/system-data', every: 60, run: async () => {
    if (!got()) keep(Object.fromEntries((await json('https://gbfs.lyft.com/gbfs/2.3/bay/en/station_information.json')).data.stations.map(s => [s.station_id, s]))); const stations = got()
    return (await json('https://gbfs.lyft.com/gbfs/2.3/bay/en/station_status.json')).data.stations.filter(s => stations[s.station_id]).map(s => { const i = stations[s.station_id]; return { id: s.station_id, p: [i.lon, i.lat], name: i.name, bikes: s.num_bikes_available, e: s.num_ebikes_available ?? 0, docks: s.num_docks_available } }) } } } },
  weather: { label: 'Weather', what: 'Temperature, wind, clouds, rain and visibility', providers: {
    ...(r.weather?.stations && { nws: { name: 'National Weather Service', url: 'https://www.weather.gov/documentation/services-web-api', every: 300, note: `Measured at ${r.weather.stations.length} airports, updated about hourly`, run: nws(r.weather.stations) } }),
    openmeteo: { name: 'Open-Meteo', url: 'https://open-meteo.com', every: 600, note: `Weather model for ${points(r).length} places, not direct measurements`, run: openMeteo(points(r)) } } },
  tide: { label: 'Tide level', what: 'Water level at 6 gauges and the next high or low', providers: { noaa: { name: 'NOAA CO-OPS', url: 'https://tidesandcurrents.noaa.gov', every: 360, run: () => tide(get) } } },
  currents: { label: 'Tidal currents', what: 'Speed and direction of the flow at stations around the Bay', providers: { noaa: { name: 'NOAA current predictions', url: 'https://tidesandcurrents.noaa.gov/noaacurrents/', every: 300, note: 'Official predictions, not live measurements', run: () => currents(get, inside) } } },
  ocean: { label: 'Ocean waves', what: 'Swell height, period and direction, and offshore wind', providers: { ndbc: { name: 'NDBC buoys 46237 and 46026', url: 'https://www.ndbc.noaa.gov/station_page.php?station=46237', every: 900, run: () => ocean(get) } } },
  quakes: { label: 'Earthquakes', what: 'Every quake recorded in the last 7 days', providers: { usgs: { name: 'USGS', url: 'https://earthquake.usgs.gov/earthquakes/feed/', every: 60, run: async () => (await json('https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson')).features.filter(f => inside(...f.geometry.coordinates)).map(f => ({ id: f.id, p: f.geometry.coordinates.slice(0, 2), depth: f.geometry.coordinates[2], mag: f.properties.mag, place: f.properties.place, at: f.properties.time })) } } },
  chp: { label: 'Highway incidents', what: 'Crashes and hazards from dispatch logs', providers: { chp: { name: 'California Highway Patrol', url: 'https://cad.chp.ca.gov', every: 60, run: async () => {
    const x = await (await get('https://media.chp.ca.gov/sa_xml/sa.xml')).text(), pick = (s, t) => s.match(new RegExp(`<${t}>"?(.*?)"?</${t}>`))?.[1] ?? ''
    return x.split('<Log ID').slice(1).map(s => { const m = pick(s, 'LATLON').split(':').map(Number); return { id: s.match(/"(.*?)"/)[1], p: [-m[1] / 1e6, m[0] / 1e6], type: pick(s, 'LogType').replace(/^\S+?-/, ''), where: pick(s, 'Location'), at: pick(s, 'LogTime') } }).filter(i => inside(...i.p)) } } } },
  calls: { label: '911 calls', what: 'San Francisco police and fire dispatch, to the nearest intersection', providers: { datasf: { name: 'DataSF', url: 'https://data.sf.gov/d/gnap-fj3t', every: 120, note: 'Calls marked sensitive are left out', run: async () => (await json('https://data.sf.gov/resource/gnap-fj3t.json?$limit=250&$order=received_datetime%20DESC&$where=sensitive_call=false')).filter(c => c.intersection_point).map(c => ({
    id: c.id, p: c.intersection_point.coordinates, type: c.call_type_final_desc ?? c.call_type_original_desc, pri: c.priority_final, agency: c.agency, where: c.intersection_name?.replaceAll(' \\ ', ' & '), at: c.received_datetime })) } } },
  cams: { label: 'Traffic cameras', what: 'Still images from highway cameras', providers: { caltrans: { name: `Caltrans District ${r.caltrans ?? 4}`, url: 'https://cwwp2.dot.ca.gov', every: 3600, run: async () => (await json(`https://cwwp2.dot.ca.gov/data/d${r.caltrans ?? 4}/cctv/cctvStatusD0${r.caltrans ?? 4}.json`)).data.map(d => d.cctv).filter(c => c.inService === 'true').map(c => ({ id: c.index, p: [+c.location.longitude, +c.location.latitude], name: c.location.locationName, img: c.imageData.static.currentImageURL })).filter(c => inside(...c.p)) } } },
})
