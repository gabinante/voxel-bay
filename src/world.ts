import * as THREE from 'three'
export interface Index { half: number; cmx: number; cmy: number; k: number; tile: number; levels: Record<string, Record<string, [number, number]>> }
export const U = {
  uSun: { value: new THREE.Vector3(0, 1, 0) }, uSunCol: { value: new THREE.Color() }, uSky: { value: new THREE.Color() }, uGround: { value: new THREE.Color() },
  uFog: { value: new THREE.Color() }, uFogD: { value: 1e-5 }, uFogH: { value: 500 }, uNight: { value: 0 }, uTime: { value: 0 }, uTide: { value: 1 },
  uShV: { value: new THREE.Matrix4() }, uShR: { value: 1 }, uShF: { value: 1 }, uShT: { value: null as THREE.Texture | null }, uShOn: { value: 0 },
  // swell: travel direction xz, amplitude (m), wavenumber. wind: velocity xz (m/s). gate: where ocean swell enters the Bay
  uSwell: { value: new THREE.Vector4(1, 0, .5, .02) }, uSwellW: { value: .45 }, uWind: { value: new THREE.Vector2(3, 0) }, uGate: { value: -29500 },
}
export const SEA = `uniform vec4 uSwell; uniform float uSwellW,uGate; uniform vec2 uWind;
float swellAmp(vec2 p){ return uSwell.z*mix(1.,.04,smoothstep(-500.,4500.,p.x-uGate)); }
float swellPh(vec2 p){ vec2 q=vec2(-uSwell.y,uSwell.x); return dot(p,uSwell.xy)*uSwell.w - uTime*uSwellW + sin(dot(p,q)*.0031)*1.1; }`
export const FOG = `uniform vec3 uFog; uniform float uFogD, uFogH;
vec3 fogged(vec3 c, vec3 w){ vec3 d=w-cameraPosition; float L=length(d), a=max(cameraPosition.y,0.)/uFogH, b=max(w.y,0.)/uFogH, s=b-a;
  float m = abs(s)<1e-3 ? exp(-a) : (exp(-a)-exp(-b))/s; return mix(uFog, c, exp(-L*uFogD*m)); }
vec3 tone(vec3 c){ c=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14); return pow(clamp(c,0.,1.),vec3(1./2.2)); }`
const vert = `attribute vec4 qa; attribute vec4 qb; uniform float uCell, uTide, uTime; ${SEA}
varying vec3 vW, vC; varying float vDown; flat varying float vFace, vKind, vAo; flat varying vec2 vCellId;
void main(){ float f=mod(qb.w,8.), k=mod(floor(qb.w/8.),8.); vFace=f; vKind=k; vAo=floor(qb.w/64.);
  float x=mod(qa.x,256.), z=floor(qa.x/256.); vec2 q=position.xy; float y=(qa.y-1000.)*.1, l=qa.z*.1; vec3 p;
  if(f<.5) p=vec3(x+q.x,y,z+1.-q.y); else if(f<1.5) p=vec3(x+1.,y-l*(1.-q.y),z+1.-q.x); else if(f<2.5) p=vec3(x,y-l*(1.-q.y),z+q.x);
  else if(f<3.5) p=vec3(x+q.x,y-l*(1.-q.y),z+1.); else if(f<4.5) p=vec3(x+1.-q.x,y-l*(1.-q.y),z); else p=vec3(x+q.x,y,z+q.y);
  p.xz*=uCell; if(k>.5&&k<1.5) p.y+=uTide; vDown=f>.5&&f<4.5?l*(1.-q.y):0.;
  vec4 w=modelMatrix*vec4(p,1.); if(k>.5&&k<1.5&&uCell<17.){ float ph=swellPh(w.xz); w.y+=swellAmp(w.xz)*(sin(ph)+.18*sin(ph*2.+1.)); } vW=w.xyz; vC=pow(qb.rgb/255.,vec3(2.2)); vCellId=floor((modelMatrix[3].xz)/uCell+.5)+vec2(x,z);
  gl_Position=projectionMatrix*viewMatrix*w; }`
const frag = `uniform mat4 uShV; uniform float uShR,uShF,uShOn; uniform sampler2D uShT; uniform float uCell,uNight,uTime; uniform vec3 uSun,uSunCol,uSky,uGround; ${FOG} ${SEA}
varying vec3 vW, vC; varying float vDown; flat varying float vFace, vKind, vAo; flat varying vec2 vCellId;
float h2(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
float shadow(vec3 w, vec3 n){ if(uShOn<.5) return 1.; float tx=2.*uShR/4096.; vec4 p=uShV*vec4(w+n*(tx*1.5+uCell*.15)+uSun*tx,1.); vec2 u=p.xy/uShR*.5+.5; float z=-p.z/uShF;
  if(u.x<0.||u.y<0.||u.x>1.||u.y>1.) return 1.; float s=0.; for(int i=0;i<4;i++){ vec2 o=(vec2(i&1,i>>1)-.5)/4096.; s+=step(z,texture2D(uShT,u+o).r+tx*.6/uShF); }
  vec2 e=abs(u-.5)*2.; return mix(s*.25,1.,smoothstep(.85,1.,max(e.x,e.y))); }
void main(){
  vec3 n = vFace<.5?vec3(0,1,0):vFace<1.5?vec3(1,0,0):vFace<2.5?vec3(-1,0,0):vFace<3.5?vec3(0,0,1):vFace<4.5?vec3(0,0,-1):vec3(0,-1,0);
  vec3 V=normalize(cameraPosition-vW), c; float dist=length(cameraPosition-vW);
  if((vKind>.5&&vKind<1.5)||(vKind>4.5&&vFace<.5)){
    // Wave slopes: ocean swell plus wind sea in seven directions around the wind. Each fades out before
    // it gets finer than a pixel; what is lost becomes roughness, so distant glitter stays soft.
    vec2 P=vW.xz, G=vec2(0.); float px=max(length(dFdx(P)),length(dFdy(P))), ws=length(uWind), rough=.0;
    bool lake=vKind>4.; float open=lake?.35:1.; vec2 wd=ws>.3?uWind/ws:vec2(.8,.6);
    if(!lake){ float A=swellAmp(P); G+=uSwell.xy*uSwell.w*A*cos(swellPh(P)); }
    float st=(.018+.011*min(ws,14.))*open, crest=0.;
    for(int i=0;i<7;i++){ float f=float(i), an=(h2(vec2(f,3.))-.5)*2.3, L=34.*pow(.62,f); vec2 d=vec2(wd.x*cos(an)-wd.y*sin(an),wd.x*sin(an)+wd.y*cos(an)); float kk=6.2832/L, om=sqrt(9.81*kk);
      float wob=sin(dot(P,vec2(-d.y,d.x))*kk*.37+f*2.)*1.2, ph=dot(P,d)*kk-uTime*om+wob+f*1.7, vis=1.-smoothstep(.16,.5,px/L), sh=cos(ph); G+=d*st*sh*(.6+.4*sh)*vis; rough+=st*st*(1.-vis); crest+=sin(ph)*vis; }
    vec2 cq=P*.9+wd*uTime*.6; float n0=h2(floor(cq)), micro=(1.-smoothstep(.15,.6,px));
    vec3 N=normalize(vec3(-G.x,1.,-G.y)); float nv=max(dot(N,V),.02), fr=.02+.98*pow(1.-nv,5.)/(1.+rough*60.); vec3 Rr=reflect(-V,N); Rr.y=abs(Rr.y);
    float light=.25*dot(uSky,vec3(.33))+max(uSun.y,0.)*dot(uSunCol,vec3(.33))*.35;
    vec3 deep=lake?vec3(.03,.075,.07):mix(vec3(.012,.06,.085),vec3(.05,.115,.105),smoothstep(-2000.,14000.,vW.x-uGate)); // the Bay is greener and siltier than the ocean
    vec3 sky=mix(uFog,uSky,smoothstep(0.,.45,Rr.y))*.95; c=mix(deep*(light*3.2+.25*uSky), sky, fr);
    float th=max(0.,dot(G,normalize(uSun.xz+1e-4)))*max(uSun.y,0.); c+=vec3(.02,.10,.09)*th*3.*dot(uSunCol,vec3(.33));
    float sp=mix(420.,30.,clamp(sqrt(rough)*9.+px*.004,0.,1.)); c+=uSunCol*shadow(vW,vec3(0,1,0))*pow(max(dot(Rr,uSun),0.),sp)*sp*.006;
    float foam=smoothstep(3.6-min(ws,16.)*.13,4.6-min(ws,16.)*.13,crest+n0*.7)*smoothstep(4.,9.,ws)*micro*open; c=mix(c,(uSky+uSunCol*max(uSun.y,0.))*.8,foam*.7);
  } else {
    float sun=max(dot(n,uSun),0.); if(sun>0.) sun*=shadow(vW,n); vec3 amb=mix(uGround,uSky,n.y*.5+.5);
    float ao=vFace<.5?1.-vAo*.13:1.;
    float lum=dot(vC,vec3(.3,.6,.1)); vec3 a=max(mix(vec3(lum),vC,1.45),0.)*.72*(.92+.16*h2(vCellId)); if(vFace>.5) a*=.82;
    c=a*(amb*ao+uSunCol*sun*mix(1.,ao,.5));
    // voxel edges, faded out before they alias
    vec2 uv=vFace<.5||vFace>4.5?vW.xz:vec2(vFace<2.5?vW.z:vW.x,vW.y); float s=min(uCell,4.); vec2 cs=vFace<.5||vFace>4.5?vec2(uCell):vec2(uCell,s);
    vec2 e=abs(fract(uv/cs+.5)-.5)*cs, fw=fwidth(uv); float px=max(fw.x,fw.y); float line=1.-smoothstep(0.,max(px*1.2,.06),min(e.x,e.y));
    c*=1.-line*.22*(1.-smoothstep(.08,.35,px/uCell));
    if(uNight>.01&&vKind>1.5&&vKind<2.5){
      if(vFace>.5&&vFace<4.5){ vec2 wv=vec2(vFace<2.5?vW.z:vW.x,vW.y); vec2 id=floor(wv/vec2(4.,4.)); vec2 q=fract(wv/vec2(4.,4.));
        float bld=h2(floor(vW.xz/40.)+5.), lit=step(.55+.35*bld,h2(id+vFace*17.)), m=step(.22,q.x)*step(q.x,.78)*step(.25,q.y)*step(q.y,.8);
        float far=smoothstep(.15,.7,px/4.), vfar=smoothstep(1.,5.,px); vec3 warm=mix(vec3(1.,.6,.26),vec3(.7,.84,1.),step(.72,h2(id.yx+3.)));
        c+=warm*uNight*mix(mix(lit*m,lit*.4,far),.10*(1.-bld*.6),vfar)*1.1; } }
    // street lighting on paved (grey) ground
    if(uNight>.01&&vFace<.5&&(vKind<.5||vKind>3.5)){ float sat=max(vC.r,max(vC.g,vC.b))-min(vC.r,min(vC.g,vC.b)); float pave=step(sat,.05+lum*.1)*step(.1,lum);
      c+=vec3(1.,.58,.24)*uNight*pave*(uCell<5.?.03+step(.972,h2(vCellId+7.))*.9:.05); }
  }
  gl_FragColor=vec4(tone(fogged(c,vW)),1.); }`

interface Tile { mesh?: THREE.Mesh; top?: Int16Array; kind?: Uint8Array; state: 0 | 1 | 2; used: number; L: number; x: number; z: number; quads: number }
export class World {
  group = new THREE.Group(); tiles = new Map<string, Tile>(); mats: THREE.ShaderMaterial[] = []; detail = 4; depth: THREE.ShaderMaterial[] = []
  private pool: Worker[] = []; private busy: number[] = []; private queue: { key: string; d: number }[] = []; private frame = 0
  private quad = new THREE.BufferAttribute(new Float32Array([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0]), 3); private idx = new THREE.BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1)
  maxL: number; pending = 0; drawn = 0; quads = 0; version = 0
  constructor(public ix: Index) {
    this.maxL = Math.max(...Object.keys(ix.levels).map(Number))
    for (let L = 0; L <= this.maxL; L++) this.mats[L] = new THREE.ShaderMaterial({ vertexShader: vert, fragmentShader: frag, uniforms: { ...U, uCell: { value: 1 << L } } })
    for (let L = 0; L <= this.maxL; L++) this.depth[L] = new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { ...U, uCell: { value: 1 << L } },
      vertexShader: vert, fragmentShader: `uniform mat4 uShV; uniform float uShF; varying vec3 vW; void main(){ gl_FragColor=vec4(-(uShV*vec4(vW,1.)).z/uShF,0.,0.,1.); }` })
    for (let i = 0; i < Math.min(6, navigator.hardwareConcurrency || 4); i++) {
      const w = new Worker(new URL('./mesher.ts', import.meta.url), { type: 'module' }); this.busy[i] = 0
      w.onmessage = e => { this.busy[i]--; this.pending--; this.done(e.data) }; this.pool.push(w)
    }
  }
  xz(lon: number, lat: number): [number, number] {
    const R = 6378137, { cmx, cmy, k } = this.ix
    return [(lon * Math.PI / 180 * R - cmx) * k, -(Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) * R - cmy) * k]
  }
  private done(m: { id: string; err?: string; n: number; a: Uint16Array; b: Uint8Array; top: Int16Array; kind: Uint8Array }) {
    const t = this.tiles.get(m.id); if (!t) return
    if (m.err) { console.warn('tile', m.id, m.err); this.tiles.delete(m.id); return }
    const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', this.quad); g.setIndex(this.idx)
    g.setAttribute('qa', new THREE.InstancedBufferAttribute(m.a, 4)); g.setAttribute('qb', new THREE.InstancedBufferAttribute(m.b, 4)); g.instanceCount = m.n
    const s = 128 << t.L, [lo, hi] = this.ix.levels[t.L][`${t.x}_${t.z}`]
    g.boundingBox = new THREE.Box3(new THREE.Vector3(0, lo / 10 - 40, 0), new THREE.Vector3(s, hi / 10 + 10, s)); g.boundingSphere = g.boundingBox.getBoundingSphere(new THREE.Sphere())
    const mesh = new THREE.Mesh(g, this.mats[t.L]); mesh.position.set(t.x * s - this.ix.half, 0, t.z * s - this.ix.half); mesh.matrixAutoUpdate = false; mesh.updateMatrix(); mesh.visible = false
    this.group.add(mesh); t.mesh = mesh; t.top = m.top; t.kind = m.kind; t.state = 2; t.quads = m.n; this.version++
  }
  private want(L: number, x: number, z: number, d: number) {
    const key = `${L}/${x}_${z}`; let t = this.tiles.get(key)
    if (!t) { t = { state: 0, used: 0, L, x, z, quads: 0 }; this.tiles.set(key, t) }
    t.used = this.frame; if (t.state === 0) this.queue.push({ key, d }); return t
  }
  update(cam: THREE.Vector3) {
    this.frame++; this.queue = []; for (const t of this.tiles.values()) if (t.mesh) t.mesh.visible = false
    this.drawn = this.quads = 0
    const visit = (L: number, x: number, z: number) => {
      const t = this.tiles.get(`${L}/${x}_${z}`)!, s = 128 << L, X = x * s - this.ix.half, Z = z * s - this.ix.half
      const dx = Math.max(X - cam.x, 0, cam.x - X - s), dz = Math.max(Z - cam.z, 0, cam.z - Z - s), d = Math.hypot(dx, Math.max(0, cam.y - 100), dz)
      if (L > 0 && d < s * this.detail * .5 && this.ix.levels[L - 1][`${2 * x}_${2 * z}`]) {
        const c = [0, 1, 2, 3].map(i => this.want(L - 1, 2 * x + (i & 1), 2 * z + (i >> 1), d / s))
        if (c.every(q => q.state === 2)) { for (const q of c) visit(q.L, q.x, q.z); return }
      }
      if (t.mesh) { t.mesh.visible = true; this.drawn++; this.quads += t.quads }
    }
    const root = this.want(this.maxL, 0, 0, 0); if (root.state === 2) visit(this.maxL, 0, 0)
    this.queue.sort((a, b) => a.d - b.d)
    for (const { key } of this.queue) {
      const i = this.busy.indexOf(Math.min(...this.busy)); if (this.busy[i] >= 2) break
      const t = this.tiles.get(key)!; if (t.state) continue; t.state = 1; this.busy[i]++; this.pending++
      this.pool[i].postMessage({ id: key, url: new URL(`/tiles/${key}.bin`, location.href).href, cell: 1 << t.L })
    }
    if (this.tiles.size > 900) {
      const old = [...this.tiles].filter(([, t]) => t.used < this.frame - 120 && t.state !== 1).sort((a, b) => a[1].used - b[1].used).slice(0, this.tiles.size - 800)
      for (const [k, t] of old) { if (t.mesh) { this.group.remove(t.mesh); t.mesh.geometry.deleteAttribute('position'); t.mesh.geometry.setIndex(null); t.mesh.geometry.dispose() } this.tiles.delete(k) }
    }
  }
  private shRT?: THREE.WebGLRenderTarget; private shCam = new THREE.OrthographicCamera(); private shScene = new THREE.Scene(); private shKey = ''; private shAt = 0
  /** Re-renders the sun shadow map around the viewed point, only when something relevant changed. */
  shadows(R: THREE.WebGLRenderer, focus: THREE.Vector3, dist: number, now: number) {
    const sun = U.uSun.value; if (sun.y < .03) { U.uShOn.value = 0; return }
    const rr = Math.min(26000, Math.max(1000, dist * 1.8)), g = rr / 8, key = [Math.round(focus.x / g), Math.round(focus.z / g), Math.round(Math.log2(rr) * 6), this.version, sun.x.toFixed(3), sun.y.toFixed(3)].join()
    if (key === this.shKey || now - this.shAt < 250) return; this.shKey = key; this.shAt = now
    this.shRT ??= new THREE.WebGLRenderTarget(4096, 4096, { type: THREE.FloatType, format: THREE.RedFormat, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, generateMipmaps: false })
    const c = this.shCam, back = rr + 3000 / Math.max(sun.y, .15); c.left = c.bottom = -rr; c.right = c.top = rr; c.near = 1; c.far = back * 2 + rr; c.position.copy(focus).setY(0).addScaledVector(sun, back + rr * .5); c.lookAt(focus.x, 0, focus.z); c.updateProjectionMatrix(); c.updateMatrixWorld()
    U.uShV.value.copy(c.matrixWorldInverse); U.uShR.value = rr; U.uShF.value = c.far; U.uShT.value = null
    const vis = this.group.children.filter(m => m.visible) as THREE.Mesh[], mats = vis.map(m => m.material as THREE.ShaderMaterial), parent = this.group.parent!
    vis.forEach((m, i) => { m.material = this.depth[this.mats.indexOf(mats[i])] }); this.shScene.add(this.group)
    const old = new THREE.Color(); R.getClearColor(old); const oa = R.getClearAlpha(); R.setClearColor(0xffffff, 1); R.setRenderTarget(this.shRT); R.clear(); R.render(this.shScene, c); R.setRenderTarget(null); R.setClearColor(old, oa)
    parent.add(this.group); vis.forEach((m, i) => { m.material = mats[i] }); U.uShT.value = this.shRT.texture; U.uShOn.value = 1
  }
  /** Surface height at a point from the finest loaded tile (includes rooftops), rounded as the mesher draws it. */
  height(x: number, z: number) {
    const H = this.ix.half; if (Math.abs(x) >= H || Math.abs(z) >= H) return 0
    for (let L = 0; L <= this.maxL; L++) { const s = 128 << L, i = Math.floor((x + H) / s), j = Math.floor((z + H) / s), t = this.tiles.get(`${L}/${i}_${j}`)
      if (t?.top) { const c = 1 << L; const k = (Math.floor((z + H - j * s) / c) + 1) * 130 + Math.floor((x + H - i * s) / c) + 1, st = Math.min(c, 4); return t.kind![k] === 1 ? 0 : Math.max(1, Math.round(t.top[k] / 10 / st)) * st } }
    return 0
  }
  isWater(x: number, z: number) {
    const H = this.ix.half; if (Math.abs(x) >= H || Math.abs(z) >= H) return false
    for (let L = 0; L <= this.maxL; L++) { const s = 128 << L, i = Math.floor((x + H) / s), j = Math.floor((z + H) / s), t = this.tiles.get(`${L}/${i}_${j}`)
      if (t?.kind) { const c = 1 << L; return t.kind[(Math.floor((z + H - j * s) / c) + 1) * 130 + Math.floor((x + H - i * s) / c) + 1] === 1 } }
    return false
  }
  /** Street level: the lowest surface nearby, so vehicles sit under trees and beside buildings. */
  ground(x: number, z: number) { let h = 1e9; for (const [a, b] of [[0, 0], [6, 0], [-6, 0], [0, 6], [0, -6]]) h = Math.min(h, this.height(x + a, z + b)); return h }
}
