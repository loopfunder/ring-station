"""Procedural Blender 5.3.0 generator for Ring Station berth m009: Centrifuge Medical Clinic."""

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
    fx, fy = x * period, y * period
    ix, iy = int(math.floor(fx)) % period, int(math.floor(fy)) % period
    tx, ty = fx - math.floor(fx), fy - math.floor(fy)
    tx, ty = tx * tx * (3.0 - 2.0 * tx), ty * ty * (3.0 - 2.0 * ty)
    ix1, iy1 = (ix + 1) % period, (iy + 1) % period
    return ((_hash2(ix, iy, seed) * (1.0 - tx) + _hash2(ix1, iy, seed) * tx) * (1.0 - ty) +
            (_hash2(ix, iy1, seed) * (1.0 - tx) + _hash2(ix1, iy1, seed) * tx) * ty)


def _fbm(u, v, seed, base_period=8):
    val, amp, p = 0.0, 0.5, base_period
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
                panel = 1.0 - (0.14 if (abs((u * 4.0) % 1.0 - 0.5) > 0.485 or abs((v * 4.0) % 1.0 - 0.5) > 0.485) else 0.0)
                h = (0.55 * streak + 0.45 * fb) * panel
                shade = (0.88 + 0.20 * streak) * panel
                r_loc = max(0.08, min(0.95, roughness + (0.5 - streak) * 0.14))
            elif pattern == "ceramic":
                tile = 1.0 - (0.10 if (abs((u * 4.0) % 1.0 - 0.5) > 0.48 or abs((v * 4.0) % 1.0 - 0.5) > 0.48) else 0.0)
                h = (0.7 + 0.3 * fb) * tile
                shade = (0.93 + 0.09 * fb) * tile
                r_loc = max(0.30, min(0.78, roughness + (0.5 - fb) * 0.12))
            elif pattern == "carbon":
                twill = 0.5 + 0.5 * math.sin((u * 32.0 + v * 32.0) * math.pi) * math.cos((u * 32.0 - v * 32.0) * math.pi)
                h = 0.6 * twill + 0.4 * fb
                shade = 0.80 + 0.35 * twill + 0.10 * fb
                r_loc = max(0.15, min(0.92, roughness + (0.5 - twill) * 0.16))
            elif pattern == "copper":
                streak = _vnoise(u * 0.3, v, 24, seed + 5) * 0.55 + fb * 0.45
                h = streak
                shade = 0.86 + 0.26 * streak
                r_loc = max(0.14, min(0.65, roughness + (0.5 - streak) * 0.14))
            elif pattern == "deck":
                gx = abs((u * 12.0) % 1.0 - 0.5)
                gy = abs((v * 12.0) % 1.0 - 0.5)
                rib = 1.0 if (gx > 0.36 or gy > 0.36) else 0.35
                h = rib * (0.8 + 0.2 * fb)
                shade = (0.65 + 0.42 * rib) * (0.9 + 0.12 * fb)
                r_loc = max(0.25, min(0.92, roughness + (1.0 - rib) * 0.20))
            else:
                h = fb
                shade = 0.90 + 0.18 * fb
                r_loc = roughness

            heights[idx] = h
            p4 = idx * 4
            albedo_px[p4] = max(0.0, min(1.0, base_rgb[0] * shade))
            albedo_px[p4 + 1] = max(0.0, min(1.0, base_rgb[1] * shade))
            albedo_px[p4 + 2] = max(0.0, min(1.0, base_rgb[2] * shade))
            albedo_px[p4 + 3] = 1.0
            mr_px[p4] = 1.0
            mr_px[p4 + 1] = r_loc
            mr_px[p4 + 2] = metallic
            mr_px[p4 + 3] = 1.0

    norm_px = [0.0] * (n * 4)
    for y in range(size):
        ym, yp = (y - 1) % size, (y + 1) % size
        for x in range(size):
            xm, xp = (x - 1) % size, (x + 1) % size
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


def _make_textured_mat(name, prefix, base_rgb, metallic, roughness, pattern, seed, use_normal=True, use_mr=True, tex_size=256):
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

    if use_mr:
        tex_mr = nt.nodes.new("ShaderNodeTexImage")
        tex_mr.image = img_mr
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.mode = "RGB"
        nt.links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

    if use_normal:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.image = img_nrm
        nrm_node = nt.nodes.new("ShaderNodeNormalMap")
        nrm_node.inputs["Strength"].default_value = 0.65
        nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
        nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_simple_mat(name, base_rgb, metallic, roughness):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def _make_emissive_mat(name, base_rgb, em_rgb, strength):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["Roughness"].default_value = 0.22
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
    bsdf.inputs["Metallic"].default_value = 0.14
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["Alpha"].default_value = 0.22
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


def add_arch_segment_x(bm, x0, x1, y_rad, z_base, z_peak, thick_r, theta0, theta1, segs=16):
    part = bmesh.new()
    ring_out_0, ring_in_0, ring_out_1, ring_in_1 = [], [], [], []
    rx_out, rz_out = y_rad, z_peak - z_base
    rx_in, rz_in = y_rad - thick_r, rz_out - thick_r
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


def add_ring_torus(bm, cx, cy, cz, major_r, minor_r, maj_segs=24, min_segs=10):
    part = bmesh.new()
    rings = []
    for i in range(maj_segs):
        phi = 2.0 * math.pi * (i / maj_segs)
        cp, sp = math.cos(phi), math.sin(phi)
        ring = []
        for j in range(min_segs):
            th = 2.0 * math.pi * (j / min_segs)
            rr = major_r + minor_r * math.cos(th)
            zz = cz + minor_r * math.sin(th)
            ring.append(part.verts.new((cx + rr * cp, cy + rr * sp, zz)))
        rings.append(ring)
    for i in range(maj_segs):
        ni = (i + 1) % maj_segs
        for j in range(min_segs):
            nj = (j + 1) % min_segs
            f = part.faces.new([rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]])
            f.smooth = True
    _finalize_shell(bm, part)


def create_mesh_obj(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_medical_clinic():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "titanium", (0.56, 0.60, 0.66), 0.88, 0.34, "brushed", 301),
        "ti_trim": _make_textured_mat("MachinedTitaniumTrim", "ti_trim", (0.72, 0.76, 0.82), 0.90, 0.28, "brushed", 311),
        "carbon": _make_textured_mat("DarkCarbonTruss", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 317, use_normal=False),
        "ceramic": _make_textured_mat("AerospaceCeramicCladding", "ceramic", (0.88, 0.89, 0.91), 0.12, 0.58, "ceramic", 331, use_mr=False),
        "copper": _make_textured_mat("CopperThermalBaffle", "copper", (0.68, 0.38, 0.18), 0.88, 0.30, "copper", 337),
        "deck": _make_textured_mat("CompositeConcourseDeck", "deck", (0.28, 0.30, 0.34), 0.35, 0.52, "deck", 347, use_normal=False),
        "foliage": _make_simple_mat("HydroponicTerraceFoliage", (0.11, 0.24, 0.09), 0.02, 0.78),
        "glass": _make_glass_mat("OrbitalCanopyGlazing"),
        "cyan": _make_emissive_mat("OrbitalNavBeacon", (0.24, 0.62, 0.84), (0.25, 0.72, 1.0), 3.6),
        "warm": _make_emissive_mat("TungstenConcourseLight", (0.98, 0.78, 0.46), (1.0, 0.70, 0.30), 4.5),
    }

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_carbon = bmesh.new()
    bm_ceramic = bmesh.new()
    bm_copper = bmesh.new()
    bm_deck = bmesh.new()
    bm_foliage = bmesh.new()
    bm_glass = bmesh.new()
    bm_cyan = bmesh.new()
    bm_warm = bmesh.new()

    # 1. Ribbed Orbital Keel Hull
    keel_poly = [
        (-5.2, -1.44), (5.2, -1.44),
        (6.88, -0.35), (6.88, 1.82),
        (5.65, 1.82), (5.65, 0.02),
        (-5.65, 0.02), (-5.65, 1.82),
        (-6.88, 1.82), (-6.88, -0.35),
    ]
    add_prism_yz(bm_hull, -11.92, 11.92, keel_poly)
    add_box(bm_trim, 0.0, 0.0, -1.78, 23.8, 8.8, 0.58)
    for side in (-1.0, 1.0):
        add_box(bm_warm, 0.0, side * 6.92, -0.42, 22.6, 0.12, 0.36)

    # 2. Mating End Flanges (X = +-12.0)
    for sx in (-1.0, 1.0):
        add_arch_segment_x(bm_trim, sx * 11.46 if sx > 0 else -12.0, 12.0 if sx > 0 else -11.46,
                           6.92, 1.82, 11.85, 0.98, 0.0, math.pi, segs=20)
        add_box(bm_trim, sx * 11.74, 0.0, 0.15, 0.52, 13.7, 3.32)
        add_box(bm_carbon, sx * 11.90, 0.0, 0.35, 0.20, 4.90, 2.58)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.92, ly, lz, 0.16, 0.26, 0.32)

    # 3. Seven Arched Ribs + Double Dorsal Spine + Canopy Glazing
    for rx in (-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
        x0, x1 = max(-12.0, rx - 0.26), min(12.0, rx + 0.26)
        if abs(rx) < 11.5:
            add_arch_segment_x(bm_trim, x0, x1, 6.92, 1.82, 11.85, 0.72, 0.0, math.pi, segs=20)
        add_arch_segment_x(bm_carbon, x0 + 0.06, x1 - 0.06, 6.18, 1.82, 11.12, 0.34, 0.06, math.pi - 0.06, segs=18)
        px = max(-11.78, min(11.78, rx))
        for side in (-1.0, 1.0):
            add_box(bm_trim, px, side * 6.88, 0.38, 0.44, 0.28, 2.88, bevel=0.03)

    for dy in (-0.85, 0.85):
        add_box(bm_trim, 0.0, dy, 11.68, 23.8, 0.34, 0.34)
    add_box(bm_copper, 0.0, 0.0, 11.60, 23.8, 0.42, 0.22)

    for theta_deg in (30, 56, 78, 102, 124, 150):
        th = math.radians(theta_deg)
        py, pz = 6.24 * math.cos(th), 1.82 + 9.20 * math.sin(th)
        add_box(bm_carbon, 0.0, py, pz, 23.8, 0.20, 0.22, rot_euler=(th, 0.0, 0.0))
    for theta_deg in (40, 140):
        th = math.radians(theta_deg)
        py, pz = 5.95 * math.cos(th), 1.82 + 8.90 * math.sin(th)
        for bx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_box(bm_warm, bx, py, pz, 3.30, 0.14, 0.16)

    for i_bay in range(6):
        bx0 = -11.65 + i_bay * 4.0
        bx1 = bx0 + 3.30
        n_seg = 12
        part = bmesh.new()
        th0, th1 = math.radians(24.0), math.radians(156.0)
        r_y, r_z = 6.19, 9.16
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

    # 4. Concourse Floor Deck
    add_box(bm_deck, 0.0, 0.0, 0.12, 23.3, 12.6, 0.24)

    # 5. Central Sterile Ceramic Medical Rotunda Dome (R = 3.55, Z = 0.25..9.2)
    add_cyl(bm_ceramic, 0.0, 0.0, 2.65, 3.70, 3.55, 4.80, segs=32, axis="Z")
    add_cyl(bm_trim, 0.0, 0.0, 0.45, 3.90, 3.90, 0.45, segs=32, axis="Z")
    add_cyl(bm_copper, 0.0, 0.0, 5.10, 3.62, 3.62, 0.22, segs=32, axis="Z")
    # Stepped ceramic dome cupola & glowing cyan medical skylight ring
    add_cyl(bm_ceramic, 0.0, 0.0, 6.20, 3.40, 2.45, 1.95, segs=28, axis="Z")
    add_ring_torus(bm_cyan, 0.0, 0.0, 7.25, 2.20, 0.22, maj_segs=28, min_segs=10)
    add_cyl(bm_glass, 0.0, 0.0, 7.35, 2.05, 0.90, 1.25, segs=20, axis="Z")
    # Geodesic structural dome ribs over rotunda skylight
    for k in range(8):
        ang = k * (math.pi / 4.0)
        add_box(bm_trim, 1.30 * math.cos(ang), 1.30 * math.sin(ang), 7.65, 2.0, 0.14, 0.14, rot_euler=(0.0, 0.55, ang))
    # Recessed glazed observation ports around the rotunda perimeter
    for k in range(8):
        ang = k * (math.pi / 4.0) + math.pi / 8.0
        px, py = 3.58 * math.cos(ang), 3.58 * math.sin(ang)
        add_box(bm_carbon, px, py, 2.95, 0.30, 1.25, 1.35, rot_euler=(0.0, 0.0, ang))
        add_box(bm_glass, px * 1.01, py * 1.01, 2.95, 0.12, 1.00, 1.10, rot_euler=(0.0, 0.0, ang))

    # 6. 24 Exterior Vertical Ceramic O2 Manifold Cylinders (2 per bay x 6 bays x 2 sides)
    bay_centers = [-10.0, -6.0, -2.0, 2.0, 6.0, 10.0]
    for side in (-1.0, 1.0):
        # Upper and lower copper supply manifold header pipes
        add_cyl(bm_copper, 0.0, side * 6.52, 3.85, 0.14, 0.14, 22.8, segs=12, axis="X")
        add_cyl(bm_trim, 0.0, side * 6.52, 2.15, 0.12, 0.12, 22.8, segs=12, axis="X")
        for bx in bay_centers:
            for dx in (-0.85, 0.85):
                cx = bx + dx
                cy = side * 6.58
                add_cyl(bm_ceramic, cx, cy, 3.05, 0.42, 0.42, 1.90, segs=14, axis="Z")
                add_cyl(bm_trim, cx, cy, 2.45, 0.46, 0.46, 0.14, segs=14, axis="Z")
                add_cyl(bm_trim, cx, cy, 3.55, 0.46, 0.46, 0.14, segs=14, axis="Z")
                add_cyl(bm_copper, cx, cy, 4.10, 0.36, 0.18, 0.28, segs=14, axis="Z")
                add_box(bm_cyan, cx, cy + side * 0.42, 3.05, 0.12, 0.08, 0.55)

    # 7. Four Elevated Biophilic Recovery Terrace Decks (X=+-6.5, Y=+-2.8, Z=4.15)
    for tx in (-6.6, 6.6):
        for ty in (-2.9, 2.9):
            add_box(bm_deck, tx, ty, 4.10, 4.60, 2.55, 0.22)
            add_box(bm_ceramic, tx, ty, 4.55, 4.30, 2.25, 0.65, bevel=0.04)
            add_box(bm_foliage, tx, ty, 4.98, 3.90, 1.85, 0.44)
            # Support columns down to main deck
            for dx in (-1.9, 1.9):
                for dy in (-0.95, 0.95):
                    add_cyl(bm_trim, tx + dx, ty + dy, 2.10, 0.18, 0.18, 3.95, segs=12, axis="Z")

    # 8. Overhead Ceramic & Copper Medical Conduit Pipes along Upper Gallery (Z=8.35, Y=+-3.6)
    for side in (-1.0, 1.0):
        add_cyl(bm_ceramic, 0.0, side * 3.55, 8.35, 0.34, 0.34, 22.8, segs=14, axis="X")
        for cx in (-8.0, -4.0, 0.0, 4.0, 8.0):
            add_cyl(bm_copper, cx, side * 3.55, 8.35, 0.42, 0.42, 0.32, segs=14, axis="X")
            add_box(bm_trim, cx, side * 3.55, 9.25, 0.22, 0.22, 1.60)

    create_mesh_obj("Part_titanium", bm_hull, mats["ti_hull"])
    create_mesh_obj("Part_titanium_bright", bm_trim, mats["ti_trim"])
    create_mesh_obj("Part_carbon", bm_carbon, mats["carbon"])
    create_mesh_obj("Part_ceramic", bm_ceramic, mats["ceramic"])
    create_mesh_obj("Part_copper", bm_copper, mats["copper"])
    create_mesh_obj("Part_deck", bm_deck, mats["deck"])
    create_mesh_obj("Part_foliage", bm_foliage, mats["foliage"])
    create_mesh_obj("Part_glass", bm_glass, mats["glass"])
    create_mesh_obj("Part_cyan_beacon", bm_cyan, mats["cyan"])
    create_mesh_obj("Part_warm_light", bm_warm, mats["warm"])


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
    build_medical_clinic()
    export_embedded_gltf(parse_out_arg())


if __name__ == "__main__":
    main()
