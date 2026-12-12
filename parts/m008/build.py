"""Procedural Blender 5.3.0 generator for Ring Station berth m008: Hydroponic Seed Vault."""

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
    bsdf.inputs["Alpha"].default_value = 0.28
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


def add_cyl(bm, cx, cy, cz, r1, r2, depth, segs=12, axis="Z", rot_euler=None, smooth=True):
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


def create_mesh_obj(name, bm, mat):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_seed_vault():
    mats = {
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "titanium", (0.10, 0.35, 0.29), 0.53, 0.36, "brushed", 201),
        "ti_trim": _make_textured_mat("MachinedTitaniumTrim", "ti_trim", (0.84, 0.78, 0.56), 0.48, 0.33, "brushed", 211),
        "carbon": _make_textured_mat("DarkCarbonTruss", "carbon", (0.14, 0.16, 0.19), 0.28, 0.54, "carbon", 223, use_normal=False),
        "copper": _make_textured_mat("CopperThermalBaffle", "copper", (0.68, 0.38, 0.18), 0.88, 0.30, "copper", 233),
        "deck": _make_textured_mat("CompositeConcourseDeck", "deck", (0.28, 0.30, 0.34), 0.35, 0.52, "deck", 241, use_normal=False),
        "foliage": _make_simple_mat("HydroponicTerraceFoliage", (0.11, 0.24, 0.09), 0.02, 0.78),
        "glass": _make_glass_mat("OrbitalCanopyGlazing"),
        "cyan": _make_emissive_mat("OrbitalNavBeacon", (0.24, 0.62, 0.84), (0.25, 0.72, 1.0), 3.6),
        "warm": _make_emissive_mat("TungstenConcourseLight", (0.98, 0.78, 0.46), (1.0, 0.70, 0.30), 4.5),
    }

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_carbon = bmesh.new()
    bm_copper = bmesh.new()
    bm_deck = bmesh.new()
    bm_foliage = bmesh.new()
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
        add_box(bm_copper, 0.0, side * 6.72, 1.98, 23.8, 0.22, 0.24)
        for k in range(3):
            add_box(bm_copper, 0.0, side * 6.66, 2.38 + k * 0.24, 22.8, 0.14, 0.10)

    # 2. Mating End Flanges (X = +-12.0)
    for sx in (-1.0, 1.0):
        add_box(bm_trim, sx * 11.68, 0.0, 0.15, 0.52, 13.7, 3.32)
        add_box(bm_carbon, sx * 11.86, 0.0, 0.35, 0.16, 4.90, 2.58)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.92, ly, lz, 0.16, 0.26, 0.32)

    # 3. Glazing, crown lanterns and supporting scrolls are fitted as
    # separate material batches once the bridge is assembled.
    # 4. Concourse Floor Deck & Six Armored Cryo-Seed Silos (3 per side at X={-6, 0, 6}, Y=+-3.2)
    add_box(bm_deck, 0.0, 0.0, 0.12, 23.3, 12.6, 0.24)
    for sx in (-6.0, 0.0, 6.0):
        for sy in (-3.2, 3.2):
            # Octagonal/cylindrical silo base & armored body
            add_cyl(bm_carbon, sx, sy, 0.55, 1.56, 1.56, 0.65, segs=8, axis="Z", smooth=False)
            add_cyl(bm_hull, sx, sy, 2.45, 1.38, 1.38, 3.20, segs=12, axis="Z")
            # Conical dome cap & copper collar rings
            add_cyl(bm_trim, sx, sy, 4.45, 1.36, 0.62, 0.85, segs=12, axis="Z")
            add_cyl(bm_copper, sx, sy, 4.95, 0.58, 0.42, 0.28, segs=12, axis="Z")
            add_cyl(bm_copper, sx, sy, 1.85, 1.44, 1.44, 0.20, segs=12, axis="Z")
            add_cyl(bm_copper, sx, sy, 3.35, 1.44, 1.44, 0.20, segs=12, axis="Z")
            # Vertical glowing cyan cryo-seed status slot facing aisle & outboard
            side = -1.0 if sy < 0 else 1.0
            add_box(bm_cyan, sx, sy + side * 1.38, 2.50, 0.36, 0.14, 1.65)
            add_box(bm_cyan, sx, sy - side * 1.38, 2.50, 0.36, 0.14, 1.65)

    # 5. Terraced Green Hydroponic Grow Beds between Silos (X in [-4.5..4.5], Y=+-3.5)
    for gx in (-3.0, 3.0):
        for gy in (-3.45, 3.45):
            add_box(bm_carbon, gx, gy, 0.62, 2.65, 2.25, 0.80, bevel=0.04)
            add_box(bm_foliage, gx, gy, 1.25, 2.35, 1.95, 0.48)
            add_box(bm_carbon, gx, gy, 1.64, 2.20, 1.45, 0.35)
            add_box(bm_foliage, gx, gy, 1.98, 1.95, 1.20, 0.38)
            add_box(bm_warm, gx, gy, 2.65, 2.10, 0.32, 0.12)

    # 6. Elevated Central Longitudinal Mezzanine Viewing Bridge (Z = 5.35, Y in [-1.35, 1.35])
    add_box(bm_deck, 0.0, 0.0, 5.35, 22.8, 2.70, 0.18)
    for side in (-1.0, 1.0):
        add_box(bm_copper, 0.0, side * 1.30, 6.22, 22.6, 0.08, 0.08)
        for px in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
            add_box(bm_copper, px, side * 1.30, 5.78, 0.08, 0.08, 0.88)
            add_box(bm_carbon, px, side * 1.15, 2.78, 0.22, 0.22, 5.10)
    # Central glowing cyan botanical telemetry console
    add_box(bm_carbon, 0.0, 0.0, 5.90, 2.40, 1.25, 0.92, bevel=0.04)
    add_box(bm_cyan, 0.0, -0.64, 6.02, 1.85, 0.08, 0.56)
    add_box(bm_cyan, 0.0, 0.64, 6.02, 1.85, 0.08, 0.56)

    # Copper lateral coolant & nutrient conduits flanking the mezzanine
    for cy in (-2.2, 2.2):
        add_cyl(bm_copper, 0.0, cy, 4.85, 0.14, 0.14, 22.6, segs=10, axis="X")

    create_mesh_obj("Part_titanium", bm_hull, mats["ti_hull"])
    create_mesh_obj("Part_titanium_bright", bm_trim, mats["ti_trim"])
    create_mesh_obj("Part_carbon", bm_carbon, mats["carbon"])
    create_mesh_obj("Part_copper", bm_copper, mats["copper"])
    create_mesh_obj("Part_deck", bm_deck, mats["deck"])
    create_mesh_obj("Part_foliage", bm_foliage, mats["foliage"])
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
    for mat in doc['materials']:
        if mat['name']=='OrbitalCanopyGlazing':
            mat['pbrMetallicRoughness']['baseColorFactor']=[.12,.49,.52,.28]
            mat['emissiveFactor']=[.006,.044,.059]
            mat['extensions']={'KHR_materials_clearcoat': {
                'clearcoatFactor':.87,'clearcoatRoughnessFactor':.13}}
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
    build_seed_vault()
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
    # Shaped ribs and spaced clerestory panes for a trio of bell-shaped roofs.
    pine=material('Bottle green','0d4b44',.4,.27,'enamel',coat=.56,glow=('31866f',.13))
    cream=material('Ivory edging','eee0b6',.27,.39,'ceramic',coat=.28,glow=('ebd9b8',.051))
    brass=material('Honed brass','d09b45',.65,.27,coat=.41,glow=('bc7a2c',.11))
    dark=material('Blackened copper','263a39',.59,.35)
    leaf=material('Camellia','47a546',.04,.54,'enamel',coat=.24,glow=('559b3a',.33))
    lime=material('Verbena','a0d75b',.05,.48,'enamel',coat=.36,glow=('9ec34d',.27))
    citrus=material('Mandarin','f38b2c',.05,.37,'enamel',coat=.23,glow=('fa631e',.47))
    glow=material('Frosted bulbs','fff6cc',.12,.33,glow=('ffda94',2.65))
    glass='OrbitalCanopyGlazing'
    for k,cx in enumerate((-7.61,0.,7.61)):
        c=X*cx
        dz=4.91 if k==1 else 3.28
        profile=[(6.18,1),(6.18+dz*.19,.955),(6.18+dz*.45,.82),
                 (6.18+dz*.67,.56),(6.18+dz*.82,.29),(6.18+dz,.136)]
        def surface(a,z,r):
            factor=r*(1+.025*sin(5*a)**2)
            return c+X*3.638*cos(a)*factor+Y*6.29*sin(a)*factor+Z*z
        loft(glass,[[surface(tau*j/20,h,r) for j in range(20)] for h,r in profile],caps=False)
        scale=(3.638,6.29)
        turn(pine,c,[(5.76,.985),(5.81,1.026),(6.24,1.024),(6.31,.967),(5.84,.93)],
             22,closed=True,scale=scale)
        turn(brass,c,[(5.89,1.01),(5.92,1.042),(6.11,1.042),(6.14,1.01)],
             22,closed=True,scale=scale)
        for j in range(10):
            a=tau*j/10
            tube(cream if j%5 else brass,[surface(a,h,r) for h,r in profile],.127,6)
        # Suspended crown, brass terminal and luminous glass bead.
        apex=c+Z*(6.18+dz)
        turn(pine,apex,[(-.31,.71),(-.09,.8),(.14,.67),(.35,.39)],16,scale=(1,1.29))
        rod(brass,apex+Z*.26,apex+Z*.72,.39,12,end=.21)
        bead(glow,apex+Z*.74,.278,8,5)
        # Narrow crown galleries light the bridge beneath the glazing.
        for j in range(6):
            a=tau*(j+.5)/6
            p=surface(a,5.96,.962)
            rod(glow,p-Z*.39,p,.173,8)
        # Four buttresses land directly on the outer hull rail.
        for s in (-1,1):
            m=Y*s
            block(pine,c+m*6.29+Z*5.84,(6.37,.58,.54))
            block(glow,c+m*6.56+Z*5.87,(5.75,.085,.115))
            for j in (-1,1):
                foot=c+X*j*2.64+m*6.35
                rod(cream,foot+Z*1.66,foot+Z*5.95,.189,8)
                rod(brass,foot+Z*2.88,foot+Z*3.27,.266,8)
                tube(brass,bezier(foot+Z*4.14,foot+Z*5.42,
                                   c+X*j*1.51+m*6.16+Z*5.63,c+m*6.16+Z*5.82,5),.095,5)
                block(pine,foot+Z*1.88,(.66,.86,2.53))
            # A low balcony protects each gallery pod.
            block(cream,c+m*6.61+Z*.78,(5.56,.74,1.16))
            block(pine,c+m*6.96+Z*.78,(5.27,.19,.9))
            for j in range(6):
                block(brass,c+m*7.05+Z*.78+X*(j-2.5)*.78,(.64,.087,.62))
                block(glow,c+m*7.10+Z*.78+X*(j-2.5)*.78,(.42,.052,.33))

    # Branching sculptural citrus trees occupy the four former block terraces.
    for side in (-1,1):
        m=Y*side
        for direction in (-1,1):
            b=X*3*direction+m*3.45
            for s in (-1,1):
                a=b+X*.94*s
                rod(brass,a+Z*2.01,a+Z*2.67,.065,7)
            # Curved leaves with an axial fold and a tapered edge.
            def blade(base,d,length,width,pigment):
                p=V(d).normalized()
                q=Z.cross(p).normalized()
                rows=[]
                for t,w in ((0,.05),(.33,.81),(.62,1.),(.86,.65),(1,.04)):
                    crest=.25*length*sin(pi*t)
                    origin=base+p*(length*t)+Z*crest
                    rows.append([origin+q*width*w*k+Z*h for k,h in
                        ((0,.086*w),(1,.0),(0,-.035),(-1,.0))])
                loft(pigment,rows,smooth=False)
            for branch in range(3):
                a=tau*branch/3+side*.4+direction*.7
                p=X*cos(a)+Y*sin(a)
                h=3.84+.52*branch
                end=b+p*.76+Z*h
                tube(dark,bezier(b+Z*2.,b+Z*3.12,b+p*.64+Z*3.32,end,7),
                     [.101,.092,.09,.082,.078,.066,.058,.032],6)
                for j in range(4):
                    angle=tau*j/4+a
                    d=X*cos(angle)+Y*sin(angle)+Z*(.28+.57*cos(angle*3+direction))
                    blade(end,d,.71+.52*sin(4.51*j+branch)**2,.267,lime if j%3==1 else leaf)
                bead(citrus,end-Z*.15,.197,7,4)
        # The pods are banded individually so that each status slot stays visible.
        for x in (-6.,0.,6.):
            a=X*x+Y*3.2*side
            rod(cream,a+Z*3.74,a+Z*4.04,1.42,14)
            rod(brass,a+Z*5.04,a+Z*5.37,.39,12)
            rod(glow,a+Z*5.23,a+Z*5.48,.22,10)
            rod(pine,a+Z*4.82,a+Z*4.86,.72,10)
            block(pine,X*x+m*2.09+Z*5.02,(.48,.44,.61))
        # Brass joining strips across the gap between adjacent conservatories.
        for x in (-3.805,3.805):
            if side>0:
                block(pine,X*x+Z*6.18,(.59,2.79,.56))
            block(cream,X*x+m*1.23+Z*5.83,(.6,.32,.96))
    # Slim end panels are stepped so that the bezel, numbers and dark enamel
    # remain distinct even when the adjoining node is viewed at grazing angles.
    for s in (-1,1):
        panel=X*11.942*s
        block(brass,panel+Z*.14,(.045,4.93,2.66))
        block(pine,panel+Z*.14+X*.024*s,(.032,4.48,2.31))
        for j,segments in enumerate(('abcdef','abcdefg')):
            for seg in segments:
                u,v,w,h={'a':(0,.74,1.1,.157),'b':(.47,.37,.163,.76),
                         'c':(.47,-.37,.163,.76),'d':(0,-.74,1.1,.157),
                         'e':(-.47,-.37,.163,.76),'f':(-.47,.37,.163,.76),
                         'g':(0,0,1.1,.157)}[seg]
                block(glow,(11.988*s,s*(u+1.5*j-.75),.14+v),(.024,w,h))
        for j in (-1,1):
            c=panel+Y*j*4.78+Z*.15
            block(pine,c,(.045,3.18,2.29))
            for k in (-1,0,1):
                block(brass,c+X*.028*s+Y*.92*k,(.039,.78,1.91))
                block(dark,c+X*.047*s+Y*.92*k,(.021,.61,1.56))
                block(glow,c+X*.054*s+Y*.92*k,(.008,.21,.45))
            # A pair of fluted clay urns at each end of the viewing deck.
            f=X*10*s+Y*3.36*j+Z*.22
            turn(brass,f,[(0,.74),(.28,.61),(1.39,.91),(1.55,.88)],10,smooth=False)
            rod(pine,f+Z*1.46,f+Z*1.72,.97,12)
            rod(dark,f+Z*1.64,f+Z*2.96,.122,7)
            for k in range(7):
                a=tau*k/7+j
                v=X*cos(a)+Y*sin(a)
                d=v+Z*(.78 if k%2 else -.58)
                blade(f+Z*2.93,d,1.33,.36,leaf if k%2 else lime)
            bead(citrus,f+Z*3.03,.27,7,4)

    mesh_objects()


if __name__ == "__main__":
    main()
