import test from 'node:test'
import assert from 'node:assert/strict'
import { region, route, named, near, built, HALF } from './regions.mjs'
test('addresses name their region, and nothing outside regions/ can be reached', () => {
  assert.equal(route('/tiles/root.json')[0].id, 'bay'); const [r, rest] = route('/r/placer/api/region'); assert.equal(r.id, 'placer'); assert.equal(rest, '/api/region')
  for (const p of ['/r/..%2fx/', '/r/../x', '/r/nowhere/', '/r/Bay/', '/r/a.b/']) assert.equal(route(p)[0], undefined, p)
})
test('positions agree with pipeline/geo.py', () => {
  const r = region('placer'), [x, z] = r.xz(r.box[0], r.box[3]); assert.ok(Math.abs(x + HALF) < .01 && Math.abs(z + HALF) < .01)
  const [a, b] = r.xz(-121.0775, 38.8965); assert.ok(Math.abs(a + 29484) < 400 && Math.abs(b - 13700) < 700, `${a} ${b}`); assert.ok(r.inside(-121.0775, 38.8965) && !r.inside(-122.4, 37.8))
})
test('a page hears only of regions with tiles, and never of itself', () => {
  const r = region('bay'), ids = built().map(o => o.id); assert.ok(near(r).every(o => o.id !== 'bay' && ids.includes(o.id))); assert.deepEqual(named('b', r), [])
  if (ids.includes('placer')) { assert.equal(named('placer', r)[0].to, '/r/placer/'); assert.equal(named('bay', region('placer'))[0].to, '/') }
})
