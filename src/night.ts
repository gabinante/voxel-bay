// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT (window shares and their use, lamp pool falloff)
import { BASE } from './region'
import * as THREE from 'three'
/** Built by pipeline/lights.py. Lamp sources: 0 city inventory, 1 mapped in OpenStreetMap, 2 inferred along streets. */
export interface NightMeta { built: string; lamps: { inventory: number; mapped: number; inferred: number }; sources: Record<string, { name: string; url: string; terms: string; fetched: string; edited: string | null; lamps: number; colour_known: number; brightness_known: number }> }
// Share of windows lit at about 16:30, 18:30, 20:30, 22:30 and 03:00, how one building differs from the next (quantiles of
// its share over the median), share of buildings lit in whole floors, and share of warm and neutral light. Residential,
// office, hotel, public and religious are hand counts from 268 dated photos of WARSAW, not of the Bay Area. Retail, other
// and unlit are assumptions. The shader caps a building at 60% lit.
const EVEN = [.3, .5, .7, .85, 1, 1.15, 1.3, 1.5, 1.8]
const KIND: { wd: number[]; we: number[]; q: number[]; fl: number; c: [number, number] }[] = [
  { wd: [.158, .1, .141, .143, .084], we: [.209, .111, .136, .129, .124], q: [0, .14, .504, .815, 1, 1.2, 1.528, 2.053, 3.182], fl: .02, c: [.77, .19] },   // residential
  { wd: [.3, .201, .124, .14, .15], we: [.153, .093, .129, .111, .112], q: [0, .279, .584, .857, 1, 1.143, 1.639, 2.25, 5.323], fl: .15, c: [.34, .55] },   // office
  { wd: [.116, .093, .154, .144, .102], we: [.13, .097, .096, .116, .116], q: [0, .554, .722, .9, 1, 1.132, 1.385, 2.407, 2.85], fl: 0, c: [.79, .2] },     // hotel
  { wd: [.6, .55, .35, .12, .06], we: [.6, .5, .3, .1, .06], q: EVEN, fl: 0, c: [.35, .5] },                                                                 // retail
  { wd: [.145, .04, .076, .06, .095], we: [.038, .09, .066, .071, .073], q: [0, 0, 0, .42, 1, 1.552, 2.152, 4.898, 25], fl: .12, c: [.61, .33] },            // public
  { wd: [.138, .036, .068, .031, .053], we: [.031, .086, .06, .048, .064], q: [0, 0, 0, .185, 1, 1.731, 3.462, 5.952, 25], fl: .12, c: [.62, .32] },         // religious
  { wd: [.12, .06, .05, .05, .04], we: [.04, .04, .04, .04, .04], q: EVEN, fl: 0, c: [.2, .55] },                                                            // other
  { wd: [0, 0, 0, 0, 0], we: [0, 0, 0, 0, 0], q: EVEN, fl: 0, c: [1, 0] },                                                                                    // unlit
]
const HOURS = [16.5, 18.5, 20.5, 22.5, 27], WORLD = 131072, N = 2048, NEAR = 2, FAR = WORLD / N
const blank = () => ({ value: null as THREE.Texture | null })
export const NU = {
  uLp0: blank(), uLp1: blank(), uLp2: blank(), uBd0: blank(), uBd1: blank(), uNOn: { value: 0 }, uW0: { value: new THREE.Vector3(0, 0, 1) }, uW1: { value: new THREE.Vector3(0, 0, 1) },
  uWMed: { value: KIND.map(() => 0) }, uWQ: { value: KIND.flatMap(k => k.q) }, uWFl: { value: KIND.map(k => k.fl) }, uWC: { value: KIND.map(k => new THREE.Vector2(...k.c)) },
}
/** Fragment declarations. Needs h2() above it. uW0 and uW1 are the near and middle windows: centre x, z and half width. */
export const NIGHT_PARS = `uniform sampler2D uLp0,uLp1,uLp2,uBd0,uBd1; uniform float uNOn,uWMed[8],uWQ[72],uWFl[8]; uniform vec3 uW0,uW1; uniform vec2 uWC[8]; varying float vUp;
vec4 lampLight(vec2 p){ vec2 a=(p-uW0.xy)/uW0.z, b=(p-uW1.xy)/uW1.z; vec4 n=texture2D(uLp0,a*.5+.5), m=texture2D(uLp1,b*.5+.5), f=texture2D(uLp2,p/${WORLD}.+.5);
  vec2 A=abs(a), B=abs(b); return mix(mix(f,m,1.-smoothstep(.8,.98,max(B.x,B.y))),n,1.-smoothstep(.8,.98,max(A.x,A.y))); }
vec2 building(vec2 p){ vec2 a=(p-uW0.xy)/uW0.z, b=(p-uW1.xy)/uW1.z; vec4 t=vec4(0.);
  if(max(abs(a.x),abs(a.y))<.98) t=textureLod(uBd0,a*.5+.5,0.); else if(max(abs(b.x),abs(b.y))<.98) t=textureLod(uBd1,b*.5+.5,0.);
  return t.a>.5?vec2(floor(t.r*8.),t.g):vec2(0.,h2(floor(p/24.)+5.)); }
vec3 roomLight(float r, vec2 c){ return r<c.x?mix(vec3(1.,.6,.27),vec3(1.,.76,.48),r/max(c.x,.01)):r<c.x+c.y?vec3(1.,.93,.8):vec3(.78,.89,1.); }
vec3 windows(vec3 w, vec3 n, float face, float cell, float px){
  vec2 b=building(w.xz-n.xz*(1.5+cell*.5)); int k=int(b.x); if(k==7) return vec3(0.); float t=b.y*7.999; int i=k*9+int(t);
  float s=min(uWMed[k]*mix(uWQ[i],uWQ[i+1],fract(t)),.6); vec2 wv=vec2(face<2.5?w.z:w.x,w.y)/4., id=floor(wv), q=fract(wv), hb=vec2(face*17.+b.y*57.,b.y*91.);
  bool byFloor=h2(vec2(b.y*91.7,3.1))<uWFl[k]; float lit=byFloor?step(h2(vec2(id.y,b.y*57.3)),s)*step(h2(id+hb),.92):step(h2(id+hb),s);
  float m=step(.22,q.x)*step(q.x,.78)*step(.25,q.y)*step(q.y,.8), far=smoothstep(.15,.7,px/4.), vfar=smoothstep(1.,5.,px); vec3 mean=roomLight(uWC[k].x*.5,uWC[k])*uWC[k].x+vec3(1.,.93,.8)*(1.-uWC[k].x);
  return mix(roomLight(h2(id+hb+7.1),uWC[k])*(.75+.5*h2(id+hb+3.3))*lit*mix(m,.31,far),mean*s*.31,vfar)*1.3; }`
/** Adds night light to c on solid faces: lamp pools on streets, a little on the walls beside them, and lit windows. Short building walls are roof steps, far above the lamps. */
export const NIGHT_LIT = `if(uNight>.01&&vFace<4.5){ bool top=vFace<.5; float co=smoothstep(4.,40.,uCell), cv=top?(vKind<.5||vKind>4.5?1.:vKind<2.5?.5*co:vKind<3.5?.22+.3*co:.8):(vKind>3.5?0.:.4*exp(-vUp/5.)*(vKind>1.5&&vKind<2.5?smoothstep(2.5,6.,vUp+vDown):1.));
  c=mix(c,vec3(dot(c,vec3(.3,.6,.1)))*vec3(.9,1.,1.12),.5*uNight);
  if(uNOn>.5){ vec4 L=lampLight(vW.xz+n.xz*2.); L.rgb/=1.+.8*L.r; vec3 al=mix(vec3(lum),vC,.55)*.85+.012; float wide=smoothstep(3.,64.,uCell);
    c+=uNight*cv*L.rgb*(al*1.4+(top?L.a*mix(.45,.1,co)+wide*1.7:0.)); }
  if(!top&&vKind>1.5&&vKind<2.5) c+=windows(vW,n,vFace,uCell,px)*uNight; }`
/** Lamps glinting off water near the shore. */
export const NIGHT_WATER = `if(uNight>.01&&uNOn>.5) c+=lampLight(P-V.xz*14.).rgb*uNight*(.05+.4*fr);`
const RGB = [[1, .5, .1], [1, .6, .24], [1, .74, .44], [1, .79, .53], [1, .88, .73], [1, .94, .88]].map(c => `vec3(${c.map(v => v.toFixed(2))})`).join()
export class Night {
  meta?: NightMeta; private state = 0; private lx!: Uint16Array; private lz!: Uint16Array; private li!: Uint8Array; private lamps!: THREE.Mesh; private boxes!: THREE.Mesh; private cam = new THREE.OrthographicCamera()
  private uW = { value: new THREE.Vector4() }; private rt: THREE.WebGLRenderTarget[] = []; private key = ['', '']
  private async load() {
    this.state = 1
    try {
      const [r, m] = await Promise.all([fetch(`${BASE}/api/night.bin`), fetch(`${BASE}/api/night.json`)]); if (!r.ok || !m.ok) throw Error(`HTTP ${r.status}, ${m.status}`)
      const b = await r.arrayBuffer(); this.meta = await m.json(); const [n, k] = new Uint32Array(b, 0, 2); let o = 8
      const u16 = (c: number) => { const a = new Uint16Array(b, o, c); o += c * 2; return a }, u8 = (c: number) => { const a = new Uint8Array(b, o, c); o += c; return a }
      this.lx = u16(n); this.lz = u16(n); this.li = u8(n); const lm = u8(n), bin = b.slice(o); o = 0
      const v = (c: number) => { const a = new Uint16Array(bin, o, c); o += c * 2; return a }, w = (c: number) => { const a = new Uint8Array(bin, o, c); o += c; return a }
      this.lamps = this.quads(n, { x: this.lx, z: this.lz, i: this.li, l: lm }, `varying vec2 q; varying vec3 col; varying float core; attribute float x,z,i,l; uniform vec4 uW; const vec3 K[6]=vec3[6](${RGB});
        void main(){ float lm=l*150., R=clamp(.25*sqrt(lm),10.,36.), S=max(R,uW.w*1.2), g=.65*clamp(sqrt(lm/4000.),.7,1.45)*R*R/(S*S); q=position.xy*2.-1.; col=K[int(mod(i,8.))]*g; core=S/max(1.3,uW.w*.7);
        gl_Position=vec4((vec2(x,z)*2.-${WORLD / 2}.+q*S-uW.xy)/uW.z,0.,1.); }`, `varying vec2 q; varying vec3 col; varying float core;
        void main(){ float d=length(q); if(d>1.) discard; gl_FragColor=vec4(col*exp(-2.6*d)*(1.-d*d),.9*max(0.,1.-d*core)); }`, true)
      this.boxes = this.quads(k, { x: v(k), z: v(k), i: w(k), l: w(k), w: w(k), t: w(k) }, `varying vec2 o; attribute float x,z,i,l,w,t; uniform vec4 uW;
        float h(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
        void main(){ vec2 p=vec2(x+65536.*mod(i,4.),z+65536.*mod(floor(i/4.),4.))*.5-${WORLD / 2}., e=(position.xy*2.-1.)*(vec2(l,w)+.8); float a=t*${(Math.PI / 256).toFixed(8)};
        o=vec2((floor(i/16.)+.5)/8.,h(p)); gl_Position=vec4((p+e.x*vec2(cos(a),sin(a))+e.y*vec2(-sin(a),cos(a))-uW.xy)/uW.z,0.,1.); }`, `varying vec2 o; void main(){ gl_FragColor=vec4(o,0.,1.); }`, false)
      this.state = 2
    } catch (e) { console.warn('No night data (run pipeline/lights.py):', String(e)); this.state = 3 }
  }
  private quads(n: number, at: Record<string, Uint16Array | Uint8Array>, vertexShader: string, fragmentShader: string, add: boolean) {
    const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.instanceCount = n
    for (const k in at) g.setAttribute(k, new THREE.InstancedBufferAttribute(at[k], 1))
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms: { uW: this.uW }, depthTest: false, depthWrite: false, side: THREE.DoubleSide, transparent: add, blending: add ? THREE.CustomBlending : THREE.NoBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor }))
    m.frustumCulled = false; return m
  }
  private draw(R: THREE.WebGLRenderer, i: number, mesh: THREE.Mesh, x: number, z: number, half: number, light: boolean) {
    const t = this.rt[i] ??= new THREE.WebGLRenderTarget(N, N, { depthBuffer: false, type: light ? THREE.HalfFloatType : THREE.UnsignedByteType, minFilter: light ? THREE.LinearMipmapLinearFilter : THREE.NearestFilter, magFilter: light ? THREE.LinearFilter : THREE.NearestFilter, generateMipmaps: light, anisotropy: light ? 4 : 1 })
    const c = R.getClearColor(new THREE.Color()), a = R.getClearAlpha(); this.uW.value.set(x, z, half, half * 2 / N); R.setClearColor(0, 0); R.setRenderTarget(t); R.clear(); R.render(mesh, this.cam); R.setRenderTarget(null); R.setClearColor(c, a); return t.texture
  }
  /** Call a few times a second. Loads on the first dusk, then redraws the light and building maps as the view moves. ms: the time being shown. */
  update(R: THREE.WebGLRenderer, night: number, ms: number, x: number, z: number, dist: number) {
    if (night <= .01) return
    if (!this.state) void this.load()
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/Los_Angeles', weekday: 'short', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' }).formatToParts(ms).map(q => [q.type, q.value]))
    let h = +p.hour + +p.minute / 60; const early = h < 12; if (early) h += 24
    // after midnight it is still the evening of the day before
    const day = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(p.weekday), eve = (day + (early ? 6 : 0)) % 7, i = Math.max(0, Math.min(3, HOURS.findIndex(c => c > h) - 1 < 0 ? (h < HOURS[0] ? 0 : 3) : HOURS.findIndex(c => c > h) - 1)), f = THREE.MathUtils.clamp((h - HOURS[i]) / (HOURS[i + 1] - HOURS[i]), 0, 1)
    KIND.forEach((k, j) => { const s = eve === 0 || eve === 6 ? k.we : k.wd; NU.uWMed.value[j] = s[i] + (s[i + 1] - s[i]) * f })
    if (this.state !== 2) return
    if (!NU.uNOn.value) { NU.uLp2.value = this.draw(R, 4, this.lamps, 0, 0, WORLD / 2, true); NU.uNOn.value = 1 }
    const mid = dist < 6000 ? 8 : dist < 14000 ? 16 : 32
    for (const [j, texel, W, L, B] of [[0, NEAR, NU.uW0, NU.uLp0, NU.uBd0], [1, mid, NU.uW1, NU.uLp1, NU.uBd1]] as const) {
      const half = texel * N / 2, g = half / 8, cx = Math.round(x / g) * g, cz = Math.round(z / g) * g, key = `${cx},${cz},${texel}`; if (key === this.key[j]) continue
      this.key[j] = key; L.value = this.draw(R, j, this.lamps, cx, cz, half, true); B.value = this.draw(R, j + 2, this.boxes, cx, cz, half, false); W.value.set(cx, cz, half)
    }
  }
  /** How many lamps within r metres come from a city inventory, from OpenStreetMap, and from guesswork: for telling the viewer. */
  sources(x: number, z: number, r: number): [inventory: number, mapped: number, inferred: number] {
    const n: [number, number, number] = [0, 0, 0]; if (this.state !== 2) return n
    for (let i = 0; i < this.lx.length; i++) if (Math.abs(this.lx[i] * 2 - WORLD / 2 - x) < r && Math.abs(this.lz[i] * 2 - WORLD / 2 - z) < r) n[this.li[i] >> 3 & 3]++
    return n
  }
}
