"""What the lidar and the photos say about one spot, for drawing a landmark model.

usage: survey.py NAME LAT LON [RADIUS] [TURN] [OUT]     writes OUT/NAME_survey.png and prints outlines by height
The picture: the aerial photo and a height map from above, then both elevations, all in the model's frame (a right, b down
or away; y up) with a grid every 10 m. Without TURN, the main direction of the walls is worked out and printed.
"""
import sys
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from geo import *
import fine, landmarks
def points(x, z, R):
    import laspy
    a, b, c, d = merc_bbox(x - R, z - R, 2 * R); N, q = fine.nodes()
    def rd(i): f = laspy.read(RAW / f"lidar/{N[i]}.laz"); X, Z, k = (np.asarray(f.x) - CMX) * K - x, (CMY - np.asarray(f.y)) * K - z, np.asarray(f.classification); o = (abs(X) < R) & (abs(Z) < R) & (k != 7) & (k != 18); return np.column_stack([X, np.asarray(f.z), Z])[o]
    with ThreadPoolExecutor(6) as ex: return np.concatenate(list(ex.map(rd, np.flatnonzero((q[:, 0] < c) & (q[:, 2] > a) & (q[:, 1] < d) & (q[:, 3] > b)))))
def photo(x, z, R):
    from PIL import Image
    n = int(4 * R); o = np.zeros((n, n, 3), np.uint8); X0, Z0 = SF["x0"], SF["z0"]
    for src in fine.SHOTS:
        for j in range(int(z - R - Z0) // 512, int(z + R - Z0) // 512 + 1):
            for i in range(int(x - R - X0) // 512, int(x + R - X0) // 512 + 1):
                f = RAW / f"{src}/{i}_{j}.jpg"
                if not f.exists(): continue
                a = np.asarray(Image.open(f).convert("RGB")); jj, ii = np.mgrid[:n, :n]; u, v = ((x - R - X0 - i * 512) * 2 + ii).astype(int), ((z - R - Z0 - j * 512) * 2 + jj).astype(int); k = (u >= 0) & (v >= 0) & (u < 1024) & (v < 1024) & (o.max(-1) == 0); o[k] = a[v[k], u[k]]
    return o
def main(name, lat, lon, R=60, turn=None, out="."):
    from PIL import Image, ImageDraw
    x, z = landmarks.world(lat, lon); P = points(x, z, R * 1.45); g = np.percentile(P[:, 1], 2)
    if turn is None:
        q = P[(P[:, 1] > g + 8) & (np.hypot(P[:, 0], P[:, 2]) < R * .6)][:, [0, 2]]; best = max((sum((np.histogram(q @ v, np.arange(-R, R, .5))[0].astype(float) ** 2).sum() for v in ((np.cos(t), np.sin(t)), (-np.sin(t), np.cos(t)))), t) for t in np.radians(np.arange(0, 90, .5))); turn = float(np.degrees(best[1]))
    t = np.radians(turn); u, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)]); Q = np.column_stack([P[:, [0, 2]] @ u, P[:, 1], P[:, [0, 2]] @ n]); Q = Q[(abs(Q[:, 0]) < R) & (abs(Q[:, 2]) < R)]
    print(f"{name}: at ({lat}, {lon}) turn {turn:.1f}, ground about {g:.1f}, top {np.percentile(Q[:, 1], 99.99):.1f}, {len(Q)} returns"); print("returns by height: y, count, a 2/50/98%, b 2/50/98% (walls show as many returns; within the radius, so neighbours count)")
    top = Q[:, 1].max(); step = max((top - g) / 28, 2)
    for y in np.arange(g + 2, top, step): k = (Q[:, 1] >= y) & (Q[:, 1] < y + step); print(f"  {y:6.1f} {k.sum():6d}", *(np.percentile(Q[k][:, i], [2, 50, 98]).round(1).tolist() for i in (0, 2))) if k.sum() > 20 else None
    s = min(900 / (2 * R), 12.); W = int(2 * R * s); img = Image.fromarray(photo(x, z, R * 1.45)).resize((int(2.9 * R * s),) * 2, Image.BICUBIC).rotate(turn, Image.BICUBIC); c = img.size[0] // 2; img = img.crop((c - W // 2, c - W // 2, c - W // 2 + W, c - W // 2 + W))
    h = np.full((W, W), -99.); i, j = ((Q[:, 2] + R) * s).astype(int).clip(0, W - 1), ((Q[:, 0] + R) * s).astype(int).clip(0, W - 1); w = max(int(s * .5), 1)
    for e in range(w):
        for f in range(w): np.maximum.at(h, (np.minimum(i + e, W - 1), np.minimum(j + f, W - 1)), Q[:, 1])
    v = np.clip((h - g) / (top - g), 0, 1); hm = np.stack([255 * np.clip(1.5 - abs(4 * v - k), 0, 1) for k in (3, 2, 1)], -1).astype(np.uint8); H = int((top - g + 10) * s); H, sy = (H, s) if H < 1500 else (1500, 1500 / (top - g + 10)); el = []
    for a in (0, 2): e = np.full((H, W, 3), 255, np.uint8); e[(H - 1 - (Q[:, 1] - g + 2) * sy).astype(int).clip(0, H - 1), ((Q[:, a] + R) * s).astype(int).clip(0, W - 1)] = (30, 40, 70); el.append(Image.fromarray(e))
    I = Image.new("RGB", (2 * W + 10, W + H + 10), (255, 255, 255)); I.paste(img, (0, 0)); I.paste(Image.fromarray(hm), (W + 10, 0)); I.paste(el[0], (0, W + 10)); I.paste(el[1], (W + 10, W + 10)); d = ImageDraw.Draw(I)
    for ox, oy, hh in ((0, 0, W), (W + 10, 0, W), (0, W + 10, H), (W + 10, W + 10, H)):
        for m in range(-int(R // 10) * 10, int(R) + 1, 10): q = ox + (m + R) * s; d.line([(q, oy), (q, oy + hh)], fill=(255, 120, 120) if m % 50 == 0 else (225, 190, 190)); d.text((q + 1, oy + 1), str(m), fill=(200, 0, 0))
        for m in range(-int(R // 10) * 10, int(R) + 1, 10) if hh == W else range(0, int(top) + 10, 10):
            q = oy + (m + R) * s if hh == W else oy + hh - 1 - (m - g + 2) * sy
            if oy <= q <= oy + hh: d.line([(ox, q), (ox + W, q)], fill=(255, 120, 120) if m % 50 == 0 else (225, 190, 190)); d.text((ox + 1, q - 10), str(m), fill=(200, 0, 0))
    I.thumbnail((1900, 2400)); I.save(f"{out}/{name}_survey.png"); print(f"{out}/{name}_survey.png")
if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3: sys.exit(__doc__)
    main(a[0], float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 60, None if len(a) < 5 or a[4] == "auto" else float(a[4]), a[5] if len(a) > 5 else ".")
