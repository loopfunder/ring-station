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
        "ti_hull": _make_textured_mat("BrushedTitaniumHull", "titanium", (0.14, 0.17, 0.29), 0.51, 0.41, "brushed", 401),
        "ti_trim": _make_textured_mat("MachinedTitaniumTrim", "ti_trim", (0.84, 0.86, 0.79), 0.38, 0.38, "brushed", 409),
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
    add_box(bm_trim, 0.0, 0.0, -1.72, 23.8, 8.8, 0.58)
    for side in (-1.0, 1.0):
        add_box(bm_warm, 0.0, side * 6.92, -0.42, 22.6, 0.12, 0.36)
        add_box(bm_copper, 0.0, side * 6.72, 2.02, 23.8, 0.22, 0.24)
        for k in range(3):
            add_box(bm_copper, 0.0, side * 6.66, 2.42 + k * 0.24, 22.8, 0.14, 0.10)

    # 2. Mating End Flanges (X = +-12.0)
    for sx in (-1.0, 1.0):
        add_box(bm_trim, sx * 11.68, 0.0, 0.15, 0.52, 13.7, 3.32)
        add_box(bm_carbon, sx * 11.86, 0.0, 0.35, 0.16, 4.90, 2.58)
        for ly in (-2.68, 2.68):
            for lz in (1.45, -0.55):
                add_box(bm_cyan, sx * 11.92, ly, lz, 0.16, 0.26, 0.32)

    # 3. Local bridge glazing is fitted behind the open reflectors.
    # 4. Concourse Deck & Copper Waveguide Conduits
    add_box(bm_deck, 0.0, 0.0, 0.12, 23.3, 12.6, 0.24)
    for wy in (-1.35, 0.0, 1.35):
        add_cyl(bm_copper, 0.0, wy, 0.42, 0.14, 0.14, 22.6, segs=12, axis="X")

    # 5. Three Gimbaled Parabolic Relay Dish Antennae along X = -7.41, 0.0, +7.41
    global dishes
    dishes = [
        (-7.41, -1.06, 3.92, 2.58, 0.86, (.86, 0.0, -.42)),
        (0.0, -0.72, 6.09, 3.88, 1.31, (1.02, 0.0, .12)),
        (7.41, -1.08, 4.21, 2.66, 0.95, (1.14, 0.0, .41)),
    ]
    for dx, dy, ped_h, d_rad, d_depth, d_rot in dishes:
        # Pedestal column & copper azimuth/elevation gimbal rings
        base_x=dx-1.48*math.sin(d_rot[2])
        base_y=dy+1.48*math.cos(d_rot[2])
        add_cyl(bm_carbon, base_x, base_y, 0.55, 1.05, 1.15, 0.72, segs=20, axis="Z")
        add_cyl(bm_trim, base_x, base_y, 0.55 + ped_h * 0.5, 0.68, 0.58, ped_h, segs=20, axis="Z")
        add_cyl(bm_copper, base_x, base_y, ped_h + 0.45, 0.82, 0.82, 0.34, segs=20, axis="Z")
        add_cyl(bm_copper, base_x, base_y, ped_h + 0.95, 0.64, 0.64, 0.48, segs=18, axis="X")
        # Parabolic dish bowl
        dish_cz = ped_h + 1.35
        add_parabolic_dish(bm_trim, dx, dy, dish_cz, d_rad, d_depth, 0.14, d_rot, radial_segs=32, ring_segs=8)
        # The dished rear trusses follow the bowl in local coordinates.
        rot_m = Euler(d_rot, "XYZ").to_matrix()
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
        if m['name']=='MachinedTitaniumTrim':
            m['emissiveFactor']=[.058,.061,.089]
            m['normalTexture']['scale']=.35
        if m['name']=='OrbitalCanopyGlazing':
            m['pbrMetallicRoughness']['baseColorFactor']=[.15,.33,.65,.42]
            m['emissiveFactor']=[.011,.034,.079]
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
    build_relay_array()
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


def lamp(name, pos, color, watts):
    data=bpy.data.lights.new(name,'POINT')
    data.energy=watts
    data.color=srgb(color)
    data.shadow_soft_size=.003
    ob=bpy.data.objects.new(name,data)
    ob.location=V(pos)*UNIT
    scene.collection.objects.link(ob)


def fit_details():
    global scene
    scene=bpy.context.scene
    scene.frame_set(scene.frame_start)
    # High-gain antennae on three independently canted pedestals.
    night=material('Midnight enamel','25234e',.27,.38,'enamel',coat=.45,glow=('534caa',.105))
    iris=material('Iris fairings','6956ae',.36,.33,'enamel',coat=.36,glow=('8062db',.16))
    graphite=material('Graphite oxide','1d2940',.59,.44,glow=('416382',.069))
    ivory=material('Dove ceramic','f3ead3',.18,.39,'ceramic',coat=.29,glow=('d2d6fd',.053))
    gold=material('Satin gold','e8b53c',.67,.34,coat=.29,glow=('e4a644',.071))
    lamp=material('Magenta lights','feabd0',.12,.27,glow=('ff68aa',4.02))
    ice=material('Cool lamps','baedff',.09,.33,glow=('a2dbff',2.4))
    glass='OrbitalCanopyGlazing'

    def unit(a):
        return X*cos(a)+Y*sin(a)

    def bar(mat,a,b,w,h=None):
        v=V(b)-V(a)
        block(mat,(V(a)+V(b))/2,(w,h or w,v.length),rot=v.to_track_quat('Z','Y').to_matrix())

    for x,y,h,r,depth,rot in dishes:
        c=V((x,y,h+1.35))
        v=Euler(rot).to_matrix()
        up=v@Z
        def surface(t,a,offset=0):
            return c+v@(unit(a)*(r*t)+Z*(depth*t*t+offset))
        # The flanged rim, reflector gores and tapered carbon ribs are all
        # sampled from the same parabolic profile as the original dish.
        turn(night,c,[(depth-.22,r-.21),(depth-.18,r+.061),(depth+.082,r+.073),
                      (depth+.13,r-.067),(depth-.03,r-.181)],48,up,closed=True,along=v@X)
        turn(gold,c,[(depth-.091,r+.025),(depth-.036,r+.125),(depth+.061,r+.071)],
             48,up,closed=True,along=v@X)
        turn(iris,c,[(.02,r*.16),(.06,r*.22),(.15,r*.19),(.21,r*.08)],22,up,along=v@X)
        rod(gold,c+up*.14,c+up*.35,.29,14)
        for j in range(8):
            a=tau*j/8
            # Each blade thickens towards its socket on the mounting boss.
            rows=[]
            tangent=v@unit(a+pi/2)
            for t,w in ((.09,.18),(.41,.15),(.77,.13),(.99,.09)):
                p=surface(t,a,-.113)
                rows.append([p+tangent*u*w-up*z*w*1.97 for u,z in ((-1,0),(-1,1),(1,1),(1,0))])
            loft(iris,rows,smooth=False)
            # Shallow section line inside the bowl. Each sample follows a vertex
            # of the eight-ring parent mesh to avoid floating decals.
            rows=[]
            for b in range(1,9):
                p=surface(b/8,a)
                rows.append([p+tangent*u+up*z for u,z in
                             ((-.022,-.027),(.022,-.027),(.022,.026),(-.022,.026))])
            loft(gold if j%2 else graphite,rows,smooth=False)
            p=surface(1.,a)
            rod(ice if j%2 else lamp,p+up*.075,p+up*.17,.086,7)
        pole=c+up*(depth+1.35)
        turn(night,pole,[(.14,.29),(.23,.32),(.42,.26),(.51,.17)],16,up)
        rod(gold,pole+up*.19,pole+up*.31,.348,16)
        rod(lamp,pole+up*.42,pole+up*.55,.18,14)
        for i in range(3):
            a=tau*i/3
            p=surface(.80,a)
            d=(pole-p).normalized()
            rod(gold,p-d*.09,p+d*.21,.127,8)
            rod(graphite,pole-d*.66,pole-d*.17,.097,8)
        # A crossed pair of yoke cheeks carries the rotating head.
        b=V((x-1.48*sin(rot[2]),y+1.48*cos(rot[2]),0))
        delta=b-X*x-Y*y
        collar=c+delta-Z*.42
        rod(graphite,collar,c-up*.057,.452,16,end=.582)
        rod(gold,collar+up*.21,collar+up*.39,.532,14)
        for t in (.625,.875):
            z=depth*t*t
            turn(night if t<.7 else gold,c,
                 [(z-.056,t*r-.044),(z+.006,t*r-.026),
                  (z+.05,t*r+.027),(z-.025,t*r+.039)],
                 32,up,closed=True,along=v@X)
        for j in range(8):
            a=tau*(j+.5)/8
            p=surface(.996,a)
            rod(gold,p-up*.19,p+up*.13,.102,7)

        turn(night,b,[(.19,1.48),(.32,1.57),(.71,1.54),(.97,1.15),(1.13,.92)],22)
        rod(iris,b+Z*.44,b+Z*.65,1.6,24)
        rod(gold,b+Z*.62,b+Z*.75,1.58,24)
        turn(iris,b,[(h-.38,.78),(h-.24,.91),(h+.03,.93),(h+.19,.79)],18)
        turn(graphite,b,[(h+.14,.68),(h+.42,.97),(h+.59,.94),(h+.75,.56)],18)
        for s in (-1,1):
            cap=c+delta+X*.94*s-Z*.47
            arm=b+X*.61*s+Z*(h-.06)
            bar(iris,arm,cap,.42,.39)
            rod(gold,c+delta+X*.11*s-Z*.47,cap+X*.31*s,.36,14)
            rod(night,cap,cap+X*.43*s,.28,14)
            rod(ice,cap+X*.33*s,cap+X*.49*s,.14,10)
            # External balancing stays and a loop at the gimbal.
            bar(graphite,b+Y*1.84+X*.55*s+Z*.19,b+Y*.28+X*.4*s+Z*(h-.24),.31,.24)
            tube(gold,bezier(cap,cap+Y*1.71+X*.72*s,arm+Y*1.56,arm,10),.088,7)
        for j in range(8):
            p=unit(tau*j/8)
            rod(iris if j%2 else gold,b+p*.68+Z*.89,b+p*.59+Z*(h+.29),.088,7)
        # Bronze power looms return to a dedicated tray below each pedestal.
        for s in (-1,1):
            end=X*x+X*s*1.16-Y*2.76+Z*.37
            block(graphite,end,(.86,.81,.52),.083)
            block(iris,end+Z*.31,(.76,.64,.16))
            block(lamp,end-Y*.39,(.46,.14,.16))
            tube(gold,bezier(b+X*s*.42-Y*.51+Z*(h-.97),
                b+X*s*1.13-Y*1.96+Z*(h-1.41),end+Z*2.23,end+Z*.26,10),.093,8)
        for z in (1.36,h-.79):
            rod(graphite,b+Z*(z-.09),b+Z*(z+.09),.78,16)

    # Grounding shoes over the three original conduit runs.
    for x in (-10.4,-5.,-2.,2.,5.,10.4):
        for y in (-1.35,0.,1.35):
            block(iris,(x,y,.349),(.27,.51,.32))
            block(gold,(x,y,.532),(.19,.47,.132))

    # Stacked observation gallery. Sheltered equipment bays alternate with the
    # windows and narrow clerestory lights in the upper walkway.
    for j in range(5):
        x=(j-2)*4
        block(night,(x,5.59,4.58),(3.87,.57,2.44),.097)
        block(iris,(x,5.94,4.62),(3.52,.22,1.97))
        for k in (-1,0,1):
            block(graphite,(x+k*.94,6.08,4.59),(.82,.24,1.36))
            block(ice if (j+k)%3 else lamp,(x+k*.94,6.23,4.61),(.56,.11,.94))
        block(iris,(x,4.97,6.45),(3.76,2.04,.26))
        block(graphite,(x,4.94,6.62),(3.27,1.55,.16))
        for k in range(6):
            block(gold,(x+.49*(k-2.5),4.96,6.7),(.11,1.39,.081))
        for k in (-1,1):
            block(graphite,(x+k*.73,4.4,3.78),(.19,.34,.96))
            bar(iris,(x+k*1.6,4.21,3.29),(x+k*.43,3.83,.2),.29)
    for x in (-10.,-6.,-2.,2.,6.,10.):
        block(iris,(x,5.09,5.4),(.42,2.12,1.95))
        block(ice,(x,3.96,5.39),(.17,.18,1.21))
        block(graphite,(x,4.84,1.81),(.75,.85,3.26))
        block(ivory,(x,4.32,1.88),(.44,.45,2.47))
    block(iris,(0,4.02,3.31),(22.81,.32,.48))
    block(gold,(0,3.99,6.29),(22.71,.19,.39))
    # The two side towers carry signal bulbs and vertical grille panels.
    for sign in (-1,1):
        p=X*sign*10.74+Y*4.82
        block(graphite,p+Z*3.53,(1.97,2.56,6.56),.14)
        block(iris,p+Z*6.36,(2.42,2.6,.78),.12)
        block(night,p+X*1.04*sign+Z*4.67,(.27,1.98,2.52))
        for j in (-1,0,1):
            block(ice,p+X*1.17*sign+Z*4.69+Y*.52*j,(.11,.17,1.86))
        rod(gold,p+Z*6.72,p+Z*7.31,.61,16,end=.52)
        rod(night,p+Z*7.28,p+Z*8.04,.47,12)
        rod(lamp,p+Z*7.55,p+Z*7.84,.49,12)
        turn(ivory,p,[(7.99,.46),(8.27,.32),(8.38,.23)],12)
        rod(gold,p+Z*8.31,p+Z*9.65,.082,9)
        bead(lamp,p+Z*9.6,.167,10,5)
        for j in (-1,1):
            block(graphite,p+Z*1.18+Y*j*.85,(2.11,.58,1.81))
        for y in (-1,1):
            p=X*sign*10.62+Y*y*6.63
            block(iris,p+Z*1.53,(.65,.74,3.52))
            block(ivory,p+Z*3.11,(.88,.84,.37))
            block(lamp,p+Z*3.37,(.72,.69,.19))
    for s in (-1,1):
        for x in (-8,-4,0,4,8):
            p=X*x+Y*6.67*s
            block(graphite,p+Z*1.59,(.47,.52,3.14))
            block(gold,p+Z*2.63,(.55,.61,.84))
            block(iris,p+Z*3.13,(.46,.56,.29))
        for i in range(6):
            p=X*(i*4-10)+Y*6.93*s+Z*.66
            block(night,p,(3.62,.28,1.47))
            block(iris,p+Y*.149*s,(3.27,.097,1.13))
            for z in (-1,1):
                block(ice if z<0 else gold,p+Y*.21*s+Z*.23*z,(2.76,.078,.178))
    # Port star and sector identifier, inset flush with the landing edge.
    for s in (-1,1):
        c=X*11.94*s+Z*.145
        block(gold,c,(.051,4.98,2.77))
        block(night,c+X*.033*s,(.042,4.64,2.48))
        for j,segments in enumerate(('bc','abcdef')):
            for seg in segments:
                u,v,w,h={'a':(0,.74,1.1,.157),'b':(.47,.37,.163,.76),
                         'c':(.47,-.37,.163,.76),'d':(0,-.74,1.1,.157),
                         'e':(-.47,-.37,.163,.76),'f':(-.47,.37,.163,.76)}[seg]
                block(ice,(11.99*s,s*(u+1.5*j-1.15),.14+v),(.02,w,h))
        for j in (-1,1):
            f=c+Y*j*4.73
            block(iris,f,(.045,3.41,2.54))
            block(graphite,f+X*.025*s,(.041,3.16,2.34))
            for k in range(6):
                block(gold,f+X*.047*s+Y*(k-2.5)*.421,(.022,.228,1.49))
                block(lamp if k in (1,4) else ice,f+X*.055*s+Y*(k-2.5)*.421,
                      (.01,.16,.77+.37*cos(k*1.56)))

    mesh_objects()


if __name__ == "__main__":
    main()
