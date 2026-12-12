"""Procedural Blender 5.3.0 generator for Ring Station berth m004: Orbital Machine Shop."""

import base64
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Deterministic pure-Python procedural PBR texture synthesis (no external I/O)
# ---------------------------------------------------------------------------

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
    """Create packed albedo, packed metallic-roughness (G=rough, B=metal), and normal-map images."""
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
                panel = 1.0 - (0.14 if (abs((u * 4.0) % 1.0 - 0.5) > 0.485 or abs((v * 4.0) % 1.0 - 0.5) > 0.485) else 0.0)
                h = (0.55 * streak + 0.45 * fb) * panel
                shade = (0.88 + 0.20 * streak) * panel
                r_loc = max(0.08, min(0.95, roughness + (0.5 - streak) * 0.14))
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
            else:  # enamel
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

    img_alb = _pack_img(f"{prefix}_albedo", albedo_px, "sRGB")
    img_mr = _pack_img(f"{prefix}_mr", mr_px, "Non-Color")
    img_nrm = _pack_img(f"{prefix}_normal", norm_px, "Non-Color")
    return img_alb, img_mr, img_nrm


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
    bsdf.inputs["Alpha"].default_value = 0.156
    bsdf.inputs["Coat Weight"].default_value = 0.90
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    return mat


# ---------------------------------------------------------------------------
# Manifold BMesh Geometry Helpers (always recalc outward normals per shell)
# ---------------------------------------------------------------------------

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
    _apply_box_uv(bm_part)
    vert_map = {}
    for v in bm_part.verts:
        vert_map[v] = bm_target.verts.new(v.co)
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


def add_prism_yz(bm, x0, x1, pts_yz):
    """Extrude a closed 2D polygon in YZ along X in [x0, x1]."""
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


# ---------------------------------------------------------------------------
# Common Ring Station Chassis + m004 Machine Shop Assemblies
# ---------------------------------------------------------------------------

def build_chassis_and_shop():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "ti", (0.58, 0.62, 0.68), 0.88, 0.34, "brushed", 11),
        "ti_ribs": _make_textured_mat("MachinedTitaniumRibs", "ti_rib", (0.72, 0.76, 0.82), 0.90, 0.28, "brushed", 23, coat=0.25, coat_rough=0.18),
        "carbon": _make_textured_mat("DarkCarbonTruss", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 37),
        "amber": _make_textured_mat("OxideAmberGantryEnamel", "oxide", (0.72, 0.30, 0.08), 0.32, 0.34, "enamel", 53, coat=0.45, coat_rough=0.14),
        "kapton": _make_textured_mat("GoldKaptonMLI", "kapton", (0.85, 0.60, 0.14), 0.92, 0.26, "kapton", 71),
        "grating": _make_textured_mat("IndustrialDeckGrating", "deck", (0.24, 0.26, 0.30), 0.72, 0.48, "grating", 89),
        "glass": _make_glass_mat("OrbitalCanopyGlazing"),
        "cyan": _make_emissive_mat("CyanTelemetryBeacon", (0.20, 0.86, 1.0), (0.20, 0.86, 1.0), 5.5),
        "tungsten": _make_emissive_mat("TungstenWorkbayLight", (1.0, 0.84, 0.60), (1.0, 0.84, 0.60), 5.5),
    }

    bm_hull = bmesh.new()
    bm_ribs = bmesh.new()
    bm_carbon = bmesh.new()
    bm_amber = bmesh.new()
    bm_gantry = bmesh.new()
    bm_lathes = bmesh.new()
    bm_kapton = bmesh.new()
    bm_deck = bmesh.new()
    bm_glass = bmesh.new()
    bm_cyan = bmesh.new()
    bm_warm = bmesh.new()

    # 1. Armored Keel Hull (X in [-12, 12], Y in [-6.88, 6.88], Z in [-2.03, 1.82])
    keel_poly = [
        (-5.2, -1.44), (5.2, -1.44),
        (6.88, -0.35), (6.88, 1.82),
        (5.65, 1.82), (5.65, 0.02),
        (-5.65, 0.02), (-5.65, 1.82),
        (-6.88, 1.82), (-6.88, -0.35),
    ]
    add_prism_yz(bm_hull, -12.0, 12.0, keel_poly)
    # Lower structural keel ribs & skid plates
    add_box(bm_ribs, 0.0, 0.0, -1.73, 24.0, 8.6, 0.58)
    for rx in (-11.75, -8.0, -4.0, 0.0, 4.0, 8.0, 11.75):
        add_box(bm_ribs, rx, 0.0, -1.78, 0.48, 10.2, 0.50)

    # Side keel recessed warm illumination & gold viewport bays (6 bays along X)
    bay_centers = [-10.0, -6.0, -2.0, 2.0, 6.0, 10.0]
    for bx in bay_centers:
        for side in (-1.0, 1.0):
            # recessed dark carbon frame & warm amber viewport
            add_box(bm_carbon, bx, side * 6.91, 0.58, 1.56, 0.12, 0.72)
            add_box(bm_kapton, bx, side * 6.94, 0.58, 1.28, 0.08, 0.50)
            # continuous lower white/warm LED strip along keel recess
            add_box(bm_warm, bx, side * 6.89, -0.28, 3.35, 0.08, 0.24)
            # vertical hull buttress ribs
    for rx in (-11.75, -8.0, -4.0, 0.0, 4.0, 8.0, 11.75):
        for side in (-1.0, 1.0):
            add_box(bm_ribs, rx, side * 6.88, 0.38, 0.46, 0.28, 2.86, bevel=0.03)

    # 2. Twin Mating Flanges at X = -12.0 and X = +12.0
    for sx in (-1.0, 1.0):
        fx = sx * 11.7
        # End bulkhead wall around pressure hatch
        add_box(bm_ribs, fx, 0.0, 0.15, 0.52, 13.6, 3.30)
        # Recessed central dark pressure hatch
        add_box(bm_carbon, sx * 11.9, 0.0, 0.35, 0.12, 4.85, 2.55)
        add_box(bm_ribs, sx * 11.85, 0.0, 0.35, 0.15, 4.20, 2.05)
        # 4 glowing cyan docking alignment latches per flange
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.90, ly, lz, 0.18, 0.28, 0.34)

    # 3. Glazed shop clerestories and east/west transom windows.
    for i in range(3):
        x0 = -11.58+i*7.72
        add_box(bm_glass,x0+7.69,0.,9.49,.078,12.74,2.32)
        for side in (-1.,1.):
            add_box(bm_glass,x0+3.86,side*6.17,5.5,7.67,.035,5.29)
    for sx in (-1.,1.):
        add_box(bm_glass,sx*11.49,-.66,5.12,.05,11.21,6.52)
    # Side sill gold Kapton thermal conduits (Y = +-6.90, Z = 1.92)
    for side in (-1.0, 1.0):
        add_cyl(bm_kapton, 0.0, side * 6.86, 1.92, 0.20, 0.20, 23.8, segs=12, axis="X")
        for rx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_cyl(bm_carbon, rx, side * 6.86, 1.92, 0.24, 0.24, 0.24, segs=12, axis="X")

    # 4. External Thermal Radiator Louvres (2 end bays x 2 sides x 5 amber slats + side frame)
    for bx in (-10.,10.):
        for side in (-1.0, 1.0):
            # side louvre frame
            add_box(bm_carbon, bx - 1.62, side * 6.62, 2.92, 0.14, 0.36, 2.36)
            add_box(bm_carbon, bx + 1.62, side * 6.62, 2.92, 0.14, 0.36, 2.36)
            for k in range(5):
                lz = 2.52 + k * 0.34
                add_box(bm_amber, bx, side * 6.66, lz, 3.16, 0.34, 0.10, rot_euler=(side * 0.28, 0.0, 0.0))

    # 5. Shop Floor Deck & Elevated Rear Catwalk Grating
    add_box(bm_deck, 0.0, 0.0, 0.14, 22.9, 11.2, 0.24)
    # Catwalk along Y = +4.45..+5.45, Z = 3.05
    add_box(bm_deck, 0.0, 4.95, 3.05, 22.8, 1.05, 0.14)
    # Catwalk carbon support brackets & safety handrails (OxideAmber)
    for rx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
        add_box(bm_carbon, rx, 5.15, 1.62, 0.22, 0.90, 2.86)
        add_box(bm_amber, rx, 4.46, 3.60, 0.08, 0.08, 1.02)
    add_box(bm_amber, 0.0, 4.46, 4.10, 22.6, 0.08, 0.08)
    add_box(bm_amber, 0.0, 4.46, 3.62, 22.6, 0.06, 0.06)

    # 6. Twin Cylindrical CNC Lathe Pods (X = -5.5 and +5.5, centered near Y = 0.4, Z = 2.15)
    for lx in (-5.6, 5.6):
        # Carbon & Titanium machine bed
        add_box(bm_carbon, lx, 0.45, 0.86, 5.4, 2.10, 1.25, bevel=0.05)
        add_box(bm_amber, lx, 0.45, 1.54, 5.2, 1.95, 0.22)
        # Main lathe drum cylinder
        add_cyl(bm_lathes, lx, 0.45, 2.38, 1.05, 1.05, 4.6, segs=20, axis="X")
        # Headstock & chuck rings + gold Kapton collar
        add_cyl(bm_carbon, lx - 2.15, 0.45, 2.38, 1.18, 1.18, 0.85, segs=20, axis="X")
        add_cyl(bm_kapton, lx + 1.55, 0.45, 2.38, 1.14, 1.14, 0.42, segs=20, axis="X")
        add_cyl(bm_lathes, lx + 2.25, 0.45, 2.38, 0.72, 0.72, 0.90, segs=16, axis="X")
        # Glowing cyan status beacons along lathe pod bed & spindle ring
        add_box(bm_cyan, lx, -0.58, 1.56, 3.8, 0.12, 0.14)
        add_cyl(bm_cyan, lx - 1.65, 0.45, 2.38, 1.12, 1.12, 0.16, segs=20, axis="X")

    # Central Rotary Tool Carousel & Pedestal (X = 0.0, Y = 0.0)
    add_cyl(bm_carbon, 0.0, 0.0, 0.65, 1.75, 1.95, 0.80, segs=20, axis="Z")
    add_cyl(bm_cyan, 0.0, 0.0, 1.12, 1.62, 1.62, 0.18, segs=20, axis="Z")
    add_cyl(bm_gantry, 0.0, 0.0, 2.10, 1.35, 1.15, 1.85, segs=18, axis="Z")
    add_cyl(bm_kapton, 0.0, 0.0, 3.25, 0.82, 0.82, 0.55, segs=16, axis="Z")
    add_cyl(bm_lathes, 0.0, 0.0, 4.10, 0.48, 0.36, 1.25, segs=16, axis="Z")

    # 7. Overhead Double-Girder Gantry Tool Bridge (OxideAmberGantryEnamel, X in [-11.2, 11.2], Z in [4.8, 7.5])
    for gy in (-3.9, 3.9):
        add_box(bm_carbon, 0.0, gy, 5.45, 22.4, 0.42, 0.48)
        for rx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_box(bm_carbon, rx, gy * 1.12, 2.90, 0.34, 0.55, 5.35)
    # Moving double gantry bridge spanning Y across X = -1.2..+1.2
    for gx in (-1.05, 1.05):
        add_box(bm_gantry, gx, 0.0, 6.35, 0.52, 8.80, 0.85, bevel=0.04)
    # End trucks & overhead hoist trolley
    add_box(bm_gantry, 0.0, -4.15, 6.07, 3.10, 0.65, 0.88, bevel=0.03)
    add_box(bm_gantry, 0.0, 4.15, 6.07, 3.10, 0.65, 0.88, bevel=0.03)
    add_box(bm_carbon, 0.0, 0.0, 7.05, 2.65, 2.15, 0.78, bevel=0.05)
    add_cyl(bm_gantry, 0.0, 0.0, 5.65, 0.55, 0.55, 1.85, segs=16, axis="Z")
    add_cyl(bm_cyan, 0.0, 0.0, 4.65, 0.62, 0.62, 0.22, segs=16, axis="Z")

    # Additional carbon truss cross-struts to deliver rich skeletal industrial detail
    for sx in (-8.0, -4.0, 4.0, 8.0):
        for side in (-1.0, 1.0):
            add_box(bm_carbon, sx, side * 4.75, 2.88, 0.20, 0.20, 5.68, rot_euler=(side * 0.3, 0.0, 0.0))

    create_mesh_obj("ArmoredKeelHull", bm_hull, mats["ti_hull"])
    create_mesh_obj("TitaniumDeckRibsAndFlanges", bm_ribs, mats["ti_ribs"])
    create_mesh_obj("DarkCarbonTrussAndRails", bm_carbon, mats["carbon"])
    create_mesh_obj("ExternalThermalLouvres", bm_amber, mats["amber"])
    create_mesh_obj("GantryToolBridgeAndCarousels", bm_gantry, mats["amber"])
    create_mesh_obj("CylindricalCNCLathePods", bm_lathes, mats["ti_ribs"])
    create_mesh_obj("GoldKaptonThermalBlankets", bm_kapton, mats["kapton"])
    create_mesh_obj("ShopFloorAndCatwalkGrating", bm_deck, mats["grating"])
    create_mesh_obj("OrbitalCanopyGlazing", bm_glass, mats["glass"])
    create_mesh_obj("CyanCNCStatusBeacons", bm_cyan, mats["cyan"])
    create_mesh_obj("TungstenWorkbayStrips", bm_warm, mats["tungsten"])


# ---------------------------------------------------------------------------
# glTF Export (GLB -> embedded UTF-8 glTF, zero cameras/lights/skins/anims)
# ---------------------------------------------------------------------------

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
    add_maps(doc)
    out_path.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")


def parse_out_arg() -> Path:
    argv = sys.argv
    if "--" in argv:
        args = argv[argv.index("--") + 1:]
    else:
        args = []
    if "--out" in args:
        idx = args.index("--out")
        if idx + 1 >= len(args):
            raise SystemExit("--out requires a path")
        return Path(args[idx + 1]).resolve()
    return Path(__file__).resolve().parent / "part.gltf"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build_chassis_and_shop()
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


def sample(n, fn):
    return [V(fn(i/n)) for i in range(n+1)]


def bezier(a, b, c, d, n=14):
    return sample(n, lambda t: V(a)*(1-t)**3 + V(b)*(3*t*(1-t)**2) + V(c)*(3*t*t*(1-t)) + V(d)*t**3)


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


def tube(mat, pts, radius, n=8, ref=None, close=False):
    pts = list(map(V,pts))
    profiles = []
    for j,p in enumerate(pts):
        w = ((pts[(j+1)%len(pts)] if j<len(pts)-1 or close else p) -
             (pts[j-1] if j or close else p)).normalized()
        u,v,w = frame(w,ref)
        ref = u
        r = radius[j] if isinstance(radius,(list,tuple)) else radius
        profiles.append([p+(u*cos(tau*i/n)+v*sin(tau*i/n))*r for i in range(n)])
    loft(mat,profiles,closed=close)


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
    # Three north lights, sloped service panels and an open work bay.
    orange=material('Flame enamel','eb5929',.27,.32,'enamel',coat=.54,glow=('bf361a',.095))
    slate=material('Navy powdercoat','253755',.38,.42,'brushed',coat=.23,glow=('506f92',.048))
    pale=material('Oxide primer','eddac1',.36,.36,'enamel',coat=.31)
    graphite=material('Gunblue alloy','132238',.55,.37,glow=('466896',.047))
    brass=material('Aluminium bronze','d98c42',.7,.28,coat=.3)
    light=material('Task lights','ffe5aa',.08,.28,glow=('ffca6d',3.1))
    led=material('State indicators','9ef5ff',.13,.36,glow=('65dfff',3.8))

    def rail(mat,a,b,wide,deep=None):
        line=V(b)-V(a)
        block(mat,(V(a)+V(b))/2,(wide,deep or wide,line.length),
              rot=line.to_track_quat('Z','X').to_matrix())

    for s in (-1,1):
        y=6.37*s
        block(slate,(0,y,8.24),(23.6,.56,.76),.067)
        block(orange,(0,y+s*.32,8.5),(23.55,.12,.24))
        block(light,(0,y+s*.31,7.98),(22.97,.13,.083))
        block(slate,(0,y,2.22),(23.42,.34,.33))
        block(light,(0,y,2.36),(22.98,.38,.075))
        for x in (-11.58,-3.86,3.86,11.58):
            block(orange,(x,y,5.23),(.64,.67,7.1),.08)
            block(slate,(x,y+.35*s,5.06),(.33,.08,4.38))
            for k in (-1,1):
                z=5.29+2.34*k
                block(pale,(x,y+s*.35,z),(.56,.13,.33))
                rod(graphite,(x,y+.36*s,z),(x,y+.49*s,z),.12,8)
            for k in (-1,1):
                end=x+k*1.79
                if abs(end)>11.8: continue
                rail(brass,(x,y,6.28),(end,y,8.22),.22)
        # Continuous outer truss supporting the elevated rail running through the shop.
        for x in (-10,-6,-2,2,6,10):
            block(orange,(x,4.43*s,5.53),(1.28,.49,.63))
            block(light,(x,4.7*s,5.54),(.86,.093,.16))
            rail(slate,(x,4.32*s,5.52),(x,6.26*s,8.15),.24)
            for k in (-1,1):
                rail(orange,(x,4.31*s,4.18),(x+k,4.11*s,5.49),.21)
    for j in range(3):
        x0=-11.58+7.72*j
        x=x0+3.86
        slope=radians(16.7)
        # A raised front truss and inset inspection cover follow each roof slope.
        block(graphite,(x,0,9.56),(8.,12.47,.28),rot=(0,-slope,0))
        for y in (-4.39,-1.47,1.47,4.39):
            block(slate,(x,y,9.72),(7.57,2.77,.095),rot=(0,-slope,0))
            for k in (-1,1):
                block(brass,(x,y+1.18*k,9.79),(7.29,.113,.102),rot=(0,-slope,0))
            block(pale,(x+.3,y,9.91),(5.12,1.59,.1),rot=(0,-slope,0))
            for k in range(9):
                d=(k-4)*.5
                block(graphite,(x+.3+d,y,9.99+.3*d),(.26,1.33,.11),rot=(0,-slope,0))
        for y in (-6.31,6.31):
            block(orange,(x,y,9.62),(8.06,.49,.48),rot=(0,-slope,0))
            block(slate,(x0+7.71,y,9.56),(.32,.4,2.6))
            for dx in (1.98,3.92,5.86):
                rail(slate,(x0+dx,y,8.35),(x0+dx,y,8.54+dx*.298),.21)
                rail(pale,(x0+dx,y,8.4),(x0+dx+1.82,y,8.57+(dx+1.82)*.29),.14)
        for y in (-4.,-2.,0.,2.,4.):
            block(pale,(x0+7.69,y,9.49),(.13,.18,2.36))
        block(orange,(x0+7.63,0,10.78),(.38,12.86,.43))
        block(light,(x0+7.5,0,10.77),(.245,12.34,.19))
        block(slate,(x0,0,8.41),(.44,12.88,.56))
    # Endposts, radiant extractors with curved vanes and bolted housings.
    for s in (-1,1):
        ax=X*s
        block(slate,(11.51*s,0,8.31),(.42,12.74,.57))
        block(orange,(11.51*s,0,5.09),(.5,.4,6.64))
        block(slate,(11.36*s,3.08,5.1),(.46,5.85,6.4),.12)
        block(orange,(11.62*s,3.08,5.1),(.23,5.22,5.51),.08)
        c=ax*11.63+Y*3.08+Z*5.1
        rod(graphite,c,c+ax*.15,2.36,32)
        turn(brass,c,[(.08,2.2),(.19,2.37),(.31,2.3),(.32,2.13),(.15,2.05)],36,ax,closed=True)
        turn(pale,c,[(.11,.62),(.25,.71),(.31,.55)],20,ax)
        rod(led,c+ax*.28,c+ax*.35,.31,16)
        for i in range(10):
            a=tau*i/10
            p=Y*cos(a)+Z*sin(a)
            q=ax.cross(p)
            # Slightly twisted blades seated in the hub.
            rows=[]
            for r,w,bias,t in ((.5,.14,0,.02),(.9,.23,.07,.055),
                               (1.65,.34,.03,.073),(1.99,.24,-.11,.025)):
                rows.append([c+ax*(.246+h+k*t)+p*r+q*(k*w+bias)
                             for k,h in ((-1,-.026),(-1,.026),(1,.026),(1,-.026))])
            loft(pale if i in (1,5) else slate if i else orange,rows)
            d=c+p*2.23
            rod(light if i%2 else graphite,d+ax*.26,d+ax*.36,.086,6)
        # Docking doors and threshold hazard paint.
        for y in (-4.39,4.39):
            block(slate,(11.94*s,y,.29),(.11,3.21,2.48))
            for i in range(5):
                block(orange,(11.973*s,y+(i-2)*.53,.37),(.053,.25,1.47),rot=(.31,0,0))
            block(light,(11.984*s,y,1.38),(.032,2.92,.14))
        for i in (-1,1):
            block(orange,(11.674*s,-2.87+i*2.32,5.05),(.32,.21,6.56))
        # The aisle is protected by a low picket and a sliding warning rail.
        for j in range(7):
            block(brass,((j-3)*3.7,5.98*s,2.71),(.098,.19,1.08))
        block(brass,(0,5.98*s,3.19),(22.38,.21,.1))
    # Flexible supply loops and a directional bar on each moving truck.
    for s in (-1,1):
        c=Y*4.4*s
        block(slate,c+Z*6.12,(3.32,.36,.77),.06)
        for j in range(7):
            block(orange,c+X*(j-3)*.4+Y*.2*s+Z*6.12,(.21,.1,.7),rot=(0,-.36,0))
        tube(orange,bezier(c+Z*6.49,c+Z*8.92,Y*2.4*s+Z*7.24,Y*s+Z*7.21),.105,9)
        tube(graphite,bezier(c+X*.26+Z*6.49,c+X*.26+Z*8.35,
                              Y*2.4*s+X*.26+Z*7.13,Y*s+X*.26+Z*7.13),.089,8)
        for i in (-1,1):
            b=X*1.16*i+Z*6.13+Y*4.62*s
            rod(pale,b-Y*.2*s,b+Y*.08*s,.24,12)
            rod(led,b+Y*.06*s,b+Y*.105*s,.142,10)
    # Enamel berth numbers and recessed lower guard bars on both end doors.
    for s in (-1,1):
        for j,segments in enumerate(('abcedf','bcfg')):
            for seg in segments:
                u,v,w,h={'a':(0,.7,.87,.15),'b':(.39,.35,.16,.71),'c':(.39,-.35,.16,.71),
                         'd':(0,-.7,.87,.15),'e':(-.39,-.35,.16,.71),'f':(-.39,.35,.16,.71),
                         'g':(0,0,.87,.15)}[seg]
                block(pale,(11.97*s,s*(u+j*1.24-.62),.78+.79*v),(.053,w,.82*h))
        block(orange,(11.96*s,0,.09),(.076,4.29,.12))
        for k in (-1,1):
            for y in (-1.99,1.99):
                rod(brass,(11.91*s,y,.36+k*.93),(11.988*s,y,.36+k*.93),.1,7)
        for j in (-8.,0.,8.):
            p=V((j,6.72*s,8.13))
            block(orange,p,(1.45,.18,.67),.046)
            for i in (-1,0,1):
                block(pale,p+Y*.094*s+X*.32*i,(.16,.04,.49),rot=(0,.32,0))
        for x in (-6.,-2.,2.,6.):
            c=V((x,6.98*s,.58))
            block(graphite,c,(1.32,.104,.54),.04)
            for j in (-1,0,1):
                block(led,c+Y*s*.063+X*.36*j,(.19,.04,.26))
            for u in (-1,1):
                block(orange,c+X*u*1.17-Y*.041*s,(.48,.18,.81),.04)
                rod(graphite,c+X*1.17*u,c+X*1.17*u+Y*.127*s,.14,8)
    # Bright seals are fitted to the lower edge of the roof clerestories.
    for i in range(3):
        x=-3.86+7.72*i
        block(orange,(x,0,8.61),(.36,12.61,.28))
        block(light,(x+.18,0,8.72),(.13,12.58,.083))

    mesh_objects()


if __name__ == "__main__":
    main()
