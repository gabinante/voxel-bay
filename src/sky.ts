import * as THREE from 'three'
import { U, FOG } from './world'
/** Solar direction (X east, Y up, Z south) for a UTC time and place. Good to a fraction of a degree. */
export function sunDir(ms: number, lon = -122.42, lat = 37.77) {
  const r = Math.PI / 180, d = ms / 864e5 + 2440587.5 - 2451545, g = (357.529 + .98560028 * d) * r, l = (280.459 + .98564736 * d + 1.915 * Math.sin(g) + .02 * Math.sin(2 * g)) * r, e = 23.439 * r
  const ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l)), dec = Math.asin(Math.sin(e) * Math.sin(l)), H = (280.46062 + 360.98564737 * d + lon) * r - ra, p = lat * r
  return new THREE.Vector3(-Math.cos(dec) * Math.sin(H), Math.sin(p) * Math.sin(dec) + Math.cos(p) * Math.cos(dec) * Math.cos(H), -(Math.cos(p) * Math.sin(dec) - Math.sin(p) * Math.cos(dec) * Math.cos(H)))
}
const CELL = 220, RANGE = 20000, MAX = 27000
export class Sky {
  private pre: THREE.InstancedMesh; private alpha = { value: 0 }
  dome: THREE.Mesh; clouds: THREE.InstancedMesh; cover = 0; base = 600; wind = new THREE.Vector2(); vis = 16000; private haze = 1 / 70000; private off = new THREE.Vector2(); private key = ''
  constructor() {
    this.dome = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, depthTest: false, uniforms: { ...U, uTop: { value: new THREE.Color() } },
      vertexShader: `varying vec3 d; void main(){ d=position; vec4 p=projectionMatrix*mat4(mat3(viewMatrix))*vec4(position,1.); gl_Position=vec4(p.xy,0.,p.w); }`,
      fragmentShader: `${FOG} uniform vec3 uSky,uSun,uSunCol,uTop; uniform float uNight; varying vec3 d; float h(vec3 p){ return fract(sin(dot(p,vec3(12.99,78.23,37.7)))*43758.5); }
      void main(){ vec3 v=normalize(d); vec3 c=mix(uFog,uTop,pow(clamp(v.y,0.,1.),.45)); float s=max(dot(v,uSun),0.); c+=uSunCol*(pow(s,1800.)*6.+pow(s,8.)*.06);
      c+=uNight*step(.9988,h(floor(v*220.)))*smoothstep(.05,.4,v.y)*.7; gl_FragColor=vec4(tone(c),1.); }` }))
    this.dome.frustumCulled = false; this.dome.renderOrder = -10
    const vs = `varying vec3 w,n; void main(){ vec4 p=modelMatrix*instanceMatrix*vec4(position,1.); w=p.xyz; n=normal; gl_Position=projectionMatrix*viewMatrix*p; }`, geo = new THREE.BoxGeometry(1, 1, 1)
    this.clouds = new THREE.InstancedMesh(geo, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { ...U, uAlpha: this.alpha }, vertexShader: vs,
      fragmentShader: `${FOG} uniform vec3 uSky,uSun,uSunCol; uniform float uAlpha; varying vec3 w,n; void main(){ vec3 c=uSky*.8+uSunCol*(.28+.12*max(dot(n,uSun),0.))*step(0.,uSun.y); float d=length(w.xz-cameraPosition.xz);
        gl_FragColor=vec4(tone(fogged(c,w)),uAlpha*smoothstep(100.,900.,length(w-cameraPosition))*(1.-smoothstep(${RANGE * .55}.,${RANGE * .95}.,d))); }` }), MAX)
    // Depth-only pass first, so just the outer surface is drawn and the faces between blocks never show.
    this.pre = new THREE.InstancedMesh(geo, new THREE.ShaderMaterial({ colorWrite: false, transparent: true, vertexShader: vs, fragmentShader: 'varying vec3 w,n; void main(){ gl_FragColor=vec4(1.); }' }), MAX)
    this.pre.instanceMatrix = this.clouds.instanceMatrix; this.clouds.add(this.pre)
    for (const [m, o] of [[this.pre, 5], [this.clouds, 6]] as const) { m.frustumCulled = false; m.count = 0; m.renderOrder = o }
  }
  light(ms: number, lon: number, lat: number) {
    const s = sunDir(ms, lon, lat), y = s.y, day = THREE.MathUtils.smoothstep(y, -.1, .2), gold = Math.exp(-((y / .16) ** 2)), oc = this.cover, C = (r: number, g: number, b: number) => new THREE.Color(r, g, b)
    U.uSun.value.copy(s); U.uNight.value = 1 - THREE.MathUtils.smoothstep(y, -.12, .04)
    U.uSunCol.value.copy(C(1.75, 1.6, 1.36)).lerp(C(2.1, .95, .4), gold).multiplyScalar(THREE.MathUtils.smoothstep(y, -.02, .12) * (1 - oc * .75))
    const grey = C(.62, .66, .7).multiplyScalar(Math.max(day, .03))
    U.uSky.value.copy(C(.075, .095, .16)).lerp(C(.34, .45, .64), day).lerp(grey, oc * .6)
    U.uGround.value.copy(C(.04, .042, .06)).lerp(C(.2, .19, .18), day)
    U.uFog.value.copy(C(.018, .026, .05)).lerp(C(.55, .68, .82), day).lerp(C(.85, .42, .22), gold * .45 * (day > .02 ? 1 : 0)).lerp(grey, oc * .5)
    ;(this.dome.material as THREE.ShaderMaterial).uniforms.uTop.value.copy(C(.004, .008, .022)).lerp(C(.09, .24, .58), day).lerp(grey, oc * .6)
    // Stations report 10 statute miles as "10 or more", so treat that as clear air.
    this.haze = this.vis >= 15000 ? 1 / 70000 : 1.2 / Math.max(this.vis, 200)
  }
  update(dt: number, cam: THREE.Vector3) {
    this.off.addScaledVector(this.wind, dt)
    // Clouds are for looking up at. From above they disappear so the map stays readable.
    // one station's fog says nothing about a whole region: it thins out as the view widens
    const wide = THREE.MathUtils.smoothstep(cam.y, 5000, 18000); U.uFogD.value = this.haze + (Math.min(this.haze, 1 / 70000) - this.haze) * wide
    const above = THREE.MathUtils.smoothstep(cam.y, this.base - 300, this.base + 100); this.alpha.value += (.34 * (1 - above) - this.alpha.value) * Math.min(1, dt * 4)
    ;(this.clouds.material as THREE.Material).visible = (this.pre.material as THREE.Material).visible = this.alpha.value > .004
    const R = Math.floor(RANGE / CELL), gx = Math.floor((cam.x - this.off.x) / CELL), gz = Math.floor((cam.z - this.off.y) / CELL), k = `${gx >> 3},${gz >> 3},${this.cover},${this.base}`
    this.clouds.position.set(this.off.x, 0, this.off.y); if (k === this.key) return; this.key = k
    const h = (x: number, z: number) => { const v = Math.sin(x * 127.1 + z * 311.7) * 43758.5453; return v - Math.floor(v) }
    const vn = (x: number, z: number) => { const i = Math.floor(x), j = Math.floor(z), u = x - i, v = z - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v); return (h(i, j) * (1 - a) + h(i + 1, j) * a) * (1 - b) + (h(i, j + 1) * (1 - a) + h(i + 1, j + 1) * a) * b }
    const m = new THREE.Matrix4(), cut = 1 - this.cover; let c = 0
    if (this.cover > 0) for (let i = -R; i <= R; i++) for (let j = -R; j <= R; j++) {
      if (i * i + j * j > R * R) continue
      const x = (gx >> 3 << 3) + i, z = (gz >> 3 << 3) + j, v = .55 * vn(x * .055, z * .075) + .3 * vn(x * .16 + 9, z * .16) + .15 * vn(x * .45, z * .45 + 5), e = v - (.24 + cut * .52); if (e <= 0 && this.cover < 1) continue
      const t = 40 + Math.round(Math.max(0, e) * 9) * 60; m.makeScale(CELL, t, CELL).setPosition((x + .5) * CELL, this.base + t / 2, (z + .5) * CELL); if (c < MAX) this.clouds.setMatrixAt(c++, m)
    }
    this.clouds.count = this.pre.count = c; this.clouds.instanceMatrix.needsUpdate = true
  }
}
