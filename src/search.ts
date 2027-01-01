import type { World } from './world'
import { BASE, baseOf, type Place, type View } from './region'
interface Hit { name: string; kind: string; city: string; area: string; lon: number; lat: number; y: number; dist: number; view?: View; to?: string }
interface Rig { views: Record<string, View>; world: World; target: { x: number; y: number; z: number }; eye: { x: number; y: number; z: number }; go: (v: View, y?: number) => void; others: Place[] }
/** Place search box: a combobox over /api/search, which lists the ready-made views until something is typed. Names come from open map data, so they are only ever set as text. */
export function searchBox(form: HTMLFormElement, canvas: HTMLElement, { world, target, eye, go, views, others }: Rig) {
  const box = form.querySelector('input')!, list = form.querySelector('ul')!, note = form.querySelector('p')!, H = world.ix.half
  let hits: Hit[] = [], cur = -1, seq = 0, shown = 0, timer = 0, flight = 0, enter = false, picked = ''
  const VIEWS: Hit[] = Object.entries(views).map(([name, view]) => ({ name, kind: '', city: '', area: '', lon: view[0], lat: view[1], y: view[5] ?? 20, dist: view[2], view }))
  const MAPS: Hit[] = others.map(o => ({ name: o.name, kind: 'Map', city: o.place === o.name ? '' : o.place, area: '', lon: 0, lat: 0, y: 0, dist: 0, to: `${baseOf(o.id)}/` }))
  const lonlat = (x: number, z: number) => { const { cmx, cmy, k } = world.ix, R = 6378137; return [(cmx + x / k) / R * 180 / Math.PI, (2 * Math.atan(Math.exp((cmy - z / k) / R)) - Math.PI / 2) * 180 / Math.PI] }
  const mark = (i: number) => { cur = i; [...list.children].forEach((e, j) => e.setAttribute('aria-selected', String(j === i))); if (i < 0) box.removeAttribute('aria-activedescendant'); else { box.setAttribute('aria-activedescendant', `hit${i}`); list.children[i].scrollIntoView({ block: 'nearest' }) } }
  const open = (on: boolean) => { list.hidden = !on; box.setAttribute('aria-expanded', String(on)) }
  const close = () => { seq++; clearTimeout(timer); enter = false; open(false); note.textContent = ''; mark(-1) }
  const browse = () => { seq++; show([...VIEWS, ...MAPS.slice(0, 6)], true) }
  function show(h: Hit[], all = false) {
    list.toggleAttribute('data-views', all); hits = h; shown = seq; list.replaceChildren(...h.map((r, i) => {
      const li = document.createElement('li'), b = document.createElement('b'), s = document.createElement('small'); li.id = `hit${i}`; li.setAttribute('role', 'option')
      b.textContent = r.name; s.textContent = [r.kind, r.area, r.city].filter((v, j, a) => v && a.indexOf(v) === j).join(', '); li.append(b); if (s.textContent) li.append(s)
      li.onpointerdown = e => e.preventDefault(); li.onclick = () => pick(r); li.onpointermove = () => { if (cur !== i) mark(i) }; return li }))
    open(h.length > 0); mark(h.length && !all ? 0 : -1); note.textContent = h.length ? '' : 'No matching place'
  }
  async function ask() {
    const q = box.value.trim(), n = ++seq; if (!q) { enter = false; return browse() }
    try {
      const r = await fetch(`${BASE}/api/search?q=${encodeURIComponent(q)}&at=${lonlat(target.x, target.z).map(v => v.toFixed(3))}`); if (!r.ok) throw Error(String(r.status))
      const h = await r.json() as Hit[]; if (n !== seq) return
      const own = q.length > 1 ? VIEWS.filter(v => v.name.toLowerCase().startsWith(q.toLowerCase()) && !h.some(r => r.name === v.name)) : []; h.unshift(...own.map(v => ({ ...v, kind: 'View' }))); show(h); if (enter && h.length) pick(h[0]); enter = false
    } catch { if (n === seq) { enter = false; hits = []; open(false); note.textContent = 'Search is not available' } }
  }
  function pick(h: Hit) {
    if (h.to) { location.href = h.to; return }
    box.value = picked = h.name; close(); box.blur(); canvas.focus?.({ preventScroll: true })
    const dx = target.x - eye.x, dz = target.z - eye.z, d0 = Math.hypot(dx, target.y - eye.y, dz), h0 = Math.atan2(dx, -dz) * 180 / Math.PI, t0 = Math.acos(Math.min(1, (eye.y - target.y) / d0)) * 180 / Math.PI
    const to: View = h.view?.slice(0, 5) as View ?? [h.lon, h.lat, h.dist, (Math.round(h0) + 360) % 360, h.kind === 'Street' ? 36 : 52], [x1, z1] = world.xz(h.lon, h.lat), x0 = target.x, y0 = target.y, z0 = target.z, y1 = h.y, turn = ((to[3] - h0 + 540) % 360 + 360) % 360 - 180
    const p = new URLSearchParams(location.hash.slice(1)); p.delete('place'); p.delete('at'); p.delete('y'); const rest = p.toString(); history.replaceState(null, '', `#at=${to.join()}${y1 > 20 ? `&y=${y1}` : ''}${rest ? '&' + rest : ''}`)
    cancelAnimationFrame(flight); if (matchMedia('(prefers-reduced-motion: reduce)').matches || Math.abs(x1) > H || Math.abs(z1) > H) return go(to, y1)
    const far = Math.hypot(x1 - x0, z1 - z0), T = 900 + 350 * Math.log2(1 + far / 1500), up = Math.max(0, Math.log(Math.max(d0, h.dist, far * .8) / Math.max(d0, h.dist))), start = performance.now()
    const step = (now: number) => {      // rises over long hops, so the ground between is not streamed in full detail
      const f = Math.min(1, Math.max(0, (now - start) / T)), e = f * f * (3 - 2 * f), m = (a: number, b: number) => a + (b - a) * e
      const [lo, la] = lonlat(m(x0, x1), m(z0, z1)); if (f === 1) return go(to, y1)
      go([lo, la, Math.exp(m(Math.log(d0), Math.log(h.dist)) + up * Math.sin(Math.PI * e)), h0 + turn * e, m(t0, to[4])], m(y0, y1)); flight = requestAnimationFrame(step) }
    flight = requestAnimationFrame(step)
  }
  const stop = () => cancelAnimationFrame(flight); canvas.addEventListener('pointerdown', stop); canvas.addEventListener('wheel', stop, { passive: true })
  box.oninput = () => { clearTimeout(timer); seq++; enter = false; timer = window.setTimeout(ask, 60) }
  const start = () => { if (!box.value.trim() || box.value === picked) browse(); else void ask() }
  box.onfocus = () => { box.select(); start() }
  box.onclick = () => { if (list.hidden) start() }
  box.onblur = close
  box.onkeydown = e => {
    if (e.isComposing) return
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && !list.hidden) { e.preventDefault(); mark(e.key === 'ArrowDown' ? (cur + 1) % hits.length : cur > 0 ? cur - 1 : hits.length - 1) }
    else if (e.key === 'ArrowDown') { e.preventDefault(); start() }
    else if (e.key === 'Enter') { e.preventDefault(); if (!list.hidden && cur >= 0 && shown === seq) pick(hits[cur]); else if (box.value.trim()) { clearTimeout(timer); enter = true; void ask() } }
    else if (e.key === 'Escape') { e.preventDefault(); if (!list.hidden || note.textContent) close(); else if (box.value) box.value = ''; else box.blur() }
  }
  form.onsubmit = e => e.preventDefault()
  window.addEventListener('keydown', e => { const t = e.target as HTMLElement; if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || t.closest?.('input,textarea,select,dialog,[contenteditable]')) return; e.preventDefault(); box.focus() })
}
