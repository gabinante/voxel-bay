// Turns one tile of voxel columns into packed quads. Only exposed faces are emitted.
// Quad = u16 [x | z<<8, topY, length, extra] + u8 [r, g, b, face | kind<<3 | ao<<6]. Heights are dm + 1000.
// extra = wall direction (0: the face's own, else 1 + 7.5 degree steps from +x towards +z) | thin<<6 | sub-x<<7 | sub-z<<10.
// Thin quads are max(1, cell / 8) m wide and sit at that sub-cell position.
// Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT (the ideas of wallAngle and meshDetail)
const N = 130, NN = N * N, REACH = 7
const DX = new Int32Array([1, 0, -1, 0]), DZ = new Int32Array([0, 1, 0, -1]), PX = new Float64Array(REACH * 2 + 1), PZ = new Float64Array(REACH * 2 + 1)
/** Furthest any outline point between a and b strays from the line joining them, in cells. */
function bend(a: number, b: number) {
  const x = PX[a], z = PZ[a], ux = PX[b] - x, uz = PZ[b] - z, l = Math.sqrt(ux * ux + uz * uz); if (l < 2) return 9
  let m = 0; for (let i = a + 1; i < b; i++) { const e = Math.abs((PX[i] - x) * uz - (PZ[i] - z) * ux); if (e > m) m = e } return m / l
}
/** A wall at an angle to the grid is a staircase of x and z faces; it is lit as the plane it stands for. That plane comes from
 *  walking the outline (cells higher than lvl) both ways from the face. At a corner the straighter side counts, so corners stay sharp. */
function wallAngle(h: Int32Array, x0: number, z0: number, d0: number, lvl: number, sharp: boolean) {
  PX[REACH] = x0 + DX[d0] * .5; PZ[REACH] = z0 + DZ[d0] * .5; let lo = REACH, hi = REACH; const far = sharp ? REACH : 4
  for (let side = 1; side > -2; side -= 2) {
    let x = x0, z = z0, d = d0
    for (let k = 1; k <= far; k++) {
      const t = d + side & 3, ax = x + DX[t], az = z + DZ[t], bx = ax + DX[d], bz = az + DZ[d]
      if (ax < 0 || az < 0 || ax >= N || az >= N || bx < 0 || bz < 0 || bx >= N || bz >= N) break
      if (h[bz * N + bx] > lvl) { x = bx; z = bz; d = t + 2 & 3 } else if (h[az * N + ax] > lvl) { x = ax; z = az } else d = t
      const i = REACH + side * k; PX[i] = x + DX[d] * .5; PZ[i] = z + DZ[d] * .5; if (side > 0) hi = i; else lo = i
    }
  }
  let a = lo, b = hi
  if (sharp && bend(lo, hi) > 1.1) { const l = REACH - lo > 3 ? bend(lo, REACH) : 9, r = hi - REACH > 3 ? bend(REACH, hi) : 9; if (Math.min(l, r) < 1.1) { if (l < r) b = REACH; else a = REACH } }
  const nx = PZ[b] - PZ[a], nz = PX[a] - PX[b], l = Math.sqrt(nx * nx + nz * nz)
  if (l < 2 || (nx * DX[d0] + nz * DZ[d0]) / l < .05) return 0
  const q = (Math.round(Math.atan2(nz, nx) / (Math.PI / 24)) + 48) % 48; return q === d0 * 12 ? 0 : 1 + q
}
/** The columns of a tile; the layout is described in pipeline/tiles.py. */
function unpack(buf: ArrayBuffer) {
  const v = new DataView(buf), n = v.getUint32(0, true); if (n !== 0xFFFFFFFE) return { nf: n, top: new Int16Array(buf, 4, NN), rgb: new Uint8Array(buf, 4 + NN * 2, NN * 3), kind: new Uint8Array(buf, 4 + NN * 5, NN), o0: 4 + NN * 6 }
  const b = new Uint8Array(buf, 8), top = new Int16Array(NN), rgb = new Uint8Array(NN * 3), kind = b.slice(NN * 2, NN * 3), M = N / 2, hue = [new Int8Array(M * M), new Int8Array(M * M)]
  for (let q = 0; q < 2; q++) for (let j = 0; j < M; j++) for (let i = 0, a = 0; i < M; i++) hue[q][j * M + i] = a = a + b[NN * 4 + (q * M + j) * M + i] << 24 >> 24
  const fit = (c: number) => c < 0 ? 0 : c > 255 ? 255 : c
  for (let j = 0; j < N; j++) for (let i = 0, t = 0, g = 0; i < N; i++) {
    const o = j * N + i, z = b[o] | b[NN + o] << 8; top[o] = t += z >> 1 ^ -(z & 1); g = g + b[NN * 3 + o] & 255; if (kind[o] === 1 || kind[o] === 5) continue
    const c = g * 4 + 2, h = (j >> 1) * M + (i >> 1); rgb[o] = fit(c + hue[0][h] * 4); rgb[NN + o] = c; rgb[2 * NN + o] = fit(c + hue[1][h] * 4)
  }
  return { nf: v.getUint32(4, true), top, rgb, kind, o0: 8 + NN * 4 + M * M * 2 }
}
self.onmessage = async (e: MessageEvent<{ id: string; url: string; cell: number }>) => {
  const { id, url, cell } = e.data
  try {
    const r = await fetch(url); if (!r.ok) throw Error(String(r.status))
    const buf = await r.arrayBuffer(), { nf, top, rgb, kind, o0 } = unpack(buf)
    const wide = cell < 1 ? 2 : 1, step = Math.min(cell, 4) * 10, h = new Int32Array(NN)
    for (let i = 0; i < NN; i++) h[i] = kind[i] === 1 ? 0 : Math.max(1, Math.round(top[i] / step)) * step
    let cap = 60000, n = 0, A = new Uint16Array(cap * 4), B = new Uint8Array(cap * 4)
    const quad = (x: number, z: number, y: number, len: number, r: number, g: number, b: number, f: number, w = 0) => {
      if (n === cap) { cap *= 2; const a = new Uint16Array(cap * 4), c = new Uint8Array(cap * 4); a.set(A); c.set(B); A = a; B = c }
      const o = n++ * 4; A[o] = x | z << 8; A[o + 1] = y + 1000; A[o + 2] = len; A[o + 3] = w; B[o] = r; B[o + 1] = g; B[o + 2] = b; B[o + 3] = f
    }
    const nb = [1, -1, N, -N], dir = [0, 2, 1, 3], ring = [1, -1, N, -N, N + 1, N - 1, -N + 1, -N - 1], skirt = cell * 10 + step * 2
    for (let z = 0; z < 128; z++) for (let x = 0; x < 128; x++) {
      const i = (z + 1) * N + x + 1, y = h[i], k = kind[i] << 3, r = rgb[i], g = rgb[NN + i], b = rgb[2 * NN + i]
      let hi = 0; if (kind[i] !== 1) for (const d of ring) if (h[i + d] > y) hi++
      quad(x, z, y, 0, r, g, b, k | Math.min(3, (hi + 1) >> 1) << 6)
      let wr = -1, wg = 0, wb = 0
      for (let f = 0; f < 4; f++) {
        const edge = f === 0 ? x === 127 : f === 1 ? x === 0 : f === 2 ? z === 127 : z === 0
        const open = Math.max(0, y - h[i + nb[f]]), len = open + (edge ? skirt : 0)
        if (!len) continue
        if (wr < 0) {        // walls take the building's average colour, so facades are not streaky
          wr = r; wg = g; wb = b
          if (kind[i] === 2 || kind[i] === 4 && open > 30) { let c = 0; wr = wg = wb = 0; for (let v = z + 1 - 6 * wide; v <= z + 1 + 6 * wide; v += 3 * wide) for (let u = x + 1 - 6 * wide; u <= x + 1 + 6 * wide; u += 3 * wide) { const j = v * N + u; if (u < 0 || v < 0 || u >= N || v >= N || kind[j] !== kind[i] || Math.abs(h[j] - y) > 60) continue; c++; wr += rgb[j]; wg += rgb[NN + j]; wb += rgb[2 * NN + j] }
            if (c) { wr /= c; wg /= c; wb /= c } else { wr = r; wg = g; wb = b } }
        }
        quad(x, z, y, len, wr, wg, wb, k | f + 1, open ? wallAngle(h, x + 1, z + 1, dir[f], y - open * .5, kind[i] === 2 || kind[i] === 4 && open > 30) : 0)
      }
    }
    let hang: Uint32Array | undefined      // tops of hanging voxels, sorted: (z << 7 | x) << 16 | top in cells
    if (nf) {
      const f8 = new Uint8Array(buf, o0, nf * 8), at = (o: number) => f8[o] | f8[o + 1] << 8 | (f8[o + 2] | f8[o + 3] << 8) << 16
      const has = new Map<number, number>(); for (let o = 0; o < f8.length; o += 8) has.set(at(o), o)
      hang = Uint32Array.from([...has.keys()].filter(v => !has.has(v + 65536)), v => (((v >>> 8 & 127) << 7 | v & 127) << 16 | (v >>> 16) + 1) >>> 0).sort()
      const c = cell * 10, SX = [1, -1, 0, 0], SZ = [0, 0, 1, -1], same = (a: number, b: number) => f8[a + 4] === f8[b + 4] && f8[a + 5] === f8[b + 5] && f8[a + 6] === f8[b + 6] && f8[a + 7] === f8[b + 7]
      for (let o = 0; o < f8.length; o += 8) {
        const x = f8[o], z = f8[o + 1], yi = f8[o + 2] | f8[o + 3] << 8, me = at(o); if (has.get(me) !== o) continue
        const y = (yi + 1) * c, way = f8[o + 7] & 63, k = f8[o + 7] & 64 ? 2 : 4, above = has.get(me + 65536), t = way ? (way - 1) * Math.PI / 24 : 0
        const q = (f: number, l: number, w = 0) => quad(x, z, f === 5 ? y - c : y, l, f8[o + 4], f8[o + 5], f8[o + 6], k << 3 | f, w)
        if (above === undefined) q(0, 0); if (yi > 0 && !has.has(me - 65536)) q(5, 0)
        for (let f = 0; f < 4; f++) {      // sides: one quad for each vertical run of a colour
          const X = x + SX[f], Z = z + SZ[f]; if (X < 0 || Z < 0 || X > 127 || Z > 127) continue
          const by = (Z << 8 | X) - (z << 8 | x), open = (v: number) => !has.has(v + by); if (!open(me) || above !== undefined && same(o, above) && open(me + 65536)) continue
          let n = 1; for (let v = me - 65536, p = has.get(v); n <= yi && p !== undefined && same(o, p) && open(v); v -= 65536, p = has.get(v)) n++
          q(f + 1, n * c, way && Math.cos(t) * SX[f] + Math.sin(t) * SZ[f] > .05 && way - 1 !== dir[f] * 12 ? way : 0)
        }
      }
    }
    // Coarse levels: thin structures at true size, as vertical runs.
    const o1 = o0 + nf * 8, nt = buf.byteLength - o1 >> 3
    if (nt) {
      const dv = new DataView(buf, o1), u = Math.max(1, cell / 8), per = cell / u, at = (x: number, z: number, y: number) => (y * 1024 + z) * 1024 + x, has = new Set<number>()
      const run = (i: number) => { const w = dv.getUint32(i * 8, true); return [w & 1023, w >>> 10 & 1023, w >>> 20, dv.getUint8(i * 8 + 7)] }
      for (let i = 0; i < nt; i++) { const [x, z, y, l] = run(i); for (let k = 0; k < l; k++) has.add(at(x, z, y + k)) }
      for (let i = 0; i < nt; i++) {
        const [x, z, y, l] = run(i), sx = x % per, sz = z % per, w = 64 | sx << 7 | sz << 10
        const q = (f: number, Y: number, len: number) => quad((x - sx) / per, (z - sz) / per, Y * u * 10, len, dv.getUint8(i * 8 + 4), dv.getUint8(i * 8 + 5), dv.getUint8(i * 8 + 6), 4 << 3 | f, w)
        for (let f = 0; f < 4; f++) { let k = 0; const X = x + DX[dir[f]], Z = z + DZ[dir[f]]; while (k < l && has.has(at(X, Z, y + k))) k++; if (k < l) q(f + 1, y + l, l * u * 10) }
        if (!has.has(at(x, z, y + l))) q(0, y + l, 0)
      }
    }
    const a = A.slice(0, n * 4), b = B.slice(0, n * 4), t = top.slice(), kd = kind.slice()
    ;(self as unknown as Worker).postMessage({ id, n, a, b, top: t, kind: kd, hang }, [a.buffer, b.buffer, t.buffer, kd.buffer])
  } catch (err) { (self as unknown as Worker).postMessage({ id, err: String(err) }) }
}
