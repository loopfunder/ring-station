"""Ring Station berth m019: Battery & Flywheel Vault.

Three pairs of counter-rotating titanium flywheels hang in ribbed radiation
shields above a transit tunnel. Battery banks line both walkways and feed two
copper busbars, which climb to the flywheel hubs.

Rebuild (Blender 5.3, no add-ons):
    blender -b --factory-startup -P build.py -- part.gltf
Metres, Blender Z up, flange faces at X = -12 and X = +12. The glTF is Y up.
"""
import base64
import json
import struct
import sys
import tempfile
import zlib
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector as V
from mathutils.bvhtree import BVHTree

X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
TILE = 1.6                      # metres covered by one texture repeat
MAP = 104                       # texture size in pixels
WHEEL_Z = 7.0                   # height of the flywheel axles
STATIONS = (-7.5, 0.0, 7.5)     # one flywheel pair at each
TUNNEL_Z = 1.12                 # flange and tunnel centre line

# name: (sRGB tint, metallic, roughness, surface, clearcoat, emission tint, emission strength)
MATERIALS = {
    'Flywheel titanium': ('ccd3d9', .58, .32, 'turned', 0, 'a9b7c4', .11),
    'Structural steel': ('7b8793', .55, .42, 'brushed', 0, '5f6c7a', .08),
    'Graphite casing': ('353c46', .25, .52, 'painted', 0, '35404e', .07),
    'Shield ceramic': ('e4dfd0', .03, .55, 'tiles', 0, 'cfc9b8', .07),
    'Signal yellow': ('f2ae14', .08, .38, 'painted', .55, 'd89a10', .08),
    'Busbar copper': ('e58a50', .68, .30, 'copper', 0, 'd06a32', .13),
    'Tungsten': ('3f4247', .85, .38, 'turned', 0, None, 0),
    'Deck tread': ('6d757c', .60, .60, 'tread', 0, '56606a', .05),
    'Elastomer seal': ('191c20', 0, .80, 'painted', 0, None, 0),
    'Charge light': ('46d8ae', 0, .30, None, 0, '3dffc0', 1.5),
    'Work light': ('ffe9c4', 0, .30, None, 0, 'ffc978', 1.7),
}
TI, STEEL, GRAPHITE, CERAMIC, YELLOW, COPPER, TUNGSTEN, TREAD, SEAL, CHARGE, WORK = MATERIALS

batches = {}                    # (assembly, material) -> verts, faces, uvs
assembly = 'Structure'


def srgb(h):
    return [((int(h[i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 for i in (0, 2, 4)]


def loft(mat, rows, closed=False, caps=True, tile=TILE):
    """Skin a run of matching polygons. UVs follow the true lengths in both directions."""
    vs, fs, uv = batches.setdefault((assembly, mat), ([], [], []))
    rows = [[V(p) for p in row] for row in rows]
    n, base = len(rows[0]), len(vs)
    for row in rows:
        vs.extend(row)
    wide = max(rows, key=lambda r: sum((r[(j + 1) % n] - r[j]).length for j in range(n)))
    around = [0.]
    for j in range(n):
        around.append(around[-1] + (wide[(j + 1) % n] - wide[j]).length)
    count = len(rows) if closed else len(rows) - 1
    along = [0.]
    for i in range(count):
        a, b = rows[i], rows[(i + 1) % len(rows)]
        along.append(along[-1] + max((p - q).length for p, q in zip(a, b)))
    for i in range(count):
        lo, hi = base + i * n, base + (i + 1) % len(rows) * n
        for j in range(n):
            k = (j + 1) % n
            fs.append((lo + j, lo + k, hi + k, hi + j))
            uv += [(around[j] / tile, along[i] / tile), (around[j + 1] / tile, along[i] / tile),
                   (around[j + 1] / tile, along[i + 1] / tile), (around[j] / tile, along[i + 1] / tile)]
    if caps and not closed:
        for i in (0, len(rows) - 1):
            row = rows[i]
            u = (row[1] - row[0]).normalized()
            w = max((u.cross(p - row[0]) for p in row), key=lambda c: c.length).normalized()
            v = w.cross(u)
            order = range(n) if i else range(n)[::-1]
            fs.append(tuple(base + i * n + j for j in order))
            uv += [(row[j].dot(u) / tile, row[j].dot(v) / tile) for j in order]


def basis(axis):
    w = V(axis).normalized()
    u = (Z if abs(w.z) < .9 else X)
    u = (u - w * u.dot(w)).normalized()
    return u, w.cross(u), w


def turned(mat, c, axis, profile, n):
    """Solid of revolution: profile is (distance along axis, radius), ends capped."""
    u, v, w = basis(axis)
    loft(mat, [[V(c) + w * d + (u * cos(tau * j / n) + v * sin(tau * j / n)) * r
                for j in range(n)] for d, r in profile])


def ring(mat, c, axis, section, n, start=0., sweep=tau):
    """Sweep a closed (along axis, radius) section around the axis."""
    u, v, w = basis(axis)
    full = abs(sweep - tau) < 1e-6
    rows = []
    for i in range(n if full else n + 1):
        a = start + sweep * i / n
        d = u * cos(a) + v * sin(a)
        rows.append([V(c) + w * h + d * r for h, r in section])
    loft(mat, rows, closed=full)


def rod(mat, a, b, r, n=8):
    turned(mat, a, V(b) - V(a), [(0, r), ((V(b) - V(a)).length, r)], n)


def block(mat, c, dims, cut=0., rot=None, top=Z):
    """Box, with an optional chamfer around the face that points along `top`."""
    x, y, z = dims[0] / 2, dims[1] / 2, dims[2] / 2
    m = rot or Matrix.Identity(3)
    if top == Z:
        place = lambda a, b, h: V((a, b, h))
        a, b, h = x, y, z
    elif abs(top.y):
        place = lambda a, b, h: V((a, h * top.y, b))
        a, b, h = x, z, y
    else:
        place = lambda a, b, h: V((h * top.x, a, b))
        a, b, h = y, z, x
    row = lambda d, e: [V(c) + m @ place(p, q, d) for p, q in
                        ((a - e, b - e), (-a + e, b - e), (-a + e, -b + e), (a - e, -b + e))]
    loft(mat, [row(-h, 0), row(h - cut, 0), row(h, cut)] if cut else [row(-h, 0), row(h, 0)])


def beam(mat, a, b, w, h, up=Z):
    """Rectangular bar from a to b."""
    path(mat, [a, b], w, h, up)


def path(mat, pts, w, h, side):
    """Flat bar bent through points. `side` is the direction of its width."""
    pts = [V(p) for p in pts]
    rows = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        s = (V(side) - t * V(side).dot(t)).normalized()
        f = t.cross(s)
        grow = 1.
        if 0 < i < len(pts) - 1:
            grow = 1 / max(.5, t.dot((pts[i + 1] - p).normalized()))
        rows.append([p + s * (w / 2 * q) + f * (h / 2 * grow * r) for q, r in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    loft(mat, rows)


# ------------------------------------------------------------------ flanges
def flange(s):
    """Docking collar. The mating face is a flat ring at |X| = 12, radius 1.84 to 2.31."""
    c, out = V((s * 12, 0, TUNNEL_Z)), X * s
    turned(STEEL, c, out, [(-1.30, 2.02), (-.98, 2.54), (-.56, 2.68), (-.16, 2.68)], 24)
    ring(TI, c, out, [(-.2, 2.42), (-.05, 2.38), (0, 2.31), (0, 1.84), (-.2, 1.78)], 24)
    ring(SEAL, c, out, [(-.2, 1.79), (-.05, 1.68), (-.2, 1.50)], 24)
    turned(CERAMIC, c, out, [(-.2, 1.42), (-.09, 1.36), (-.09, .70), (-.05, .62)], 16)
    for i in range(4):
        a = tau * (i + .5) / 4
        d = Y * cos(a) + Z * sin(a)
        turned(TUNGSTEN, c + d * 2.52 - out * .16, out, [(0, .11), (.10, .11)], 6)
    for i in range(4):
        a = tau * i / 4
        spin = Matrix.Rotation(a, 3, 'X')
        block(YELLOW, c + spin @ V((-s * .36, 0, 2.70)), (.44, .62, .22), 0, spin)
        block(WORK, c + spin @ V((-s * .36, 0, 2.82)), (.2, .34, .06), 0, spin)
    for y in (-1, 1):
        # Load blocks carry the collar into the deck girders.
        block(STEEL, (s * 11.35, y * 3.0, -.42), (1.1, 1.9, .9), .12, top=X * s)


for side in (-1, 1):
    flange(side)

# ------------------------------------------------------------------- tunnel
rod(STEEL, (-11, 0, TUNNEL_Z), (11, 0, TUNNEL_Z), 2.02, 20)
for x in STATIONS:
    turned(CERAMIC, (x - 2.45, 0, TUNNEL_Z), X, [(0, 2.05), (.1, 2.16), (4.8, 2.16), (4.9, 2.05)], 18)

# --------------------------------------------------------------------- deck
for s in (-1, 1):
    block(GRAPHITE, (0, s * 4.3, -.36), (22.5, 4.9, .38))
    block(TREAD, (0, s * 6.15, -.15), (22.2, 1.2, .10))
    block(CERAMIC, (0, s * 6.87, -.44), (22.6, .40, .78), .1, top=Y * s)
    rod(STEEL, (-10.9, s * 1.55, -1.34), (10.9, s * 1.55, -1.34), .34, 10)
    rod(COPPER, (-10.7, s * 4.4, -.95), (10.7, s * 4.4, -.95), .17, 8)
    for x in (-10.4, -6.24, -2.08, 2.08, 6.24, 10.4):
        path(STEEL, [(x, s * 6.7, -.72), (x, s * 1.2, -1.45)], .34, .42, X)
    for i, x in enumerate((-9.0, -4.0, 4.0, 9.0)):
        block(YELLOW, (x, s * 7.075, -.42), (1.5, .07, .34))
        block(WORK, (x + 1.45, s * 7.075, -.42), (.7, .05, .13))
    # Handrail
    for i in range(7):
        x = -10.8 + 3.6 * i
        beam(STEEL, (x, s * 6.87, -.1), (x, s * 6.87, .95), .07, .07, X)
    for z, m in ((.45, STEEL), (.95, YELLOW)):
        beam(m, (-10.85, s * 6.87, z), (10.85, s * 6.87, z), .075, .075, Z)
    # Copper mains, one bar for each pole
    for y in (4.72, 5.28):
        beam(COPPER, (-10.6, s * y, 2.98), (10.6, s * y, 2.98), .30, .10, Z)
    for x in (-10.55, 10.55):
        block(YELLOW, (x, s * 5.0, 2.98), (.22, 1.0, .56), .06, top=X * (1 if x > 0 else -1))
        block(GRAPHITE, (x, s * 5.0, 1.27), (.34, .7, 2.9))

# Ladder of cross ties under the tunnel
for x in (-8.3, -4.1, 0, 4.1, 8.3):
    block(STEEL, (x, 0, -1.34), (.36, 3.1, .3))

# ---------------------------------------------------------- flywheel station
SHIELD = [(-3.45, 3.20), (-3.45, 3.38)]
for k in range(3):
    y = -2.1 + 2.1 * k
    SHIELD += [(y - .40, 3.38), (y - .25, 3.62), (y + .25, 3.62), (y + .40, 3.38)]
SHIELD += [(3.45, 3.38), (3.45, 3.20)]


def station():
    c = V((0, 0, WHEEL_Z))
    start, sweep = radians(-125), radians(250)
    ring(CERAMIC, c, Y, SHIELD, 21, start, sweep)
    for s in (-1, 1):
        ring(YELLOW, c, Y, [(s * 3.38, 3.10), (s * 3.38, 3.52), (s * 3.62, 3.46), (s * 3.62, 3.16)], 21, start, sweep)
        # Columns, brace and foot
        for d in (-1, 1):
            foot, head = V((d * 2.95, s * 3.5, -.2)), V((d * 2.72, s * 3.5, 5.22))
            beam(YELLOW, foot, head, .36, .34, X)
            block(STEEL, foot + Z * .14, (.8, .7, .26))
            beam(STEEL, (d * 2.85, s * 3.5, 2.3), (d * .55, s * 3.5, 3.72), .16, .2, Y)
        beam(STEEL, (-2.8, s * 3.5, 3.74), (2.8, s * 3.5, 3.74), .30, .26, Z)
        # Three-legged outboard bearing bracket
        hub = c + Y * s * 3.52
        for a in (28, 152):
            d = V((cos(radians(a)), 0, sin(radians(a))))
            beam(YELLOW, hub + d * .3, hub + d * 3.3, .20, .16, Y.cross(d))
        beam(YELLOW, hub - Z * .3, V((0, s * 3.52, 3.74)), .34, .16, X)
        turned(YELLOW, c + Y * s * 3.38, Y * s, [(0, .58), (.24, .58), (.32, .48)], 12)
        turned(CHARGE, c + Y * s * 3.68, Y * s, [(0, .30), (.06, .26)], 10)
        # Twin copper risers from the mains to the bearing commutator
        for d in (-1, 1):
            path(COPPER, [(d * .32, s * (5.28 if d > 0 else 4.72), 3.0),
                          (d * .32, s * 3.80, 4.40), (d * .32, s * 3.72, 6.75)], .16, .08, X)
        # Spin direction chevrons: the two sides turn against each other.
        for a in (62, 90, 118):
            t = radians(a)
            d, f = V((cos(t), 0, sin(t))), V((-sin(t), 0, cos(t))) * s
            p = c + d * 3.31 + Y * s * 3.60
            tri = lambda h: [p + Y * s * h + f * .30, p + Y * s * h - f * .15 + d * .14, p + Y * s * h - f * .15 - d * .14]
            loft(SEAL, [tri(0), tri(.06)])
    # Radiator packs on the shoulders
    for a in (52, 128):
        spin = Matrix.Rotation(radians(90 - a), 3, 'Y')
        block(GRAPHITE, c + spin @ V((0, 0, 3.64)), (1.5, 4.4, .20), .06, spin)
        for i in range(4):
            block(STEEL, c + spin @ V((-.54 + .36 * i, 0, 3.80)), (.07, 4.1, .22), 0, spin)


def rotor():
    """One wheel on the -Y side. The rear wheel is this one turned half a turn about Z."""
    c, out = V((0, 0, WHEEL_Z)), -Y
    ring(TI, c, out, [(1.25, 2.20), (1.25, 2.92), (2.80, 2.98), (2.98, 2.84), (2.98, 2.36)], 26)
    ring(COPPER, c, out, [(2.90, 2.38), (3.06, 2.48), (2.90, 2.58)], 26)
    for i in range(5):
        spin = Matrix.Rotation(tau * i / 5, 3, 'Y')
        block(TUNGSTEN, c + spin @ V((0, -3.0, 2.72)), (.62, .12, .19), 0, spin)
    for i in range(6):
        # The tips trail, so the sweep shows which way the wheel turns.
        rows = []
        for k in range(4):
            t = k / 3
            r = .62 + 1.72 * t
            a = tau * (i + .5) / 6 + .62 * t * t
            d = V((cos(a), 0, sin(a)))
            f = V((-sin(a), 0, cos(a)))
            half, y0, y1 = .20 - .05 * t + .05 * t * t, 1.55, 2.95 - .22 * t
            rows.append([c + d * r + f * half - Y * y1, c + d * r - f * half - Y * (y1 - .12),
                         c + d * r - f * half - Y * y0, c + d * r + f * half - Y * y0])
        loft(TI, rows)
    turned(TUNGSTEN, c, out, [(1.2, .86), (2.98, .86), (3.40, .46)], 14)


def bearing():
    """Motor-generator between the wheels, carried by a central pylon."""
    c = V((0, 0, WHEEL_Z))
    turned(GRAPHITE, c - Y * 1.22, Y, [(0, .62), (.14, 1.10), (2.30, 1.10), (2.44, .62)], 14)
    for d in (-1, 1):
        beam(YELLOW, (d * 1.55, 0, 3.05), (d * .35, 0, WHEEL_Z - .7), .8, .34, Y)
    block(STEEL, (0, 0, 3.30), (3.9, 1.5, .34), .1)
    beam(STEEL, (-.95, 0, 4.9), (.95, 0, 4.9), .5, .22, Y)


def bank():
    """Four battery cabinets on the -Y side with their series links."""
    for i, level in enumerate((3, 3, 2, 3)):
        x = -2.13 + 1.42 * i
        block(GRAPHITE, (x, -5.0, 1.0), (1.30, 1.24, 2.4), .12)
        block(CERAMIC, (x, -5.64, 1.12), (1.04, .10, 1.56))
        # State of charge: the lit bar stands in a dark gauge.
        block(SEAL, (x, -5.69, 1.12), (.50, .06, 1.24))
        tall = .36 * level
        block(CHARGE, (x, -5.72, .56 + tall / 2), (.34, .06, tall))
        for d in (-1, 1):
            block(COPPER, (x + d * .40, -5.0, 2.26), (.20, .5, .20))
        if i < 3:
            block(COPPER, (x + .71, -5.0, 2.37), (.86, .30, .07))
    for x, y in ((-2.53, -5.28), (2.53, -4.72)):
        turned(CERAMIC, (x, y, 2.15), Z, [(0, .11), (.22, .20), (.34, .11), (.52, .19), (.70, .10)], 8)


def reactor():
    """Smoothing choke between banks."""
    c = V((0, -5.0, -.2))
    turned(CERAMIC, c, Z, [(0, .62), (.22, .62), (.34, .40), (2.2, .40), (2.62, .34)], 10)
    for k in range(2):
        turned(COPPER, c + Z * (.56 + .80 * k), Z, [(0, .54), (.6, .54)], 12)
    turned(CERAMIC, c + Z * 2.6, Z, [(0, .15), (.60, .15)], 6)


turn = Matrix.Rotation(pi, 4, 'Z')
at = lambda x, y=0, z=0: Matrix.Translation((x, y, z))
PLACES = {'Structure': [Matrix.Identity(4)]}
for name, build, spots in (
        ('Shield station', station, [at(x) for x in STATIONS]),
        ('Bearing', bearing, [at(x) for x in STATIONS]),
        ('Rotor', rotor, [at(x) @ m for x in STATIONS for m in (Matrix.Identity(4), turn)]),
        ('Battery bank', bank, [at(x) @ m for x in STATIONS for m in (Matrix.Identity(4), turn)]),
        ('Choke', reactor, [at(x) @ m for x in (-3.75, 3.75) for m in (Matrix.Identity(4), turn)])):
    assembly = name
    build()
    PLACES[name] = spots
assembly = 'Structure'

# Crown walkway ties the three shields together and carries the beacons.
CROWN = WHEEL_Z + 3.72
for x in STATIONS:
    block(STEEL, (x, 0, CROWN - .14), (.7, 1.6, .30))
for y in (-.62, .62):
    beam(YELLOW, (-8.3, y, CROWN), (8.3, y, CROWN), .20, .30, Y)
    beam(STEEL, (-8.2, y, CROWN + .95), (8.2, y, CROWN + .95), .07, .07, Y)
    for i in range(5):
        x = -8.16 + 4.08 * i
        beam(STEEL, (x, y, CROWN), (x, y, CROWN + .95), .07, .07, X)
block(TREAD, (0, 0, CROWN + .08), (16.4, 1.1, .07))
for x in (-3.75, 3.75):
    for d in (-1, 1):
        beam(STEEL, (x, 0, CROWN - .12), (x + d * 1.98, 0, 9.55), .5, .16, Y)
for x in (-8.3, 8.3):
    block(YELLOW, (x, 0, CROWN + .02), (.24, 1.5, .42), .06, top=X * (1 if x > 0 else -1))
    turned(GRAPHITE, (x, 0, CROWN + .2), Z, [(0, .17), (.35, .12)], 8)
    turned(CHARGE, (x, 0, CROWN + .54), Z, [(0, .15), (.24, .10)], 8)


# Berth number on both long sides
def digits(text, origin, right, out):
    segs = {'a': (0, 1, 1, 0), 'b': (.5, .5, 0, 1), 'c': (.5, -.5, 0, 1), 'd': (0, -1, 1, 0),
            'e': (-.5, -.5, 0, 1), 'f': (-.5, .5, 0, 1), 'g': (0, 0, 1, 0)}
    shape = {'1': 'bc', '9': 'abcdfg'}
    for i, ch in enumerate(text):
        for name in shape[ch]:
            u, v, h, w = segs[name]
            p = V(origin) + right * (i * .62 + u * .40) + Z * v * .36
            block(GRAPHITE, p, (.48 if h else .10, .06, .10 if h else .33))


for s in (-1, 1):
    block(YELLOW, (0, s * 7.08, -.34), (1.9, .10, 1.10))
    digits('19', (.31 * s, s * 7.14, -.34), X * (1 if s < 0 else -1), Y * s)


# ----------------------------------------------------------- Blender meshes
def make_objects():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    made = []
    for (group, mat), (vs, fs, uv) in batches.items():
        me = bpy.data.meshes.new(f'{group} - {mat}')
        me.from_pydata(vs, [], fs)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(uv, 'f').ravel())
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for e in bm.edges:
            e.smooth = e.is_manifold and e.calc_face_angle() < radians(34)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(bpy.data.materials.get(mat) or bpy.data.materials.new(mat))
        for i, m in enumerate(PLACES[group]):
            ob = bpy.data.objects.new(f'{me.name} {i + 1}', me)
            ob.matrix_world = m
            bpy.context.scene.collection.objects.link(ob)
            if i == 0:
                made.append((group, ob))
    return made


def contact_shade(made):
    """Vertex colour from hemisphere rays against the assembled module."""
    pts, polys = [], []
    for (group, mat), (vs, fs, uv) in batches.items():
        for m in PLACES[group]:
            base = len(pts)
            pts += [m @ v for v in vs]
            polys += [tuple(base + i for i in f) for f in fs]
    tree = BVHTree.FromPolygons(pts, polys)
    k = 36
    golden = pi * (3 - 5 ** .5)
    ball = [V((cos(golden * i) * (1 - z * z) ** .5, sin(golden * i) * (1 - z * z) ** .5, z))
            for i in range(k) for z in [1 - (2 * i + 1) / k]]
    for group, ob in made:
        me, m = ob.data, PLACES[group][0]
        # Offset along the mean face normal so rays leave the surface.
        col = me.color_attributes.new('Contact', 'BYTE_COLOR', 'POINT')
        out = np.ones((len(me.vertices), 4), 'f')
        for i, v in enumerate(me.vertices):
            n = (m.to_3x3() @ v.normal).normalized()
            p = m @ v.co + n * .02
            hit = tot = 0.
            for d in ball:
                w = d.dot(n)
                if w > .05:
                    tot += w
                    q = tree.ray_cast(p, d, 2.2)
                    if q[0] is not None:
                        hit += w * (1 - q[3] / 2.2)
            out[i, :3] = 1 - .62 * (hit / tot if tot else 0)
        col.data.foreach_set('color', out.ravel())
        me.color_attributes.active_color = col


# ----------------------------------------------------------------- textures
def png(a):
    a = np.clip(a, 0, 255).astype('u1')
    h, w = a.shape[:2]
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    raw = b''.join(b'\0' + row.tobytes() for row in a)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def surface(kind):
    """Seamless tint, roughness/metal and normal maps from filtered noise."""
    n = MAP
    rng = np.random.default_rng(1900 + sum(kind.encode()))
    fx, fy = np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n)

    def noise(sx, sy):
        g = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-(fx / sx) ** 2 - (fy / sy) ** 2)).real
        return g / g.std()
    v, u = np.mgrid[:n, :n] / n
    cloud, fine = noise(3, 3), noise(26, 26)
    tint, rough, height = 232 + 6 * cloud + 3 * fine, .06 * cloud + .04 * fine, .05 * cloud + .08 * fine
    line = lambda t, w: np.clip(1 - np.minimum(t % 1, 1 - t % 1) / w, 0, 1)
    if kind == 'brushed':
        hair = noise(2, 60)
        tint, rough, height = tint + 7 * hair, rough + .08 * hair, height + .16 * hair
    elif kind == 'turned':
        hair = noise(60, 1.5)
        tint, rough, height = tint + 6 * hair, rough + .07 * hair, height + .13 * hair
    elif kind == 'painted':
        chips = np.clip(noise(14, 14) - 2.1, 0, 1)
        tint, rough, height = tint - 60 * chips, rough + .25 * chips, height * .6 - .5 * chips
    elif kind == 'tiles':
        # Stacked shield plates: a wide seam, a finer mid joint and four fasteners each
        seam = np.maximum(line(u, .013), line(v, .013))
        seam = np.maximum(seam, .45 * line(v * 2, .02))
        a, b = np.minimum(u, 1 - u), np.minimum(v, 1 - v)
        stud = np.clip(1.6 - np.hypot(a - .07, b - .07) / .016, 0, 1)
        tint, rough, height = tint - 95 * seam - 55 * stud, rough + .2 * seam, height * .4 - 1.1 * seam + .5 * stud
    elif kind == 'copper':
        patina = np.clip(noise(6, 6) - .9, 0, 1.2)
        hair = noise(2, 50)
        tint, rough, height = tint - 38 * patina + 6 * hair, rough + .28 * patina + .06 * hair, height + .1 * hair
    elif kind == 'tread':
        a, b = (u * 8) % 1 - .5, (v * 8) % 1 - .5
        flip = np.where((np.floor(u * 8) + np.floor(v * 8)) % 2, 1, -1)
        p, q = (a + flip * b) * .707, (a - flip * b) * .707
        bump = np.clip(1.4 - np.hypot(p / .34, q / .11), 0, 1)
        tint, rough, height = tint - 34 + 34 * bump, rough - .12 * bump, height + 1.1 * bump
    dx = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dy = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    nrm = np.dstack((dx, dy, np.full_like(dx, 1.6)))
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    one = np.ones_like(tint)
    return (png(np.dstack((tint, tint, tint))),
            png(np.dstack((one * 255, 205 * (1 + rough), one * 255))),
            png(127.5 + 127.5 * nrm))


def dress(doc):
    """Attach the shared maps and physical factors to the exported materials."""
    doc.update(images=[], textures=[], samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)])
    sets, used = {}, set()
    for mat in doc['materials']:
        tint, metal, rough, kind, coat, glow, power = MATERIALS[mat['name']]
        pbr = dict(baseColorFactor=[round(c, 4) for c in srgb(tint)] + [1], metallicFactor=metal, roughnessFactor=rough)
        if kind:
            if kind not in sets:
                sets[kind] = len(doc['textures'])
                for part, data in zip(('tint', 'roughness', 'normal'), surface(kind)):
                    doc['textures'].append(dict(source=len(doc['images']), sampler=0))
                    doc['images'].append(dict(name=f'{kind} {part}', mimeType='image/png',
                                              uri='data:image/png;base64,' + base64.b64encode(data).decode()))
            first = sets[kind]
            pbr.update(baseColorTexture=dict(index=first), metallicRoughnessTexture=dict(index=first + 1),
                       roughnessFactor=min(1, round(rough * 1.24, 3)))
            mat['normalTexture'] = dict(index=first + 2, scale=.6)
        mat['pbrMetallicRoughness'] = pbr
        ext = {}
        if coat:
            ext['KHR_materials_clearcoat'] = dict(clearcoatFactor=coat, clearcoatRoughnessFactor=.2)
        if glow:
            k = min(1, power)
            mat['emissiveFactor'] = [round(c * k, 4) for c in srgb(glow)]
            if power > 1:
                ext['KHR_materials_emissive_strength'] = dict(emissiveStrength=power)
        mat.pop('extensions', None)
        if ext:
            mat['extensions'] = ext
            used |= set(ext)
    doc['extensionsUsed'] = sorted(used)


def export(path):
    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / 'm019.glb'
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB', export_yup=True, export_normals=True,
                                  export_texcoords=True, export_vertex_color='ACTIVE', export_animations=False,
                                  export_cameras=False, export_lights=False)
        raw = glb.read_bytes()
    size = struct.unpack_from('<I', raw, 12)[0]
    doc = json.loads(raw[20:20 + size])
    blob = raw[28 + size:]
    doc['buffers'] = [dict(byteLength=len(blob),
                           uri='data:application/octet-stream;base64,' + base64.b64encode(blob).decode())]
    dress(doc)
    path.write_text(json.dumps(doc, separators=(',', ':')) + '\n', encoding='utf-8')
    print('WROTE', path, path.stat().st_size, 'bytes')


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    target = Path(args[0] if args else Path(__file__).with_name('part.gltf')).resolve()
    made = make_objects()
    total = 0
    for group, ob in made:
        ob.data.calc_loop_triangles()
        t = len(ob.data.loop_triangles)
        total += t * len(PLACES[group])
        print(f'TRIS {ob.data.name}: {t} x {len(PLACES[group])}')
    print('TRIS total', total)
    if '--count' in args:
        return
    contact_shade(made)
    export(target)


main()
