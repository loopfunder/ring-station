"""Procedural Blender 5.3.0 generator for Ring Station berth m010: Deep-Space Relay Array."""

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


def _make_textured_mat(name, prefix, base_rgb, metallic, roughness, pattern, seed, use_normal=True, tex_size=256):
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

    if use_normal:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.image = img_nrm
        nrm_node = nt.nodes.new("ShaderNodeNormalMap")
        nrm_node.inputs["Strength"].default_value = 0.65
        nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
        nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])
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


def add_parabolic_dish(bm, cx, cy, cz, radius, depth, thickness, rot_euler, radial_segs=28, ring_segs=7):
    """Closed manifold thick parabolic dish shell oriented along local +Z before rot_euler."""
    part = bmesh.new()
    xform = Matrix.Translation((cx, cy, cz)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    front_rings = []
    back_rings = []
    # Center front and back pole vertices
    v_fc = part.verts.new(xform @ Vector((0.0, 0.0, 0.0)))
    v_bc = part.verts.new(xform @ Vector((0.0, 0.0, -thickness)))

    for j in range(1, ring_segs + 1):
        frac = j / ring_segs
        r = radius * frac
        z_f = depth * (frac * frac)
        z_b = z_f - thickness
        f_ring, b_ring = [], []
        for i in range(radial_segs):
            ang = 2.0 * math.pi * (i / radial_segs)
            vx, vy = r * math.cos(ang), r * math.sin(ang)
            f_ring.append(part.verts.new(xform @ Vector((vx, vy, z_f))))
            b_ring.append(part.verts.new(xform @ Vector((vx, vy, z_b))))
        front_rings.append(f_ring)
        back_rings.append(b_ring)

    # Inner cap tris around pole
    for i in range(radial_segs):
        ni = (i + 1) % radial_segs
        part.faces.new([v_fc, front_rings[0][i], front_rings[0][ni]]).smooth = True
        part.faces.new([v_bc, back_rings[0][ni], back_rings[0][i]]).smooth = True

    # Ring quads
    for j in range(ring_segs - 1):
        for i in range(radial_segs):
            ni = (i + 1) % radial_segs
            part.faces.new([front_rings[j][i], front_rings[j + 1][i], front_rings[j + 1][ni], front_rings[j][ni]]).smooth = True
            part.faces.new([back_rings[j][ni], back_rings[j + 1][ni], back_rings[j + 1][i], back_rings[j][i]]).smooth = True

    # Rim bevel wall
    outer_f = front_rings[-1]
    outer_b = back_rings[-1]
    for i in range(radial_segs):
        ni = (i + 1) % radial_segs
        part.faces.new([outer_f[i], outer_b[i], outer_b[ni], outer_f[ni]])

    _finalize_shell(bm, part)


def create_mesh_obj(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_relay_array():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "titanium", (0.56, 0.60, 0.66), 0.88, 0.34, "brushed", 401),
        "ti_trim": _make_textured_mat("MachinedTitaniumTrim", "ti_trim", (0.72, 0.76, 0.82), 0.90, 0.28, "brushed", 409),
        "carbon": _make_textured_mat("DarkCarbonTruss", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 419, use_normal=False),
        "copper": _make_textured_mat("CopperThermalBaffle", "copper", (0.68, 0.38, 0.18), 0.88, 0.30, "copper", 431),
        "deck": _make_textured_mat("CompositeConcourseDeck", "deck", (0.28, 0.30, 0.34), 0.35, 0.52, "deck", 439, use_normal=False),
        "glass": _make_glass_mat("OrbitalCanopyGlazing"),
        "cyan": _make_emissive_mat("OrbitalNavBeacon", (0.24, 0.62, 0.84), (0.25, 0.72, 1.0), 3.6),
        "warm": _make_emissive_mat("TungstenConcourseLight", (0.98, 0.78, 0.46), (1.0, 0.70, 0.30), 4.5),
    }

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_carbon = bmesh.new()
    bm_copper = bmesh.new()
    bm_deck = bmesh.new()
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
        add_box(bm_copper, 0.0, side * 6.72, 2.02, 23.8, 0.22, 0.24)
        for k in range(3):
            add_box(bm_copper, 0.0, side * 6.66, 2.42 + k * 0.24, 22.8, 0.14, 0.10)

    # 2. Mating End Flanges (X = +-12.0)
    for sx in (-1.0, 1.0):
        add_arch_segment_x(bm_trim, sx * 11.46 if sx > 0 else -12.0, 12.0 if sx > 0 else -11.46,
                           6.92, 1.82, 11.85, 0.98, 0.0, math.pi, segs=22)
        add_box(bm_trim, sx * 11.74, 0.0, 0.15, 0.52, 13.7, 3.32)
        add_box(bm_carbon, sx * 11.90, 0.0, 0.35, 0.20, 4.90, 2.58)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.92, ly, lz, 0.16, 0.26, 0.32)

    # 3. Seven Arched Ribs + Double Dorsal Spine + Canopy Glazing
    for rx in (-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
        x0, x1 = max(-12.0, rx - 0.26), min(12.0, rx + 0.26)
        if abs(rx) < 11.5:
            add_arch_segment_x(bm_trim, x0, x1, 6.92, 1.82, 11.85, 0.72, 0.0, math.pi, segs=22)
        add_arch_segment_x(bm_carbon, x0 + 0.06, x1 - 0.06, 6.18, 1.82, 11.12, 0.34, 0.06, math.pi - 0.06, segs=20)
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
        th0, th1 = math.radians(28.0), math.radians(152.0)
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

    # 4. Concourse Deck & Copper Waveguide Conduits
    add_box(bm_deck, 0.0, 0.0, 0.12, 23.3, 12.6, 0.24)
    for wy in (-1.35, 0.0, 1.35):
        add_cyl(bm_copper, 0.0, wy, 0.42, 0.14, 0.14, 22.6, segs=12, axis="X")

    # 5. Three Gimbaled Parabolic Relay Dish Antennae along X = -6.2, 0.0, +6.2
    dishes = [
        (-6.2, -0.75, 2.35, 2.25, 0.85, (0.72, 0.0, -0.25)),
        (0.0, -0.45, 3.15, 3.25, 1.18, (0.68, 0.0, 0.0)),
        (6.2, -0.75, 2.35, 2.25, 0.85, (0.72, 0.0, 0.25)),
    ]
    for dx, dy, ped_h, d_rad, d_depth, d_rot in dishes:
        # Pedestal column & copper azimuth/elevation gimbal rings
        add_cyl(bm_carbon, dx, dy, 0.55, 1.05, 1.15, 0.72, segs=20, axis="Z")
        add_cyl(bm_trim, dx, dy, 0.55 + ped_h * 0.5, 0.68, 0.58, ped_h, segs=20, axis="Z")
        add_cyl(bm_copper, dx, dy, ped_h + 0.45, 0.82, 0.82, 0.34, segs=20, axis="Z")
        add_cyl(bm_copper, dx, dy, ped_h + 0.95, 0.64, 0.64, 0.48, segs=18, axis="X")
        # Parabolic dish bowl
        dish_cz = ped_h + 1.35
        add_parabolic_dish(bm_trim, dx, dy, dish_cz, d_rad, d_depth, 0.14, d_rot, radial_segs=32, ring_segs=8)
        # Radial carbon back-ribs behind dish
        rot_m = Euler(d_rot, "XYZ").to_matrix()
        for k in range(6):
            ang = k * (math.pi / 3.0)
            local_p = rot_m @ Vector((d_rad * 0.48 * math.cos(ang), d_rad * 0.48 * math.sin(ang), d_depth * 0.12 - 0.22))
            add_box(bm_carbon, dx + local_p.x, dy + local_p.y, dish_cz + local_p.z,
                    d_rad * 0.86, 0.12, 0.14, rot_euler=(d_rot[0], d_rot[1], d_rot[2] + ang))
        # Tripod feed struts + glowing cyan feed horn
        horn_local = rot_m @ Vector((0.0, 0.0, d_depth + 1.35))
        hx, hy, hz = dx + horn_local.x, dy + horn_local.y, dish_cz + horn_local.z
        add_cyl(bm_copper, hx, hy, hz, 0.22, 0.30, 0.42, segs=14, rot_euler=d_rot)
        add_cyl(bm_cyan, hx, hy, hz, 0.24, 0.16, 0.22, segs=14, rot_euler=d_rot)
        for k in range(3):
            ang = k * (2.0 * math.pi / 3.0)
            rim_p = rot_m @ Vector((d_rad * 0.80 * math.cos(ang), d_rad * 0.80 * math.sin(ang), d_depth * 0.64))
            mx = (dx + rim_p.x + hx) * 0.5
            my = (dy + rim_p.y + hy) * 0.5
            mz = (dish_cz + rim_p.z + hz) * 0.5
            vec = (hx - (dx + rim_p.x), hy - (dy + rim_p.y), hz - (dish_cz + rim_p.z))
            slen = math.sqrt(vec[0] * vec[0] + vec[1] * vec[1] + vec[2] * vec[2])
            pitch = math.acos(max(-1.0, min(1.0, vec[2] / slen)))
            yaw = math.atan2(vec[1], vec[0])
            add_cyl(bm_carbon, mx, my, mz, 0.055, 0.055, slen, segs=8, rot_euler=(0.0, pitch, yaw))

    # 6. Elevated Rear-Side Glazed Telemetry Control Bridge (Y in [4.1, 5.9], Z in [3.2, 6.4])
    add_box(bm_deck, 0.0, 4.95, 3.30, 22.8, 1.90, 0.20)
    add_box(bm_trim, 0.0, 4.95, 6.25, 22.6, 1.85, 0.24)
    for px in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
        add_box(bm_carbon, px, 4.15, 4.78, 0.24, 0.24, 2.90)
        add_box(bm_carbon, px, 5.70, 2.15, 0.26, 0.26, 4.10)
    # Bridge forward glass curtain & glowing cyan telemetry monitor windows
    add_box(bm_glass, 0.0, 4.12, 4.78, 21.8, 0.06, 2.65)
    for mx in (-8.0, -4.0, 0.0, 4.0, 8.0):
        add_box(bm_carbon, mx, 4.35, 4.45, 2.20, 0.35, 1.05)
        add_box(bm_cyan, mx, 4.16, 4.55, 1.85, 0.08, 0.72)

    create_mesh_obj("Part_titanium", bm_hull, mats["ti_hull"])
    create_mesh_obj("Part_titanium_bright", bm_trim, mats["ti_trim"])
    create_mesh_obj("Part_carbon", bm_carbon, mats["carbon"])
    create_mesh_obj("Part_copper", bm_copper, mats["copper"])
    create_mesh_obj("Part_deck", bm_deck, mats["deck"])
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
    build_relay_array()
    export_embedded_gltf(parse_out_arg())


if __name__ == "__main__":
    main()
