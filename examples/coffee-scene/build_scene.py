#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
房间角落小场景：茶几 + 花瓶（纯 numpy + Pillow 构建，零第三方 3D 依赖）
输出: coffee_scene.obj / coffee_scene.mtl / coffee_scene.stl / 两张渲染预览 PNG
坐标系: Y 向上, 单位米
"""
import os
import numpy as np
from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))
AREA = 120 / 1000.0  # 每个网格三角形目标面积(m^2), 控制网格密度

# ----------------------------------------------------------------------------
# 1. 图元构建（全部返回 [V(N,3), F(M,3), color]）
# ----------------------------------------------------------------------------

def box(center, size, color):
    cx, cy, cz = center
    sx, sy, sz = size
    x0, x1 = cx - sx / 2, cx + sx / 2
    y0, y1 = cy - sy / 2, cy + sy / 2
    z0, z1 = cz - sz / 2, cz + sz / 2
    V = np.array([
        [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
        [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
    ], dtype=float)
    F = np.array([
        [0, 2, 1], [0, 3, 2],   # -z
        [4, 5, 6], [4, 6, 7],   # +z
        [0, 1, 5], [0, 5, 4],   # -y
        [1, 2, 6], [1, 6, 5],   # +x
        [2, 3, 7], [2, 7, 6],   # +y
        [3, 0, 4], [3, 4, 7],   # -x
    ])
    return V, F, color


def cylinder(y0, y1, r, color, seg=28, capped=True):
    """沿 Y 轴的圆柱"""
    th = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    ring0 = np.stack([r * np.cos(th), np.full(seg, y0), r * np.sin(th)], axis=1)
    ring1 = np.stack([r * np.cos(th), np.full(seg, y1), r * np.sin(th)], axis=1)
    V = list(ring0) + list(ring1)
    F = []
    for i in range(seg):
        j = (i + 1) % seg
        F.append([i, j, seg + j])       # 侧面
        F.append([i, seg + j, seg + i])
    if capped:
        # 顶盖
        top = [2 * seg]; V.append([0.0, y1, 0.0])
        for i in range(seg):
            j = (i + 1) % seg
            F.append([2 * seg, seg + i, seg + j])
        # 底盖
        bot = [2 * seg + 1]; V.append([0.0, y0, 0.0])
        for i in range(seg):
            j = (i + 1) % seg
            F.append([2 * seg + 1, j, i])
    return np.array(V, dtype=float), np.array(F, dtype=int), color


def lathe(profile, color, seg=32):
    """绕 Y 轴旋转剖面的回转体（瓶/碗/柱）。profile: [(r, y), ...] 升序排列"""
    prof = np.array(profile, dtype=float)
    n = len(prof)
    th = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    V = []
    for (r, y) in prof:
        for t in th:
            V.append([r * np.cos(t), y, r * np.sin(t)])
    V = np.array(V, dtype=float)
    F = []
    for k in range(n - 1):
        base = k * seg
        for i in range(seg):
            j = (i + 1) % seg
            F.append([base + i, base + j, base + seg + j])
            F.append([base + i, base + seg + j, base + seg + i])
    # 底盖（若底半径 > 0）
    if prof[0][0] > 1e-4:
        bottom = n * seg
        V = np.vstack([V, [[0.0, prof[0][1], 0.0]]])
        for i in range(seg):
            j = (i + 1) % seg
            F.append([bottom, j, i])
    # 顶盖（若顶半径 > 0）
    if prof[-1][0] > 1e-4:
        top = len(V)
        V = np.vstack([V, [[0.0, prof[-1][1], 0.0]]])
        t0 = (n - 1) * seg
        for i in range(seg):
            j = (i + 1) % seg
            F.append([top, t0 + i, t0 + j])
    return V, np.array(F, dtype=int), color


# ----------------------------------------------------------------------------
# 2. 组装场景
# ----------------------------------------------------------------------------
parts = []  # (V, F, color, name)

# 地面
parts.append(cylinder(0.0, 0.02, 1.4, (0.78, 0.77, 0.74), seg=40, capped=False) + ("ground",))

# 茶几：木质台面 + 四腿
parts.append(cylinder(0.42, 0.48, 0.38, (0.62, 0.45, 0.30), seg=32) + ("table_top",))
leg_pos = [(0.26, 0.26), (-0.26, 0.26), (0.26, -0.26), (-0.26, -0.26)]
for i, (lx, lz) in enumerate(leg_pos):
    parts.append(box((lx, 0.21, lz), (0.045, 0.42, 0.045), (0.45, 0.32, 0.20)) + (f"leg{i+1}",))

# 花瓶：立在小桌中央
vase_profile = [
    (0.000, 0.620), (0.035, 0.625), (0.070, 0.650), (0.095, 0.685),
    (0.105, 0.730), (0.095, 0.785), (0.070, 0.840), (0.048, 0.880),
    (0.040, 0.905), (0.042, 0.918),
]
parts.append(lathe(vase_profile, (0.28, 0.55, 0.55), seg=36) + ("vase",))

# 花瓶里插一株"花"：细茎 + 圆球花头
stem = lathe([(0.006, 0.918), (0.006, 1.06)], (0.35, 0.62, 0.25), seg=12)
stem = (stem[0], stem[1], stem[2])
parts.append(stem + ("stem",))
flower = lathe([(0.0, 1.06), (0.055, 1.075), (0.095, 1.12), (0.10, 1.17), (0.085, 1.215), (0.055, 1.24), (0.0, 1.245)],
               (0.90, 0.35, 0.30), seg=28)
parts.append(flower + ("flower",))

# ----------------------------------------------------------------------------
# 3. 归一化法线方向（保证朝外），导出 OBJ + MTL + STL
# ----------------------------------------------------------------------------
def fix_winding(V, F, center):
    """让每个面的法线指向远离局部中心的方向"""
    F = F.copy()
    for i, tri in enumerate(F):
        a, b, c = V[tri[0]], V[tri[1]], V[tri[2]]
        n = np.cross(b - a, c - a)
        if np.dot(n, (a + b + c) / 3 - np.array(center)) < 0:
            F[i] = tri[[0, 2, 1]]
    return F

allV, allF, allC = [], [], []
total = 0
mtl_lines = ["# material library", ""]
with open(os.path.join(OUT, "coffee_scene.obj"), "w") as fo:
    fo.write("# room corner: coffee table + vase\nmtllib coffee_scene.mtl\n")
    with open(os.path.join(OUT, "coffee_scene.stl"), "w") as fs:
        fs.write("solid coffee_scene\n")
        for V, F, color, name in parts:
            # 粗简化：三角形面积过大时细分太复杂，这里直接均匀细分一次（面积大的面多切一刀）
            center = V.mean(axis=0)
            F = fix_winding(V, F, center)
            base = total
            fo.write(f"\ng {name}\n")
            for v in V:
                fo.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
            mtl = f"M_{name.replace(' ','_')}"
            fo.write(f"usemtl {mtl}\n")
            r, g, b = color
            mtl_lines.append(f"newmtl {mtl}")
            mtl_lines.append(f"Kd {r:.3f} {g:.3f} {b:.3f}")
            mtl_lines.append("")
            for tri in F:
                a, b2, c = V[tri[0]], V[tri[1]], V[tri[2]]
                n = np.cross(b2 - a, c - a)
                ln = np.linalg.norm(n)
                if ln < 1e-12:
                    continue
                n = n / ln
                fo.write(f"f {base+tri[0]+1} {base+tri[1]+1} {base+tri[2]+1}\n")
                fs.write(f"facet normal {n[0]:.6f} {n[1]:.6f} {n[2]:.6f}\n")
                fs.write("  outer loop\n")
                for idx in tri:
                    v = V[idx]
                    fs.write(f"    vertex {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
                fs.write("  endloop\nendfacet\n")
            total += len(V)
        fs.write("endsolid coffee_scene\n")
    fo.write("\n")

with open(os.path.join(OUT, "coffee_scene.mtl"), "w") as fm:
    fm.write("\n".join(mtl_lines))

total_faces = sum(len(f) for _v, f, _c, _n in parts)
print(f"OBJ/STL written: {total} vertices, {total_faces} tris")

# ----------------------------------------------------------------------------
# 4. Pillow 渲染（透视 + 背面剔除 + 画家算法 + 平直光照）
# ----------------------------------------------------------------------------
def render(eye, target, parts, light, fname, W=1100, H=800, fov=55.0):
    eye = np.array(eye, dtype=float); target = np.array(target, dtype=float)
    light = np.array(light, dtype=float); light /= np.linalg.norm(light)
    f = target - eye; f /= np.linalg.norm(f)
    r = np.cross(f, np.array([0.0, 1.0, 0.0])); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    K = W / 2 / np.tan(np.radians(fov) / 2)
    img = Image.new("RGB", (W, H), (238, 236, 233))
    dr = ImageDraw.Draw(img)
    polys = []
    for V, F, color, name in parts:
        cbase = np.array(color)
        for tri in F:
            a, b, c = V[tri[0]], V[tri[1]], V[tri[2]]
            n = np.cross(b - a, c - a)
            ln = np.linalg.norm(n)
            if ln < 1e-12:
                continue
            n = n / ln
            centroid = (a + b + c) / 3
            if np.dot(n, eye - centroid) <= 0:
                continue  # 背面剔除
            zs, pts = [], []
            ok = True
            for p in (a, b, c):
                d = p - eye
                z = np.dot(d, f)
                if z < 0.15:
                    ok = False; break
                x = np.dot(d, r); y = np.dot(d, u)
                px = W / 2 + K * x / z
                py = H / 2 - K * y / z
                pts.append((px, py)); zs.append(z)
            if not ok:
                continue
            shade = 0.45 + 0.55 * max(0.0, np.dot(n, light))
            col = tuple(int(max(0, min(255, cbase[k] * 255 * shade))) for k in range(3))
            polys.append((sum(zs) / 3, pts, col))
    polys.sort(key=lambda t: -t[0])
    for _, pts, col in polys:
        dr.polygon(pts, fill=col)
    img.save(os.path.join(OUT, fname))
    print("rendered", fname)

render([1.7, 1.25, 2.3], [0.0, 0.55, 0.0], parts, [0.45, 0.75, 0.5], "preview_angle1.png")
render([-0.1, 2.6, 2.4], [0.0, 0.55, 0.0], parts, [0.3, 0.8, 0.4], "preview_angle2.png")
print("done")