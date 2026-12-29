// node --test server/*.test.mjs    Small made-up timetables, so results don't depend on today's downloads or the machine's time zone.
import test from 'node:test'
import assert from 'node:assert/strict'
import gtfs from 'gtfs-realtime-bindings'
import { dayOf, dayStart, shiftDay, servicesOn, prepare, vehicles, buildDay, onMap, merge } from './transit.mjs'
import { trains, overlay } from './bart.mjs'
import { muniLive } from './sources.mjs'
import { locate, rowsOf, run, when, ease } from '../src/transit.ts'
const at = iso => Date.parse(iso) / 1000
// a straight 3 km line with stops every km, there (pattern 0) and back (pattern 1)
const base = (o = {}) => ({ agency: 'x', name: 'X', feeds: [{ from: '20260101', to: '20271231', cal: [['wk', '1111100', '20260101', '20271231'], ['sa', '0000010', '20260101', '20271231'], ['su', '0000001', '20260101', '20271231']], exc: { 20261225: [['wk', 2], ['su', 1]] } }],
  routes: [['1', '1', 'One', 'LRV', '#ff0000']], shapes: [{ v: [0, 0, 30000, 0], y: Array(151).fill(0), k: [[0, 0]] }, { v: [30000, 0, -30000, 0], y: Array(151).fill(0), k: [[0, 0]] }], stops: ['A', 'B', 'C', 'D'], ids: ['A-1', 'B-1', 'C-1', 'D-1'],
  patterns: [[0, [0, 1, 2, 3], [0, 1000, 2000, 3000]], [1, [3, 2, 1, 0], [0, 1000, 2000, 3000]]], timings: [[0, 0, 100, 20, 100, 20, 100, 0]], trips: [], ...o })
const net = (trips, o) => prepare(base({ trips, ...o })), T = (id, p, start, svc = 'wk', block = 'b') => [id, 0, p, 0, svc, block, 'End', start]
const noon = 43200

test('service days follow California, across midnight and clock changes', () => {
  assert.equal(dayOf(at('2026-12-28T07:59:00Z')), '20261227'); assert.equal(dayOf(at('2026-12-28T08:01:00Z')), '20261228')
  assert.equal(dayStart('20261228'), at('2026-12-28T08:00:00Z')); assert.equal(dayStart('20260701'), at('2026-07-01T07:00:00Z'))
  assert.equal(dayStart('20260308'), at('2026-03-08T07:00:00Z'))      // clocks go forward: noon minus 12 h is 11 pm the day before
  assert.equal(dayStart('20261101'), at('2026-11-01T08:00:00Z'))      // and back: 1 am
  assert.equal(shiftDay('20261231', 1), '20270101'); assert.equal(shiftDay('20260301', -1), '20260228')
})
test('weekdays, weekends, holidays and dates outside the feed', () => {
  const n = net([]); const on = d => [...servicesOn(n, d)].join()
  assert.equal(on('20261228'), 'wk'); assert.equal(on('20261226'), 'sa'); assert.equal(on('20261227'), 'su'); assert.equal(on('20261225'), 'su'); assert.equal(on('20280101'), '')
})
test('a trip past midnight runs on its own service day, and nothing runs outside hours', () => {
  const n = net([T('late', 0, 86400 + 1800)])      // 24:30 on weekdays
  assert.equal(onMap(vehicles(n, at('2026-12-29T08:31:00Z')), at('2026-12-29T08:31:00Z')), 1)      // Monday's, on Tuesday
  assert.equal(onMap(vehicles(n, at('2026-12-26T08:31:00Z')), at('2026-12-26T08:31:00Z')), 0)      // Friday was Christmas
  assert.equal(onMap(vehicles(n, at('2026-12-28T08:31:00Z')), at('2026-12-28T08:31:00Z')), 0)      // Sunday has none
  assert.equal(vehicles(n, at('2026-12-29T11:00:00Z')).length, 0)
  const m = net([T('noon', 0, noon)]); for (const d of ['2026-03-09T19:01:00Z', '2026-11-02T20:01:00Z', '2026-07-01T19:01:00Z']) assert.equal(onMap(vehicles(m, at(d)), at(d)), 1, d)
})
test('an ended timetable is an error, not an empty map', () => assert.throws(() => vehicles(net([]), at('2028-01-05T20:00:00Z')), /timetable ended/))
test('a block waits out its layover and turns around where it stands', () => {
  const n = net([T('a', 0, noon), T('b', 1, noon + 900)]), t0 = dayStart('20261228') + noon, v = vehicles(n, t0 + 340)
  assert.equal(v.length, 1); const r = rowsOf(v[0].g), x = t => { const q = locate(n, r, t0 + t); return q && (q.p ? 3000 - q.s : q.s) }
  assert.equal(x(341), 3000); assert.equal(x(600), 3000)
  const w = rowsOf(vehicles(n, t0 + 890)[0].g); for (let t = 860; t <= 1000; t++) { const q = locate(n, w, t0 + t); assert.ok(q, `gone at ${t}`); assert.ok((q.p ? 3000 - q.s : q.s) <= 3000) }
  assert.equal(locate(n, w, t0 + 1000).p, 1)
})
test('trips that overlap in one block are two vehicles; BART-style trips without blocks are linked at the terminus', () => {
  assert.equal(buildDay(net([T('a', 0, noon), T('b', 1, noon + 100)]), '20261228').length, 2)
  const b = buildDay(net([T('a', 0, noon, 'wk', 0), T('b', 1, noon + 700, 'wk', 0), T('c', 0, noon + 9000, 'wk', 0)]), '20261228'); assert.deepEqual(b.map(b => b.trips.map(t => t.id).join()).sort(), ['a,b', 'c'])
})
test('motion between stops: ends met, never backwards, no faster than it can brake', () => {
  for (const [D, S] of [[1000, 100], [300, 30], [50, 40], [2000, 45]]) { let p = 0; assert.equal(run(0, S, D, 1), 0); assert.equal(run(S, S, D, 1), D); for (let t = 0; t <= S; t += .25) { const s = run(t, S, D, 1); assert.ok(s >= p - 1e-9 && s <= D + 1e-9); p = s } }
})
test('a changed plan is taken up without a jump or reversing', () => {
  const n = net([T('a', 0, noon)]), t0 = dayStart('20261228') + noon, plan = d => rowsOf(vehicles(n, t0 + 160, t => ({ T: t.T.map(v => v + d), m: 'e', d }))[0].g)
  for (const d of [45, -45]) { const A = plan(0), B = plan(d), t = t0 + 160, a = locate(n, A, t); let off = when(n, B, a.p, a.s, t) - t, p = a.s
    assert.ok(Math.abs(off - d) < 1.5, `${off}`); for (let k = 0; k < 240; k++) { const q = locate(n, B, t + k + off); if (!q) break; assert.ok(q.s >= p - .5 && q.s - p < 35, `${d} at ${k}: ${p} to ${q.s}`); p = q.s; off = ease(off, 1) } assert.equal(p, 3000) }
})
test('BART: predictions move a train, a cancelled one goes, and trains missing from the feed are not shown as live', () => {
  const n = net([T('a', 0, noon, 'wk', 0), T('b', 0, noon + 100, 'wk', 0)]), t0 = dayStart('20261228') + noon, st = d => [['C', 220 + d], ['D', 340 + d]].map(([s, t]) => ({ s, arr: t0 + t, dep: t0 + t + 20, late: d }))
  const v = trains(n, t0 + 180, [{ id: 'a', st: st(60) }]); assert.deepEqual(v.map(v => [v.id, v.m, v.d]), [['28ta', 'e', 60]])
  const T0 = buildDay(n, '20261228')[0].trips[0]; assert.equal(overlay(n, T0, { st: st(60) })[0], t0 + 60)       // stops already passed take the same delay
  const old = Float64Array.from(T0.T); old[3] = t0 + 215; const run = overlay(n, T0, { st: st(0) }, old); assert.ok(run[4] - run[3] >= 75)       // a stale departure can't squeeze the run to the next stop
  assert.equal(trains(n, t0 + 185, [{ id: 'a', gone: true, st: [] }]).length, 0)
})
test('Muni: a GPS report shifts its block, off-route or unknown trips stay raw, the rest stay scheduled', () => {
  const n = net([T('a', 0, noon), T('b', 0, noon, 'wk', 'c')]), now = dayStart('20261228') + noon + 200
  const v = merge(n, now, [{ id: 'v1', trip: 'SF:a', line: '1', p: [0, 0], x: 1000, z: 5, at: now }]); const a = v.find(v => v.id === '28bb')
  assert.equal(a.m, 'l'); assert.ok(a.d >= 79 && a.d <= 81, `${a.d}`); assert.equal(locate(n, rowsOf(a.g), now).s, 1000); assert.equal(v.find(v => v.id === '28bc').m, 's')
  const w = merge(n, now, [{ id: 'v2', trip: 'zz', line: '1', p: [0, 0], x: 1000, z: 5, at: now }, { id: 'v3', trip: 'a', line: '1', p: [0, 0], x: 1000, z: 900, at: now }]); assert.deepEqual(w.map(v => [v.id, !v.g]), [['v2', true], ['v3', true]])
})
test('Muni: decodes a hand-made GTFS-realtime vehicle feed', () => {
  const F = gtfs.transit_realtime.FeedMessage, n = net([T('a', 0, noon)]), now = dayStart('20261228') + noon + 200
  const b = F.encode(F.fromObject({ header: { gtfsRealtimeVersion: '2.0', timestamp: now }, entity: [{ id: '9', vehicle: { trip: { tripId: 'nope', routeId: '1' }, position: { latitude: 37.78, longitude: -122.41, bearing: 90, speed: 5 }, timestamp: now } }, { id: '10', vehicle: {} }] })).finish()
  const v = muniLive(b, now, n); assert.equal(v.length, 1); assert.equal(v[0].line, '1'); assert.equal(v[0].gs, 5)
})
