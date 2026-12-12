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
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "titanium", (0.16, 0.19, 0.27), 0.62, 0.4, "brushed", 301),
        "ti_trim": _make_textured_mat("MachinedTitaniumTrim", "ti_trim", (0.61, 0.7, 0.79), 0.66, 0.31, "brushed", 311),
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
    add_box(bm_trim, 0.0, 0.0, -1.72, 23.8, 8.8, 0.58)
    for side in (-1.0, 1.0):
        add_box(bm_warm, 0.0, side * 6.92, -0.42, 22.6, 0.12, 0.36)

    # 2. Mating End Flanges (X = +-12.0)
    for sx in (-1.0, 1.0):
        add_box(bm_trim, sx * 11.68, 0.0, 0.15, 0.52, 13.7, 3.32)
        add_box(bm_carbon, sx * 11.86, 0.0, 0.35, 0.16, 4.90, 2.58)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.92, ly, lz, 0.16, 0.26, 0.32)

    # 3. The upper centrifuge is fitted when the gallery is complete.
    # 4. Concourse Floor Deck
    add_box(bm_deck, 0.0, 0.0, 0.12, 23.3, 12.6, 0.24)

    # 5. Central Sterile Ceramic Medical Rotunda Dome (R = 3.55, Z = 0.25..9.2)
    add_cyl(bm_ceramic, 0.0, 0.0, 2.65, 3.70, 3.55, 4.80, segs=32, axis="Z")
    add_cyl(bm_trim, 0.0, 0.0, 0.45, 3.90, 3.90, 0.45, segs=32, axis="Z")
    add_cyl(bm_copper, 0.0, 0.0, 5.10, 3.62, 3.62, 0.22, segs=32, axis="Z")
    # Stepped ceramic dome cupola & glowing cyan medical skylight ring
    add_cyl(bm_ceramic, 0.0, 0.0, 6.20, 3.40, 2.45, 2.04, segs=28, axis="Z")
    add_ring_torus(bm_cyan, 0.0, 0.0, 7.25, 2.20, 0.22, maj_segs=28, min_segs=10)
    add_cyl(bm_glass, 0.0, 0.0, 7.39, 2.17, 0.90, 1.32, segs=20, axis="Z")
    # Geodesic structural dome ribs over rotunda skylight
    for k in range(8):
        ang = k * (math.pi / 4.0)
        add_box(bm_trim, 1.30 * math.cos(ang), 1.30 * math.sin(ang), 7.65, 2.0, 0.14, 0.14, rot_euler=(0.0, 0.55, ang))
    # Recessed glazed observation ports around the rotunda perimeter
    for k in range(8):
        ang = k * (math.pi / 4.0) + math.pi / 8.0
        px, py = 3.58 * math.cos(ang), 3.58 * math.sin(ang)
        add_box(bm_carbon, px, py, 2.95, 0.30, 1.25, 1.35, rot_euler=(0.0, 0.0, ang))
        add_box(bm_glass, px * 1.044, py * 1.044, 2.95, 0.12, 1.00, 1.10, rot_euler=(0.0, 0.0, ang))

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
            add_box(bm_trim, cx, side * 3.55, 8.67, 0.22, 0.22, 0.74)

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
    for m in doc['materials']:
        if m['name']=='AerospaceCeramicCladding':
            m['emissiveFactor']=[.032,.044,.061]
            m['normalTexture']['scale']=.36
        if m['name']=='OrbitalCanopyGlazing':
            m['pbrMetallicRoughness']['baseColorFactor']=[.14,.42,.51,.186]
            m['emissiveFactor']=[.008,.029,.051]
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
    build_medical_clinic()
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


def bead(mat, c, radii, n=16, rings=9, axis=Z, along=None):
    x,y,z = radii if hasattr(radii,'__len__') else (radii,)*3
    angles = [-pi*.5+pi*(j+.5)/rings for j in range(rings)]
    turn(mat,c,[(z*sin(a),cos(a)) for a in angles],n,axis,scale=(x,y),along=along)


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
    # Ceramic centrifuge annulus and paired winter gardens.
    white=material('White porcelain','f4ecdd',.14,.39,'ceramic',coat=.38,glow=('b1c7e2',.083))
    plum=material('Mulberry enamel','553558',.24,.32,'enamel',coat=.33,glow=('966580',.071))
    coral=material('Persimmon panels','df4c4a',.14,.29,'enamel',coat=.54,glow=('ee564c',.15))
    graphite=material('Charcoal alloy','1b2541',.4,.42,glow=('35528a',.092))
    metal=material('Anodised rails','b6bfce',.58,.35,coat=.22)
    window=material('Lavender glazing','304476',.4,.19,'enamel',coat=.82,glow=('5573c0',.19))
    ice=material('Opal panels','c3edff',.07,.21,glow=('99ddff',2.5))
    light=material('Apricot guide lamps','f6b99d',.09,.29,glow=('ff9865',2.91))
    green=material('Recovery garden','6ca86a',.02,.51,'enamel',glow=('4d9164',.23))
    blossom=material('Rose blooms','fd8b96',.04,.58,'enamel',glow=('f95577',.21))
    glass='OrbitalCanopyGlazing'

    def radial(a):
        return X*cos(a)+Y*sin(a)

    def bar(mat,a,b,width,depth=None):
        d=V(b)-V(a)
        block(mat,(V(a)+V(b))/2,(width,depth or width,d.length),rot=d.to_track_quat('Z','Y').to_matrix())

    # The ring and its inner gallery frame the original rotunda skylight.
    turn(white,ORIGIN,[(8.42,3.71),(8.42,4.89),(8.59,5.18),(8.87,5.46),
                        (10.89,5.46),(11.28,5.08),(11.46,4.74),(11.46,3.38),
                        (11.19,2.99),(8.93,2.99)],56,closed=True)
    turn(plum,ORIGIN,[(9.04,5.4),(9.11,5.57),(10.74,5.57),(10.82,5.4)],56,closed=True)
    turn(coral,ORIGIN,[(10.97,5.14),(11.12,5.38),(11.47,4.91),(11.47,4.41),(11.36,4.43)],
         56,closed=True)
    turn(graphite,ORIGIN,[(9.02,3.06),(9.15,2.91),(10.76,2.91),(10.91,3.09)],48,closed=True)
    for z,r in ((8.83,5.42),(11.48,3.67)):
        turn(ice,ORIGIN,[(z-.088,r-.085),(z-.038,r+.085),(z+.038,r+.085),
                        (z+.088,r-.085)],48,closed=True)
    for j in range(12):
        a=tau*j/12
        p=radial(a)
        # Thick external housings straddle individual panoramic ribbon windows.
        block(white,p*5.5+Z*9.95,(.46,.39,1.99),rot=(0,0,a))
        block(coral,p*5.74+Z*9.95,(.11,.31,1.28),rot=(0,0,a))
        for z in (9.21,10.69):
            block(ice,p*5.71+Z*z,(.17,.26,.14),rot=(0,0,a))
        for k in range(3):
            q=a+(k+1)*tau/48
            d=radial(q)
            block(window,d*5.57+Z*9.92,(.14,.69,1.31),rot=(0,0,q))
            block(ice if (k+j)%4 else light,d*5.65+Z*9.94,(.047,.44,.72),rot=(0,0,q))
        c=radial(a+pi/12)*3.17+Z*10.02
        block(coral,c,(.73,.13,1.44),rot=(0,0,a+pi/12))
        block(graphite,p*4.04+Z*11.46,(.4,1.12,.092),rot=(0,0,a))
        block(light,p*4.04+Z*11.52,(.19,.8,.063),rot=(0,0,a))
    # A tapered cage of paired outriggers transfers the annulus to the rotunda.
    for j in range(8):
        a=tau*(j+.5)/8
        p=radial(a)
        s=Z.cross(p)
        for sign in (-1,1):
            bar(metal,p*3.37+s*.26*sign+Z*4.94,p*4.4+s*.68*sign+Z*8.62,.25,.39)
        bar(coral,p*3.39+Z*4.89,p*4.81+Z*8.71,.5,.59)
        block(white,p*3.89+Z*6.5,(.72,.81,.52),rot=(0,.31,a))
        block(ice,p*4.23+Z*6.41,(.16,.46,.216),rot=(0,.31,a))
        block(ice,p*3.81+Z*2.97,(.073,.91,.75),rot=(0,0,a))
    turn(coral,ORIGIN,[(4.42,3.47),(4.54,3.71),(4.89,3.71),(4.96,3.48)],36,closed=True)

    for sx in (-1,1):
        for sy in (-1,1):
            a=X*6.6*sx+Y*2.9*sy
            # Low windscreens and curved awnings follow each garden terrace.
            block(plum,a+Z*4.01,(5.11,3.01,.43),.122)
            block(coral,a+Z*4.29,(4.89,2.81,.26),.084)
            block(white,a+Y*sy*1.28+Z*4.82,(4.77,.32,.86),.071)
            block(light,a+Y*sy*1.44+Z*4.87,(3.93,.067,.22))
            for k in (-1,1):
                c=a+X*k*2.16
                bar(metal,c+Y*sy*1.17+Z*4.92,c+Y*sy*.55+Z*7.92,.16)
                bar(white,c-Y*sy*1.16+Z*4.1,c-Y*sy*1.16+Z*7.72,.26)
                bar(coral,c+Y*sy*.69+Z*7.84,c-Y*sy*1.32+Z*7.71,.3)
            block(glass,a+Y*sy*.93+Z*6.46,(4.32,.085,2.93),rot=(sy*.203,0,0))
            for dz in (-1.16,.96):
                block(metal,a+Y*sy*(.93-.202*dz)+Z*(6.46+dz),(4.48,.19,.13))
            for i in (-1,1):
                block(plum,a+Y*.93*sy+X*i*1.86+Z*6.39,(.12,.19,2.88),rot=(sy*.203,0,0))
            block(graphite,a-Y*sy*1.07+Z*6.17,(4.5,.24,3.09))
            block(window,a-Y*sy*.9+Z*6.22,(4.11,.24,2.61))
            block(white,a-Y*sy*.15+Z*7.885,(4.82,3.28,.36),.12)
            block(coral,a+Y*sy*1.36+Z*7.92,(4.81,.46,.39),.078)
            block(ice,a+Y*sy*1.58+Z*7.91,(4.04,.067,.13))
            for j in range(5):
                b=a+X*(j-2)*.71+Y*.18*sy
                height=1.24+.29*cos(3.75*j+sx+sy)
                rod(graphite,b+Z*5.02,b+Z*(5.13+height),.062,7)
                c=b+Z*(5.14+height)
                bead(green,c,(.48,.43,.62),9,5)
                for k in (-1,1):
                    bead(blossom,c+X*k*.2+Y*sy*.29+Z*k*.16,.142,6,4)
            # A slender arch under each overhanging end of the gallery.
            c=X*10.21*sx+Y*3.55*sy
            bar(white,c+Z*.18,c+Z*8.54,.7,.73)
            block(plum,c+Z*1.07,(1.12,1.24,1.76),.14)
            block(coral,c+Z*7.62,(1.19,1.24,.94),.12)
            block(coral,c+Z*3.21,(.96,1.16,.47))
            block(light,c+X*.58*sx+Z*7.62,(.16,.67,.38))
            bar(metal,c+Z*4.73,c-X*1.77*sx+Z*8.43,.34,.47)
            bar(metal,c+Z*4.73,c-Y*2.82*sy+Z*8.19,.36,.46)
        # The foyer nests below a clock face with a pulse trace.
        front=X*10.21*sx
        block(white,front+Z*8.35,(1.38,8.53,.59),.12)
        block(plum,front+Z*7.61,(1.17,6.96,1.23),.11)
        block(coral,front+Z*8.99,(1.44,8.23,.78),.13)
        block(ice,front+X*.67*sx+Z*8.96,(.14,7.36,.25))
        d=front+X*.68*sx+Z*7.82
        rod(white,d-X*.52*sx,d+X*.38*sx,2.21,32,bevel=.14)
        rod(graphite,d+X*.35*sx,d+X*.45*sx,1.91,32)
        rod(window,d+X*.4*sx,d+X*.55*sx,1.67,32)
        path=[(-1.47,0),(-.98,0),(-.72,.32),(-.51,0),(-.28,0),(-.05,-.76),
              (.23,1.05),(.48,-.24),(.65,0),(1.48,0)]
        tube(light,[d+X*.63*sx+Y*u*sx+Z*h for u,h in path],.12,8,ref=X)
        for j in range(12):
            a=tau*j/12
            block(ice,d+X*.458*sx+(Y*cos(a)+Z*sin(a))*1.79,(.055,.14,.086),rot=(a,0,0))
        # A glazed double entrance and illuminated threshold.
        block(graphite,front+Z*3.12,(1.08,5.56,5.97),.17)
        block(window,front+X*.56*sx+Z*3.26,(.21,4.96,4.44))
        for k in (-1,1):
            block(plum,front+X*.62*sx+Y*k*1.08+Z*3.11,(.23,1.93,3.78))
            block(ice,front+X*.76*sx+Y*k*1.08+Z*3.82,(.12,1.39,1.26))
            block(white,front+X*.72*sx+Y*k*2.41+Z*3.17,(.37,.4,4.61))
        block(coral,front+X*.68*sx+Z*1.78,(.69,5.46,.36))
        block(white,front+X*.92*sx+Z*5.51,(1.37,6.63,.39),.098)
        block(light,front+X*1.58*sx+Z*5.45,(.12,5.8,.17))

    for sy in (-1,1):
        m=Y*sy
        # Framed rack and ceramic side sill below the cylinders.
        block(white,m*6.37+Z*2.01,(22.91,1.17,.49))
        block(graphite,m*6.49+Z*4.39,(23.1,.82,.35))
        block(coral,m*6.88+Z*4.38,(22.86,.26,.43))
        for x in (-11,-8,-4,0,4,8,11):
            c=X*x+m*6.03
            block(plum,c+Z*3.08,(.41,.45,2.6))
            block(ice,c+m*.98+Z*4.4,(.36,.15,.21))
        for j in range(6):
            x=j*4-10
            block(coral,X*x+m*6.92+Z*.81,(3.86,.29,1.12))
            block(white,X*x+m*7.028+Z*.8,(3.69,.19,.81))
            for k in (-1,0,1):
                block(graphite,X*(x+k*.94)+m*7.11+Z*.8,(.75,.073,.51))
                block(ice,X*(x+k*.94)+m*7.141+Z*.8,(.44,.084,.25))
    # The raised characters repeat the station berth number in both directions.
    for s in (-1,1):
        off=X*11.94*s
        block(coral,off+Z*.145,(.05,4.96,2.74))
        block(graphite,off+Z*.145+X*.033*s,(.042,4.64,2.48))
        for j,segments in enumerate(('abcdef','abcdfg')):
            for seg in segments:
                u,v,w,h={'a':(0,.74,1.1,.157),'b':(.47,.37,.163,.76),
                         'c':(.47,-.37,.163,.76),'d':(0,-.74,1.1,.157),
                         'e':(-.47,-.37,.163,.76),'f':(-.47,.37,.163,.76),
                         'g':(0,0,1.1,.157)}[seg]
                block(ice,(11.992*s,s*(u+1.5*j-.75),.14+.98*v),(.016,w,h))
        for j in (-1,1):
            c=off+Y*j*4.74+Z*.15
            block(coral,c,(.045,3.34,2.43))
            block(white,c+X*.028*s,(.04,3.01,2.09))
            for k in range(5):
                block(plum,c+X*.048*s+Y*(k-2)*.47,(.022,.29,1.49),rot=(.19,0,0))
            b=X*11.37*s+Y*3.55*j+Z*8.35
            rod(graphite,b-X*.25*s,b+X*.081*s,.39,14)
            rod(ice,b+X*.05*s,b+X*.142*s,.19,12)

    mesh_objects()


if __name__ == "__main__":
    main()
