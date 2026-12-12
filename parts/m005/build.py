"""Procedural Blender 5.3.0 generator for Ring Station berth m005: Cryogenic Propellant Depot."""

import base64
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix


def _hash2(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0x7FFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0x7FFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _vnoise(x, y, period, seed):
    fx = x * period
    fy = y * period
    ix = int(math.floor(fx)) % period
    iy = int(math.floor(fy)) % period
    tx = fx - math.floor(fx)
    ty = fy - math.floor(fy)
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    v00 = _hash2(ix, iy, seed)
    v10 = _hash2(ix1, iy, seed)
    v01 = _hash2(ix, iy1, seed)
    v11 = _hash2(ix1, iy1, seed)
    return (v00 * (1.0 - tx) + v10 * tx) * (1.0 - ty) + (v01 * (1.0 - tx) + v11 * tx) * ty


def _fbm(u, v, seed, base_period=8):
    val = 0.0
    amp = 0.5
    p = base_period
    for i in range(3):
        val += amp * _vnoise(u, v, p, seed + i * 31)
        p *= 2
        amp *= 0.5
    return val


def _make_pbr_images(prefix, size, base_rgb, metallic, roughness, pattern, seed, bump_amp=0.18):
    n = size * size
    albedo_px = [0.0] * (n * 4)
    mr_px = [0.0] * (n * 4)
    heights = [0.0] * n

    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            idx = y * size + x
            fb = _fbm(u, v, seed, 8)
            if pattern == "brushed":
                streak = _vnoise(u, v * 0.25, 32, seed + 7) * 0.6 + _vnoise(u * 0.15, v, 64, seed + 13) * 0.4
                panel = 1.0 - (0.12 if (abs((u * 4.0) % 1.0 - 0.5) > 0.485 or abs((v * 4.0) % 1.0 - 0.5) > 0.485) else 0.0)
                h = (0.55 * streak + 0.45 * fb) * panel
                shade = (0.88 + 0.20 * streak) * panel
                r_loc = max(0.08, min(0.95, roughness + (0.5 - streak) * 0.14))
                m_loc = metallic
            elif pattern == "frosted":
                frost = _vnoise(u, v, 24, seed + 19) * 0.5 + fb * 0.5
                seam = 1.0 - (0.16 if abs((v * 2.0) % 1.0 - 0.5) > 0.485 else 0.0)
                h = frost * seam
                shade = (0.88 + 0.18 * frost) * seam
                r_loc = max(0.14, min(0.65, roughness + (0.5 - frost) * 0.18))
                m_loc = metallic
            elif pattern == "carbon":
                twill = 0.5 + 0.5 * math.sin((u * 32.0 + v * 32.0) * math.pi) * math.cos((u * 32.0 - v * 32.0) * math.pi)
                h = 0.6 * twill + 0.4 * fb
                shade = 0.80 + 0.35 * twill + 0.10 * fb
                r_loc = max(0.15, min(0.92, roughness + (0.5 - twill) * 0.16))
                m_loc = metallic
            elif pattern == "kapton":
                crinkle = abs(_vnoise(u, v, 12, seed + 3) - 0.5) * 2.0
                crinkle2 = abs(_vnoise(u * 1.3 + 0.2, v * 1.3, 24, seed + 9) - 0.5) * 2.0
                h = 0.6 * (1.0 - crinkle) + 0.4 * (1.0 - crinkle2)
                shade = 0.85 + 0.28 * h
                r_loc = max(0.12, min(0.60, roughness + (0.5 - h) * 0.15))
                m_loc = metallic
            elif pattern == "grating":
                gx = abs((u * 16.0) % 1.0 - 0.5)
                gy = abs((v * 16.0) % 1.0 - 0.5)
                bar = 1.0 if (gx > 0.34 or gy > 0.34) else 0.25
                h = bar * (0.8 + 0.2 * fb)
                shade = (0.45 + 0.65 * bar) * (0.9 + 0.15 * fb)
                r_loc = max(0.20, min(0.95, roughness + (1.0 - bar) * 0.25))
                m_loc = metallic * (0.4 + 0.6 * bar)
            else:
                h = fb
                shade = 0.92 + 0.16 * fb
                r_loc = max(0.10, min(0.85, roughness + (0.5 - fb) * 0.10))
                m_loc = metallic

            heights[idx] = h
            p4 = idx * 4
            albedo_px[p4] = max(0.0, min(1.0, base_rgb[0] * shade))
            albedo_px[p4 + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            albedo_px[p4 + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            albedo_px[p4 + 3] = 1.0
            mr_px[p4] = 1.0
            mr_px[p4 + 1] = r_loc
            mr_px[p4 + 2] = m_loc
            mr_px[p4 + 3] = 1.0

    norm_px = [0.0] * (n * 4)
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * bump_amp * size * 0.08
            dy = (heights[yp * size + x] - heights[ym * size + x]) * bump_amp * size * 0.08
            nx, ny, nz = -dx, -dy, 1.0
            inv_l = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            p4 = (y * size + x) * 4
            norm_px[p4] = 0.5 + 0.5 * (nx * inv_l)
            norm_px[p4 + 1] = 0.5 + 0.5 * (ny * inv_l)
            norm_px[p4 + 2] = 0.5 + 0.5 * (nz * inv_l)
            norm_px[p4 + 3] = 1.0

    def _pack_img(name, pixels, colorspace):
        img = bpy.data.images.new(name, width=size, height=size, alpha=False)
        img.colorspace_settings.name = colorspace
        img.pixels.foreach_set(pixels)
        img.pack()
        return img

    return (
        _pack_img(f"{prefix}_albedo", albedo_px, "sRGB"),
        _pack_img(f"{prefix}_mr", mr_px, "Non-Color"),
        _pack_img(f"{prefix}_normal", norm_px, "Non-Color"),
    )


def _make_textured_mat(name, prefix, base_rgb, metallic, roughness, pattern, seed, coat=0.0, coat_rough=0.15, tex_size=256):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    img_alb, img_mr, img_nrm = _make_pbr_images(prefix, tex_size, base_rgb, metallic, roughness, pattern, seed)
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_mr = nt.nodes.new("ShaderNodeTexImage")
    tex_mr.image = img_mr
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    nt.links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = img_nrm
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 0.65
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def _make_emissive_mat(name, base_rgb, em_rgb, strength):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Color"].default_value = (*em_rgb, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def _make_glass_mat(name):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.use_backface_culling = False
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.08, 0.16, 0.24, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["Alpha"].default_value = 0.22
    bsdf.inputs["Coat Weight"].default_value = 0.90
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    return mat


def _apply_box_uv(bm, scale=0.25):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if ax >= ay and ax >= az:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            elif ay >= ax and ay >= az:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)


def _finalize_shell(bm_target, bm_part):
    bmesh.ops.recalc_face_normals(bm_part, faces=bm_part.faces)
    bm_part.verts.index_update()
    ordered=sorted(bm_part.faces,key=lambda face: tuple(sorted(v.index for v in face.verts)))
    lookup={face:i for i,face in enumerate(ordered)}
    bm_part.faces.sort(key=lookup.__getitem__)
    _apply_box_uv(bm_part)
    vert_map = {v: bm_target.verts.new(v.co) for v in bm_part.verts}
    uv_src = bm_part.loops.layers.uv.verify()
    uv_dst = bm_target.loops.layers.uv.verify()
    for f in bm_part.faces:
        nf = bm_target.faces.new([vert_map[v] for v in f.verts])
        nf.smooth = f.smooth
        for l_src, l_dst in zip(f.loops, nf.loops):
            l_dst[uv_dst].uv = l_src[uv_src].uv
    bm_part.free()


def add_box(bm, cx, cy, cz, sx, sy, sz, rot_euler=(0.0, 0.0, 0.0), bevel=0.0):
    part = bmesh.new()
    bmesh.ops.create_cube(part, size=1.0)
    bmesh.ops.scale(part, vec=(sx, sy, sz), verts=part.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(part, geom=list(part.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    xform = Matrix.Translation((cx, cy, cz)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(part, matrix=xform, verts=part.verts)
    _finalize_shell(bm, part)


def add_cyl(bm, cx, cy, cz, r1, r2, depth, segs=16, axis="Z", rot_euler=None, smooth=True):
    part = bmesh.new()
    bmesh.ops.create_cone(part, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    if rot_euler is not None:
        rot_m = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    elif axis == "X":
        rot_m = Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4()
    elif axis == "Y":
        rot_m = Euler((math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    else:
        rot_m = Matrix.Identity(4)
    bmesh.ops.transform(part, matrix=Matrix.Translation((cx, cy, cz)) @ rot_m, verts=part.verts)
    for f in part.faces:
        f.smooth = smooth
    _finalize_shell(bm, part)


def add_sphere(bm, cx, cy, cz, radius, u_segs=20, v_segs=14):
    part = bmesh.new()
    bmesh.ops.create_uvsphere(part, u_segments=u_segs, v_segments=v_segs, radius=radius)
    bmesh.ops.transform(part, matrix=Matrix.Translation((cx, cy, cz)), verts=part.verts)
    for f in part.faces:
        f.smooth = True
    _finalize_shell(bm, part)


def add_prism_yz(bm, x0, x1, pts_yz):
    part = bmesh.new()
    v_back = [part.verts.new((x0, y, z)) for (y, z) in pts_yz]
    v_front = [part.verts.new((x1, y, z)) for (y, z) in pts_yz]
    part.faces.new(list(reversed(v_back)))
    part.faces.new(v_front)
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        part.faces.new([v_back[i], v_back[j], v_front[j], v_front[i]])
    _finalize_shell(bm, part)


def create_mesh_obj(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_cryo_depot():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "ti", (0.16, 0.31, 0.46), 0.72, 0.37, "brushed", 101),
        "ti_ribs": _make_textured_mat("MachinedTitaniumRibs", "ti_rib", (0.72, 0.76, 0.82), 0.90, 0.28, "brushed", 107, coat=0.25, coat_rough=0.18),
        "carbon": _make_textured_mat("DarkCarbonExoskeleton", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 113),
        "grating": _make_textured_mat("CatwalkSteelGrating", "deck", (0.24, 0.26, 0.30), 0.72, 0.48, "grating", 127),
        "kapton": _make_textured_mat("GoldKaptonCryoMLI", "kapton", (0.85, 0.60, 0.14), 0.92, 0.26, "kapton", 131),
        "frosted": _make_textured_mat("FrostedCryoTitaniumShell", "frosted", (0.80, 0.91, 1.00), 0.46, 0.39, "frosted", 137, coat=0.38, coat_rough=0.20),
        "valve": _make_textured_mat("CryoHazardValveEnamel", "valve", (0.03, 0.49, 0.64), 0.30, 0.32, "enamel", 149, coat=0.40, coat_rough=0.15),
        "glass": _make_glass_mat("OrbitalCanopyGlazing"),
        "gauge": _make_emissive_mat("CryoLevelGaugeBeacon", (0.18, 0.86, 1.0), (0.18, 0.86, 1.0), 5.5),
        "amber": _make_emissive_mat("AmberHazardDeckLight", (1.0, 0.82, 0.50), (1.0, 0.82, 0.50), 5.5),
    }

    bm_hull = bmesh.new()
    bm_ribs = bmesh.new()
    bm_carbon = bmesh.new()
    bm_deck = bmesh.new()
    bm_kapton = bmesh.new()
    bm_tanks = bmesh.new()
    bm_valves = bmesh.new()
    bm_pipes = bmesh.new()
    bm_glass = bmesh.new()
    bm_gauge = bmesh.new()
    bm_amber = bmesh.new()

    # 1. Armored Keel Hull & Ribbed Chassis
    keel_poly = [
        (-5.2, -1.44), (5.2, -1.44),
        (6.88, -0.35), (6.88, 1.82),
        (5.65, 1.82), (5.65, 0.02),
        (-5.65, 0.02), (-5.65, 1.82),
        (-6.88, 1.82), (-6.88, -0.35),
    ]
    add_prism_yz(bm_hull, -12.0, 12.0, keel_poly)
    add_box(bm_ribs, 0.0, 0.0, -1.73, 24.0, 8.6, 0.58)
    for rx in (-11.75, -8.0, -4.0, 0.0, 4.0, 8.0, 11.75):
        add_box(bm_ribs, rx, 0.0, -1.78, 0.48, 10.2, 0.50)

    bay_centers = [-10.0, -6.0, -2.0, 2.0, 6.0, 10.0]
    for bx in bay_centers:
        for side in (-1.0, 1.0):
            add_box(bm_amber, bx, side * 6.89, -0.28, 3.35, 0.08, 0.24)
    for rx in (-11.75, -8.0, -4.0, 0.0, 4.0, 8.0, 11.75):
        for side in (-1.0, 1.0):
            add_box(bm_ribs, rx, side * 6.88, 0.38, 0.46, 0.28, 2.86, bevel=0.03)

    # 2. Twin Mating Flanges (X = +-12.0) with Kapton collars
    for sx in (-1.0, 1.0):
        fx = sx * 11.69
        add_box(bm_ribs, fx, 0.0, 0.15, 0.52, 13.6, 3.30)
        add_box(bm_carbon, sx * 11.88, 0.0, 0.35, 0.15, 4.85, 2.55)
        add_box(bm_ribs, sx * 11.82, 0.0, 0.35, 0.16, 4.20, 2.05)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_gauge, sx * 11.90, ly, lz, 0.18, 0.28, 0.34)
        # Flange cryo coupler bosses
        for side in (-1.0, 1.0):
            add_cyl(bm_kapton, sx * 11.51, side * 6.55, 2.55, 0.42, 0.42, 0.65, segs=14, axis="Y")
            add_cyl(bm_valves, sx * 11.51, side * 6.72, 2.55, 0.30, 0.30, 0.22, segs=14, axis="Y")

    # 3. Local observation pods glazed at both ends of the upper bridge.
    for sx in (-1.,1.):
        add_box(bm_glass, sx*10.78, 0., 7.16, .071, 4.98, 2.38)

    # 4. Six Large Spherical Cryo Propellant Tanks (3x2 at X={-6,0,6}, Y={-2.24, 2.24}, Z=3.45)
    for tx in (-6.0, 0.0, 6.0):
        for ty in (-2.24, 2.24):
            add_sphere(bm_tanks, tx, ty, 3.45, 2.05, u_segs=20, v_segs=14)
            # Gold Kapton upper polar dome cap & equatorial ring
            add_cyl(bm_kapton, tx, ty, 5.38, 0.92, 0.56, 0.42, segs=16, axis="Z")
            add_cyl(bm_valves, tx, ty, 5.72, 0.28, 0.28, 0.34, segs=12, axis="Z")
            # Carbon exoskeleton cradle legs & support ring
            add_cyl(bm_carbon, tx, ty, 3.45, 2.13, 2.13, 0.24, segs=20, axis="Z")
            for ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                px = tx + 1.85 * math.cos(ang)
                py = ty + 1.85 * math.sin(ang)
                add_box(bm_carbon, px, py, 1.85, 0.28, 0.28, 3.30)
            # Glowing cyan cryo-level gauge indicator strip on outer flank
            side = -1.0 if ty < 0 else 1.0
            add_box(bm_gauge, tx, ty + side * 2.12, 3.45, 0.18, 0.12, 1.55)

    # 5. Four Smaller Upper Helium Pressurant Spheres (X={-3, 3}, Y={-1.85, 1.85}, Z=7.55)
    for hx in (-3.0, 3.0):
        for hy in (-1.85, 1.85):
            add_sphere(bm_tanks, hx, hy, 7.55, 0.94, u_segs=16, v_segs=10)
            add_cyl(bm_valves, hx, hy, 7.55, 1.02, 1.02, 0.16, segs=16, axis="Z")
            add_box(bm_carbon, hx, hy, 8.65, 0.24, 0.24, 1.20)
    # Longitudinal suspension truss rails for helium spheres
    for hy in (-1.85, 1.85):
        add_box(bm_carbon, 0.0, hy, 9.15, 22.6, 0.26, 0.28)

    # 6. External Gold & Silver Cryo Pipe Manifolds + Hazard Valves & Safety Rails along Y = +-6.65
    for side in (-1.0, 1.0):
        # Lower gold Kapton insulated manifold
        add_cyl(bm_kapton, 0.0, side * 6.72, 1.95, 0.24, 0.24, 23.6, segs=12, axis="X")
        # Mid titanium cryogenic supply pipe
        add_cyl(bm_pipes, 0.0, side * 6.55, 2.75, 0.20, 0.20, 23.2, segs=12, axis="X")
        # Upper gold Kapton return line
        add_cyl(bm_kapton, 0.0, side * 6.58, 3.65, 0.18, 0.18, 23.2, segs=12, axis="X")
        # Vertical manifold risers & orange hazard valve handwheels in each bay
        for bx in (-8.0, -4.0, 0.0, 4.0, 8.0):
            add_cyl(bm_pipes, bx - 0.65, side * 6.49, 4.34, 0.15, 0.15, 3.20, segs=10, axis="Z")
            add_cyl(bm_valves, bx + 0.55, side * 6.73, 2.75, 0.28, 0.28, 0.47, segs=12, axis="Y")
        # Safety railing along lower bay
        add_box(bm_valves, 0.0, side * 6.68, 4.35, 22.8, 0.08, 0.08)

    # 7. Floor Deck, Elevated Catwalk Grating (Z=4.85) & Access Ladder
    add_box(bm_deck, 0.0, 0.0, 0.14, 22.9, 11.2, 0.24)
    # Side catwalks along Y = +-4.85, Z = 4.85
    for side in (-1.0, 1.0):
        add_box(bm_deck, 0.0, side * 4.85, 4.85, 22.6, 1.25, 0.14)
        add_box(bm_valves, 0.0, side * 4.26, 5.75, 22.4, 0.08, 0.08)
        for rx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_box(bm_valves, rx, side * 4.26, 5.30, 0.08, 0.08, 0.90)
    # Maintenance ladder at X = +10.2, Y = -4.35
    for ly in (-4.60, -4.10):
        add_box(bm_pipes, 10.2, ly, 2.55, 0.08, 0.08, 4.70)
    for k in range(10):
        add_box(bm_pipes, 10.2, -4.35, 0.55 + k * 0.44, 0.06, 0.52, 0.06)

    create_mesh_obj("ArmoredKeelHull", bm_hull, mats["ti_hull"])
    create_mesh_obj("TitaniumBulkheadsAndCradles", bm_ribs, mats["ti_ribs"])
    create_mesh_obj("CarbonExoskeletonAndSupports", bm_carbon, mats["carbon"])
    create_mesh_obj("CatwalkGratingAndDeck", bm_deck, mats["grating"])
    create_mesh_obj("GoldKaptonFlangeCollarsAndMLI", bm_kapton, mats["kapton"])
    create_mesh_obj("SphericalCryoPropellantTanks", bm_tanks, mats["frosted"])
    create_mesh_obj("CryoValvesAndSafetyRails", bm_valves, mats["valve"])
    create_mesh_obj("ExternalCryoPipeManifolds", bm_pipes, mats["ti_ribs"])
    create_mesh_obj("OrbitalCanopyGlazing", bm_glass, mats["glass"])
    create_mesh_obj("CryoLevelGaugeIndicators", bm_gauge, mats["gauge"])
    create_mesh_obj("AmberHazardAndDeckLights", bm_amber, mats["amber"])


def export_embedded_gltf(out_path: Path):
    fit_details()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        glb_path = Path(tmpdir) / "export.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(glb_path),
            export_format="GLB",
            export_yup=True,
            export_apply=True,
            export_materials="EXPORT",
            export_normals=True,
            export_texcoords=True,
            export_cameras=False,
            export_lights=False,
            export_animations=False,
            export_skins=False,
            export_morph=False,
            export_image_format="JPEG",
            export_jpeg_quality=75,
        )
        raw = glb_path.read_bytes()

    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2:
        raise RuntimeError("Unexpected GLB header")
    offset = 12
    json_bytes = b""
    bin_bytes = b""
    while offset < total_len:
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        offset += 8
        chunk_data = raw[offset:offset + chunk_len]
        offset += chunk_len
        if chunk_type == 0x4E4F534A:
            json_bytes = chunk_data
        elif chunk_type == 0x004E4942:
            bin_bytes = chunk_data

    doc = json.loads(json_bytes.decode("utf-8").rstrip("\x00 "))
    for key in ("cameras", "lights", "skins", "animations"):
        doc.pop(key, None)
    if doc.get("buffers"):
        doc["buffers"][0]["byteLength"] = len(bin_bytes)
        doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(bin_bytes).decode("ascii")
    # A soft frosted undercoat eases transitions into shadow between the cradles.
    for mat in doc['materials']:
        if mat['name']=='FrostedCryoTitaniumShell':
            mat['emissiveFactor']=[.043,.082,.114]
        if mat['name']=='CryoHazardValveEnamel':
            mat['emissiveFactor']=[.011,.048,.06]
    add_maps(doc)
    out_path.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")


def parse_out_arg() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    if "--out" in args:
        idx = args.index("--out")
        if idx + 1 >= len(args):
            raise SystemExit("--out requires a path")
        return Path(args[idx + 1]).resolve()
    return Path(__file__).resolve().parent / "part.gltf"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build_cryo_depot()
    export_embedded_gltf(parse_out_arg())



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
    # Twin frost-white gantries with a suspended instrument rail.
    cobalt=material('Ultramarine casing','183771',.29,.39,coat=.4,glow=('315493',.11))
    cerulean=material('Turquoise enamel','24bad6',.34,.32,coat=.52,glow=('4688bf',.19))
    white=material('Alumina shields','f1f7f9',.26,.39,coat=.25,glow=('9fbece',.036))
    amber=material('Amber collars','da7620',.49,.31,coat=.2)
    graphite=material('Anodised track','152844',.51,.35,glow=('507a93',.056))
    ice=material('Bridge luminaires','affaff',.18,.22,glow=('87ddff',3.65))
    warm=material('Docking eyes','ffde83',.15,.31,glow=('ffac5d',2.6))

    def beam(mat,a,b,dims):
        v=V(b)-V(a)
        block(mat,(V(a)+V(b))/2,(*dims,v.length),rot=v.to_track_quat('Z','Y').to_matrix())

    for end in (-1,1):
        x=end*10.16
        p=X*x
        # The bridge frame carries four smaller suspension pods.
        block(cobalt,p+Z*8.72,(1.96,6.45,.89),.15)
        block(cerulean,p+Z*9.36,(1.96,5.48,.56),.13)
        block(white,p+Z*9.72,(1.64,4.79,.49),.14)
        block(ice,p+Z*10.,(.75,3.83,.16))
        block(cobalt,p+Z*5.68,(1.85,6.61,.66),.12)
        block(white,p+Z*5.99,(1.82,5.64,.28))
        for j in (-1,0,1):
            block(graphite,p+X*.64*end+Y*1.22*j+Z*7.12,(.22,.16,2.56))
        for sign in (-1,1):
            m=Y*sign
            # A pair of splayed portal legs, tied into the deck and catwalk.
            foot=p+m*5.08+Z*.26
            elbow=p+m*3.78+Z*5.75
            crown=p+m*2.81+Z*8.96
            beam(white,foot,elbow,(.84,.79))
            beam(white,elbow,crown,(.91,.88))
            beam(cobalt,foot+X*.45*end,elbow+X*.45*end,(.19,.55))
            beam(cobalt,elbow+X*.48*end,crown+X*.48*end,(.21,.53))
            block(graphite,foot+Z*.35,(1.23,1.41,1.05),.1)
            block(cobalt,elbow,(1.48,1.27,1.13),.14)
            rod(cerulean,elbow+X*.65*end,elbow+X*.89*end,.46,14)
            rod(warm,elbow+X*.83*end,elbow+X*.94*end,.19,12)
            beam(cerulean,p+m*4.96+Z*4.75,elbow,(.61,.47))
            beam(cobalt,p+X*end*.27+m*5.49+Z*1.83,p+X*end*.27+m*6.91+Z*2.55,(.3,.44))
            block(amber,p+X*end*1.23+m*6.57+Z*2.1,(.54,.43,.84))
        # Twin bulkhead hatch fittings register flush at the nominal station joint.
        for y in (-4.61,4.61):
            c=X*11.95*end+Y*y+Z*.28
            block(cobalt,c,(.061,3.28,2.24))
            block(white,c+X*.017*end,(.042,2.81,1.68))
            for j in range(7):
                block(graphite,c+X*.035*end+Y*(j-3)*.35,(.029,.16,1.19))
            block(ice,c+X*.026*end+Z*.92,(.046,2.13,.088))
        block(amber,(11.956*end,0,.8),(.058,4.37,1.47))
        block(graphite,(11.979*end,0,.8),(.028,3.92,1.19))
        for j,segments in enumerate(('abcdef','afgcd')):
            for seg in segments:
                u,v,w,h={'a':(0,.45,.72,.116),'b':(.294,.225,.13,.455),
                         'c':(.294,-.225,.13,.455),'d':(0,-.45,.72,.116),
                         'e':(-.294,-.225,.13,.455),'f':(-.294,.225,.13,.455),
                         'g':(0,0,.72,.116)}[seg]
                block(ice,(11.992*end,end*(u+.94*j-.47),.8+v),(.016,w,h))
    for sign in (-1,1):
        m=Y*sign
        # Shared pipes are bundled in visible, bolted clamps.
        for idx in range(6):
            x=(idx-2.5)*4
            c=X*x+m*6.56
            block(cobalt,c+Z*2.93,(.39,.47,2.59))
            block(white,c+m*.26+Z*2.77,(.43,.22,2.05))
            for z in (2.31,3.32):
                b=c+m*.32+Z*z
                rod(graphite,b,b+m*.15,.14,8)
            block(ice,c+m*.25+Z*4.04,(.33,.22,.18))
            beam(graphite,c+Z*3.82,X*x+m*5.26+Z*4.88,(.25,.25))
            block(cobalt,(x,6.95*sign,.73),(3.29,.21,1.15))
            block(cerulean,(x,7.06*sign,.73),(2.78,.08,.71))
            block(ice,(x,7.11*sign,.73),(2.07,.08,.17))
        for j in range(5):
            x=j*4-8.65
            c=X*x+m*6.48+Z*5.91
            block(cobalt,c,(.43,.43,.45))
            rod(cerulean,c,c-m*1.32,.134,9)
            rod(graphite,c-m*1.27,c-m*1.27-Z*1.12,.132,9)
            block(white,c-m*.43,(.23,.41,.44))
        block(cerulean,(0,6.61*sign,4.25),(22.75,.26,.18))
        # Alternate bridge braces reveal the four smaller silver globes.
        y=1.96*sign
        block(cobalt,(0,y,9.39),(20.45,.48,.35))
        block(white,(0,y,10.41),(20.68,.56,.38))
        for k in range(10):
            x=(k-4.5)*2.
            beam(cerulean,(x-.99,y,9.46+.92*(k%2)),(x+.99,y,10.38-.92*(k%2)),(.16,.19))
        for x in (-9.,-6.,0.,6.,9.):
            block(ice,(x,2.25*sign,10.39),(1.4,.11,.13))
        # Each large cryostat wears two bands and a graduated foreplate.
        for x in (-6,0,6):
            b=X*x+m*2.24
            for flank in (-1,1):
                rod(cobalt,b+Z*(3.46+flank*.7),b+Z*(3.46+flank*.97),1.98,20)
            c=b+m*2.02+Z*3.46
            block(graphite,c,(.86,.19,1.98))
            block(cerulean,c+m*.11,(.41,.055,1.69))
            block(ice,c+m*.16,(.13,.09,1.45))
            for z in range(5):
                block(white,c+m*.11+X*.27+Z*(z*.27-.54),(.18,.08,.094))
            rod(amber,b+Z*5.68,b+Z*5.98,.39,12)
            rod(graphite,b+Z*5.96,b+Z*6.35,.22,10)
            rod(cerulean,b+Z*6.3,b+Z*6.53,.46,12)
            rod(ice,b+Z*6.47,b+Z*6.59,.24,10)
            rod(cerulean,b+Z*4.7,b+Z*4.88,1.63,18)
    # The two upper beams form a single bridge, with four transverse saddles.
    for x in (-9.7,-3.3,3.3,9.7):
        block(cobalt,(x,0,10.37),(.62,4.42,.41))
        block(cerulean,(x,0,10.59),(.38,4.25,.11))
    block(amber,(0,0,10.36),(19.64,.58,.21))
    for i in (-6.,0.,6.):
        block(white,(i,0,10.47),(.32,3.96,.26))
        block(warm,(i,0,10.62),(.21,2.9,.08))

    mesh_objects()


if __name__ == "__main__":
    main()
