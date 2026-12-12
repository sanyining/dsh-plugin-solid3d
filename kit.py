#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
3d-kit —— 本机可复用的实体建模工具（零第三方依赖：numpy + Pillow）

为什么是它：所有 AI 3D 服务输出的都是"带纹理的单层壳"，用来"看"；
这个工具输出的是**闭合实体**（流形可校验）+ 可选置换浮雕，用来"用"。

用法:
  python3 kit.py stele  --out out/stele                     # 默认石碑 2.6×1.3×0.42
  python3 kit.py stele  --height 3.2 --width 1.0 --thickness 0.5 --out out/big
  python3 kit.py stele  --image ref.png --region 1000,1330,80,720 --out out/carved
  python3 kit.py slab   --height 2 --width 3 --thickness 0.2 --out out/panel
  python3 kit.py rock   --out out/rock
  python3 kit.py check  out/stele/stele_solid.obj           # 校验是否闭合、体积
  python3 kit.py render out/stele/stele_solid.obj           # 四视角预览
"""
import os, sys, math, struct, json
import numpy as np
from PIL import Image, ImageDraw

# ---------------------------------------------------------------- 工具
def blur(a, r):
    r = int(r)
    if r < 1:
        return a.astype(np.float32)
    k = 2 * r + 1
    p = np.pad(a.astype(np.float32), ((r, r), (r, r)), mode="edge")
    ii = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return (ii[k:, k:] - ii[:-k, k:] - ii[k:, :-k] + ii[:-k, :-k]) / (k * k)

def fix_winding(V, F):
    """把每个面的法线朝外（用于近似凸体，保证渲染/打印正确）"""
    c = V.mean(axis=0)
    F = F.copy()
    for i, t in enumerate(F):
        a, b, d = V[t[0]], V[t[1]], V[t[2]]
        n = np.cross(b - a, d - a)
        if np.dot(n, (a + b + d) / 3 - c) < 0:
            F[i] = t[[0, 2, 1]]
    return F

def vertex_normals(V, F):
    N = np.zeros_like(V)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(b - a, c - a)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-12)

# ---------------------------------------------------------------- 几何构造
def solid_slab(height, width, thickness, nu=130, nv=260, relief=None,
               carve=0.035, seed=7, top_round=0.12, jitter=0.03):
    """参数化实体板（石碑/浮雕板通用）：正面可带高度场置换，背面/侧壁闭合"""
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * np.pi, 8)

    def half_width(t):
        tr = 1.0 if t < 1 - top_round else math.sqrt(max(0.0, 1 - ((t - (1 - top_round)) / top_round) ** 2))
        j = (jitter * math.sin(2.6 * math.pi * t + ph[0])
             + jitter * 0.6 * math.sin(6.1 * math.pi * t + ph[1])
             + jitter * 0.33 * math.sin(13.0 * math.pi * t + ph[2]))
        return max(0.05, (1.0 + j) * tr)

    def inside(u, v):
        return abs((u - 0.5) * 2) <= half_width(v) * 0.98

    def rel(u, v):
        if relief is None:
            return (0.06 * math.sin(9.0 * u + ph[3]) * math.sin(7.0 * v + ph[4])
                    + 0.04 * math.sin(21.0 * u) * math.sin(17.0 * v))
        h, w = relief.shape
        return float(relief[min(h - 1, int(v * (h - 1))), min(w - 1, int(u * (w - 1)))])

    Vf = np.zeros((nu + 1, nv + 1, 3))
    Vb = np.zeros((nu + 1, nv + 1, 3))
    for i in range(nu + 1):
        for j in range(nv + 1):
            u, v = i / nu, j / nv
            r = rel(u, v) * carve if inside(u, v) else 0.0
            back = (0.012 * math.sin(7.3 * u + ph[5]) * math.sin(5.1 * v + ph[6])
                    + 0.007 * math.sin(15 * u + ph[7]) * math.sin(11 * v))
            Vf[i, j] = ((u - 0.5) * width, v * height, thickness / 2 + r)
            Vb[i, j] = ((u - 0.5) * width, v * height, -thickness / 2 + back)

    verts, fi, bi = [], {}, {}
    def add(p):
        verts.append(p); return len(verts) - 1
    for i in range(nu + 1):
        for j in range(nv + 1):
            fi[(i, j)] = add(Vf[i, j]); bi[(i, j)] = add(Vb[i, j])

    F = []
    def quad(a, b, c, d):
        F.append((a, b, c)); F.append((a, c, d))

    ins = [[inside((i + .5) / nu, (j + .5) / nv) for j in range(nv)] for i in range(nu)]
    for i in range(nu):
        for j in range(nv):
            if not ins[i][j]:
                continue
            quad(fi[(i, j)], fi[(i + 1, j)], fi[(i + 1, j + 1)], fi[(i, j + 1)])
            quad(bi[(i, j)], bi[(i, j + 1)], bi[(i + 1, j + 1)], bi[(i + 1, j)])
            for di, dj, pair in [(-1, 0, [(i, j), (i, j + 1)]), (1, 0, [(i + 1, j + 1), (i + 1, j)]),
                                 (0, -1, [(i + 1, j), (i, j)]), (0, 1, [(i, j + 1), (i + 1, j + 1)])]:
                ii, jj = i + di, j + dj
                if 0 <= ii < nu and 0 <= jj < nv and ins[ii][jj]:
                    continue
                a1, b1 = pair
                quad(fi[a1], fi[b1], bi[b1], bi[a1])
    return np.array(verts, float), np.array(F, int)

def rock(center, radii, seed, nu=44, nv=24, rough=0.075):
    rng = np.random.default_rng(seed); p0 = rng.uniform(0, 6.28, 8)
    V, F = [], []
    for j in range(nv + 1):
        th = math.pi * j / nv
        for i in range(nu):
            pm = 2 * math.pi * i / nu
            n = np.array([math.sin(th) * math.cos(pm), math.cos(th), math.sin(th) * math.sin(pm)])
            r = 1.0
            for k, f in enumerate([1.9, 3.4, 6.1, 9.7, 15.3, 23.0]):
                r += rough * math.sin(f * n[0] + p0[k]) * math.sin(f * .8 * n[1] + p0[(k + 1) % 8]) \
                     * math.sin(f * 1.1 * n[2] + p0[(k + 2) % 8])
            V.append([center[0] + n[0] * r * radii[0], center[1] + n[1] * r * radii[1],
                      center[2] + n[2] * r * radii[2]])
    for j in range(nv):
        for i in range(nu):
            a = j * nu + i; b = j * nu + (i + 1) % nu
            c = (j + 1) * nu + (i + 1) % nu; d = (j + 1) * nu + i
            F += [[a, b, c], [a, c, d]]
    return np.array(V, float), np.array(F, int)

def box(center, size):
    cx, cy, cz = center; sx, sy, sz = size
    V = [[cx-sx/2,cy-sy/2,cz-sz/2],[cx+sx/2,cy-sy/2,cz-sz/2],[cx+sx/2,cy+sy/2,cz-sz/2],[cx-sx/2,cy+sy/2,cz-sz/2],
         [cx-sx/2,cy-sy/2,cz+sz/2],[cx+sx/2,cy-sy/2,cz+sz/2],[cx+sx/2,cy+sy/2,cz+sz/2],[cx-sx/2,cy+sy/2,cz+sz/2]]
    F = [[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]
    return np.array(V, float), np.array(F, int)

# ---------------------------------------------------------------- 校验
def manifold_stats(F):
    from collections import defaultdict
    ec = defaultdict(int)
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ec[(min(a, b), max(a, b))] += 1
    h = defaultdict(int)
    for c in ec.values():
        h[c] += 1
    return dict(h), len(ec)

def volume(V, F):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)

# ---------------------------------------------------------------- 导出
def export_obj(path, groups):
    """groups: [(name, V, F, (r,g,b))]"""
    base = os.path.join(os.path.dirname(path), os.path.splitext(os.path.basename(path))[0])
    with open(path, "w") as fo, open(base + ".mtl", "w") as fm:
        fo.write(f"# built by 3d-kit\nmtllib {os.path.basename(base)}.mtl\n")
        off = 0
        for nm, V, F, col in groups:
            fo.write(f"\ng {nm}\nusemtl M_{nm}\n")
            fm.write(f"newmtl M_{nm}\nKd {col[0]:.3f} {col[1]:.3f} {col[2]:.3f}\n\n")
            for v in V:
                fo.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
            for t in F:
                fo.write(f"f {off+t[0]+1} {off+t[1]+1} {off+t[2]+1}\n")
            off += len(V)
    return path

def export_stl(path, groups):
    with open(path, "w") as fs:
        fs.write("solid model\n")
        for nm, V, F, _c in groups:
            for t in F:
                a, b, c = V[t[0]], V[t[1]], V[t[2]]
                n = np.cross(b - a, c - a); ln = np.linalg.norm(n)
                if ln < 1e-12:
                    continue
                n /= ln
                fs.write(f"facet normal {n[0]:.6f} {n[1]:.6f} {n[2]:.6f}\n  outer loop\n")
                for k in t:
                    p = V[k]
                    fs.write(f"    vertex {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}\n")
                fs.write("  endloop\nendfacet\n")
        fs.write("endsolid model\n")
    return path

def export_glb(path, groups):
    """带顶点色 + 法线的 GLB：任何查看器打开都不会是一团灰"""
    Vs, Fs, Cs = [], [], []
    off = 0
    for nm, V, F, col in groups:
        Vs.append(V)
        Fs.append(F + off)
        Cs.append(np.tile(np.array(col, dtype=np.float32), (len(V), 1)))
        off += len(V)
    V = np.vstack(Vs).astype(np.float32)
    F = np.vstack(Fs).astype(np.uint32)
    C = np.vstack(Cs).astype(np.float32)
    N = vertex_normals(V.astype(np.float64), F.astype(np.int64)).astype(np.float32)

    pos = V.tobytes(); nrm = N.tobytes(); col = C.tobytes(); idx = F.tobytes()
    while len(pos) % 4: pos += b"\0"
    while len(nrm) % 4: nrm += b"\0"
    while len(col) % 4: col += b"\0"
    while len(idx) % 4: idx += b"\0"
    bin_blob = pos + nrm + col + idx

    def view(o, l, target=None):
        d = {"buffer": 0, "byteOffset": o, "byteLength": l}
        if target: d["target"] = target
        return d

    gltf = {
        "asset": {"version": "2.0", "generator": "3d-kit"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "model"}],
        "meshes": [{"primitives": [{
            "attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2},
            "indices": 3, "material": 0, "mode": 4}]}],
        "materials": [{"pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.85}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": int(len(V)), "type": "VEC3",
             "min": V.min(axis=0).tolist(), "max": V.max(axis=0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": int(len(N)), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": int(len(C)), "type": "VEC3"},
            {"bufferView": 3, "componentType": 5125, "count": int(F.size), "type": "SCALAR"},
        ],
        "bufferViews": [
            view(0, len(pos), 34962),
            view(len(pos), len(nrm), 34962),
            view(len(pos) + len(nrm), len(col), 34962),
            view(len(pos) + len(nrm) + len(col), len(idx), 34963),
        ],
        "buffers": [{"byteLength": len(bin_blob)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    while len(js) % 4:
        js += b" "
    total = 12 + 8 + len(js) + 8 + len(bin_blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(bin_blob), 0x004E4942)); f.write(bin_blob)
    return path

# ---------------------------------------------------------------- 渲染
def render(path, outdir, prefix="view", Wp=880, Hp=1120, fov=40.0):
    groups = load_obj(path)
    allv = np.vstack([g[1] for g in groups])
    lo, hi = allv.min(0), allv.max(0)
    ctr = (lo + hi) / 2
    size = float(np.linalg.norm(hi - lo))
    d = size * 1.45
    COL = {g[0]: g[3] for g in groups}

    def shot(eye, name, target=None):
        target = ctr if target is None else np.array(target, float)
        eye = np.array(eye, float)
        f = target - eye; f /= np.linalg.norm(f)
        r = np.cross(f, np.array([0., 1., 0.])); r /= np.linalg.norm(r); u = np.cross(r, f)
        K = Wp / 2 / math.tan(math.radians(fov) / 2)
        light = np.array([-0.32, 0.80, 0.50]); light /= np.linalg.norm(light)
        img = Image.new("RGB", (Wp, Hp), (24, 24, 27)); dr = ImageDraw.Draw(img)
        polys = []
        for nm, V, F, col in groups:
            cb = np.array(COL[nm])
            for t in F:
                a, b, c = V[t[0]], V[t[1]], V[t[2]]
                n = np.cross(b - a, c - a); ln = np.linalg.norm(n)
                if ln < 1e-12: continue
                n /= ln
                if np.dot(n, eye - (a + b + c) / 3) <= 0: continue
                zs, pts, ok = [], [], True
                for p in (a, b, c):
                    dd = p - eye; z = float(np.dot(dd, f))
                    if z < 0.05: ok = False; break
                    pts.append((Wp/2 + K*np.dot(dd, r)/z, Hp/2 - K*np.dot(dd, u)/z)); zs.append(z)
                if not ok: continue
                sh = 0.28 + 0.72 * max(0., np.dot(n, light))
                polys.append((sum(zs)/3, pts, tuple(int(max(0, min(255, cb[k]*255*sh))) for k in range(3))))
        polys.sort(key=lambda t: -t[0])
        for _, pts, c in polys:
            dr.polygon(pts, fill=c)
        img.save(os.path.join(outdir, name)); print("  rendered", name)

    y = ctr[1]
    shot((ctr[0] + 0.05*size, y, ctr[2] + d), f"{prefix}_front.png")
    shot((ctr[0] - 0.05*size, y, ctr[2] - d), f"{prefix}_back.png")
    shot((ctr[0] + d, y + 0.1*size, ctr[2] + 0.12*d), f"{prefix}_side.png")
    shot((ctr[0] + 0.62*d, y + 0.42*size, ctr[2] + 0.72*d), f"{prefix}_hero.png")

def load_obj(path):
    V, groups = [], []
    cur_name, cur_faces = None, []
    mtls = {}
    base = os.path.splitext(path)[0] + ".mtl"
    if os.path.exists(base):
        nm = None
        for line in open(base):
            p = line.split()
            if not p: continue
            if p[0] == "newmtl": nm = p[1]
            elif p[0] == "Kd" and nm: mtls[nm] = tuple(float(x) for x in p[1:4])
    def flush():
        nonlocal cur_faces, cur_name
        if cur_name and cur_faces:
            groups.append((cur_name, np.array(V, float), np.array(cur_faces, int),
                           mtls.get("M_" + cur_name, (0.7, 0.7, 0.7))))
        cur_faces = []
    for line in open(path):
        p = line.split()
        if not p: continue
        if p[0] == "v": V.append([float(p[1]), float(p[2]), float(p[3])])
        elif p[0] == "g" or p[0] == "o":
            flush(); cur_name = p[1] if len(p) > 1 else "obj"
        elif p[0] == "f":
            idx = [int(x.split("/")[0]) - 1 for x in p[1:4]]
            cur_faces.append(idx)
    flush()
    if not groups:
        raise SystemExit("no geometry in " + path)
    return groups

# ---------------------------------------------------------------- CLI
def rel_from_image(img, region):
    x0, x1, y0, y1 = region
    im = Image.open(img).convert("L")
    g = np.asarray(im, dtype=np.float32) / 255.0
    f = blur(g[y0:y1, x0:x1], 1)
    flat = f - blur(f, 40)
    flat = np.clip(flat / (np.abs(flat).max() + 1e-6), -1, 1)
    return -flat          # 阴刻：暗处凹

def parse(argv):
    a = {"cmd": argv[1] if len(argv) > 1 else "help"}
    kv = {}
    i = 2
    while i < len(argv):
        if argv[i].startswith("--"):
            k = argv[i][2:]
            v = argv[i+1] if i + 1 < len(argv) and not argv[i+1].startswith("--") else "1"
            kv[k] = v
            i += 2 if (i + 1 < len(argv) and not argv[i+1].startswith("--")) else 1
        else:
            if "path" not in kv and "path" not in a:
                a["path"] = argv[i]
            i += 1
    a.update(kv)
    return a

def main():
    a = parse(sys.argv)
    cmd = a["cmd"]
    if cmd == "help":
        print(__doc__); return

    if cmd == "check":
        groups = load_obj(a["path"])
        V = np.vstack([g[1] for g in groups])
        for nm, gv, gf, _ in groups:
            h, ne = manifold_stats(gf)
            closed = (list(h.keys()) == [2])
            print(f"{nm:16s} tris={len(gf):7d} edges={ne:7d} manifold={h} closed={'YES' if closed else 'NO'} vol={volume(gv, gf):.4f} m3")
        lo, hi = V.min(0), V.max(0)
        print(f"bbox: {hi - lo}  (W×H×D)")
        return

    if cmd == "render":
        groups = load_obj(a["path"])
        outdir = os.path.dirname(os.path.abspath(a["path"]))
        render(a["path"], outdir, a.get("prefix", "view"))
        return

    outdir = a.get("out", "out/" + cmd)
    os.makedirs(outdir, exist_ok=True)

    if cmd == "stele":
        H = float(a.get("height", 2.60)); W = float(a.get("width", 1.30)); T = float(a.get("thickness", 0.42))
        carve = float(a.get("carve", 0.035))
        relief = None
        if a.get("image"):
            region = tuple(int(x) for x in a.get("region", "1000,1330,80,720").split(","))
            relief = rel_from_image(a["image"], region)
            print(f"relief from image: {relief.shape}")
        V, F = solid_slab(H, W, T, relief=relief, carve=carve)
        V[:, 1] += 0.60
        F = fix_winding(V, F)
        g = [("stele", V, F, (0.70, 0.64, 0.50))]
        g.append(("base", *box((0, 0.30, 0), (W * 1.7, 0.60, T * 3.2)), (0.30, 0.30, 0.32)))
    elif cmd == "slab":
        H = float(a.get("height", 2.0)); W = float(a.get("width", 3.0)); T = float(a.get("thickness", 0.15))
        relief = rel_from_image(a["image"], tuple(int(x) for x in a.get("region", "0,512,0,512").split(","))) if a.get("image") else None
        V, F = solid_slab(H, W, T, nu=90, nv=int(90 * H / W), relief=relief, carve=float(a.get("carve", 0.03)))
        F = fix_winding(V, F)
        g = [("slab", V, F, (0.72, 0.70, 0.66))]
    elif cmd == "rock":
        V, F = rock((0, 0.5, 0), (0.5, 0.5, 0.45), int(a.get("seed", 5)))
        F = fix_winding(V, F)
        g = [("rock", V, F, (0.55, 0.50, 0.42))]
    else:
        print("unknown command:", cmd); print(__doc__); return

    obj = export_obj(os.path.join(outdir, "model.obj"), g)
    export_stl(os.path.join(outdir, "model.stl"), g)
    export_glb(os.path.join(outdir, "model.glb"), g)
    print(f"wrote {obj} (+ .mtl), model.stl, model.glb  ->  {outdir}")

    allV = np.vstack([x[1] for x in g])
    totF = sum(len(x[2]) for x in g)
    print(f"verts={len(allV)}  tris={totF}  bbox={(allV.max(0)-allV.min(0)).round(3)}")
    for nm, gv, gf, _ in g:
        h, _ne = manifold_stats(gf)
        print(f"  {nm}: manifold={h} closed={'YES' if list(h.keys())==[2] else 'NO'} vol={volume(gv,gf):.4f}m3")

    if a.get("render", "1") != "0":
        render(obj, outdir)

if __name__ == "__main__":
    main()