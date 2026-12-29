// BART publishes predicted arrivals, not GPS. Trains follow the timetable's stops and track, at the predicted times.
import gtfs from 'gtfs-realtime-bindings'
import { load, vehicles, buildDay, dayOf, shiftDay } from './transit.mjs'
const sta = id => id.split('-')[0]
const seen = new Map()        // trip -> { T: stop times, predicted or as last predicted, at: when last in the feed, d: how late BART calls it }
// BART's own delay is used in text: the published times are cut to whole minutes and run about a minute ahead of what it works to
const extra = new Map()       // trips the feed added, by its id
export const parse = b => gtfs.transit_realtime.FeedMessage.decode(new Uint8Array(b)).entity.filter(e => e.tripUpdate).map(({ tripUpdate: u }) => ({ id: u.trip.tripId, gone: [3, 7].includes(u.trip.scheduleRelationship),
  st: u.stopTimeUpdate.map(s => ({ s: sta(s.stopId), arr: Number(s.arrival?.time ?? s.departure?.time ?? 0), dep: Number(s.departure?.time ?? s.arrival?.time ?? 0), late: s.departure?.delay ?? s.arrival?.delay })).filter(s => s.arr) })).filter(u => u.st.length || u.gone)
/** The timetable trip that calls at these stations in this order nearest these times. The live feed often leaves out the terminus. */
function similar(net, u, trips) {
  let best, bd = 1200
  for (const t of trips) { const ids = net.patterns[t.p][1].map(i => sta(net.ids[i])), k = ids.indexOf(u.st[0].s); if (k < 0 || Math.abs(t.T[2 * k] - u.st[0].arr) >= bd) continue
    if (u.st.every((s, j) => ids[k + j] === s.s) && ids.length - k - u.st.length <= 1) { bd = Math.abs(t.T[2 * k] - u.st[0].arr); best = t } }
  return best
}
/** Stop times of trip t with the feed's predictions over them; stops already passed keep what was last predicted. */
export function overlay(net, t, u, old) {
  const ids = net.patterns[t.p][1].map(i => sta(net.ids[i])), T = Float64Array.from(old ?? t.T); let k = ids.indexOf(u.st[0].s), first = k, d = 0; if (k < 0) return null
  for (const s of u.st) { while (k < ids.length && ids[k] !== s.s) k++; if (k === ids.length) break; T[2 * k] = s.arr; T[2 * k + 1] = Math.max(s.arr, s.dep); d = s.dep - t.T[2 * k + 1]; k++ }
  for (; k < ids.length; k++) { T[2 * k] = t.T[2 * k] + d; T[2 * k + 1] = t.T[2 * k + 1] + d }
  if (!old) { const e = T[2 * first] - t.T[2 * first]; for (let j = 0; j < 2 * first; j++) T[j] = t.T[j] + e }
  // a train can't have left the last stop later than the run to the next one allows, whatever was predicted then
  for (let j = 2 * first - 1; j >= 0; j--) T[j] = Math.min(T[j], T[j + 1] - (j % 2 ? .75 * (t.T[j + 1] - t.T[j]) : 0)); return T
}
export function trains(net, now, updates) {
  const today = dayOf(now), trips = [shiftDay(today, -1), today].flatMap(d => buildDay(net, d)).flatMap(b => b.trips).filter(t => t.T[0] < now + 7200 && t.T.at(-1) > now - 7200), byId = new Map(trips.map(t => [t.id, t])), inFeed = new Set(updates.map(u => u.id))
  for (const u of updates) {
    if (u.gone) { seen.delete(u.id); continue }
    let t = byId.get(u.id), key = u.id
    if (!t) { t = similar(net, u, trips); if (!t) continue; key = inFeed.has(t.id) ? u.id : t.id }       // the timetable's own trip under another id, or an added train
    const T = overlay(net, t, u, seen.get(key)?.T); if (!T) continue
    seen.set(key, { T, at: now, d: u.st[0].late }); if (key !== t.id) extra.set(key, t)
  }
  // dropped mid-route means cancelled; dropped at the end means it arrived
  for (const [k, s] of seen) if (now - s.at > 10800 || (now - s.at > 180 && s.T.at(-1) > s.at + 300)) { seen.delete(k); extra.delete(k) }
  const live = t => { const s = seen.get(t.id); if (s) return { T: s.T, m: 'e', d: s.d }; return /^Grey/.test(net.routes[t.r][1]) ? undefined : null }       // the airport shuttle is not in the feed
  const out = vehicles(net, now, live)
  if (extra.size) { const one = { ...net, days: new Map() }, ids = [...extra].filter(([k]) => seen.has(k)); one.days.set(shiftDay(today, -1), []).set(today, ids.map(([k, t]) => ({ id: 'x' + k, trips: [{ ...t, id: k }] }))).set(shiftDay(today, 1), []); out.push(...vehicles(one, now, live)) }
  return out
}
export async function pollBart(get) {
  const b = await (await get('https://api.bart.gov/gtfsrt/tripupdate.aspx')).arrayBuffer(); return trains(load('bart'), Date.now() / 1000, parse(b))
}
