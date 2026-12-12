"""Procedural Blender 5.3 generator for Ring Station berth m011: Water Reclamation Plant.

Run:  blender --background --python build.py -- --out part.gltf

Everything is generated in code: tileable PBR maps (albedo with seam grime,
packed roughness/metallic, tangent-space normal) are synthesised with numpy,
geometry is built from lathed, swept and chamfered primitives, and the result
is exported as a single embedded glTF 2.0 file (base64 buffers, no lights,
no cameras). Blender Z-up becomes glTF Y-up on export.

Layout (Blender metres): X runs along the ring (+/-12 m mating flanges),
-Y is the front service side, +Y carries the pressurised transit corridor.
"""

import base64
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

TAU = 2.0 * math.pi
DECK = 0.30  # deck top height


# ---------------------------------------------------------------------------
# Tileable texture synthesis
# ---------------------------------------------------------------------------

def _pnoise(size, px, py, rng):
    """Periodic value noise, px cells across and py cells down."""
    g = rng.random((py, px)).astype(np.float32)
    cx = np.arange(size, dtype=np.float32) * px / size
    cy = np.arange(size, dtype=np.float32) * py / size
    ix0 = np.floor(cx).astype(int)
    iy0 = np.floor(cy).astype(int)
    tx = cx - ix0
    ty = cy - iy0
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    ix1 = (ix0 + 1) % px
    iy1 = (iy0 + 1) % py
    a = g[iy0][:, ix0]
    b = g[iy0][:, ix1]
    c = g[iy1][:, ix0]
    d = g[iy1][:, ix1]
    tx = tx[None, :]
    ty = ty[:, None]
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty


def _fbm(size, base, octaves, rng, gain=0.5, aspect=(1, 1)):
    acc = np.zeros((size, size), np.float32)
    amp, tot, p = 1.0, 0.0, base
    for _ in range(octaves):
        acc += amp * _pnoise(size, p * aspect[0], p * aspect[1], rng)
        tot += amp
        amp *= gain
        p *= 2
    return acc / tot


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _uv(size):
    u = (np.arange(size, dtype=np.float32) + 0.5) / size
    return np.meshgrid(u, u)


def _seam_dist(coord, count, size):
    """Pixel distance to the nearest of `count` evenly spaced seams."""
    f = (coord * count) % 1.0
    return np.minimum(f, 1.0 - f) * size / count


def _rgb(c, tone):
    return np.stack([c[0] * tone, c[1] * tone, c[2] * tone], -1)


def tex_hull(S, rng):
    U, V = _uv(S)
    n1 = _fbm(S, 3, 5, rng)
    n2 = _fbm(S, 24, 3, rng)
    row = np.floor(V * 2)
    pu = (U * 3 + (row % 2) * 0.5) % 1.0
    du = np.minimum(pu, 1 - pu) * S / 3
    dv = _seam_dist(V, 2, S)
    d = np.minimum(du, dv)
    groove = 1 - _smooth(0.0, 2.2, d)
    grime = (1 - _smooth(0.0, 14.0, d)) * (0.45 + 0.55 * n1)
    pid = (np.floor(U * 3 + (row % 2) * 0.5) * 7 + row * 3) % 5
    tone_panel = 0.92 + 0.04 * pid
    # rivet rows 6 px inside each seam
    pitch = S / 24.0
    rv = ((V * 24) % 1.0 - 0.5) * pitch
    ru = ((U * 24) % 1.0 - 0.5) * pitch
    riv = (np.hypot(du - 6.0, rv) < 2.0) | (np.hypot(dv - 6.0, ru) < 2.0)
    riv = riv.astype(np.float32)
    tone = tone_panel * (0.86 + 0.22 * n2) * (1 - 0.55 * grime) * (1 - 0.5 * groove) + 0.10 * riv
    alb = _rgb((0.47, 0.485, 0.51), tone)
    rough = np.clip(0.50 + 0.14 * (n1 - 0.5) + 0.22 * grime - 0.12 * riv, 0.3, 0.9)
    metal = np.clip(0.30 - 0.15 * grime + 0.5 * riv, 0, 1)
    height = -1.0 * groove + 0.8 * riv + 0.15 * n2
    return alb, rough, metal, height


def tex_copper(S, rng):
    U, V = _uv(S)
    n1 = _fbm(S, 3, 5, rng)
    n2 = _fbm(S, 20, 3, rng)
    n3 = _fbm(S, 8, 4, rng)
    drip = _pnoise(S, 40, 2, rng) * 0.6 + _pnoise(S, 80, 3, rng) * 0.4
    du = _seam_dist(U, 3, S)
    dv = _seam_dist(V, 4, S)
    lap = 1 - _smooth(0.0, 2.5, dv)
    vseam = 1 - _smooth(0.0, 1.6, du)
    near = 1 - _smooth(0.0, 18.0, np.minimum(du, dv))
    mask = _smooth(0.56, 0.70, 0.55 * n1 + 0.30 * drip + 0.22 * near * (V % 0.25 * 4))
    oxid = _smooth(0.35, 0.65, n3)
    copper = _rgb((0.74, 0.44, 0.29), 0.86 + 0.26 * n2)
    copper_old = _rgb((0.46, 0.27, 0.18), 0.85 + 0.3 * n2)
    copper = copper * (1 - oxid[..., None] * 0.6) + copper_old * (oxid[..., None] * 0.6)
    patina = _rgb((0.30, 0.50, 0.43), 0.80 + 0.32 * n3)
    m = mask[..., None]
    alb = copper * (1 - m) + patina * m
    alb *= (1 - 0.45 * lap - 0.35 * vseam)[..., None]
    rough = np.clip(0.30 + 0.10 * n2 + 0.48 * mask + 0.2 * lap, 0.18, 0.92)
    metal = np.clip(0.95 * (1 - mask) * (1 - 0.4 * lap), 0, 1)
    height = (1 - _smooth(0.0, 3.0, dv)) * 0.9 - vseam * 0.6 + 0.35 * mask * n2
    return alb, rough, metal, height


def tex_alloy(S, rng):
    streak = _pnoise(S, 160, 2, rng) * 0.55 + _pnoise(S, 64, 1, rng) * 0.45
    n1 = _fbm(S, 4, 4, rng)
    tone = (0.86 + 0.20 * streak) * (0.92 + 0.10 * n1)
    alb = _rgb((0.80, 0.80, 0.82), tone)
    rough = np.clip(0.26 + 0.12 * (1 - streak) + 0.08 * (n1 - 0.5), 0.12, 0.5)
    metal = np.ones((S, S), np.float32)
    height = 0.5 * streak + 0.1 * n1
    return alb, rough, metal, height


def tex_grating(S, rng):
    U, V = _uv(S)
    n1 = _fbm(S, 4, 4, rng)
    n2 = _fbm(S, 32, 2, rng)
    fu = (U * 16) % 1.0
    fv = (V * 4) % 1.0
    bear = _smooth(0.0, 0.03, fu) * (1 - _smooth(0.25, 0.28, fu))
    cross = _smooth(0.0, 0.015, fv) * (1 - _smooth(0.07, 0.085, fv))
    bar = np.maximum(bear, cross)
    wear = _smooth(0.55, 0.8, n1) * bar
    hole = _rgb((0.05, 0.05, 0.055), np.ones_like(n1))
    steel = _rgb((0.40, 0.41, 0.43), (0.80 + 0.30 * n2) * (1 + 0.35 * wear))
    b = bar[..., None]
    alb = hole * (1 - b) + steel * b
    rough = np.clip(0.92 * (1 - bar) + bar * (0.56 - 0.18 * wear + 0.08 * n2), 0.2, 0.95)
    metal = np.clip(bar * 0.85, 0, 1)
    height = bar * 1.0 + 0.08 * n2
    return alb, rough, metal, height


def tex_basalt(S, rng):
    U, V = _uv(S)
    n1 = _fbm(S, 6, 5, rng)
    sp = _fbm(S, 64, 2, rng)
    d = np.minimum(_seam_dist(U, 4, S), _seam_dist(V, 4, S))
    gap = 1 - _smooth(0.5, 2.5, d)
    cell = (np.floor(U * 4) * 5 + np.floor(V * 4) * 3) % 7
    tone = (0.84 + 0.05 * cell) * (0.80 + 0.30 * n1) * (0.88 + 0.24 * sp) * (1 - 0.6 * gap)
    alb = _rgb((0.31, 0.305, 0.30), tone)
    rough = np.clip(0.80 + 0.10 * (n1 - 0.5) + 0.08 * gap, 0.65, 0.95)
    metal = np.zeros((S, S), np.float32)
    height = -1.0 * gap + 0.35 * sp + 0.2 * n1
    return alb, rough, metal, height


def tex_enamel(S, rng):
    n1 = _fbm(S, 6, 5, rng)
    n2 = _fbm(S, 3, 4, rng)
    chip = _smooth(0.66, 0.70, n1)
    enamel = _rgb((0.60, 0.17, 0.08), 0.85 + 0.25 * n2)
    steel = _rgb((0.46, 0.46, 0.48), np.ones_like(n1))
    c = chip[..., None]
    alb = (enamel * (1 - c) + steel * c) * (1 - 0.25 * _smooth(0.5, 0.9, n2))[..., None]
    rough = np.clip(0.36 + 0.10 * n2 + 0.16 * chip, 0.2, 0.7)
    metal = np.clip(chip * 0.85, 0, 1)
    height = 1.0 - chip + 0.05 * n2
    return alb, rough, metal, height


def _height_to_normal(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def _image(name, rgb, colorspace):
    s = rgb.shape[0]
    img = bpy.data.images.new(name, width=s, height=s, alpha=False)
    img.colorspace_settings.name = colorspace
    rgba = np.concatenate([np.clip(rgb, 0, 1), np.ones((s, s, 1), np.float32)], -1)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.pack()
    return img


def textured_material(name, fn, size, seed, normal_strength, bump, coat=0.0, coat_rough=0.12):
    rng = np.random.default_rng(seed)
    alb, rough, metal, height = fn(size, rng)
    mr = np.stack([np.zeros_like(rough), rough, metal], -1)
    nrm = _height_to_normal(height, bump)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = _image(name + "_albedo", alb, "sRGB")
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    t_mr = nt.nodes.new("ShaderNodeTexImage")
    t_mr.image = _image(name + "_orm", mr, "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    nt.links.new(t_mr.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    t_n = nt.nodes.new("ShaderNodeTexImage")
    t_n.image = _image(name + "_normal", nrm, "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if coat > 0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def flat_material(name, rgb, metallic, roughness, emit=None, strength=0.0, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = strength
    if coat > 0:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.03
    return mat


# ---------------------------------------------------------------------------
# Geometry kernel: per-material builders with explicit UVs and smoothing
# ---------------------------------------------------------------------------

class MB:
    def __init__(self, tile):
        self.v, self.f, self.uv, self.sm = [], [], [], []
        self.tile = tile

    def vert(self, p):
        self.v.append(Vector(p))
        return len(self.v) - 1

    def face(self, idx, uvs, smooth):
        self.f.append(tuple(idx))
        self.uv.append([(float(a), float(b)) for a, b in uvs])
        self.sm.append(bool(smooth))

    def box_face(self, idx, smooth=False):
        pts = [self.v[i] for i in idx]
        n = _newell(pts)
        ax = max(range(3), key=lambda k: abs(n[k]))
        a, b = [(1, 2), (0, 2), (0, 1)][ax]
        s = 1.0 / self.tile
        self.face(idx, [(p[a] * s, p[b] * s) for p in pts], smooth)


def _newell(pts):
    n = Vector((0.0, 0.0, 0.0))
    for i, p in enumerate(pts):
        q = pts[(i + 1) % len(pts)]
        n.x += (p.y - q.y) * (p.z + q.z)
        n.y += (p.z - q.z) * (p.x + q.x)
        n.z += (p.x - q.x) * (p.y + q.y)
    return n


def axis_matrix(center, axis):
    """Frame whose local +Z points along `axis` ('X', 'Y', 'Z', '-X', '-Y')."""
    rot = {
        "Z": Matrix.Identity(4),
        "X": Matrix.Rotation(math.pi / 2, 4, "Y"),
        "-X": Matrix.Rotation(-math.pi / 2, 4, "Y"),
        "Y": Matrix.Rotation(-math.pi / 2, 4, "X"),
        "-Y": Matrix.Rotation(math.pi / 2, 4, "X"),
    }[axis]
    return Matrix.Translation(Vector(center)) @ rot


def lathe(mb, runs, segs, M, phase=0.0):
    """Revolve (r, h) profile runs about local Z. Runs go counter-clockwise in
    the (r, h) half-plane so faces point outward. Each run is its own smoothing
    group: run = (points, closed, smooth)."""
    tile = mb.tile
    angles = [phase + TAU * j / segs for j in range(segs)]
    for pts, closed, smooth in runs:
        rings = []
        for r, h in pts:
            if r < 1e-6:
                rings.append(("pole", mb.vert(M @ Vector((0.0, 0.0, h)))))
            else:
                rings.append(("ring", [mb.vert(M @ Vector((r * math.cos(a), r * math.sin(a), h)))
                                       for a in angles]))
        vs = [0.0]
        for i in range(1, len(pts)):
            vs.append(vs[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
        pairs = [(i, i + 1) for i in range(len(pts) - 1)]
        if closed:
            vs.append(vs[-1] + math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]))
            pairs.append((len(pts) - 1, 0))
        for k, (i, i2) in enumerate(pairs):
            r0, r1 = pts[i][0], pts[i2][0]
            v0, v1 = vs[k] / tile, vs[k + 1] / tile
            ka, kb = rings[i], rings[i2]
            for j in range(segs):
                j1 = (j + 1) % segs
                a0 = TAU * j / segs
                a1 = TAU * (j + 1) / segs
                ua0, ua1 = a0 * max(r0, 0.05) / tile, a1 * max(r0, 0.05) / tile
                ub0, ub1 = a0 * max(r1, 0.05) / tile, a1 * max(r1, 0.05) / tile
                if ka[0] == "pole" and kb[0] == "pole":
                    continue
                if ka[0] == "pole":
                    mb.face([ka[1], kb[1][j1], kb[1][j]], [((ub0 + ub1) / 2, v0), (ub1, v1), (ub0, v1)], smooth)
                elif kb[0] == "pole":
                    mb.face([ka[1][j], ka[1][j1], kb[1]], [(ua0, v0), (ua1, v0), ((ua0 + ua1) / 2, v1)], smooth)
                else:
                    mb.face([ka[1][j], ka[1][j1], kb[1][j1], kb[1][j]],
                            [(ua0, v0), (ua1, v0), (ub1, v1), (ub0, v1)], smooth)


def torus(mb, center, axis, R, r, segs, rsegs, phase=0.0):
    prof = [(R + r * math.cos(TAU * k / rsegs), r * math.sin(TAU * k / rsegs)) for k in range(rsegs)]
    lathe(mb, [(prof, True, True)], segs, axis_matrix(center, axis), phase)


def cylinder(mb, center, axis, r, h0, h1, segs, caps=True, smooth=True):
    runs = [([(r, h0), (r, h1)], False, smooth)]
    if caps:
        runs = [([(0.0, h0), (r, h0)], False, False)] + runs + [([(r, h1), (0.0, h1)], False, False)]
    lathe(mb, runs, segs, axis_matrix(center, axis))


def bolt(mb, center, axis, r, h):
    """Hex bolt head: six sides plus an outer face; the base sits inside its parent."""
    lathe(mb, [([(r, -0.03), (r, h), (0.0, h)], False, False)], 6, axis_matrix(center, axis), TAU / 12)


def fillet(points, radius, steps=6):
    """Round the interior corners of a polyline with circular-ish arcs."""
    pts = [Vector(p) for p in points]
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        d0 = (a - b)
        d1 = (c - b)
        rr = min(radius, d0.length * 0.45, d1.length * 0.45)
        p0 = b + d0.normalized() * rr
        p1 = b + d1.normalized() * rr
        for s in range(steps + 1):
            t = s / steps
            q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * b + t * t * p1
            out.append(q)
    out.append(pts[-1])
    return out


def sweep(mb, points, radius, segs, caps=(True, True), smooth=True):
    pts = [Vector(p) for p in points]
    n = len(pts)
    tans = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = (pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()
        tans.append(t.normalized())
    ref = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
    nrm = (ref - tans[0] * ref.dot(tans[0])).normalized()
    rings = []
    for i in range(n):
        t = tans[i]
        nrm = (nrm - t * nrm.dot(t)).normalized()
        bin_ = t.cross(nrm)
        rings.append([mb.vert(pts[i] + radius * (math.cos(TAU * j / segs) * nrm + math.sin(TAU * j / segs) * bin_))
                      for j in range(segs)])
    tile = mb.tile
    vlen = [0.0]
    for i in range(1, n):
        vlen.append(vlen[-1] + (pts[i] - pts[i - 1]).length)
    for i in range(n - 1):
        for j in range(segs):
            j1 = (j + 1) % segs
            u0 = TAU * radius * j / segs / tile
            u1 = TAU * radius * (j + 1) / segs / tile
            mb.face([rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]],
                    [(u0, vlen[i] / tile), (u1, vlen[i] / tile), (u1, vlen[i + 1] / tile), (u0, vlen[i + 1] / tile)],
                    smooth)
    if caps[0]:
        mb.box_face(list(reversed(rings[0])))
    if caps[1]:
        mb.box_face(rings[-1])


def cbox(mb, center, size, chamfer=0.0, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if chamfer > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=chamfer, segments=1, profile=0.5,
                        affect="EDGES", clamp_overlap=True)
    M = Matrix.Translation(Vector(center)) @ (rot if rot is not None else Matrix.Identity(4))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    base = len(mb.v)
    for v in bm.verts:
        mb.v.append(M @ v.co)
    bm.verts.index_update()
    for f in bm.faces:
        mb.box_face([base + v.index for v in f.verts])
    bm.free()


def strut(mb, a, b, size, chamfer=0.0):
    """Chamfered square beam from point a to point b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    cbox(mb, (a + b) / 2, (size, size, d.length), chamfer, rot)


def prism_x(mb, x0, x1, poly, smooth=False):
    """Extrude a convex (y, z) polygon from x0 to x1, faces oriented outward."""
    c = Vector(((x0 + x1) / 2, sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)))
    a = [mb.vert((x0, y, z)) for y, z in poly]
    b = [mb.vert((x1, y, z)) for y, z in poly]
    faces = [a[::-1], b]
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        faces.append([a[i], a[j], b[j], b[i]])
    for f in faces:
        pts = [mb.v[i] for i in f]
        fc = sum(pts, Vector()) / len(pts)
        if _newell(pts).dot(fc - c) < 0:
            f = list(reversed(f))
        mb.box_face(f, smooth)


def to_object(name, mb, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in mb.v], [], mb.f)
    uvl = me.uv_layers.new(name="UVMap")
    flat = [c for fu in mb.uv for uv in fu for c in uv]
    uvl.data.foreach_set("uv", flat)
    me.polygons.foreach_set("use_smooth", mb.sm)
    me.update()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------
# The plant
# ---------------------------------------------------------------------------

def build():
    S = 512
    mats = {
        "hull": textured_material("GunmetalHullPlating", tex_hull, S, 11, 0.8, 2.2),
        "copper": textured_material("PatinatedCopperCladding", tex_copper, S, 23, 0.7, 2.0),
        "alloy": textured_material("BrushedAlloyPipework", tex_alloy, 256, 37, 0.35, 1.2),
        "grate": textured_material("SteelDeckGrating", tex_grating, 384, 41, 1.0, 3.5),
        "basalt": textured_material("BasaltThermalTile", tex_basalt, 384, 53, 0.8, 2.0),
        "enamel": textured_material("OxideRedSafetyEnamel", tex_enamel, 256, 67, 0.5, 1.5, coat=0.35),
        "glass": flat_material("DarkSightGlass", (0.012, 0.022, 0.026), 0.0, 0.04, coat=1.0),
        "cyan": flat_material("CyanProcessIndicator", (0.05, 0.25, 0.32), 0.0, 0.3, (0.18, 0.78, 1.0), 6.0),
        "amber": flat_material("AmberObstructionLamp", (0.4, 0.18, 0.03), 0.0, 0.3, (1.0, 0.42, 0.06), 8.0),
        "port": flat_material("WarmCorridorPortGlass", (0.06, 0.045, 0.03), 0.0, 0.05, (1.0, 0.66, 0.36), 2.5, coat=1.0),
    }
    tiles = {"hull": 3.0, "copper": 2.6, "alloy": 1.2, "grate": 1.2, "basalt": 2.0,
             "enamel": 1.5, "glass": 1.0, "cyan": 1.0, "amber": 1.0, "port": 1.0}
    B = {k: MB(t) for k, t in tiles.items()}
    hull, copper, alloy, grate, basalt, enamel = (B[k] for k in ("hull", "copper", "alloy", "grate", "basalt", "enamel"))
    glass, cyan, amber = B["glass"], B["cyan"], B["amber"]

    # ---- 1. Keel, frames and deck -------------------------------------------------
    keel = [(-6.9, DECK), (-6.9, -0.45), (-5.8, -1.75), (5.8, -1.75), (6.9, -0.45), (6.9, DECK)]
    prism_x(basalt, -11.45, 11.45, keel)
    frame = [(-7.02, DECK + 0.1), (-7.02, -0.5), (-5.86, -1.86), (5.86, -1.86), (7.02, -0.5), (7.02, DECK + 0.1)]
    for fx in (-8.0, -4.0, 0.0, 4.0, 8.0):
        prism_x(hull, fx - 0.22, fx + 0.22, frame)
    # longitudinal chine strakes along the keel shoulders
    for s in (-1, 1):
        strut(hull, (-11.3, s * 6.38, -1.12), (11.3, s * 6.38, -1.12), 0.16, 0.03)
        cbox(hull, (0.0, s * 6.86, DECK + 0.08), (22.6, 0.22, 0.30), 0.04)  # deck edge curb
    # keel belly service blisters
    for bx in (-6.0, 0.0, 6.0):
        cbox(hull, (bx, 0.0, -1.80), (2.6, 4.2, 0.35), 0.08)
    # deck grating panels (sunk 5 cm into the slab, no coplanar faces)
    for gx0, gx1 in ((-11.2, -6.4), (-6.0, -2.4), (-2.0, 2.0), (2.4, 6.0), (6.4, 11.2)):
        cbox(grate, ((gx0 + gx1) / 2, -0.9, DECK + 0.02), (gx1 - gx0, 6.6, 0.14), 0.02)

    # ---- 2. Pressurised transit corridor along +Y ------------------------------
    CY, CZ, CR = 4.30, 2.40, 1.55
    cor = axis_matrix((0.0, CY, CZ), "X")
    lathe(hull, [([(CR, -11.0), (CR, 11.0)], False, True)], 26, cor)
    for hx in (-8.4, -4.2, 0.0, 4.2, 8.4):
        lathe(alloy, [([(CR - 0.04, hx - 0.18), (CR + 0.12, hx), (CR - 0.04, hx + 0.18)], False, False)], 26, cor)
    for sx in (-10.0, -6.3, -2.1, 2.1, 6.3, 10.0):
        cbox(hull, (sx, CY, DECK + 0.45), (0.5, 2.6, 1.0), 0.06)  # saddles
        # porthole on the outboard face
        pm = axis_matrix((sx, CY + CR - 0.08, CZ + 0.15), "Y")
        lathe(B["port"], [([(0.0, 0.16), (0.37, 0.16)], False, False)], 12, pm)
        lathe(alloy, [([(0.30, 0.0), (0.42, 0.12), (0.30, 0.19)], False, False)], 12, pm)
    # utility trunk lines riding on the corridor crown
    crown = CZ + CR
    for k, ty in enumerate((3.75, 4.30, 4.85)):
        r = 0.13 if k != 1 else 0.17
        sweep(alloy, [(-11.75, ty, crown + r + 0.02), (11.75, ty, crown + r + 0.02)], r, 9, smooth=True)
        for fx in (-11.55, 11.55):
            cylinder(alloy, (fx, ty, crown + r + 0.02), "X", r + 0.06, -0.08, 0.08, 12)
    for cx_ in (-9.6, -2.8, 2.8, 9.6):
        cbox(hull, (cx_, CY, crown + 0.08), (0.24, 1.7, 0.36))  # trunk cradles

    # ---- 3. Mating flanges at X = -12 and X = +12 -----------------------------
    plate = [(-7.08, DECK + 0.55), (-7.08, -0.5), (-5.9, -1.9), (5.9, -1.9), (7.08, -0.5), (7.08, DECK + 0.55)]
    for s in (-1, 1):
        prism_x(hull, min(s * 11.40, s * 11.86), max(s * 11.40, s * 11.86), plate)
        # bulkhead recess panel and bolt ring
        cbox(basalt, (s * 11.90, 0.0, -0.55), (0.14, 9.0, 1.5), 0.05)
        fm = axis_matrix((0.0, CY, CZ), "X" if s > 0 else "-X")
        lathe(alloy, [([(CR - 0.05, 10.85), (CR + 0.55, 11.22), (CR + 0.55, 11.86),
                        (CR + 0.45, 12.0), (1.20, 12.0), (1.20, 11.84)], False, False)], 28, fm)
        lathe(hull, [([(1.24, 11.90), (1.15, 11.898), (0.40, 11.889), (0.30, 11.934), (0.0, 11.934)], False, False)], 24, fm)
        for k in range(12):
            a = TAU * k / 12 + TAU / 24
            p = fm @ Vector((1.80 * math.cos(a), 1.80 * math.sin(a), 11.94))
            bolt(hull, p, "X" if s > 0 else "-X", 0.07, 0.06)
        for k in range(4):
            a = TAU * k / 4 + TAU / 8
            p = fm @ Vector((1.98 * math.cos(a), 1.98 * math.sin(a), 11.6))
            cbox(cyan, p, (0.25, 0.22, 0.22))
        # hatch handwheel
        hp = fm @ Vector((0.0, 0.0, 11.945))
        torus(enamel, hp, "X", 0.55, 0.05, 12, 4)
        for k in range(4):
            a = TAU * k / 4
            q = hp + Vector((0.0, 0.55 * math.cos(a), 0.55 * math.sin(a)))
            sweep(enamel, [hp, q], 0.03, 6, caps=(False, False))
        # keel-level process couplings (water in / brine out) that meet the next berth
        for py in (-4.2, 0.4):
            cm = axis_matrix((0.0, py, -0.40), "X" if s > 0 else "-X")
            lathe(alloy, [([(0.26, 11.30), (0.26, 11.70), (0.38, 11.74), (0.38, 11.94),
                            (0.0, 11.94)], False, False)], 12, cm)

    # ---- 4. Columns -----------------------------------------------------------------
    def column(cx, cy, r, top, head_h, nozzle_r, bands, skirt_r, mat_body, segs):
        M = axis_matrix((cx, cy, 0.0), "Z")
        lathe(hull, [([(skirt_r, DECK - 0.05), (skirt_r, DECK + 0.45), (skirt_r - 0.12, DECK + 0.6),
                       (r - 0.03, DECK + 0.9)], False, False)], segs, M)
        # body + elliptical head as one smooth skin
        prof = [(r, DECK + 0.6), (r, top)]
        for k in range(1, 7):
            t = (k / 7) * (math.pi / 2) * 0.86
            prof.append((r * math.cos(t), top + head_h * math.sin(t)))
        rn = nozzle_r
        prof_top = prof[-1]
        # close the head onto the nozzle wall so the nozzle is welded to the shell
        collar = [prof_top, (rn * 0.97, prof_top[1] + 0.04)]
        lathe(mat_body, [(prof, False, True), (collar, False, False)], segs, M)
        # nozzle, flange and blind cap
        z0 = prof_top[1] - 0.2
        lathe(alloy, [([(rn, z0), (rn, z0 + 0.55), (rn + 0.16, z0 + 0.6), (rn + 0.16, z0 + 0.74),
                        (0.0, z0 + 0.74)], False, False)], 16, M)
        for bz in bands:
            lathe(alloy, [([(r - 0.04, bz - 0.15), (r + 0.11, bz), (r - 0.04, bz + 0.15)], False, False)], segs, M)
        # head girth flange
        lathe(alloy, [([(r - 0.04, top - 0.14), (r + 0.13, top), (r - 0.04, top + 0.14)], False, False)], segs, M)
        return z0 + 0.74

    def sight_glass(cx, cy, r, z0, z1, x_off=0.0):
        y_face = cy - math.sqrt(r * r - x_off * x_off)
        cbox(glass, (cx + x_off, y_face - 0.02, (z0 + z1) / 2), (0.22, 0.2, z1 - z0), 0.02)
        for dz in (z0 - 0.06, z1 + 0.06):
            cbox(alloy, (cx + x_off, y_face - 0.02, dz), (0.36, 0.26, 0.12))
        for dx in (-0.14, 0.14):
            cbox(alloy, (cx + x_off + dx, y_face - 0.02, (z0 + z1) / 2), (0.08, 0.26, z1 - z0 + 0.24))
        lvl = z0 + (z1 - z0) * 0.58
        cbox(cyan, (cx + x_off, y_face - 0.125, (z0 + lvl) / 2), (0.10, 0.02, lvl - z0 - 0.1), 0.0)

    COLY = 0.30
    # primary vapour-compression still
    top_c = column(0.0, COLY, 2.0, 9.6, 1.5, 0.42, (2.6, 4.6, 8.3), 2.35, copper, 32)
    sight_glass(0.0, COLY, 2.0, 2.9, 5.6)
    cylinder(amber, (0.0, COLY, top_c), "Z", 0.09, -0.02, 0.14, 12)
    # secondary polishing columns
    tops = {}
    for sx in (-5.6, 5.6):
        tops[sx] = column(sx, COLY, 1.35, 7.3, 1.0, 0.30, (2.3, 5.2), 1.62, copper, 24)
        sight_glass(sx, COLY, 1.35, 2.7, 4.9)
    # manway on the still
    mw = axis_matrix((0.0, COLY - 1.9, 1.75), "-Y")
    lathe(alloy, [([(0.5, -0.05), (0.5, 0.35), (0.66, 0.38), (0.66, 0.5), (0.0, 0.5)], False, False)], 20, mw)
    for k in range(10):
        a = TAU * k / 10
        bolt(hull, mw @ Vector((0.58 * math.cos(a), 0.58 * math.sin(a), 0.5)), "-Y", 0.045, 0.05)

    # brine concentrator sphere (x = -9.4)
    BX, BZ, BR = -9.4, 3.35, 1.5
    sm = axis_matrix((BX, COLY, BZ), "Z")
    sprof = [(0.0, -BR)] + [(BR * math.sin(TAU * k / 20), -BR * math.cos(TAU * k / 20)) for k in range(1, 10)] + [(0.0, BR)]
    lathe(hull, [(sprof, False, True)], 24, sm)
    torus(alloy, (BX, COLY, BZ), "Z", BR - 0.02, 0.09, 24, 5)
    for k in range(4):
        a = TAU * k / 4 + TAU / 8
        top_p = Vector((BX + (BR - 0.15) * math.cos(a) * 0.98, COLY + (BR - 0.15) * math.sin(a) * 0.98, BZ - 0.3))
        foot = Vector((BX + 1.35 * math.cos(a), COLY + 1.35 * math.sin(a), DECK - 0.04))
        sweep(hull, [foot, top_p + Vector((0, 0, -0.2))], 0.11, 8)
        cbox(hull, (foot.x, foot.y, DECK + 0.04), (0.42, 0.42, 0.16))
    lathe(alloy, [([(0.28, BR - 0.15), (0.28, BR + 0.25), (0.42, BR + 0.28), (0.42, BR + 0.40), (0.0, BR + 0.40)],
                   False, False)], 16, sm)

    # cartridge filter housings (x = +9)
    for fx, fy, fh in ((8.75, -0.55, 5.0), (10.05, 0.95, 4.2)):
        M = axis_matrix((fx, fy, 0.0), "Z")
        fr = 0.62
        lathe(hull, [([(0.78, DECK - 0.05), (0.78, DECK + 0.3), (fr, DECK + 0.4)], False, False)], 16, M)
        prof = [(fr, DECK + 0.3), (fr, fh)]
        for k in range(1, 5):
            t = (k / 4) * (math.pi / 2)
            prof.append((fr * math.cos(t) if k < 4 else 0.0, fh + 0.42 * math.sin(t)))
        lathe(alloy, [(prof, False, True)], 16, M)
        cz_ = fh - 0.9
        lathe(enamel, [([(fr - 0.03, cz_ - 0.12), (fr + 0.14, cz_ - 0.10), (fr + 0.14, cz_ + 0.10),
                         (fr - 0.03, cz_ + 0.12)], False, False)], 16, M)

    # ---- 5. Process piping -------------------------------------------------------------
    HY = -2.25
    hdr_a = fillet([(BX, COLY - 0.3, 2.0), (BX, HY, 2.0), (8.75, HY, 2.0), (8.75, -0.9, 2.0)], 0.6, 4)
    sweep(alloy, hdr_a, 0.20, 12, caps=(False, False))
    hdr_b = fillet([(BX, COLY - 0.6, 3.4), (BX, HY, 3.4), (10.05, HY, 3.4), (10.05, 0.55, 3.4)], 0.6, 4)
    sweep(alloy, hdr_b, 0.15, 10, caps=(False, False))
    # flanged branches into each column
    for bx, z, r, col_r, col_x in ((-0.9, 2.0, 0.20, 2.0, 0.0), (0.9, 3.4, 0.15, 2.0, 0.0),
                                   (-5.6, 2.0, 0.20, 1.35, -5.6), (-5.25, 3.4, 0.15, 1.35, -5.6),
                                   (5.6, 2.0, 0.20, 1.35, 5.6), (5.25, 3.4, 0.15, 1.35, 5.6)):
        y_in = COLY - math.sqrt(col_r * col_r - (bx - col_x) ** 2) + 0.15
        sweep(alloy, [(bx, HY, z), (bx, y_in, z)], r * 0.8, 10, caps=(False, False))
        ym = (HY + y_in) / 2 - 0.05
        cylinder(alloy, (bx, ym + 0.06, z), "Y", r * 0.8 + 0.09, -0.11, 0.11, 10)
        if z < 2.5:
            # gate valve with handwheel
            cbox(enamel, (bx, ym - 0.22, z), (0.34, 0.22, 0.34), 0.03)
            stem_top = Vector((bx, ym - 0.22, z + 0.62))
            sweep(alloy, [(bx, ym - 0.22, z + 0.15), stem_top], 0.03, 6, caps=(False, True))
            torus(enamel, stem_top, "Z", 0.20, 0.025, 14, 4)
            for k in range(3):
                a = TAU * k / 3
                sweep(enamel, [stem_top, stem_top + Vector((0.2 * math.cos(a), 0.2 * math.sin(a), 0.0))],
                      0.018, 5, caps=(False, False))
    # vapour overheads from the still head to each polishing column
    for s in (-1, 1):
        path = fillet([(s * 1.0, COLY, 10.75), (s * 1.0, COLY, 11.45), (s * 5.6, COLY, 11.45),
                       (s * 5.6, COLY, tops[s * 5.6] - 0.7)], 0.95, 4)
        sweep(alloy, path, 0.26, 12, caps=(False, False))
        cylinder(alloy, (s * 5.6, COLY, 9.6), "Z", 0.36, -0.08, 0.08, 10)
        cylinder(alloy, (s * 3.3, COLY, 11.45), "X", 0.36, -0.08, 0.08, 10)
    # brine return from the left polisher into the sphere crown
    brine = fillet([(-6.80, COLY, 5.6), (BX, COLY, 5.6), (BX, COLY, BZ + BR + 0.2)], 0.55, 5)
    sweep(alloy, brine, 0.13, 10, caps=(False, False))

    # pipe stanchions holding the headers
    for sx in (-7.4, -3.2, 2.9, 7.2):
        cbox(hull, (sx, HY, (DECK + 1.75) / 2), (0.2, 0.2, 1.8 - DECK), 0.03)
        cbox(hull, (sx, HY, 1.8), (0.24, 0.7, 0.14))
        cbox(hull, (sx, HY, 3.2), (0.24, 0.6, 0.12))
        cbox(hull, (sx, HY + 0.22, 2.55), (0.14, 0.14, 1.4))

    # ---- 6. Feed pumps on the service side -----------------------------------------
    for px in (-7.9, -2.6, 3.6):
        py = -4.0
        cbox(hull, (px + 0.1, py, DECK + 0.08), (1.9, 1.1, 0.2), 0.04)  # skid
        mm = axis_matrix((px - 0.35, py, 0.95), "X")
        lathe(enamel, [([(0.0, -0.55), (0.30, -0.55), (0.34, -0.50), (0.34, 0.35), (0.26, 0.42),
                         (0.26, 0.5), (0.0, 0.5)], False, False)], 12, mm)
        cbox(hull, (px - 0.35, py, DECK + 0.36), (0.9, 0.5, 0.36))  # motor foot
        # volute casing
        vm = axis_matrix((px + 0.55, py, 0.0), "Z")
        lathe(alloy, [([(0.42, DECK + 0.1), (0.42, 1.2), (0.30, 1.28), (0.14, 1.28)], False, True)], 12, vm)
        cbox(cyan, (px - 0.35, py - 0.34, 1.05), (0.18, 0.04, 0.08), 0.0)
        # discharge riser to header A
        riser = fillet([(px + 0.55, py, 1.1), (px + 0.55, py, 1.45), (px + 0.55, HY, 1.45),
                        (px + 0.55, HY, 1.9)], 0.35, 3)
        sweep(alloy, riser, 0.09, 6, caps=(False, False))

    # ---- 7. Service catwalk along the front edge --------------------------------
    CW0, CW1, CWZ = -6.62, -4.85, 0.78
    cbox(grate, (0.0, (CW0 + CW1) / 2, CWZ - 0.05), (22.4, CW1 - CW0, 0.10), 0.015)
    for bx in (-10.8, -8.0, -5.4, -2.8, 0.0, 2.8, 5.4, 8.0, 10.8):
        cbox(hull, (bx, (CW0 + CW1) / 2, (DECK + CWZ - 0.1) / 2), (0.16, CW1 - CW0 - 0.1, CWZ - 0.1 - DECK + 0.08))
    cbox(hull, (0.0, CW0 + 0.02, CWZ + 0.06), (22.4, 0.04, 0.22), 0.0)  # toe board
    posts = [-11.0 + 1.833 * k for k in range(13)]
    for px in posts:
        sweep(enamel, [(px, CW0 + 0.12, CWZ - 0.04), (px, CW0 + 0.12, CWZ + 1.08)], 0.035, 6, caps=(False, True))
    for rz in (CWZ + 0.55, CWZ + 1.05):
        sweep(enamel, [(-11.2, CW0 + 0.12, rz), (11.2, CW0 + 0.12, rz)], 0.035, 6)
    # step blocks up from the deck at each end of the catwalk
    for sx in (-1, 1):
        for k in range(2):
            cbox(grate, (sx * 3.95, CW1 + 0.25 + 0.3 * k, DECK + 0.12 + 0.12 * k), (0.9, 0.3, 0.24 + 0.24 * k))

    # ---- 8. Elevated ring gallery around the still -----------------------------------
    RG = 6.55
    gm = axis_matrix((0.0, COLY, 0.0), "Z")
    lathe(grate, [([(1.92, RG - 0.12), (3.2, RG - 0.12), (3.2, RG), (1.92, RG)], True, False)], 36, gm)
    lathe(hull, [([(3.2, RG - 0.14), (3.26, RG - 0.14), (3.26, RG + 0.14), (3.2, RG + 0.14)], True, False)], 36, gm)
    for k in range(12):
        a = TAU * k / 12 + TAU / 24
        c, s_ = math.cos(a), math.sin(a)
        strut(hull, (1.9 * c, COLY + 1.9 * s_, RG - 1.25), (3.05 * c, COLY + 3.05 * s_, RG - 0.08), 0.12)
        if k not in (8,):
            sweep(enamel, [(3.12 * c, COLY + 3.12 * s_, RG - 0.02), (3.12 * c, COLY + 3.12 * s_, RG + 1.08)],
                  0.035, 6, caps=(False, True))
    for rz in (RG + 0.55, RG + 1.05):
        torus(enamel, (0.0, COLY, rz), "Z", 3.12, 0.035, 30, 4)
    # ladder from the deck up to the gallery (front, below post gap)
    LY = COLY - 3.40
    for lx in (-0.28, 0.28):
        sweep(enamel, [(lx, LY, DECK - 0.03), (lx, LY, RG + 1.08)], 0.04, 8, caps=(False, True))
        strut(hull, (lx, LY + 0.04, RG - 0.3), (lx, COLY - 3.18, RG - 0.3), 0.08)
    for k in range(int((RG + 0.6 - DECK) / 0.3)):
        z = DECK + 0.3 + 0.3 * k
        if z > RG + 0.9:
            break
        sweep(alloy, [(-0.32, LY, z), (0.32, LY, z)], 0.022, 5, caps=(False, False))

    # ---- 9. Obstruction lamps on the high points ----------------------------------
    for s in (-1, 1):
        cylinder(amber, (s * 2.4, COLY, 11.45 + 0.26 - 0.03), "Z", 0.07, 0.0, 0.12, 10)

    objs = []
    for key, mb in B.items():
        if mb.f:
            objs.append(to_object("m011_" + key, mb, mats[key]))
    return objs


# ---------------------------------------------------------------------------
# Embedded glTF export
# ---------------------------------------------------------------------------

ALLOWED_EXT = {"KHR_texture_transform", "KHR_materials_emissive_strength", "KHR_materials_clearcoat"}


def export_embedded_gltf(out_path: Path):
    fit_details()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / "m011.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(glb), export_format="GLB", export_yup=True, export_apply=True,
            export_materials="EXPORT", export_normals=True, export_texcoords=True,
            export_cameras=False, export_lights=False, export_animations=False,
            export_skins=False, export_morph=False, export_image_format="JPEG",
            export_jpeg_quality=78,
        )
        raw = glb.read_bytes()
    magic, version, total = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2:
        raise RuntimeError("unexpected GLB header")
    off, js, bn = 12, b"", b""
    while off < total:
        ln, ty = struct.unpack_from("<II", raw, off)
        off += 8
        if ty == 0x4E4F534A:
            js = raw[off:off + ln]
        elif ty == 0x004E4942:
            bn = raw[off:off + ln]
        off += ln
    doc = json.loads(js.decode("utf-8").rstrip("\x00 "))
    for key in ("cameras", "lights", "skins", "animations"):
        doc.pop(key, None)
    used = set(doc.get("extensionsUsed", []))
    if used - ALLOWED_EXT:
        raise RuntimeError(f"exporter emitted disallowed extensions: {sorted(used - ALLOWED_EXT)}")
    doc["buffers"][0]["byteLength"] = len(bn)
    doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(bn).decode("ascii")
    doc.setdefault("asset", {})["generator"] = "Ring Station m011 build.py (Blender glTF exporter)"
    for mat in doc['materials']:
        if mat['name']=='PatinatedCopperCladding':
            mat['emissiveFactor']=[.058,.023,.011]
            mat['extensions']={'KHR_materials_clearcoat': {
                'clearcoatFactor':.32,'clearcoatRoughnessFactor':.25}}
        elif mat['name']=='OxideRedSafetyEnamel':
            mat['emissiveFactor']=[.071,.012,.006]
        elif mat['name']=='GunmetalHullPlating':
            mat['emissiveFactor']=[.006,.012,.021]
        elif mat['name']=='BrushedAlloyPipework':
            mat['emissiveFactor']=[.019,.024,.034]
    add_maps(doc)
    out_path.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")


def parse_out() -> Path:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--out" in args:
        i = args.index("--out")
        if i + 1 >= len(args):
            raise SystemExit("--out requires a path")
        return Path(args[i + 1]).resolve()
    return Path(__file__).resolve().parent / "part.gltf"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build()
    export_embedded_gltf(parse_out())



# Fitted details for this edition. Paths use the same rest pose and
# animation rig as the original. Dimensions in metres.
import base64
import json
import struct
import zlib
import bmesh
import bpy
import numpy as np
from math import acos, atan2, cos, pi, radians, sin, sqrt, tau
from mathutils import Euler, Matrix, Vector as V

UNIT,TILE,MAPSIZE=1.,2.45,72
ORIGIN,X,Y,Z=[V(t) for t in ((0,0,0),(1,0,0),(0,1,0),(0,0,1))]
metalshop={}
rig=None
batches={}
pivots={None:ORIGIN}
objects=[]


def srgb(hexcode):
    return tuple(((int(hexcode[i:i+2], 16)/255 + .055)/1.055)**2.4 for i in (0,2,4))


def material(name, color, metallic, roughness, surface='brushed', *, coat=0., glow=None,
             iridescent=0., glass=0., nap=0.):
    """Physical base tints. Surface variation and microrelief are shared by stock type."""
    metalshop[name] = (color, metallic, roughness, surface, coat, glow, iridescent, glass, nap)
    return name


def frame(axis, along=None):
    w = V(axis).normalized()
    if along is None:
        along = Y if abs(w.dot(X)) > .91 else X
    u = (V(along)-w*V(along).dot(w)).normalized()
    return u, w.cross(u), w


def loft(mat, sections, closed=False, caps=True, smooth=True, uv=None):
    """Sweep closed polygonal sections with a continuous UV seam and planar end caps."""
    vs, fs, tex, smooths = batches.setdefault((rig, mat), ([], [], [], []))
    seq = [[V(x) for x in section] for section in sections]
    n, r, start = len(seq[0]), len(seq), len(vs)
    vs.extend(x for section in seq for x in section)
    widths = [sum((row[(j+1)%n]-row[j]).length for j in range(n)) for row in seq]
    widest = seq[widths.index(max(widths))]
    arc = [0.]
    for j in range(n):
        arc.append(arc[-1]+(widest[(j+1)%n]-widest[j]).length)
    height = [0.]
    for i in range(r - (not closed)):
        height.append(height[-1]+sum((a-b).length for a,b in zip(seq[i],seq[(i+1)%r]))/n)
    scale = uv or TILE
    uu = max(1, round(arc[-1]/scale)) / max(.00001,arc[-1])
    vv = (max(1,round(height[-1]/scale))/height[-1] if closed else 1/scale)
    for i in range(r - (not closed)):
        lo, hi = start+i*n, start+(i+1)%r*n
        for j in range(n):
            k = (j+1)%n
            fs.append((lo+j, lo+k, hi+k, hi+j))
            tex.extend([(arc[j]*uu, height[i]*vv), (arc[j+1]*uu, height[i]*vv),
                        (arc[j+1]*uu,height[i+1]*vv), (arc[j]*uu,height[i+1]*vv)])
            smooths.append(smooth)
    if caps and not closed:
        for i, sign in ((0,-1), (r-1,1)):
            u = (seq[i][1]-seq[i][0]).normalized()
            v = u.cross(seq[i][-1]-seq[i][0]).normalized().cross(u)
            fs.append(tuple(start+i*n+j for j in range(n)[::sign]))
            tex.extend([(p.dot(u)/scale,p.dot(v)/scale) for p in seq[i][::sign]])
            smooths.append(False)


def turn(mat, pos, profile, n=32, axis=Z, *, closed=False, phase=0, scale=(1,1), smooth=True, along=None):
    u,v,w = frame(axis,along)
    ring = [u*(cos(tau*j/n+phase)*scale[0])+v*(sin(tau*j/n+phase)*scale[1]) for j in range(n)]
    loft(mat, [[V(pos)+w*z+p*r for p in ring] for z,r in profile], closed, smooth=smooth)


def rod(mat, a, b, r, n=10, end=None, bevel=0, smooth=True):
    d = (V(b)-V(a)).length
    other = r if end is None else end
    e = min(bevel,r*.8,other*.8,d*.48)
    contour = [(0,r-e),(e,r),(d-e,other),(d,other-e)] if e else [(0,r),(d,other)]
    turn(mat, a, contour, n, V(b)-V(a),smooth=smooth)


def block(mat, c, dims, bevel=0, rot=(0.,0.,0.)):
    m = rot if isinstance(rot,Matrix) else Euler(rot).to_matrix()
    x,y,z = [s/2 for s in dims]
    e = min(x*.75,y*.75,z*.75,bevel)
    def row(h,d,k):
        a,b = x-d,y-d
        pts = [(a,-b),(a,b),(-a,b),(-a,-b)] if not k else [
            (a,-b+k),(a,b-k),(a-k,b),(-a+k,b),(-a,b-k),(-a,-b+k),(-a+k,-b),(a-k,-b)]
        return [V(c)+m@V((u,v,h)) for u,v in pts]
    rows = [row(-z,0,0),row(z,0,0)] if e==0 else [
        row(-z,e,e*.42),row(-z+e,0,e),row(z-e,0,e),row(z,e,e*.42)]
    loft(mat,rows,smooth=False)


def mesh_objects():
    """Build editor-friendly material batches with analytic UVs and crease-aware normals."""
    for (parent,name),(vs,fs,tex,smooths) in batches.items():
        label = (parent.name+' - ' if parent else '')+name
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata([(p-pivots[parent])*UNIT for p in vs],[],fs)
        uv = mesh.uv_layers.new(name='Grain')
        uv.data.foreach_set('uv',np.asarray(tex,dtype='f').reshape(-1))
        mesh.polygons.foreach_set('use_smooth', np.array(smooths, dtype=bool))
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        for edge in bm.edges:
            if edge.is_manifold and edge.calc_face_angle() > radians(51):
                edge.smooth = False
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        ob = bpy.data.objects.new(label,mesh)
        scene.collection.objects.link(ob)
        ob.parent = parent
        mat = bpy.data.materials.get(name)
        if not mat:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            mat.use_backface_culling = True
            m = mat.node_tree.nodes['Principled BSDF']
            tint,metal,rough = metalshop[name][:3]
            m.inputs['Base Color'].default_value = (*srgb(tint),1)
            m.inputs['Metallic'].default_value = metal
            m.inputs['Roughness'].default_value = rough
        mesh.materials.append(mat)
        objects.append(ob)
    print('Mesh triangles:',sum(len(o.data.loop_triangles) for o in objects))


def png(rows):
    """Encode an RGB8 texture without any non-Blender dependencies."""
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    n=len(rows)
    raw=b''.join(b'\0'+a.tobytes() for a in np.clip(rows,0,255).astype('u1'))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',n,n,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(raw,8))+chunk(b'IEND',b''))


def stocks(kind):
    """Bake seamless local grain, pigment loss, packed metal/roughness and tangent normals."""
    n=MAPSIZE
    rng=np.random.default_rng(sum(kind.encode())+207)
    v,u=np.mgrid[:n,:n]/n
    def noise(nx,ny):
        g=rng.uniform(-1,1,(ny,nx))
        i,j=(u*nx).astype(int),(v*ny).astype(int)
        x,y=u*nx-i,v*ny-j
        x,y=x*x*(3-2*x),y*y*(3-2*y)
        return ((1-y)*((1-x)*g[j,i]+x*g[j,(i+1)%nx])+
                y*((1-x)*g[(j+1)%ny,i]+x*g[(j+1)%ny,(i+1)%nx]))
    cloud=noise(5,5)*.6+noise(10,10)*.25+noise(22,22)*.15
    grain=noise(6,n//2)*.48+noise(3,n)*.52
    grit=noise(n,n)
    rough=cloud*.55+grain*.24+grit*.21
    h=.3*grain+.08*grit+.14*cloud
    albedo=225+17*cloud+16*grain+4*grit
    if kind=='walnut':
        whorl=np.sin(tau*(12*v+cloud*.93+.29*np.sin(2*tau*u)+.17*grain))
        albedo=199+22*whorl+19*grain+22*cloud+6*grit
        rough=whorl*.33+.43*grain+.20*grit
        h=.4*whorl+.32*grain+.13*grit
    elif kind=='enamel':
        fleck=np.clip(grit*9-7.3,0,1)
        albedo=231+15*cloud+7*grit+18*fleck
        h=.31*cloud+.09*grit+.19*fleck
        rough=.32*cloud+.11*grit+.2*fleck
    elif kind=='hammered':
        dimples=noise(21,21)+noise(42,42)*.38
        verdigris=np.clip(-2*cloud-.28,0,1)
        albedo=227+13*dimples-49*verdigris+11*grit
        rough=.44*verdigris+.3*grit+.45*dimples
        h=.64*dimples+.08*grit+.23*cloud
    elif kind=='canvas':
        warp=np.cos(tau*30*v)
        weft=np.cos(tau*30*u)
        weave=.5*(warp+weft)+.57*warp*weft
        albedo=231+10*cloud+14*weave+8*grit
        h=.38*weave+.13*grain
        rough=.21*grit+.44*weave
    elif kind=='ceramic':
        rim=np.minimum(np.abs(u-.5),np.abs(v-.5))
        edge=np.clip(1-rim*n*.67,0,1)
        albedo=235-57*edge+16*cloud+8*grit
        rough=.32*grit+.18*edge+.39*cloud
        h=.04*grit+.11*cloud-.76*edge
    elif kind=='glass':
        albedo=248+6*cloud+grit
        rough=cloud*.22+grit*.12
        h=.12*cloud+.012*grit
    dx=np.roll(h,1,axis=1)-np.roll(h,-1,axis=1)
    dy=np.roll(h,-1,axis=0)-np.roll(h,1,axis=0)
    norm=np.stack((dx,dy,np.ones_like(h)*2.1),axis=-1)
    norm/=np.linalg.norm(norm,axis=-1,keepdims=True)
    rgb=lambda a,b,c: np.stack((a,b,c),axis=-1)
    one=np.ones_like(h)
    # Preserve exact neutral grays in the tint map except for copper tarnish.
    if kind=='hammered':
        base=rgb(albedo-verdigris*34,albedo+verdigris*11,albedo+verdigris*6)
    else:
        base=rgb(albedo,albedo,albedo)
    return [png(base),png(rgb(one*255,202+68*rough,248+7*grit)),png(127.5*(1+norm))]


def add_maps(doc):
    assets={}
    def texture_set(kind):
        if kind not in assets:
            ids=[]
            for suffix,pixels in zip(['tint','occlusion-roughness-metal','normal'],stocks(kind)):
                i=len(doc.setdefault('images',[]))
                doc['images'].append(dict(name=kind+' '+suffix,mimeType='image/png',
                    uri='data:image/png;base64,'+base64.b64encode(pixels).decode()))
                ids.append(len(doc.setdefault('textures',[])))
                doc['textures'].append(dict(source=i))
            assets[kind]=ids
        return assets[kind]
    used=set(doc.get('extensionsUsed',[]))
    for mat in doc['materials']:
        if mat.get("name") not in metalshop:
            continue
        color,metal,rough,kind,coat,glow,irid,glass,nap=metalshop[mat['name']]
        base,mr,normal=texture_set(kind)
        mat['pbrMetallicRoughness']=dict(baseColorFactor=[*srgb(color),1],
            baseColorTexture={'index':base},metallicFactor=metal,
            metallicRoughnessTexture={'index':mr},roughnessFactor=min(1.,rough*1.25))
        mat['normalTexture']={'index':normal,'scale':{'glass':.1,'enamel':.22,'brushed':.32,
            'hammered':.42,'ceramic':.32,'walnut':.38}.get(kind,.35)}
        ex=mat.get('extensions',{})
        if coat:
            ex['KHR_materials_clearcoat']=dict(clearcoatFactor=coat,clearcoatRoughnessFactor=.18)
        if irid:
            ex['KHR_materials_iridescence']=dict(iridescenceFactor=irid,iridescenceIor=1.42,
                iridescenceThicknessMinimum=160,iridescenceThicknessMaximum=430)
        if glass:
            ex['KHR_materials_transmission']=dict(transmissionFactor=glass)
            ex['KHR_materials_ior']=dict(ior=1.51)
        if nap:
            ex['KHR_materials_sheen']=dict(sheenColorFactor=[v*nap for v in srgb(color)],sheenRoughnessFactor=.68)
        if glow:
            tint,strength=glow
            mat['emissiveFactor']=list(srgb(tint))
            ex['KHR_materials_emissive_strength']=dict(emissiveStrength=strength)
        if ex:
            mat['extensions']=ex
            used.update(ex)
    doc['extensionsUsed']=sorted(used)


def fit_details():
    global scene
    scene=bpy.context.scene
    scene.frame_set(scene.frame_start)
    # Fine turquoise-on-brass instruments and numbered bulkhead plaques.
    teal=material('Kingfisher enamel','167c82',.25,.34,'enamel',coat=.56,glow=('5ba4a7',.15))
    ivory=material('Ivory dial','f9e1bd',.17,.39,'enamel',coat=.27,glow=('f0c783',.32))
    brass=material('Spun brass','daa156',.66,.29,coat=.34,glow=('db9a52',.086))
    ink=material('Ink lacquer','112639',.27,.36,'enamel',coat=.29)
    ice=material('Deck lights','bcf9ff',.06,.25,glow=('69efff',3.32))
    # The panel is clocked above the upper gallery. Each raised graduation
    # has the same tangent direction as the matching sector on the arc.
    g=V((0,-1.7,8.966))
    rod(ink,g+Y*.22,g-Y*.11,.617,20)
    rod(brass,g-Y*.074,g-Y*.199,.574,20)
    rod(ivory,g-Y*.158,g-Y*.222,.481,20)
    for i in range(-6,7):
        a=i*.345
        p=Z*cos(a)+X*sin(a)
        block(teal if abs(i)==6 else ink,g+p*.383-Y*.236,
              (.041,.043,.131 if i%3==0 else .079),rot=(0,a,0))
    block(ink,g+Z*.092+X*.054-Y*.244,(.054,.049,.586),rot=(0,.53,0))
    rod(brass,g-Y*.217,g-Y*.302,.089,8)
    for s in (-1,1):
        # Ribbed plaques and edge beacons on the deck.
        for x in (-9.7,-6.,-2.,2.,6.,9.7):
            p=V((x,6.96*s,-.153))
            block(teal,p,(2.97,.2,.557))
            block(ice,p+Y*.121*s,(1.83,.076,.153))
        # Bulkhead number is recessed behind the flange face.
        c=X*11.971*s-Y*1.99-Z*.53
        block(brass,c,(.024,3.26,1.37))
        block(ink,c+X*.011*s,(.021,3.05,1.22))
        for j in (-1,1):
            p=c+Y*j*.49
            block(ivory,p+X*.022*s,(.014,.141,.86))
            block(ivory,p+X*.022*s-Z*.421,(.014,.59,.104))
            block(ivory,p+X*.022*s-Y*.092*s+Z*.362,(.014,.34,.137))
        # A service livery aligns with each copper column's seam.
        p=X*5.6*s+Y*.3
        rod(teal,p+Z*6.12,p+Z*6.85,1.38,24)
        rod(brass,p+Z*6.08,p+Z*6.24,1.41,24)
        for i in range(9):
            block(ivory,p+X*.214-Y*1.37+Z*(2.97+.19*i),(.16 if i%2 else .25,.137,.05))
        block(teal,p+Y*(-1.348)+Z*6.55,(1.13,.18,.62))
        block(ice,p+Y*(-1.45)+Z*6.55,(.73,.081,.123))
        # Striped drop collars under the high manifold.
        rod(teal,p+Z*9.69,p+Z*10.011,.33,12)
        rod(brass,p+Z*10.0,p+Z*10.11,.314,10)
    for j in range(12):
        a=tau*(j+.5)/12
        p=Y*.3+(X*cos(a)+Y*sin(a))*3.23+Z*6.54
        block(teal,p,(.18,.58,.4),rot=(0,0,a))
        block(ice,p+(X*cos(a)+Y*sin(a))*.09,(.114,.31,.16),rot=(0,0,a))
    # Direction strips on the rear of each polishing tower.
    for s in (-1,1):
        p=V((5.6*s,1.65,6.55))
        block(teal,p,(1.15,.19,.61))
        block(ice,p+Y*.114,(.71,.084,.131))
        # Port markers and amber collars by the two overhead beacons.
        p=V((s*2.41,.3,11.45))
        rod(brass,p-X*.171,p+X*.171,.315,10)
        block(ivory,p+Z*.32,(.31,.32,.128))
        for y in (-5.5,2.87):
            c=V((11.873*s,y,-.51))
            block(teal,c,(.066,1.51,.78))
            block(ice,c+X*.035*s,(.033,1.2,.11))

    mesh_objects()


if __name__ == "__main__":
    main()
