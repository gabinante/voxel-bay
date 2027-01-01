import { BASE } from './region'
interface Provider { id: string; name: string; url: string; every: number; note: string | null; needs: string | null }
interface Dataset { id: string; label: string; what: string; active: string; using: string | null; ok: boolean | null; t: number | null; err: string | null; count: number | null; providers: Provider[] }
const esc = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const span = (s: number) => s < 60 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`
const MADE: [string, string, string, string][] = [['San Francisco shapes', 'USGS lidar survey, 2023', 'https://www.usgs.gov/3d-elevation-program', '1 m'], ['East Bay and South Bay shapes', 'USGS lidar surveys, 2010 to 2023', 'https://www.usgs.gov/3d-elevation-program', '1 m in built-up areas'], ['Bay Area terrain', 'USGS 3D Elevation Program', 'https://www.usgs.gov/3d-elevation-program', '8 m elsewhere'], ['Colours', 'USGS and NAIP aerial imagery', 'https://www.usgs.gov/centers/eros/science/usgs-eros-archive-aerial-photography-national-agriculture-imagery-program-naip', '2 m in built-up areas, 8 m elsewhere'], ['Buildings and water outlines', 'Overture Maps, December 2026', 'https://overturemaps.org', '']]
/** Lists every live dataset with its provider and health. Datasets with several providers can be switched here. */
export function sourcesPanel(button: HTMLElement, dlg: HTMLDialogElement, made = MADE) {
  let timer = 0, busy = '', fail = ''
  const status = (d: Dataset, p: Provider) => busy === d.id ? ['wait', 'Switching…'] : p.needs ? ['off', `Add ${p.needs} to .env`] : d.using && d.using !== d.active && d.ok ? ['wait', `${p.name} is unavailable, using ${d.providers.find(q => q.id === d.using)?.name} for now`] : d.err ? ['bad', d.t ? `Failing, last good ${span((Date.now() - d.t) / 1000)} ago` : 'Failing'] : d.t ? ['ok', `${span(Math.max(0, (Date.now() - d.t) / 1000))} ago`] : ['wait', 'Waiting']
  const draw = (list: Dataset[]) => {
    const row = (d: Dataset) => { const p = d.providers.find(p => p.id === d.active)!, [c, t] = status(d, p)
      const pick = d.providers.length > 1 ? `<select data-id="${esc(d.id)}" aria-label="Provider for ${esc(d.label)}" ${busy ? 'disabled' : ''}>${d.providers.map(q => `<option value="${esc(q.id)}" ${q.id === d.active ? 'selected' : ''} ${q.needs ? 'disabled' : ''}>${esc(q.name)}${q.needs ? ' (needs key)' : ''}</option>`).join('')}</select> <a href="${esc(p.url)}" target="_blank" rel="noreferrer">Site</a>` : `<a href="${esc(p.url)}" target="_blank" rel="noreferrer">${esc(p.name)}</a>`
      return `<tr><th scope="row">${esc(d.label)}<small>${esc(d.what)}</small></th><td>${pick}${p.note ? `<small>${esc(p.note)}</small>` : ''}</td><td>${span(p.every)}</td><td class="${c}" title="${esc(d.err ?? '')}">${esc(t)}</td><td class="num">${d.count ?? ''}</td></tr>` }
    const focus = (document.activeElement as HTMLElement)?.dataset?.id
    dlg.innerHTML = `<form method="dialog"><h2 id="srch">Data sources</h2><button aria-label="Close">✕</button></form><p>Where each live layer comes from. Choices apply to everyone using this server.</p>${fail ? `<p class="bad" role="alert">${esc(fail)}</p>` : ''}
      <table><thead><tr><th>Layer</th><th>Provider</th><th>Checks every</th><th>Updated</th><th class="num">Items</th></tr></thead><tbody>${list.map(row).join('')}</tbody></table>
      <h3>The map itself</h3><table><tbody>${made.map(([a, b, u, r]) => `<tr><th scope="row">${a}</th><td><a href="${u}" target="_blank" rel="noreferrer">${b}</a></td><td>${r}</td></tr>`).join('')}</tbody></table>`
    if (focus) dlg.querySelector<HTMLElement>(`select[data-id="${focus}"]`)?.focus()
  }
  let last: Dataset[] = []
  const load = async () => { if (busy || document.activeElement instanceof HTMLSelectElement) return; try { last = await (await fetch(`${BASE}/api/sources`)).json(); fail = '' } catch { fail = 'Can’t reach the map server. Is it running?' } if (!busy) draw(last) }
  dlg.addEventListener('change', async e => {
    const s = e.target as HTMLSelectElement, dataset = s.dataset.id; if (!dataset) return; busy = dataset; fail = ''; const provider = s.value; draw(last)
    try { const r = await fetch(`${BASE}/api/sources`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dataset, provider }) }), j = await r.json(); if (!r.ok) throw Error(j.error); last = j } catch (x) { fail = `Couldn’t switch provider: ${(x as Error).message}` }
    busy = ''; draw(last)
  })
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close() }); dlg.addEventListener('close', () => clearInterval(timer))
  button.onclick = async () => { await load(); dlg.showModal(); timer = window.setInterval(load, 3000) }
}
