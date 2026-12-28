// Turns one tile of voxel columns into packed quads. Only exposed faces are emitted.
// Quad = u16 [x | z<<8, topY, length, 0] + u8 [r, g, b, face | kind<<3 | ao<<6]. Heights are dm + 1000.
const N = 130, NN = N * N
self.onmessage = async (e: MessageEvent<{ id: string; url: string; cell: number }>) => {
  const { id, url, cell } = e.data
  try {
    const r = await fetch(url); if (!r.ok) throw Error(String(r.status))
    const buf = await r.arrayBuffer(), nf = new DataView(buf).getUint32(0, true)
    const top = new Int16Array(buf, 4, NN), rgb = new Uint8Array(buf, 4 + NN * 2, NN * 3), kind = new Uint8Array(buf, 4 + NN * 5, NN)
    const step = Math.min(cell, 4) * 10, h = new Int32Array(NN)
    for (let i = 0; i < NN; i++) h[i] = kind[i] === 1 ? 0 : Math.max(1, Math.round(top[i] / step)) * step
    let cap = 60000, n = 0, A = new Uint16Array(cap * 4), B = new Uint8Array(cap * 4)
    const quad = (x: number, z: number, y: number, len: number, r: number, g: number, b: number, f: number) => {
      if (n === cap) { cap *= 2; const a = new Uint16Array(cap * 4), c = new Uint8Array(cap * 4); a.set(A); c.set(B); A = a; B = c }
      const o = n++ * 4; A[o] = x | z << 8; A[o + 1] = y + 1000; A[o + 2] = len; B[o] = r; B[o + 1] = g; B[o + 2] = b; B[o + 3] = f
    }
    const nb = [1, -1, N, -N], ring = [1, -1, N, -N, N + 1, N - 1, -N + 1, -N - 1], skirt = cell * 10 + step * 2
    for (let z = 0; z < 128; z++) for (let x = 0; x < 128; x++) {
      const i = (z + 1) * N + x + 1, y = h[i], k = kind[i] << 3, r = rgb[i], g = rgb[NN + i], b = rgb[2 * NN + i]
      let hi = 0; if (kind[i] !== 1) for (const d of ring) if (h[i + d] > y) hi++
      quad(x, z, y, 0, r, g, b, k | Math.min(3, (hi + 1) >> 1) << 6)
      let wr = -1, wg = 0, wb = 0
      for (let f = 0; f < 4; f++) {
        const edge = f === 0 ? x === 127 : f === 1 ? x === 0 : f === 2 ? z === 127 : z === 0
        const len = Math.max(0, y - h[i + nb[f]]) + (edge ? skirt : 0)
        if (!len) continue
        if (wr < 0) {        // walls take the building's average colour, so facades are not streaky
          wr = r; wg = g; wb = b
          if (kind[i] === 2) { let c = 0; wr = wg = wb = 0; for (let v = Math.max(0, z - 3); v <= Math.min(129, z + 5); v += 2) for (let u = Math.max(0, x - 3); u <= Math.min(129, x + 5); u += 2) { const j = v * N + u; if (kind[j] !== 2 || Math.abs(h[j] - y) > 60) continue; c++; wr += rgb[j]; wg += rgb[NN + j]; wb += rgb[2 * NN + j] }
            if (c) { wr /= c; wg /= c; wb /= c } else { wr = r; wg = g; wb = b } }
        }
        quad(x, z, y, len, wr, wg, wb, k | f + 1)
      }
    }
    if (nf) {
      const o0 = 4 + NN * 6, f8 = new Uint8Array(buf, o0, nf * 8), at = (o: number) => f8[o] | f8[o + 1] << 8 | (f8[o + 2] | f8[o + 3] << 8) << 16
      const has = new Set<number>(); for (let o = 0; o < f8.length; o += 8) has.add(at(o))
      const c = cell * 10
      for (let o = 0; o < f8.length; o += 8) {
        const x = f8[o], z = f8[o + 1], yi = f8[o + 2] | f8[o + 3] << 8, y = (yi + 1) * c, q = (f: number, l: number) => quad(x, z, f === 5 ? y - c : y, l, f8[o + 4], f8[o + 5], f8[o + 6], 4 << 3 | f)
        const test = (dx: number, dy: number, dz: number) => { const X = x + dx, Z = z + dz, Y = yi + dy; return X < 0 || Z < 0 || X > 127 || Z > 127 || Y < 0 || !has.has(X | Z << 8 | Y << 16) }
        if (test(0, 1, 0)) q(0, 0); if (test(0, -1, 0)) q(5, 0)
        if (test(1, 0, 0)) q(1, c); if (test(-1, 0, 0)) q(2, c); if (test(0, 0, 1)) q(3, c); if (test(0, 0, -1)) q(4, c)
      }
    }
    const a = A.slice(0, n * 4), b = B.slice(0, n * 4), t = top.slice(), kd = kind.slice()
    ;(self as unknown as Worker).postMessage({ id, n, a, b, top: t, kind: kd }, [a.buffer, b.buffer, t.buffer, kd.buffer])
  } catch (err) { (self as unknown as Worker).postMessage({ id, err: String(err) }) }
}
