import * as THREE from 'three'
import type { MapControls } from 'three/addons/controls/MapControls.js'

const DEG = 180 / Math.PI, MAX = 84, VIEWS = { Top: 0, Angled: 55, Low: 80 } as const

/** On-screen camera controls: a compass to drag, buttons, and Q E R F keys. All turn the camera about the middle of the view. */
export class CameraTool {
  private goal: { h?: number; t?: number } = {}
  private held = new Map<string, [number, number]>()
  private orbit = false
  private rose: SVGGElement
  private heading = ''
  private s = new THREE.Spherical()
  private v = new THREE.Vector3()

  constructor(private el: HTMLElement, private cam: THREE.Camera, private ctl: MapControls, private canvas: HTMLElement) {
    el.innerHTML = `<div id="tray" hidden><div class="seg" role="group" aria-label="Viewing angle">${Object.keys(VIEWS).map(k => `<button data-view="${k}" aria-pressed="false">${k}</button>`).join('')}</div>
<div class="seg"><button data-turn="1,0" aria-label="Turn left" title="Turn left (Q)">↺</button><button data-turn="-1,0" aria-label="Turn right" title="Turn right (E)">↻</button><button data-turn="0,-1" aria-label="Look from higher" title="Look from higher (R)">▲</button><button data-turn="0,1" aria-label="Look from lower" title="Look from lower (F)">▼</button></div>
<div class="seg"><button id="orbit" aria-pressed="false" title="Keep turning around the middle of the view">Orbit</button></div>
<div class="seg" id="dragging" role="group" aria-label="What dragging the map does"><button data-drag="move" aria-pressed="true">Drag moves</button><button data-drag="turn" aria-pressed="false">Drag turns</button></div></div>
<button id="more" aria-expanded="false" aria-controls="tray" aria-label="More camera controls" title="More camera controls">⋯</button>
<button id="compass" aria-label="Compass. Drag to turn and tilt, click to face north" title="Drag to turn and tilt. Click to face north."><svg viewBox="-32 -32 64 64" aria-hidden="true"><circle r="31"/><g><path class="n" d="M0-20 6 0H-6z"/><path d="M0 20 6 0H-6z"/><text y="-20.5">N</text></g></svg></button>`
    const tray = el.querySelector<HTMLElement>('#tray')!, more = el.querySelector<HTMLElement>('#more')!
    more.onclick = () => { tray.hidden = !tray.hidden; more.setAttribute('aria-expanded', String(!tray.hidden)) }
    this.rose = el.querySelector('g')!
    for (const b of el.querySelectorAll<HTMLElement>('[data-turn]')) {
      const d = b.dataset.turn!.split(',').map(Number) as [number, number], id = 'b' + b.dataset.turn, stop = () => this.held.delete(id)
      b.onpointerdown = e => { b.setPointerCapture(e.pointerId); this.hold(id, d) }
      b.onpointerup = b.onpointercancel = b.onlostpointercapture = stop
      b.onclick = e => { if (!e.detail) this.nudge(d[0] * 15, d[1] * 8) }        // from the keyboard or a screen reader
    }
    for (const b of el.querySelectorAll<HTMLElement>('[data-view]')) b.onclick = () => { this.goal.t = VIEWS[b.dataset.view as keyof typeof VIEWS] }
    for (const b of el.querySelectorAll<HTMLElement>('[data-drag]')) b.onclick = () => this.drag(b.dataset.drag === 'turn')
    el.querySelector<HTMLElement>('#orbit')!.onclick = () => this.spin(!this.orbit)
    this.compass(el.querySelector<HTMLElement>('#compass')!)
    canvas.addEventListener('pointerdown', () => { this.goal = {}; this.spin(false) })
    canvas.addEventListener('wheel', () => { this.goal = {} }, { passive: true })
    const keys: Record<string, [number, number]> = { q: [1, 0], e: [-1, 0], r: [0, -1], f: [0, 1] }
    window.addEventListener('keydown', e => {
      const d = keys[e.key.toLowerCase()]
      if (d && !e.ctrlKey && !e.metaKey && !e.altKey && !(e.target as HTMLElement).closest?.('input,textarea,select,dialog,[contenteditable]')) this.hold(e.key.toLowerCase(), d)
    })
    window.addEventListener('keyup', e => this.held.delete(e.key.toLowerCase()))
    window.addEventListener('blur', () => this.held.clear())
  }

  private hold(id: string, d: [number, number]) { this.goal = {}; if (d[0]) this.spin(false); this.held.set(id, d) }
  private spin(on: boolean) { this.orbit = on; this.el.querySelector('#orbit')!.setAttribute('aria-pressed', String(on)) }
  private drag(turn: boolean) {
    this.ctl.mouseButtons = turn ? { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN } : { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE }
    this.ctl.touches = turn ? { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN } : { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE }
    for (const b of this.el.querySelectorAll<HTMLElement>('[data-drag]')) b.setAttribute('aria-pressed', String((b.dataset.drag === 'turn') === turn))
  }
  private compass(b: HTMLElement) {
    let from: [number, number] | null = null, moved = false
    b.onpointerdown = e => { b.setPointerCapture(e.pointerId); from = [e.clientX, e.clientY]; moved = false; this.goal = {}; this.spin(false) }
    b.onpointermove = e => {
      if (!from) return
      const dx = e.clientX - from[0], dy = e.clientY - from[1]
      if (!moved && Math.hypot(dx, dy) < 4) return
      moved = true; from = [e.clientX, e.clientY]; this.nudge(-dx * .8, -dy * .5)
    }
    b.onpointerup = b.onpointercancel = () => { from = null }
    b.onclick = () => { if (!moved) this.goal.h = 0; moved = false }
  }

  /** Turn by h degrees and tilt by t (positive: towards the horizon) at once. */
  private nudge(h: number, t: number) {
    const o = this.ctl.target, s = this.s.setFromVector3(this.v.copy(this.cam.position).sub(o))
    s.theta += h / DEG; s.phi = Math.min(MAX / DEG, Math.max(.001, s.phi + t / DEG))
    this.cam.position.copy(o).add(this.v.setFromSpherical(s)); this.cam.lookAt(o)
  }

  update(dt: number) {
    let h = 0, t = 0
    for (const d of this.held.values()) { h += d[0] * 70 * dt; t += d[1] * 40 * dt }
    if (this.orbit) h += 6 * dt
    const s = this.s.setFromVector3(this.v.copy(this.cam.position).sub(this.ctl.target)), k = 1 - Math.exp(-dt * 7)
    if (this.goal.t !== undefined) { const d = this.goal.t - s.phi * DEG; if (Math.abs(d) < .3) delete this.goal.t; else t += d * k }
    if (this.goal.h !== undefined) { const d = ((this.goal.h - s.theta * DEG + 540) % 360 + 360) % 360 - 180; if (Math.abs(d) < .3) delete this.goal.h; else h += d * k }
    if (h || t) this.nudge(h, t)
    const a = (s.theta * DEG).toFixed(1), tilt = s.phi * DEG
    if (a + tilt.toFixed(0) !== this.heading) {
      this.heading = a + tilt.toFixed(0); this.rose.setAttribute('transform', `rotate(${a})`)
      for (const b of this.el.querySelectorAll<HTMLElement>('[data-view]')) b.setAttribute('aria-pressed', String(Math.abs(VIEWS[b.dataset.view as keyof typeof VIEWS] - tilt) < 3))
    }
  }
}
