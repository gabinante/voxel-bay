"""Smooth roads and open bridges for a window of 1 m grids.

fix(top, ground, kind, fl, rgb, x0, z0) takes and returns the arrays (heights int16 dm, x0/z0 the world position of
cell 0,0) plus an info dict. It levels ground roads where the bare earth jumps along them, and turns bridges over land
from solid columns into deck voxels in fl with the ground open below.
Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT (profile smoothing along each way).
"""
import time
from pathlib import Path
import numpy as np, shapely
from scipy import ndimage as ndi
from geo import *
# class: half width (m) of the carriageway, and the most a bridge deck may reach from its centre line
W = dict(motorway=(8, 15), trunk=(8, 14), primary=(7, 13), secondary=(6.5, 12), tertiary=(5.5, 10), residential=(4.5, 8), unclassified=(4.5, 8), living_street=(4, 7), service=(2.5, 6), link=(4, 9), rail=(2.5, 6), foot=(1.5, 3.5))
OPEN = 35                                  # dm of clearance below which a deck stays solid
_net = None
def network():
    """Every drivable road and railway, and the bridges of paths: (tree, geometries, classes, flags, levels, names)."""
    global _net
    if _net is None:
        import duckdb
        r = duckdb.sql(f"""select name, subtype, class, flags, rail_flags, levels, wkb from '{RAW}/streets.parquet' where (subtype = 'rail' and class not in ('unknown', 'funicular'))
          or class in ('motorway','trunk','primary','secondary','tertiary','residential','unclassified','living_street','service')
          or (class in ('footway','path','cycleway','pedestrian','steps','track') and flags::varchar like '%is_bridge%')""").fetchall()
        g = shapely.from_wkb([bytes(a[6]) for a in r]); c, i = shapely.get_coordinates(g, return_index=True)
        c = np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K]); g = shapely.linestrings(c, indices=i)
        import landmarks                        # the big bridges have models of their own
        for m in landmarks.load():
            if len(m["region"]): j = shapely.STRtree(g).query(a := shapely.polygons(m["region"]), predicate="intersects"); g[j] = shapely.difference(g[j], a)
        many = [(h, b) for a, b in zip(g, r) for h in shapely.get_parts(a) if shapely.get_type_id(h) == 1]; g, r = np.array([h for h, _ in many]), [b for _, b in many]
        cls = ["rail" if a[1] == "rail" else a[2] if a[2] in W else "foot" for a in r]
        _net = shapely.STRtree(g), g, cls, [(a[3] or []) + (a[4] or []) for a in r], [a[5] or [] for a in r], [a[0] for a in r]
    return _net
def spread(s, rules, key, want=None):
    """Values of linear-referenced rules at the 0-1 positions s."""
    o = np.zeros(len(s), np.int8)
    for q in rules:
        v = q[key] if want is None else any(w in q[key] for w in want)
        if v: a, b = q["between"] or (0, 1); o[(s >= a) & (s <= b)] = v
    return o
def ways(x0, z0, n):
    """Ways of the window joined end to end into chains and sampled every metre."""
    tree, G, cls, flags, levels, names = network(); out = []; ends = {}
    for q in tree.query(shapely.box(x0, z0, x0 + n, z0 + n), predicate="intersects"):
        L = G[q].length; m = max(2, int(round(L)) + 1); s = np.linspace(0, 1, m); p = shapely.get_coordinates(shapely.line_interpolate_point(G[q], s * L)); c = cls[q]
        if c in ("motorway", "trunk", "primary", "secondary", "tertiary") and spread(s, flags[q], "values", ("is_link",)).any(): c = "link"
        br = spread(s, flags[q], "values", ("is_bridge",)); lv = spread(s, levels[q], "value"); skip = spread(s, flags[q], "values", ("is_tunnel", "is_covered", "is_indoor", "is_under_construction", "is_abandoned")) | (lv < 0)
        out.append(dict(p=p, br=br, lv=np.where((br > 0) & (lv == 0), 1, lv), skip=skip, c=c, q=q, tagged=len(levels[q]) > 0)); k = len(out) - 1
        for e, a in ((0, p[0] - p[min(5, m - 1)]), (1, p[-1] - p[max(-6, -m)])): ends.setdefault((round(p[-e][0], 1), round(p[-e][1], 1), c == "rail"), []).append((k, e, a / max(np.hypot(*a), 1e-6)))
    link = {}
    for E in ends.values():
        c = sorted((float(a[2] @ b[2]) + .1 * (out[a[0]]["c"] != out[b[0]]["c"]), a[0], a[1], b[0], b[1]) for i, a in enumerate(E) for b in E[i + 1:] if a[0] != b[0])
        for d, a, ea, b, eb in c:
            if d < -.7 and (a, ea) not in link and (b, eb) not in link: link[a, ea] = (b, eb); link[b, eb] = (a, ea)
    seen = set(); P = {k: [] for k in ("p", "br", "lv", "skip", "hw", "dw", "id", "q", "tagged")}; cid = 0
    for k0 in range(len(out)):
        if k0 in seen: continue
        k, e = k0, 0; been = {k0}                    # walk back to the start of the chain
        while (k, e) in link and link[k, e][0] not in been: k, e = link[k, e]; e = 1 - e; been.add(k)
        cid += 1
        while True:
            seen.add(k); w = out[k]; f = slice(None, None, -1 if e else 1); m = len(w["p"])
            for a in ("p", "br", "lv", "skip"): P[a].append(w[a][f])
            for a, v in (("hw", W[w["c"]][0]), ("dw", W[w["c"]][1]), ("id", cid), ("q", w["q"]), ("tagged", w["tagged"])): P[a].append(np.full(m, v))
            nx = link.get((k, 1 - e))
            if nx is None or nx[0] in seen: break
            k, e = nx
    if not cid: return None
    P = {k: np.concatenate(v) for k, v in P.items()}; i, j = np.floor(P["p"][:, 0] - x0).astype(int), np.floor(P["p"][:, 1] - z0).astype(int); ok = (i >= 0) & (j >= 0) & (i < n) & (j < n)
    d = np.r_[9, np.hypot(*np.diff(P["p"], axis=0).T)]; dup = (d < .05) & (np.r_[-1, P["id"][:-1]] == P["id"]); P["id"] = np.cumsum(np.r_[True, (np.diff(P["id"]) != 0) | (np.diff(ok.astype(int)) == 1)])
    ok &= ~dup; P = {k: v[ok] for k, v in P.items()}; P["p"] = P["p"] - [x0, z0]
    st = np.flatnonzero(np.r_[True, np.diff(P["id"]) != 0]); P["runs"] = list(zip(st.tolist(), np.r_[st[1:], len(P["id"])].tolist()))
    T = np.zeros_like(P["p"])
    for a, b in P["runs"]:
        if b - a > 1: T[a:b] = np.gradient(P["p"][a:b], axis=0)
    P["t"] = T / np.maximum(np.hypot(*T.T), 1e-6)[:, None]; return P
def cells(P, s, off, n, along=0.):
    """Flat grid index of the points off metres to the side of samples s."""
    p, t = P["p"][s], P["t"][s]; x = p[:, 0] + t[:, 0] * along - t[:, 1] * off; z = p[:, 1] + t[:, 1] * along + t[:, 0] * off
    return np.clip(z.astype(np.int64), 0, n - 1) * n + np.clip(x.astype(np.int64), 0, n - 1)
def across(P, s, a, n, k, frac):
    return np.stack([a[cells(P, s, f * P["hw"][s], n)] for f in np.linspace(-frac, frac, k)], 1)
def swath(P, s, width, n):
    """All cells within width of samples s: (sample, distance from the centre line, cell)."""
    if not len(s): return s, np.zeros(0, np.float32), s
    I, B, C = [], [], []
    for b in np.arange(0, width.max() + .1, .5):
        m = s[width >= b]
        for sg in (1, -1) if b else (1,):
            for al in (0, .5): I.append(m); B.append(np.full(len(m), b, np.float32)); C.append(cells(P, m, sg * b, n, al))
    return np.concatenate(I), np.concatenate(B), np.concatenate(C)
def runs(m):
    d = np.diff(np.r_[0, m.astype(np.int8), 0]); return zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist())
med = lambda h, w: ndi.median_filter(h, min(w, len(h)), mode="nearest")
def smooth(h):
    """Knock down what stands on a road (up to about 30 m long), then smooth it."""
    for w in (61, 31, 15): m = med(h, w); h = np.where(h > m + 6, m, h)
    return ndi.uniform_filter1d(med(h, 25), min(15, len(h)), mode="nearest")
def fix(top, ground, kind, fl, rgb, x0, z0, piers=True, debug=None):
    """info: solid = (top, kind, rgb) with the decks still solid, for levels 3 and up, where a one-voxel deck would be a
    16 m slab; land = first row of fl that is a deck over land; lower / left = stacked decks inferred / left out."""
    n = top.shape[0]; P = ways(x0, z0, n); info = dict(decks=0, opened=0, moved=0, flat=0, piers=0, lower=[], left=[], land=len(fl), solid=(top, kind, rgb))
    if P is None: return top, ground, kind, fl, rgb, info
    top, ground, kind, rgb = top.copy(), ground.copy(), kind.copy(), rgb.copy(); T, G, KI, C = top.ravel(), ground.ravel(), kind.ravel(), rgb.reshape(-1, 3); N = len(P["id"]); al = np.arange(N); names = _net[5]
    br = (P["br"] > 0) & (P["skip"] == 0); road = (P["dw"] != W["rail"][1]) & (P["dw"] != W["foot"][1]) & (P["skip"] == 0)
    # --- height along every bridge, seen from above
    gm = np.median(across(P, al, G, n, 7, .75), 1).astype(np.float32); h = gm.copy(); share = np.zeros(N, np.float32); wet = np.zeros(N, bool); nb = np.flatnonzero(ndi.binary_dilation(br, iterations=30))
    tv, gv, kv = (across(P, nb, a, n, 7, .75) for a in (T.astype(np.float32), G.astype(np.float32), KI)); up = tv > gv + 20; share[nb] = up.mean(1); wet[nb] = (kv == 1).mean(1) > .5
    q = np.sort(np.where(up, tv, 1e9), 1); hi = q[np.arange(len(nb)), (up.sum(1) * .3).astype(int)]; h[nb] = np.where(up.mean(1) > .4, hi, np.median(tv, 1)); raw = h.copy()
    for a, b in P["runs"]:                          # maps often end a bridge short of where the ground meets it
        for i, j in list(runs(br[a:b])):
            for k, d in ((a + i - 1, -1), (a + j, 1)):
                last = h[k - d]
                for _ in range(30):
                    if not (a <= k < b) or br[k] or P["skip"][k] or share[k] < .7 or h[k] - gm[k] < 25 or abs(h[k] - last) > 6: break
                    br[k] = True; P["lv"][k] = P["lv"][k - d]; last = h[k]; k += d
    br &= ~wet; B = np.flatnonzero(br); deck = np.zeros(n * n, bool); H = np.zeros(n * n, np.float32); low = []; hid = np.zeros(N, bool)
    if len(B):
        lev = np.zeros(n * n, np.int8); i, b, c = swath(P, B, P["hw"][B], n); np.maximum.at(lev, c, P["lv"][i].astype(np.int8)); hid[B] = (across(P, B, lev, n, 5, .6) > P["lv"][B][:, None]).mean(1) > .5
        for a, b in P["runs"]:
            if not br[a:b].any(): continue
            for i, j in runs(br[a:b]):
                i, j = i + a, j + a; i0, j0 = i, j  # with the road either side, as far as it runs on without a jump
                while i0 > max(a, i - 40) and not wet[i0 - 1] and abs(h[i0 - 1] - h[i0]) < 8: i0 -= 1
                while j0 < min(b, j + 40) and not wet[j0] and abs(h[j0] - h[j0 - 1]) < 8: j0 += 1
                r = raw[i0:j0]; hd = hid[i0:j0].copy(); s = r.copy()
                for w in (61, 31): m = med(s, w); s = np.where(s > m + 6, m, s)
                spike = (r > s + 25) & br[i0:j0] & ~hd; hd |= spike; hd = ndi.binary_dilation(hd, iterations=2) if hd.any() else hd
                s = r.copy(); lost = np.zeros(len(r), bool)
                for u, v in list(runs(hd)):
                    if v - u < 3: continue
                    if spike[u:v].mean() > .5 and u >= 2 and v <= len(r) - 2: s[u:v] = np.linspace(np.median(r[max(0, u - 5):u]), np.median(r[v:v + 5]), v - u); hd[u:v] = False; continue      # a gantry, a tower or a cable, not a deck
                    k = i0 + (u + v) // 2; where = dict(name=names[P["q"][k]] or "ramp", m=v - u, at=[round(float(P["p"][k, 0] + x0)), round(float(P["p"][k, 1] + z0))])
                    if u < 2 or v > len(r) - 2: lost[u:v] = True; info["left"].append(dict(where, why="hidden to its end")); continue
                    e0, e1 = np.median(r[max(0, u - 5):u]), np.median(r[v:v + 5]); s[u:v] = np.linspace(e0, e1, v - u); gap = np.median(r[u:v] - s[u:v]); clear = np.median(s[u:v] - gm[i0 + u:i0 + v])
                    if gap < 45: s[u:v] = r[u:v]; hd[u:v] = False; continue           # one deck, whatever the map says
                    if clear < OPEN: continue
                    why = "too long" if v - u > 300 else "ends too far apart in height" if abs(e1 - e0) > .8 * (v - u) + 10 else "no level in the map" if not P["tagged"][i0 + u:i0 + v].any() else None
                    if why: lost[u:v] = True; info["left"].append(dict(where, why=why))
                    else: info["lower"].append(dict(where, h=round(float(np.mean([e0, e1])) / 10), under=round(float(gap) / 10))); low.append(np.arange(i0 + u, i0 + v))
                s = smooth(s); steep = ndi.uniform_filter1d((np.abs(np.gradient(s)) > 1.8).astype(np.float32), 25, mode='nearest') > .5 if len(s) > 1 else lost; lost |= steep      # the way runs under a cable
                w = slice(i - i0, j - i0); h[i:j] = s[w]; hid[i:j] = hd[w] | lost[w]
        # --- which cells are deck: the way whose height fits the surface best
        V = B[~hid[B]]; i, b, c = swath(P, V, P["dw"][V], n); d = np.abs(T[c] - h[i]); core = b <= .8 * P["hw"][i]; ok = (d < 16) & ((KI[c] != 2) | core); cost = np.full(n * n, 1e9, np.float32); v = d + b * .5; np.minimum.at(cost, c[ok], v[ok])
        m = ok.copy(); m[ok] = v[ok] <= cost[c[ok]]; H[c[m]] = h[i[m]]; hard = cost < 1e9
        m = core & ~hard[c] & (KI[c] != 2) & (h[i] > G[c] + OPEN); tall = m & (T[c] > h[i]); o = np.argsort(-b[m], kind="stable"); H[c[m][o]] = h[i[m][o]]; soft = np.zeros(n * n, bool); soft[c[tall]] = True; gap = np.zeros(n * n, bool); gap[c[m & ~tall]] = True
        sq = np.ones((5, 5), bool); far = ~core & ~hard[c] & (KI[c] != 2) & (T[c] > h[i] + 150); X = np.zeros(n * n, bool); X[c[far]] = True; lab, k = ndi.label(X.reshape(n, n), np.ones((3, 3))); lab = lab.ravel()
        long = np.bincount(lab, minlength=k + 1) >= 80; long[0] = False; far &= long[lab[c]]; o = np.argsort(-b[far], kind="stable"); H[c[far][o]] = h[i[far][o]]; soft[c[far]] = True      # suspension cables beside the lanes
        X = soft & (T > H + 45); wide = (ndi.binary_dilation(ndi.binary_opening(X.reshape(n, n), sq), iterations=2)).ravel() & X; soft &= ~wide; cable = np.flatnonzero(X & ~wide & ((KI == 4) | (long[lab])) & (T > H + 100)); ct = T[cable].copy(); deck = hard | soft; deck |= gap & ndi.binary_closing(deck.reshape(n, n), sq).ravel()
        dist, near = ndi.distance_transform_edt(~deck.reshape(n, n), return_indices=True); near = (near[0].astype(np.int64) * n + near[1]).ravel(); dist = dist.ravel()
        g = np.flatnonzero((dist > 0) & (dist <= 8) & ~wide); hn = H[near[g]]; tg = T[g].astype(np.float32); add = (np.abs(tg - hn) < 10) & (tg - G[g] >= 25) & (KI[g] != 2) & ((KI[g] != 3) | (dist[g] <= 3)); H[g[add]] = hn[add]; deck[g[add]] = True; hard[g[add]] = True
        D = deck.reshape(n, n); f = np.flatnonzero((ndi.binary_closing(D, sq) & ~D).ravel() & ~wide & (KI != 2) & (KI != 1)); f = f[(dist[f] <= 8) & (T[f] > H[near[f]] - 60)]; H[f] = H[near[f]]; deck[f] = True
        # smooth the surface itself about the profile, so a banked curve stays banked and cars go
        r = np.where(hard, np.clip(T - H, -16, 16), 0).astype(np.float32).reshape(n, n); r = ndi.minimum_filter(np.where(hard.reshape(n, n), r, 99), 5); r = ndi.maximum_filter(np.where(r > 90, -99, r), 5); hm = hard.reshape(n, n) & (r > -90)
        a, w = ndi.gaussian_filter(np.where(hm, r, 0), 2.5), ndi.gaussian_filter(hm.astype(np.float32), 2.5); H += np.where(deck, (a / np.maximum(w, .02)).ravel(), 0)
        # bare earth that is really the deck, between two stretches where it is not
        for a, b in P["runs"]:
            if not br[a:b].any(): continue
            for i, j in runs(br[a:b] & (h[a:b] - gm[a:b] < 25)):
                i, j = i + a, j + a
                if i - a < 3 or b - j < 3 or not (br[i - 3] and br[j + 2]) or h[i - 3] - gm[i - 3] < OPEN or h[j + 2] - gm[j + 2] < OPEN or j - i > 60: continue
                s = np.arange(i, j); k, _, c = swath(P, s, P["dw"][s], n); c = c[deck[c]] if len(c) else c; G[c] = np.minimum(G[c], min(gm[i - 3], gm[j + 2]))
    # --- the ground under the roads
    Rr = np.flatnonzero(road & ~br & ~wet); tgt = gm.copy(); wt = np.zeros(N, np.float32); mid = G[cells(P, al, 0., n)].astype(np.float32); use = road & ~br & ~wet; ids = np.cumsum(np.r_[True, (np.diff(P["id"]) != 0) | (np.diff(use.astype(int)) != 0)])
    st = np.flatnonzero(np.r_[True, np.diff(ids) != 0]); en = np.r_[st[1:], N]
    for a, b in zip(st.tolist(), en.tolist()):
        if not use[a] or b - a < 4: continue
        r = gm[a:b]; light = ndi.uniform_filter1d(med(r, 5), min(7, b - a), mode="nearest"); j = (np.abs(np.diff(mid[a:b])) >= 15) | (np.abs(np.diff(r)) >= 12); tgt[a:b] = light
        if not j.any(): continue
        s = smooth(r); far = np.abs(s - r) >= 10; far[:-1] |= j; far[1:] |= j; J = np.zeros(b - a, bool); J[:-1] |= j; J[1:] |= j; k = ndi.distance_transform_edt(~J); far &= k <= 40
        w = np.clip((16 - ndi.distance_transform_edt(~far)) / 8, 0, 1); wt[a:b] = w; tgt[a:b] = w * s + (1 - w) * light
    own = np.full(n * n, -1, np.int32); lat = np.full(n * n, 99, np.float32); i, b, c = swath(P, Rr, P["hw"][Rr], n); o = np.argsort(-b, kind="stable"); own[c[o]] = i[o]; lat[c[o]] = b[o]
    c = np.flatnonzero((own >= 0) & (KI != 1) & (KI != 2) & (KI != 5)); i = own[c]; t = tgt[i]; e = np.abs(t - G[c]); inner = lat[c] <= .6 * P["hw"][i]; new = np.where(e < 8, t, np.where(inner | (e < 20), wt[i] * t + (1 - wt[i]) * G[c], G[c]))
    under = deck[c]; new = np.where(under, np.minimum(new, np.maximum(G[c], H[c] - 45)), new); new = np.round(new).astype(np.int16); old = G[c].copy(); G[c] = new; info["moved"] = int((np.abs(new - old) >= 10).sum())
    big = ndi.binary_opening(((KI == 4) & ~deck & (T - G >= 45)).reshape(n, n), np.ones((7, 7), bool)).ravel()       # gantries, wires and trucks go; something wide stays
    c, i, new, old = (a[~under] for a in (c, i, new, old)); up = T[c] - old; k = KI[c]; flat = (k == 0) | ((k == 4) & ((up < 50) | ~big[c])) | ((k == 3) & (up < 35) & (lat[c] <= .7 * P["hw"][i])); T[c] = np.where(flat, new, new + np.maximum(up, 0)); KI[c[flat]] = 0; info["flat"] = int((flat & (up >= 10)).sum())
    if not len(B): info["solid"] = (top, kind, rgb); return top, ground, kind, fl, rgb, info
    # --- open the decks
    D = np.flatnonzero(deck & (H > G)); T[D] = np.round(H[D]); KI[D] = np.where(H[D] - G[D] > 20, 4, 0); o = H[D] - G[D] >= OPEN; op = D[o]; info["decks"] = len(D)
    dist, near = ndi.distance_transform_edt(~deck.reshape(n, n), return_indices=True); g = np.flatnonzero((dist.ravel() > 0) & (dist.ravel() <= 2.3)); near = near[0].ravel()[g].astype(np.int64) * n + near[1].ravel()[g]
    isop = np.zeros(n * n, bool); isop[op] = True; hn = H[near]; rim = g[isop[near] & ~wide[g] & (KI[g] != 2) & (KI[g] != 1) & (T[g] - G[g] >= 15) & (T[g] < hn + 60) & ((KI[g] != 3) | (T[g] > hn - 25))]
    info["solid"] = (top.copy(), kind.copy(), rgb.copy()); info["opened"] = len(op); iy = np.round(H[op] / 10).astype(np.int64) - 1; edge = (ndi.binary_erosion(isop.reshape(n, n), np.ones((3, 3), bool)) == 0).ravel()[op]
    rows = [np.column_stack([op % n, iy, op // n, C[op]]), np.column_stack([op[edge] % n, iy[edge] - 1, op[edge] // n, (C[op[edge]] * .8).astype(np.int64)])]
    k = isop[cable]; c = cable[k]; rows.append(np.column_stack([c % n, ct[k] // 10, c // n, C[c]]))      # a cable keeps its top voxel
    clr = np.concatenate([op, rim]); T[clr] = G[clr]; KI[clr] = 0
    # colour under the deck, from the open ground around it
    q = 8; open_ = (KI == 0); open_[clr] = False; open_ = open_.reshape(n, n); w = open_.reshape(n // q, q, n // q, q).sum((1, 3)).astype(np.float32); ws = ndi.gaussian_filter(w, 3) + 1e-6; y, x = np.divmod(clr, n)
    for a in range(3): s = ndi.gaussian_filter((rgb[..., a] * open_).reshape(n // q, q, n // q, q).sum((1, 3)).astype(np.float32), 3) / ws; C[clr, a] = np.clip(ndi.map_coordinates(s, [(y + .5) / q - .5, (x + .5) / q - .5], order=1, mode="nearest") * .85, 30, 255)
    busy = own >= 0; Q = np.flatnonzero(~br); i, b, c = swath(P, Q, P["hw"][Q] + 1, n); busy[c] = True
    for s in low:                                   # a deck hidden under another
        i, b, c = swath(P, s, P["hw"][s], n); o = np.argsort(-b, kind="stable"); L = np.full(n * n, np.nan, np.float32); L[c[o]] = h[i[o]]; c = np.unique(c); c = c[isop[c] & (H[c] - L[c] >= 40) & (L[c] - G[c] >= OPEN)]; busy[c] = True
        e = cells(P, np.r_[max(s[0] - 6, 0):s[0], s[-1] + 1:min(s[-1] + 7, N)], 0., n); col = np.median(C[e], 0) if len(e) else 120
        rows.append(np.column_stack([c % n, np.round(L[c] / 10).astype(np.int64) - 1, c // n, np.full((len(c), 3), col)]))
    if piers:                                       # not measured: a pair of columns every 30 m, off the roads and rails below
        for a, b in P["runs"]:
            for i, j in runs(br[a:b] & ~hid[a:b]):
                if j - i < 40: continue
                s = np.arange(a + i + 15, a + j - 12, 30)
                if P["hw"][s[0]] < 2: continue
                for off in (-4.5, 4.5) if P["hw"][s[0]] >= 6 else (0.,):
                    y, x = np.divmod(cells(P, s, off, n), n); y, x = y & ~1, x & ~1; c = np.stack([y * n + x, y * n + x + 1, y * n + n + x, y * n + n + x + 1], 1); ok = (isop[c] & ~busy[c] & (KI[c] == 0) & (H[c] - G[c] >= 45) & (np.abs(H[c] - h[s][:, None]) < 15)).all(1); c = c[ok].ravel()
                    T[c] = np.round(H[c] / 10) * 10 - 10; KI[c] = 4; C[c] = (150, 147, 140); busy[c] = True; info["piers"] += int(ok.sum())
    fl = np.concatenate([fl.reshape(-1, 6)] + rows).astype(np.int32); fl[:, 1] = np.maximum(fl[:, 1], 0)
    if debug is not None: debug.update(P=P, br=br, hid=hid, h=h, gm=gm, deck=deck, H=H, road=road, wet=wet)
    return top, ground, kind, fl, rgb, info
# Bay crossings the block surveys miss. Deck heights come from older USGS surveys, listed newest first (tile numbers).
# hw: half width of one direction's deck; bent, high: pier spacing (m), and where the deck is over 8 m up. San Mateo's high-rise west of its trestle was never flown: "model" is
# (first m, crest m, last m along the way, deck height at the crest, at the end): published 134.5 ft clearance + 1.8 m
# mean high water + an assumed 4.6 m girder; the crest is midway between the main-span fenders in the aerial photo.
OLD = "https://rockyweb.usgs.gov/vdelivery/Datasets/Staged/Elevation/LPC/Projects/legacy/{0}/LAZ/USGS_LPC_{0}_{1:06d}.laz"
SPANS = {
 "San Mateo - Hayward Bridge": dict(hw=8, bent=9, high=89, main=229, model=(880, 1757, 3230, 47.4, 5.3), src=[("CA_SANFRANBAY_2004", (5,)), ("CA_ALAMEDACO_2006", (586, 587, 614, 616, 644, 646))]),
 "Dumbarton Bridge": dict(hw=8, bent=60, main=104, src=[("CA_ALAMEDACO_2006", (893, 924))]),
 "Richmond-San Rafael Bridge": dict(hw=6, bent=100, main=326, src=[("ARRA_CA_GOLDENGATE_2010", (888, 924, 957, 991)), ("CA_CONTRACOSTACO_2007", (2145,)), ("CA_SANFRANBAYFEMA_2004", (2, 26, 129, 254, 284, 1498))]),
 "Antioch Bridge": dict(hw=3, bent=70, main=140, src=[("CA_DELTA_2007", (959, 1004, 1044))]),
 "Benicia-Martinez Bridge": dict(hw=8, bent=160, main=0, src=[("ARRA_CA_SANFRANCOAST_2010", (550,))])}
def unproject(x, y):
    """State Plane California 3 (US feet) or UTM 10 north (metres), NAD83, to world x, z."""
    a, f = 6378137., 1 / 298.257222101; e2 = 2 * f - f * f; e = math.sqrt(e2); r = math.radians
    if x.max() > 1e6:
        ft = 1200 / 3937; m = lambda p: math.cos(p) / math.sqrt(1 - e2 * math.sin(p) ** 2); t = lambda p: math.tan(math.pi / 4 - p / 2) / ((1 - e * math.sin(p)) / (1 + e * math.sin(p))) ** (e / 2)
        p1, p2, p0 = r(37 + 4 / 60), r(38 + 26 / 60), r(36.5); n = math.log(m(p1) / m(p2)) / math.log(t(p1) / t(p2)); F = m(p1) / (n * t(p1) ** n); r0 = a * F * t(p0) ** n
        X, Y = x * ft - 2e6, r0 - (y * ft - 5e5); T = (np.hypot(X, Y) / (a * F)) ** (1 / n); lon = np.arctan2(X, Y) / n + r(-120.5); lat = np.pi / 2 - 2 * np.arctan(T)
        for _ in range(5): q = e * np.sin(lat); lat = np.pi / 2 - 2 * np.arctan(T * ((1 - q) / (1 + q)) ** (e / 2))
    else:
        k0 = .9996; M = y / k0; mu = M / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64)); e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2)); ep = e2 / (1 - e2)
        p = mu + (1.5 * e1 - 27 * e1 ** 3 / 32) * np.sin(2 * mu) + (21 * e1 ** 2 / 16) * np.sin(4 * mu) + 151 * e1 ** 3 / 96 * np.sin(6 * mu); c, t = ep * np.cos(p) ** 2, np.tan(p) ** 2; n = a / np.sqrt(1 - e2 * np.sin(p) ** 2); R = n * (1 - e2) / (1 - e2 * np.sin(p) ** 2); d = (x - 5e5) / (n * k0)
        lat = p - n * np.tan(p) / R * (d ** 2 / 2 - (5 + 3 * t + 10 * c - 4 * c ** 2 - 9 * ep) * d ** 4 / 24); lon = r(-123) + (d - (1 + 2 * t + c) * d ** 3 / 6 + (5 - 2 * c + 28 * t) * d ** 5 / 120) / np.cos(p)
    return (lon * a - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + lat / 2)) * a) * K
def fetch(cache=None):
    """Download the older tiles one by one and keep only the points along the bridges: data/raw/bridge_points.npz."""
    import io, urllib.request, laspy, pathlib
    def get(u):
        for wait in (60, 120, 300, 600, 0):         # the server answers 429 when asked too often
            try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; live-map)"}), timeout=300).read()
            except OSError:
                if not wait: raise
                time.sleep(wait)
    _, G, _, _, _, names = network(); out = []
    for b, (name, B) in enumerate(SPANS.items()):
        area = shapely.union_all([g for g, q in zip(G, names) if q == name]).buffer(14); shapely.prepare(area); x0, z0, x1, z1 = area.bounds
        for j, (survey, tiles) in enumerate(B["src"]):
            for t in tiles:
                u = OLD.format(survey, t); f = cache and pathlib.Path(cache) / survey / u.rsplit("/", 1)[1]; p = laspy.read(f if f and f.exists() else io.BytesIO(get(u)))
                x, y, h = (np.asarray(getattr(p, a)) for a in "xyz"); foot = x.max() > 1e6; x, z = unproject(x, y); h = h * (.3048006 if foot else 1); i = np.flatnonzero((x > x0) & (x < x1) & (z > z0) & (z < z1) & (h > 3.5) & (h < 160)); i = i[shapely.contains_xy(area, x[i], z[i])]
                out.append(np.column_stack([x[i], z[i], h[i], np.full(len(i), b), np.full(len(i), j)])); print(name, survey, t, len(i), flush=True)
    a = np.concatenate(out); np.savez_compressed(RAW / "bridge_points.npz", p=a.astype(np.float32))
_spans = None
def spans():
    """Each bridge way's points, headings and deck heights every metre: [(name, half width, xy, heading, height, source)], source 1 measured, 2 modelled."""
    global _spans
    if _spans is not None: return _spans
    _spans = []; f = RAW / "bridge_points.npz"
    if not f.exists(): return _spans
    A = np.load(f)["p"].astype(np.float64); _, G, cls, _, levels, names = network()
    for b, (name, B) in enumerate(SPANS.items()):
        ids = [i for i, q in enumerate(names) if q == name and cls[i] in ("motorway", "trunk")]; ids.sort(key=lambda i: -max([v["value"] for v in levels[i]] or [0])); a = A[A[:, 3] == b]; q = shapely.points(a[:, 0], a[:, 1]); first = None
        for i in ids:
            g = G[i]; g = shapely.reverse(g) if name.startswith("San") and g.coords[0][1] < g.coords[-1][1] else g; n = int(g.length); s = np.arange(n) + .5; P = shapely.get_coordinates(shapely.line_interpolate_point(g, s)); m = shapely.dwithin(g, q, B["hw"]); u, h, j = shapely.line_locate_point(g, q[m]), a[m, 2], a[m, 4]
            z = np.full(n // 5 + 1, np.nan); k = (u // 5).astype(int); o = np.argsort(k, kind="stable"); k, h, j = k[o], h[o], j[o]; st = np.searchsorted(k, np.arange(len(z) + 1))
            for c in range(len(z)):                 # the fullest metre of height is the deck: not the truss over it, nor the lower deck
                v, w = h[st[max(c - 1, 0)]:st[min(c + 2, len(z))]], j[st[max(c - 1, 0)]:st[min(c + 2, len(z))]]
                if len(v): v = v[w == w.min()] if (w == w.min()).sum() >= 8 else v
                if len(v) >= 6: H = np.convolve(np.bincount((v * 2).astype(int), minlength=330), [1, 1, 1], "same"); p = (H.argmax() + .5) / 2; z[c] = np.median(v[np.abs(v - p) < 1.2])
            ok = np.isfinite(z)
            if ok.sum() < 8: continue
            r = ndi.median_filter(z[ok], 15, mode="nearest"); good = np.abs(z[ok] - r) < 1.5; x = (np.flatnonzero(ok)[good] + .5) * 5; r = r[good]; lab = np.cumsum(np.r_[True, np.diff(x) > 40]); keep = np.bincount(lab)[lab] >= 8; x, r = x[keep], r[keep]
            if len(x) < 8: continue
            H = np.interp(s, x, r)
            for e in np.flatnonzero(np.diff(x) > 300):      # across a long gap carry on the grades from both sides until they meet
                l, w = x > x[e] - 150, x < x[e + 1] + 150; l &= x <= x[e]; w &= x >= x[e + 1]; a1, b1 = np.polyfit(x[l], r[l], 1); a2, b2 = np.polyfit(x[w], r[w], 1); j = (s > x[e]) & (s < x[e + 1]); H[j] = np.minimum(a1 * s[j] + b1, a2 * s[j] + b2)
            H[(s < x[0] - 20) | (s > x[-1] + 20)] = np.nan; near = np.abs(s[:, None] - x[np.clip(np.searchsorted(x, s)[:, None] + [-1, 0], 0, len(x) - 1)]).min(1); src = np.where(near < 40, 1, 2)
            if "model" in B:                        # a crest between two even grades
                s0, sc, s1, top, end = B["model"]; j = x < s0; g1, z0 = np.polyfit(x[j][-60:], r[j][-60:], 1); z0 += g1 * s0; D = sc - s0; c = g1 ** 2 / (4 * max(z0 - top + g1 * D, .5)); d1 = s1 - sc; g2 = 2 * c * (d1 - math.sqrt(max(d1 ** 2 - (top - end) / c, 0)))
                d = s - sc; e = np.where(d < 0, np.where(-d < g1 / 2 / c, top - c * d ** 2, top + g1 ** 2 / 4 / c + g1 * d), np.where(d < g2 / 2 / c, top - c * d ** 2, top + g2 ** 2 / 4 / c - g2 * d)); mid = (s > s0) & (src == 2) & (s < x[x > s1].min()); H = np.where(mid & (s < s1), e, np.where(mid, end, H)); src[mid] = 2
            v = np.flatnonzero(np.isfinite(H)); v = slice(v[0], v[-1] + 1); H[v] = ndi.uniform_filter1d(ndi.median_filter(H[v], 41, mode="nearest"), 25, mode="nearest")
            if name.startswith("Richmond"):         # double deck: the lower roadway hangs about 8 m below the upper one wherever that hides it
                if first is None: first = (P, H)
                else:
                    from scipy.spatial import cKDTree
                    d, k = cKDTree(first[0]).query(P); up = first[1][k]; hid = (d < 12) & (up > 14); own = np.isfinite(H) & ((d >= 12) | (up < 7)) & (src == 1); L = np.where(hid, up - 8, np.where(own, H, np.nan)); j = np.isfinite(L); H = ndi.uniform_filter1d(np.interp(s, s[j], L[j]), 81, mode="nearest"); src = np.where(own, 1, 2)
            T = np.gradient(P, axis=0); _spans.append((name, B, P, T / np.hypot(*T.T)[:, None], H, src))
    return _spans
def add_spans(top, ground, kind, fl, rgb, x0, z0):
    """Decks for the crossings in SPANS wherever the window has none: (top, kind, fl, rgb, {bridge: [m measured, m modelled]}). Piers are modelled."""
    n = top.shape[0]; rows, did = [], {}; T, G, KI, C = top.ravel(), ground.ravel(), kind.ravel(), rgb.reshape(-1, 3); lo, hi = np.full(n * n, 999, np.int32), np.full(n * n, -99, np.int32); piers = []
    if len(fl): f = fl[:, 2] * n + fl[:, 0]; np.minimum.at(lo, f, fl[:, 1]); np.maximum.at(hi, f, fl[:, 1])
    near = lambda c, h: (np.abs(lo[c] - h) < 4) | (np.abs(hi[c] - h) < 4) | ((T[c] - G[c] > 25) & (np.abs(T[c] / 10 - h) < 4))
    for name, B, P, t, H, src in spans():
        p = P - [x0, z0]; s = np.flatnonzero((p > 0).all(1) & (p < n).all(1))
        if not len(s): continue
        Q = dict(p=p, t=t); core = np.stack([near(cells(Q, s, o, n), H[s]) for o in np.linspace(-.7, .7, 7) * B["hw"]], 1).mean(1); full = np.zeros(len(p)); full[s] = core; full = ndi.uniform_filter1d(full, 21); gz = np.zeros(len(p)); gz[s] = G[cells(Q, s, 0., n)] / 10
        need = s[(full[s] < .5) & (np.nan_to_num(H[s], nan=-9) - gz[s] > 2.5)]
        if not len(need): continue
        i, b, c = swath(Q, need, np.full(len(need), B["hw"], np.float32), n); o = np.argsort(-b, kind="stable"); h = np.full(n * n, np.nan, np.float32); h[c[o]] = H[i[o]]; c = np.unique(c); c = c[(h[c] - G[c] / 10 > 2.5)]; iy = np.maximum(np.round(h[c]).astype(np.int64) - 1, 0); m = np.zeros(n * n, bool); m[c] = True; e = (~ndi.binary_erosion(m.reshape(n, n), np.ones((3, 3), bool))).ravel()[c] & (iy > 3)
        for w, d in ((slice(None), 0), (e, 1)): rows.append(np.column_stack([c[w] % n, iy[w] - d, c[w] // n, np.full((len(c[w]), 3), (150, 154, 158) if not d else (122, 125, 128))]))
        v = did.setdefault(name, [0, 0]); v[0] += int((src[need] == 1).sum()); v[1] += int((src[need] == 2).sum()); crest = int(np.nanargmax(H)); k = need[(need % np.where(H[need] > 8, B.get("high", B["bent"]), B["bent"]) == 0) & (np.abs(need - crest) > B["main"] * .45)]
        for off in (-.55 * B["hw"], .55 * B["hw"]): c = cells(Q, k, off, n); y, x = np.divmod(c, n); piers.append((np.clip(y & ~1, 0, n - 2) * n + np.clip(x & ~1, 0, n - 2), H[k]))
    if not rows: return top, kind, fl, rgb, did
    top, kind, rgb = top.copy(), kind.copy(), rgb.copy(); T, KI, C = top.ravel(), kind.ravel(), rgb.reshape(-1, 3)
    for c, h in piers:
        for d in (0, 1, n, n + 1): ok = np.isin(KI[c + d], (0, 1, 5)); T[c[ok] + d] = np.round(h[ok]) * 10 - 10; KI[c[ok] + d] = 4; C[c[ok] + d] = (150, 147, 140)
    return top, kind, np.concatenate([fl.reshape(-1, 6)] + rows).astype(np.int32), rgb, did
def save(key, own, top, ground, kind, rgb, fl, info, out=None, made="[]"):
    """Write the level 0-2 tiles of a super-block, and beside its grids what tiles.py needs of it. Returns bytes written."""
    import json, thin, tilefmt
    from hires import SB, BL, M
    n0 = info["land"]; g = dict(top=top, rgb=rgb, kind=kind); index = {}; size = 0
    for L in range(3):
        if L: g = tilefmt.down(g)
        c, m = 1 << L, M >> L; f = tilefmt.collapse(fl, L) if len(fl) else fl; f = f.copy(); f[:, [0, 2]] -= m; by = {}
        f = f[(f[:, 0] >= 0) & (f[:, 2] >= 0) & (f[:, 0] < SB >> L) & (f[:, 2] < SB >> L)]; k = f[:, 0] // 128 * 64 + f[:, 2] // 128; o = np.argsort(k, kind="stable"); f, k = f[o], k[o]; ks, st = np.unique(k, return_index=True)
        if len(k): by = dict(zip(ks.tolist(), np.split(f, st[1:])))
        for tj in range(SB // c // 128):
            for ti in range(SB // c // 128):
                if not own[tj * 128 * c // BL, ti * 128 * c // BL]: continue
                s = (slice(m + tj * 128 - 1, m + tj * 128 + 129), slice(m + ti * 128 - 1, m + ti * 128 + 129)); F = by.get(ti * 64 + tj)
                if F is not None: F = F.copy(); F[:, 0] %= 128; F[:, 2] %= 128
                tx, tz = (key[0] + HALF) // (128 * c) + ti, (key[1] + HALF) // (128 * c) + tj; index[f"{L}/{tx}_{tz}"] = tilefmt.write(L, tx, tz, g["top"][s], g["rgb"][s], g["kind"][s], F); size += (tilefmt.OUT / str(L) / f"{tx}_{tz}.bin").stat().st_size
    keep = own.repeat(BL, 0).repeat(BL, 1); far = info["solid"]; pole = thin.both((top, kind), far[:2], ground, lambda z, x: rgb[z + M, x + M], np.pad(keep, M), key[0] + HALF, key[1] + HALF, SB)
    g = dict(zip(("top", "kind", "rgb"), far))
    for _ in range(3): g = tilefmt.down(g)
    s = slice(M // 8, M // 8 + SB // 8); k = (fl[:, [2, 0]] >= M).all(1) & (fl[:, [2, 0]] < M + SB).all(1); k[k] = keep[fl[k, 2] - M, fl[k, 0] - M]; out = out or DATA / "grid/roads"; out.mkdir(parents=True, exist_ok=True); t = out / f"{key[0]}_{key[1]}.part.npz"
    np.savez_compressed(t, own=own, fl=fl[:n0][k[:n0]], land=fl[n0:][k[n0:]], **pole, top8=g["top"][s, s], kind8=g["kind"][s, s], rgb8=g["rgb"][s, s], index=json.dumps(index), models=made, version=VERSION); t.rename(out / f"{key[0]}_{key[1]}.npz"); return size
VERSION = 1                                # raise it when the results of this file or thin.py change: every super-block is then redone
def stale(name, dst=None):
    """Whether a super-block has to be cleaned or its roads redone."""
    import clean
    key = tuple(map(int, name.split("_"))); dst = dst or DATA / f"grid/roads/{name}.npz"; src = clean.OUT / f"{name}.npz"
    if not dst.exists() or not clean.done(src, clean.stamp([clean.HI / f"{a}_{b}.npz" for a, b in clean.near(key)])) or dst.stat().st_mtime <= src.stat().st_mtime: return True
    d = np.load(dst)
    if (str(d["models"]) if "models" in d.files else "[]") != modelled(key): return True
    return (int(d["version"]) if "version" in d.files else 1) != VERSION
def modelled(key):
    """The landmark and tower models around a super-block, with their times."""
    import airports, json, landmarks
    return json.dumps([(p.name, p.stat().st_mtime_ns) for p in landmarks.around(key)] + ([("airports", airports.VERSION)] if airports.here(key[0], key[1], 4096) else []))
def redo(name, force=False, out=None):
    """Clean one finished super-block (clean.py), fix its roads and rewrite its tiles; its own grids are left as they are."""
    import airports, clean, hires, landmarks, thin
    from concurrent.futures import ThreadPoolExecutor
    key = tuple(map(int, name.split("_"))); clean.block(key); src = clean.OUT / f"{name}.npz"; dst = (out or DATA / "grid/roads") / f"{name}.npz"
    if not force and not stale(name, dst): return name, None
    t0 = time.time(); d = dict(np.load(hires.HI / f"{name}.npz")) | clean.load(key) | dict(fl=np.load(src)["fl"]); x0, z0 = key[0] - hires.M, key[1] - hires.M; n = d["top"].shape[0]
    with ThreadPoolExecutor(8) as ex: rgb = hires.imagery(x0, z0, n, ex)
    d["top"], d["kind"], parked = airports.clear(d["top"], d["ground"], d["kind"], x0, z0); made = modelled(key); L = landmarks.load(files=landmarks.around(key)); hang = near = np.zeros((0, 7), np.int32)
    if L: g, f, hang, near, _ = landmarks.place(dict(top=d["top"], kind=d["kind"], rgb=rgb), d["ground"], d["fl"], x0, z0, L); d |= dict(top=g["top"], kind=g["kind"], fl=f[:, :6]); rgb = g["rgb"]
    t1 = time.time(); top, ground, kind, fl, rgb, info = fix(d["top"], d["ground"], d["kind"], d["fl"], rgb, x0, z0); k = len(fl); top, kind, fl, rgb, info["spans"] = add_spans(top, ground, kind, fl, rgb, x0, z0)
    q = info["land"]; own = d["own"].copy(); f = fl[k:]
    for j, i in {(int(a), int(b)) for a, b in (f[:, [2, 0]] - hires.M) // hires.BL} if len(f) else ():       # open water under a rebuilt crossing that the 1 m plan left out
        if 0 <= j < 4 and 0 <= i < 4 and not own[j, i]: own[j, i] = (d["kind"][hires.M + j * hires.BL:, hires.M + i * hires.BL:][:hires.BL, :hires.BL] == 1).mean() > .9
    fl = np.concatenate([fl[:q], fl[k:], fl[q:k]]); info["land"] += len(fl) - k
    if L: fl = thin.wide(fl); q = info["land"]; fl = np.concatenate([fl[:q], hang, fl[q:], near]).astype(np.int32); info["land"] += len(hang); info["solid"] = landmarks.solid(info["solid"], near, L, x0, z0); info["models"] = len(L)
    t2 = time.time(); size = save(key, own, top, ground, kind, rgb, fl, info, out, made)
    info.pop("solid"); info["parked"] = parked; return name, dict(info, fix=round(t2 - t1, 1), sec=round(time.time() - t0, 1), mb=round(size / 1e6, 1), voxels=len(fl) - info["land"])
def city(g, ground, fl, x0, z0, cover, near, S=4096, M=128):
    """fix() over one large grid, window by window: (g with open decks, all floating voxels, the same at 8 m with solid decks). near: voxels of landmark models that only hang at levels 0 to 2."""
    import thin, tilefmt
    ok = ndi.binary_erosion(cover, np.ones((3, 3))).repeat(64, 0).repeat(64, 1); poles = []; n = g["top"].shape[0]; out = {k: v.copy() for k, v in g.items()}; low = {k: np.zeros((n // 8, n // 8) + v.shape[2:], v.dtype) for k, v in g.items()}; decks = []
    for j in range(0, n, S):
        for i in range(0, n, S):
            a, b = min(max(i - M, 0), n - S - 2 * M), min(max(j - M, 0), n - S - 2 * M); s = (slice(b, b + S + 2 * M), slice(a, a + S + 2 * M)); u = (slice(j - b, j - b + S), slice(i - a, i - a + S))
            t, e, k, f, c, info = fix(g["top"][s], ground[s], g["kind"][s], fl[:0, :6], g["rgb"][s], x0 + a, z0 + b); q = info["solid"]; w = dict(top=q[0][u], kind=q[1][u], rgb=q[2][u])
            r = np.ix_(*(np.arange(v - thin.M, v + S + thin.M).clip(0, S + 2 * M - 1) for v in (j - b, i - a))); poles.append(thin.both((t[r], k[r]), (q[0][r], q[1][r]), e[r], lambda z, x: c[u][z, x], ok[s][r], x0 + i + HALF, z0 + j + HALF, S))
            for name, v in (("top", t), ("kind", k), ("rgb", c)): out[name][j:j + S, i:i + S] = v[u]
            for _ in range(3): w = tilefmt.down(w)
            for name in low: low[name][j // 8:(j + S) // 8, i // 8:(i + S) // 8] = w[name]
            f = f + [a, 0, b, 0, 0, 0]; decks.append(f[(f[:, 0] >= i) & (f[:, 0] < i + S) & (f[:, 2] >= j) & (f[:, 2] < j + S)])
    decks = [thin.wide(d) for d in decks] + [near]; o = [x0 + HALF, 0, z0 + HALF, 0, 0, 0, 0]; np.savez_compressed(DATA / "grid/thin_sf.npz", fl=fl + o, land=np.concatenate(decks) + o, **{q: np.concatenate([p[q] for p in poles]) for q in poles[0]})
    return out, np.concatenate([fl] + decks), low
if __name__ == "__main__":
    import sys, hires
    from concurrent.futures import ProcessPoolExecutor, as_completed
    todo = sys.argv[2:] or sorted(p.stem for p in hires.HI.glob("*_*.npz") if not p.name.endswith(".part.npz"))
    if sys.argv[1:] == ["fetch"]: fetch(); sys.exit()
    if sys.argv[1:2] != ["run"]: sys.exit("usage: roads.py fetch | run [super-block names]   (then tiles.py)")
    with ProcessPoolExecutor(2) as ex:
        jobs = {ex.submit(redo, b, len(sys.argv) > 2): b for b in todo}; bad = 0
        for i, f in enumerate(as_completed(jobs), 1):
            try: print(f"{i}/{len(todo)}", *f.result(), flush=True)
            except Exception as e: bad += 1; print(f"{i}/{len(todo)}", jobs[f], "FAILED", repr(e)[:300], flush=True)
    sys.exit(f"{bad} failed; run again to retry them" if bad else 0)
