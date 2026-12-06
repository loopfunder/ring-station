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


def add_arch_segment_x(bm, x0, x1, y_rad, z_base, z_peak, thick_r, theta0, theta1, segs=12):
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
        part.faces.new([ring_out_0[i], ring_out_0[i + 1], ring_out_1[i + 1], ring_out_1[i]])
        part.faces.new([ring_in_0[i + 1], ring_in_0[i], ring_in_1[i], ring_in_1[i + 1]])
        part.faces.new([ring_in_0[i], ring_in_0[i + 1], ring_out_0[i + 1], ring_out_0[i]])
        part.faces.new([ring_out_1[i], ring_out_1[i + 1], ring_in_1[i + 1], ring_in_1[i]])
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


def build_cryo_depot():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "ti", (0.58, 0.62, 0.68), 0.88, 0.34, "brushed", 101),
        "ti_ribs": _make_textured_mat("MachinedTitaniumRibs", "ti_rib", (0.72, 0.76, 0.82), 0.90, 0.28, "brushed", 107, coat=0.25, coat_rough=0.18),
        "carbon": _make_textured_mat("DarkCarbonExoskeleton", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 113),
        "grating": _make_textured_mat("CatwalkSteelGrating", "deck", (0.24, 0.26, 0.30), 0.72, 0.48, "grating", 127),
        "kapton": _make_textured_mat("GoldKaptonCryoMLI", "kapton", (0.85, 0.60, 0.14), 0.92, 0.26, "kapton", 131),
        "frosted": _make_textured_mat("FrostedCryoTitaniumShell", "frosted", (0.78, 0.83, 0.88), 0.86, 0.24, "frosted", 137, coat=0.38, coat_rough=0.20),
        "valve": _make_textured_mat("CryoHazardValveEnamel", "valve", (0.78, 0.32, 0.08), 0.30, 0.32, "enamel", 149, coat=0.40, coat_rough=0.15),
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

    # 2. Twin Mating Flanges (X = +-12.0) with Gold Kapton Arched Flange Collars
    for sx in (-1.0, 1.0):
        fx = sx * 11.74
        add_arch_segment_x(bm_ribs, sx * 11.48 if sx > 0 else -12.0, 12.0 if sx > 0 else -11.48,
                           7.00, 1.82, 11.84, 1.02, 0.0, math.pi, segs=18)
        # Gold Kapton arched collar inside end flange
        add_arch_segment_x(bm_kapton, sx * 11.30 if sx > 0 else -11.65, 11.65 if sx > 0 else -11.30,
                           6.18, 1.82, 11.15, 0.34, 0.04, math.pi - 0.04, segs=16)
        add_box(bm_ribs, fx, 0.0, 0.15, 0.52, 13.6, 3.30)
        add_box(bm_carbon, sx * 11.88, 0.0, 0.35, 0.26, 4.85, 2.55)
        add_box(bm_ribs, sx * 11.82, 0.0, 0.35, 0.16, 4.20, 2.05)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_gauge, sx * 11.90, ly, lz, 0.18, 0.28, 0.34)
        # Flange cryo coupler bosses
        for side in (-1.0, 1.0):
            add_cyl(bm_kapton, sx * 11.68, side * 6.55, 2.55, 0.42, 0.42, 0.65, segs=14, axis="Y")
            add_cyl(bm_valves, sx * 11.68, side * 6.72, 2.55, 0.30, 0.30, 0.22, segs=14, axis="Y")

    # 3. Arched Ribs + Carbon Exoskeleton + Dorsal Spine + Canopy Glazing
    for rx in (-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
        x0, x1 = max(-12.0, rx - 0.26), min(12.0, rx + 0.26)
        if abs(rx) < 11.5:
            add_arch_segment_x(bm_ribs, x0, x1, 6.96, 1.82, 11.84, 0.72, 0.0, math.pi, segs=16)
        add_arch_segment_x(bm_carbon, x0 + 0.06, x1 - 0.06, 6.18, 1.82, 11.12, 0.34, 0.06, math.pi - 0.06, segs=14)

    for theta_deg in (30, 56, 78, 102, 124, 150):
        th = math.radians(theta_deg)
        py, pz = 6.26 * math.cos(th), 1.82 + 9.25 * math.sin(th)
        add_box(bm_carbon, 0.0, py, pz, 23.8, 0.20, 0.22, rot_euler=(th, 0.0, 0.0))
    for theta_deg in (44, 136):
        th = math.radians(theta_deg)
        py, pz = 5.95 * math.cos(th), 1.82 + 8.92 * math.sin(th)
        for bx in bay_centers:
            add_box(bm_amber, bx, py, pz, 3.30, 0.12, 0.14)

    add_box(bm_ribs, 0.0, 0.0, 11.68, 23.8, 0.92, 0.32)
    add_cyl(bm_kapton, 0.0, 0.0, 11.68, 0.16, 0.16, 23.8, segs=12, axis="X")

    # Upper curved glazing canopy (theta 35..145 deg, leaving lower side manifolds visible)
    for i_bay in range(6):
        bx0 = -11.65 + i_bay * 4.0
        bx1 = bx0 + 3.30
        n_seg = 8
        part = bmesh.new()
        th0, th1 = math.radians(34.0), math.radians(146.0)
        r_y, r_z = 6.24, 9.26
        r0, r1 = [], []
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

    # 4. Six Large Spherical Cryo Propellant Tanks (3x2 at X={-6,0,6}, Y={-2.05, 2.05}, Z=3.45)
    for tx in (-6.0, 0.0, 6.0):
        for ty in (-2.05, 2.05):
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
            add_sphere(bm_tanks, hx, hy, 7.55, 0.85, u_segs=16, v_segs=10)
            add_cyl(bm_valves, hx, hy, 7.55, 0.92, 0.92, 0.16, segs=16, axis="Z")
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
            add_cyl(bm_pipes, bx - 0.65, side * 6.10, 4.35, 0.15, 0.15, 3.20, segs=10, axis="Z")
            add_cyl(bm_valves, bx + 0.55, side * 6.76, 3.15, 0.24, 0.24, 0.14, segs=12, axis="Y")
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
    create_mesh_obj("TitaniumArchRibsAndCradles", bm_ribs, mats["ti_ribs"])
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


if __name__ == "__main__":
    main()
