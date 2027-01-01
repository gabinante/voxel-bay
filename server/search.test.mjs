// Needs data/search.json.gz (pipeline/names.py search); skipped without it.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'
import { search, words } from './search.mjs'
const skip = !fs.existsSync(new URL('../data/search.json.gz', import.meta.url)) && 'no search index built'
const FROM = { nowhere: null, 'San Francisco': [-122.4, 37.78], Oakland: [-122.27, 37.8], 'San Jose': [-121.89, 37.33], Antioch: [-121.8, 38.0] }
const FAMOUS = { 'ferry building': ['San Francisco Ferry Building', 'San Francisco'], 'mission st': ['Mission St', 'San Francisco'], 'cal memorial stadium': ['California Memorial Stadium', 'Berkeley'], sfo: ['San Francisco International Airport', 'San Mateo County'], 'coit tower': ['Coit Tower', 'San Francisco'], 'santana row': ['Santana Row', 'San Jose'], 'lake merritt': ['Lake Merritt', 'Oakland'], '24th st mission': ['24th Street Mission', 'San Francisco'], 'golden gate park': ['Golden Gate Park', 'San Francisco'], 'sf city hall': ['SF City Hall', 'San Francisco'], 'oakland city hall': ['Oakland City Hall', 'Oakland'] }
test('spellings fold together', () => { assert.deepEqual(words('Mission Street'), words('MISSION ST.')); assert.deepEqual(words("O'Farrell"), words('OFarrell')) })
for (const [q, [name, city]] of Object.entries(FAMOUS)) test(`"${q}" finds ${name} from anywhere`, { skip }, () => { for (const [from, at] of Object.entries(FROM)) { const h = search(q, at)[0]; assert.deepEqual([h?.name, h?.city], [name, city], `from ${from}`) } })
for (const q of ['city hall', 'castro st']) for (const city of ['San Francisco', 'Oakland']) test(`"${q}" from ${city} stays in ${city}`, { skip }, () => assert.equal(search(q, FROM[city])[0].city, city))
test('Oakland City Hall is the one downtown', { skip }, () => { const h = search('oakland city hall', null)[0]; assert.ok(Math.hypot((h.lon + 122.2724) * 88, (h.lat - 37.8053) * 111) < .3) })
test('odd input is harmless', { skip }, () => { for (const q of ['', '   ', '<>', '__proto__', 'constructor', 'zzzzqqq', '-'.repeat(80), 'a b c d e f g h i j']) assert.ok(Array.isArray(search(q, null))) })
test('a street is found without its "St", nearest first', { skip }, () => { for (const [q, name] of [['valencia', 'Valencia St'], ['guerrero', 'Guerrero St']]) { const h = search(q, [-122.4, 37.79])[0]; assert.deepEqual([h.name, h.city], [name, 'San Francisco']) } })
