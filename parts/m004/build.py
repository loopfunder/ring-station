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
    bsdf.inputs["Alpha"].default_value = 0.22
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


def add_arch_segment_x(bm, x0, x1, y_rad, z_base, z_peak, thick_r, theta0, theta1, segs=12):
    """Build a closed curved arch beam spanning [x0, x1] in X, with elliptical profile in YZ."""
    part = bmesh.new()
    ring_out_0, ring_in_0, ring_out_1, ring_in_1 = [], [], [], []
    rx_out = y_rad
    rz_out = z_peak - z_base
    rx_in = y_rad - thick_r
    rz_in = rz_out - thick_r
    for i in range(segs + 1):
        t = theta0 + (theta1 - theta0) * (i / segs)
        ct, st = math.cos(t), math.sin(t)
        yo, zo = rx_out * ct, z_base + rz_out * st
        yi, zi = rx_in * ct, z_base + rz_in * st
        ring_out_0.append(part.verts.new((x0, yo, zo)))
        ring_in_0.append(part.verts.new((x0, yi, zi)))
        ring_out_1.append(part.verts.new((x1, yo, zo)))
        ring_in_1.append(part.verts.new((x1, yi, zi)))
    for i in range(segs):
        # outer, inner, x0 side, x1 side
        part.faces.new([ring_out_0[i], ring_out_0[i + 1], ring_out_1[i + 1], ring_out_1[i]])
        part.faces.new([ring_in_0[i + 1], ring_in_0[i], ring_in_1[i], ring_in_1[i + 1]])
        part.faces.new([ring_in_0[i], ring_in_0[i + 1], ring_out_0[i + 1], ring_out_0[i]])
        part.faces.new([ring_out_1[i], ring_out_1[i + 1], ring_in_1[i + 1], ring_in_1[i]])
    # end caps
    part.faces.new([ring_out_0[0], ring_out_1[0], ring_in_1[0], ring_in_0[0]])
    part.faces.new([ring_in_0[segs], ring_in_1[segs], ring_out_1[segs], ring_out_0[segs]])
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
        fx = sx * 11.74
        # Outer arch flange ring & lower bulkhead
        add_arch_segment_x(bm_ribs, sx * 11.48 if sx > 0 else -12.0, 12.0 if sx > 0 else -11.48,
                           7.00, 1.82, 11.84, 1.02, 0.0, math.pi, segs=18)
        # End bulkhead wall around pressure hatch
        add_box(bm_ribs, fx, 0.0, 0.15, 0.52, 13.6, 3.30)
        # Recessed central dark pressure hatch
        add_box(bm_carbon, sx * 11.88, 0.0, 0.35, 0.26, 4.85, 2.55)
        add_box(bm_ribs, sx * 11.82, 0.0, 0.35, 0.16, 4.20, 2.05)
        # 4 glowing cyan docking alignment latches per flange
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.90, ly, lz, 0.18, 0.28, 0.34)

    # 3. Seven Arched Titanium Ribs + Carbon Truss Bracing + Dorsal Spine + Canopy Glazing
    rib_xs = [-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0]
    for rx in rib_xs:
        x0 = max(-12.0, rx - 0.26)
        x1 = min(12.0, rx + 0.26)
        if abs(rx) < 11.5:
            add_arch_segment_x(bm_ribs, x0, x1, 6.96, 1.82, 11.84, 0.72, 0.0, math.pi, segs=16)
        # Inner dark carbon truss rib chord
        add_arch_segment_x(bm_carbon, x0 + 0.06, x1 - 0.06, 6.18, 1.82, 11.12, 0.34, 0.06, math.pi - 0.06, segs=14)

    # Longitudinal carbon purlins & warm light bars along the canopy curve
    for theta_deg in (24, 52, 74, 106, 128, 156):
        th = math.radians(theta_deg)
        py = 6.28 * math.cos(th)
        pz = 1.82 + 9.25 * math.sin(th)
        add_box(bm_carbon, 0.0, py, pz, 23.8, 0.22, 0.24, rot_euler=(th, 0.0, 0.0))
    for theta_deg in (34, 62, 118, 146):
        th = math.radians(theta_deg)
        py = 5.95 * math.cos(th)
        pz = 1.82 + 8.92 * math.sin(th)
        for bx in bay_centers:
            add_box(bm_warm, bx, py, pz, 3.30, 0.12, 0.14)

    # Dorsal titanium spine & gold Kapton ridge conduit
    add_box(bm_ribs, 0.0, 0.0, 11.68, 23.8, 0.92, 0.32)
    add_cyl(bm_kapton, 0.0, 0.0, 11.68, 0.16, 0.16, 23.8, segs=12, axis="X")
    # Side sill gold Kapton thermal conduits (Y = +-6.90, Z = 1.92)
    for side in (-1.0, 1.0):
        add_cyl(bm_kapton, 0.0, side * 6.86, 1.92, 0.20, 0.20, 23.8, segs=12, axis="X")
        for rx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_cyl(bm_carbon, rx, side * 6.86, 1.92, 0.24, 0.24, 0.24, segs=12, axis="X")

    # Curved OrbitalCanopyGlazing panels spanning the 6 bays (theta 18..162 deg)
    for i_bay in range(6):
        bx0 = -11.65 + i_bay * 4.0
        bx1 = bx0 + 3.30
        n_seg = 10
        part = bmesh.new()
        th0, th1 = math.radians(17.0), math.radians(163.0)
        r_y, r_z = 6.24, 9.26
        r0 = []
        r1 = []
        for s in range(n_seg + 1):
            t = th0 + (th1 - th0) * (s / n_seg)
            py, pz = r_y * math.cos(t), 1.82 + r_z * math.sin(t)
            r0.append(part.verts.new((bx0, py, pz)))
            r1.append(part.verts.new((bx1, py, pz)))
        for s in range(n_seg):
            part.faces.new([r0[s], r0[s + 1], r1[s + 1], r1[s]])
        _apply_box_uv(part, 0.2)
        vmap = {v: bm_glass.verts.new(v.co) for v in part.verts}
        uv_s = part.loops.layers.uv.verify()
        uv_d = bm_glass.loops.layers.uv.verify()
        for f in part.faces:
            nf = bm_glass.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for ls, ld in zip(f.loops, nf.loops):
                ld[uv_d].uv = ls[uv_s].uv
        part.free()

    # 4. External Thermal Radiator Louvres (6 bays x 2 sides x 5 amber slats + side frame)
    for bx in bay_centers:
        for side in (-1.0, 1.0):
            # side louvre frame
            add_box(bm_carbon, bx - 1.62, side * 6.62, 3.22, 0.14, 0.36, 1.62)
            add_box(bm_carbon, bx + 1.62, side * 6.62, 3.22, 0.14, 0.36, 1.62)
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
            add_box(bm_carbon, rx, gy * 1.12, 3.80, 0.34, 0.55, 3.40)
    # Moving double gantry bridge spanning Y across X = -1.2..+1.2
    for gx in (-1.05, 1.05):
        add_box(bm_gantry, gx, 0.0, 6.35, 0.52, 8.80, 0.85, bevel=0.04)
    # End trucks & overhead hoist trolley
    add_box(bm_gantry, 0.0, -4.15, 6.15, 3.10, 0.65, 0.72, bevel=0.03)
    add_box(bm_gantry, 0.0, 4.15, 6.15, 3.10, 0.65, 0.72, bevel=0.03)
    add_box(bm_carbon, 0.0, 0.0, 7.05, 2.65, 2.15, 0.78, bevel=0.05)
    add_cyl(bm_gantry, 0.0, 0.0, 5.65, 0.55, 0.55, 1.85, segs=16, axis="Z")
    add_cyl(bm_cyan, 0.0, 0.0, 4.65, 0.62, 0.62, 0.22, segs=16, axis="Z")

    # Additional carbon truss cross-struts to deliver rich skeletal industrial detail
    for sx in (-8.0, -4.0, 4.0, 8.0):
        for side in (-1.0, 1.0):
            add_box(bm_carbon, sx, side * 4.9, 4.1, 0.20, 0.20, 2.8, rot_euler=(side * 0.42, 0.0, 0.0))

    create_mesh_obj("ArmoredKeelHull", bm_hull, mats["ti_hull"])
    create_mesh_obj("TitaniumArchRibsAndFlanges", bm_ribs, mats["ti_ribs"])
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


if __name__ == "__main__":
    main()
