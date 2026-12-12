"""Additional Blender detailing for m014, using the supplied glTF as the source model.

Keep part.gltf beside this script or pass the original glTF via --source.
The stock meshes, image maps and animation samples are retained in the file.
The original scene graph prefix is restored before fitting each new edition,
so rebuilding from a finished model never stacks duplicate geometry.

Run in an empty Blender instance, for example
blender -b --factory-startup -P build.py -- --out edition.gltf
"""
import copy
from argparse import ArgumentParser

UNIT,TILE=1.,2.55
STOCK_BYTES=972468
STOCK_COUNTS={'nodes': 119, 'meshes': 119, 'materials': 6, 'bufferViews': 411, 'accessors': 393}
STOCK_ROOTS=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118]
STOCK_MATERIALS=[{'doubleSided': True, 'name': 'brushed_hull_steel', 'normalTexture': {'index': 0}, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 1}, 'metallicRoughnessTexture': {'index': 2}}}, {'doubleSided': True, 'name': 'armor_gunmetal', 'normalTexture': {'index': 3}, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 4}, 'metallicRoughnessTexture': {'index': 5}}}, {'doubleSided': True, 'emissiveFactor': [1, 0.8069522380828857, 0.5271151065826416], 'extensions': {'KHR_materials_emissive_strength': {'emissiveStrength': 3}}, 'name': 'specimen_backlight', 'normalTexture': {'index': 6}, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 7}, 'metallicRoughnessTexture': {'index': 8}}}, {'doubleSided': True, 'name': 'banded_core_rock', 'normalTexture': {'index': 9}, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 10}, 'metallicRoughnessTexture': {'index': 11}}}, {'alphaMode': 'BLEND', 'doubleSided': True, 'name': 'viewing_glass', 'normalTexture': {'index': 12}, 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 0.550000011920929], 'baseColorTexture': {'index': 13}, 'metallicRoughnessTexture': {'index': 14}}}, {'doubleSided': True, 'name': 'hazard_ochre_enamel', 'normalTexture': {'index': 15}, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 16}, 'metallicRoughnessTexture': {'index': 17}}}]
STOCK_ANIMATION=[]
STOCK_REFS={}

import base64
import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from math import acos, atan2, cos, pi, radians, sin, sqrt, tau

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector as V

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
ORIGIN, X, Y, Z = [V(t) for t in ((0,0,0), (1,0,0), (0,1,0), (0,0,1))]
metalshop = {}
rig = None
batches = {}
pivots = {None: ORIGIN}
objects = []
links = {}


def srgb(hexcode):
    return tuple(((int(hexcode[i:i+2], 16)/255 + .055)/1.055)**2.4 for i in (0,2,4))


def material(name, color, metallic, roughness, surface='brushed', *, coat=0., glow=None,
             iridescent=0., glass=0., nap=0.):
    """Physical base tints. Surface variation and microrelief are shared by stock type."""
    metalshop[name] = (color, metallic, roughness, surface, coat, glow, iridescent, glass, nap)
    return name


def key(ob, f, rot=None, move=None):
    if rot is not None:
        ob.rotation_euler = rot
        ob.keyframe_insert('rotation_euler', frame=f)
    if move is not None:
        ob.location = (pivots[ob] + V(move) - pivots[ob.parent])*UNIT
        ob.keyframe_insert('location', frame=f)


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


# Copy the supplied steel maps for two aquamarine minerals and the casework.
variants={
    'Azurite': ('brushed_hull_steel','3687ce'),
    'Malachite': ('brushed_hull_steel','39dca6'),
    'Blue case': ('brushed_hull_steel','314975'),
}


def details(doc):
    panel=material('Blue case','1e3552',.33,.41)
    stock=material('brushed_hull_steel','b6bbc4',.72,.32)
    dark=material('armor_gunmetal','242830',.66,.32)
    ochre=material('hazard_ochre_enamel','e29233',.28,.33)
    lamp=material('specimen_backlight','ffd796',.04,.29)
    green=material('Malachite','208971',.31,.22)
    blue=material('Azurite','204397',.35,.19)
    if 'KHR_materials_clearcoat' not in doc['extensionsUsed']:
        doc['extensionsUsed'].append('KHR_materials_clearcoat')
    for idx in (0,5):
        doc['materials'][idx]['extensions']={'KHR_materials_clearcoat':dict(
            clearcoatFactor=.64 if idx else .36,clearcoatRoughnessFactor=.24)}

    # Extend the passenger corridor face seals to meet the +/-12 m datum.
    # A stepped octagonal lock housing carries six exposed pin bosses.
    for side in (-1,1):
        axis=X*side
        c=Y*4.4+Z*2.3+axis*11.91
        turn(panel,c,[(-.08,1.76),(.043,1.76),(.052,1.65)],24,axis)
        rod(ochre,c+axis*.043,c+axis*.068,1.38,20)
        rod(dark,c+axis*.058,c+axis*.079,1.16,20)
        rod(stock,c+axis*.073,c+axis*.09,1.,8,smooth=False)
        for j in range(6):
            a=tau*j/6
            p=c+(Y*cos(a)+Z*sin(a))*1.52
            rod(lamp,p+axis*.05,p+axis*.09,.093,6)
        # Recessed service panels above the side access grating.
        b=axis*6.72-Y*.53+Z*2.28
        rod(panel,b,b+axis*.23,1.93,8,smooth=False)
        rod(ochre,b+axis*.2,b+axis*.31,1.61,8,smooth=False)
        rod(dark,b+axis*.27,b+axis*.36,1.47,8,smooth=False)
        rod(stock,b+axis*.34,b+axis*.39,1.29,8,smooth=False)
        block(dark,b+axis*.4,(.06,.12,2.45))
        for j in (-1,1):
            block(panel,b+axis*.43+Y*.57*j+Z*.33,(.09,.75,.94))
            block(lamp,b+axis*.49+Y*.57*j+Z*.35,(.06,.56,.53))
        # Hold a pair of work lights off each leg of the A-frame.
        x=9.6*side
        block(panel,(x,-2.19,6.76),(.61,3.31,.32),.053)
        block(dark,(x,-3.87,6.74),(.73,.32,.51))
        block(lamp,(x,-4.04,6.74),(.58,.12,.37))
        block(ochre,(x,-2.95,9.93),(.81,1.95,.27))
    for y in (-6.68,6.68):
        side=1 if y>0 else -1
        for j in range(5):
            x=4*(j-2)
            block(panel,(x,y,-.74),(3.67,.36,1.16),.093)
            block(dark,(x,y+side*.19,-.74),(2.58,.13,.68))
            block(ochre,(x,y+side*.25,-.74),(2.31,.09,.4))
            block(lamp,(x,y+side*.27,-.74),(1.73,.09,.19))

    # Shelter the five illuminated cases. Uprights, sill and jambs bind the
    # glass to the wall. Slim gold dividers separate the signed sections.
    block(panel,(0,-3.82,3.84),(13.4,1.14,.48),.09)
    block(ochre,(0,-4.39,3.84),(13.14,.13,.21))
    block(dark,(0,-3.8,.84),(13.12,.99,.52),.07)
    for i in range(6):
        x=(i-2.5)*2.5
        block(stock,(x,-3.8,2.33),(.19,.86,2.84))
        block(ochre,(x,-4.25,2.33),(.12,.12,1.8))
    for i in range(5):
        x=(i-2)*2.5
        block(lamp,(x,-4.12,3.6),(1.88,.17,.115))
        for j in (-1,1):
            block(panel,(x+j*.98,-4.,2.3),(.15,.34,2.45))
        for j in range(i+1):
            block(ochre,(x-.65+.26*j,-4.3,.83),(.13,.08,.27))

    # Removable specimen cradles on the roof. Each crystalline cluster has a
    # different rake, section, shoulder height and fracture at the tip.
    for k,(x,y,height) in enumerate([(-3.93,-.76,2.43),(.1,.08,4.17),(4.02,-.6,2.86)]):
        c=V((x,y,4.57))
        turn(panel,c,[(0,1.52),(.21,1.63),(.42,1.44),(.56,1.44)],16)
        rod(lamp,c+Z*.48,c+Z*.68,1.3,16)
        rod(ochre,c+Z*.63,c+Z*.77,1.21,16)
        for j in range(7):
            a=j*tau/6+k*1.3
            d=X*cos(a)+Y*sin(a)
            n=5+j%2
            foot=c+Z*.71+(d*.76 if j else ORIGIN)
            h=height*(1. if not j else .57+.15*sin(4*a))
            r=.6 if not j else .31+.075*cos(2*a+.6)
            axis=Z+d*(.155 if j==0 else .25+.19*sin(5*a))
            u,v,w=frame(axis)
            rings=[]
            for t,scale in ((0,.91),(.79,1.),(.99,.095)):
                ring=[]
                for i in range(n):
                    ang=a+i*tau/n
                    fracture=.06*h*sin(ang+5*a) if t==.79 else 0
                    ring.append(foot+axis*h*t+w*fracture+(u*cos(ang)+v*sin(ang))*r*scale)
                rings.append(ring)
            loft(blue if (k+j)%3 else green,rings,smooth=False)
        for j in range(4):
            a=j*tau/4
            b=c+(X*cos(a)+Y*sin(a))*1.39
            block(stock,b+Z*.58,(.56,.28,.65),rot=(0,0,a))

    # High-visibility outriggers, inset rail hardware and cable chase.
    for j in range(6):
        x=(j-2.5)*3.52
        rod(panel,(x,-5.2,3.08),(x,-5.2,3.56),.58,12)
        rod(ochre,(x,-5.2,3.22),(x,-5.2,3.41),.615,12)
        block(lamp,(x,-5.77,3.33),(.35,.16,.11))
        rod(dark,(x,-5.2,3.89),(x,-5.2,4.05),.24,8)
    for j in range(16):
        x=(j-7.5)*1.17
        block(panel,(x,-2.99,8.85),(1.05,.16,.56))
        block(ochre,(x,-3.08,8.85),(.11,.09,.77),rot=(0,(-1)**j*.97,0))
    block(panel,(1.76,-3.39,8.11),(1.43,.25,.52))
    block(lamp,(1.76,-3.56,8.11),(.91,.16,.17))
    # Bundled return line and five lit docking markers along the rear gallery.
    block(panel,(0,5.97,2.42),(22.9,.32,.61))
    block(ochre,(0,6.12,2.38),(22.98,.17,.15))
    for i in range(5):
        x=4.2*(i-2)
        block(ochre,(x,5.96,2.38),(.43,.37,1.24))
        block(lamp,(x,6.13,2.38),(.31,.19,.39))
        block(lamp,(x,4.45,3.89),(.28,1.04,.12))
    for sign in (-1,1):
        block(panel,(11.89*sign,0,-.61),(.14,11.94,1.31),.056)
        for j in range(5):
            c=V((11.96*sign,2.42*(j-2),-.61))
            block(ochre,c,(.052,2.19,.73))
            block(dark,c+X*sign*.018,(.029,1.88,.5))
            block(lamp,c+X*sign*.032,(.016,1.15,.11))
        block(lamp,(9.6*sign,-2.93,10.09),(.53,1.43,.091))
    for j in range(8):
        block(lamp,(-8.1+j*2.32,-2.82,8.88),(1.3,.12,.097))


def mineral_lustre(doc):
    # Backlighting in the crystal cases stays legible on the unlit side
    # of the station. Keep every existing baked image and its UV mapping.
    for mat in doc['materials']:
        name=mat['name']
        if name in ('Malachite','Azurite'):
            mat['emissiveFactor']=[.009,.16,.097] if name=='Malachite' else [.013,.07,.23]
            mat['pbrMetallicRoughness']['metallicFactor']=.32
            mat['normalTexture']['scale']=.18
        elif name=='viewing_glass':
            mat['pbrMetallicRoughness']['baseColorFactor']=[.83,.94,1,.3]
        elif name=='hazard_ochre_enamel':
            mat['emissiveFactor']=[.05,.016,.002]
        elif name=='Blue case':
            mat['emissiveFactor']=[.003,.008,.023]
        elif name in ('armor_gunmetal','brushed_hull_steel'):
            mat['normalTexture']['scale']=.53


def fit(document):
    """Restore the original scene graph and binary data, then add one set of fittings."""
    for key,n in STOCK_COUNTS.items():
        document[key]=document[key][:n]
    document['scenes'][0]['nodes']=STOCK_ROOTS.copy()
    document['materials']=copy.deepcopy(STOCK_MATERIALS)
    for idx,node in STOCK_REFS.items():
        document['nodes'][idx]=copy.deepcopy(node)
    if STOCK_ANIMATION:
        document['animations']=copy.deepcopy(STOCK_ANIMATION)
    source=document['buffers'][0]
    prefix,data=source['uri'].split(',',1)
    body=base64.b64decode(data)[:STOCK_BYTES]
    assert len(body)==STOCK_BYTES, 'Unexpected source data'
    body+=b'\0'*(-len(body)%4)
    details(document)
    mesh_objects()

    with tempfile.TemporaryDirectory() as temp:
        model=Path(temp)/'trim.glb'
        bpy.ops.export_scene.gltf(filepath=str(model),export_format='GLB',export_yup=True,
            export_materials='EXPORT',export_texcoords=True,export_normals=True,
            export_animations=False,export_cameras=False,export_lights=False)
        raw=model.read_bytes()
    length=struct.unpack_from('<I',raw,12)[0]
    extra=json.loads(raw[20:20+length])
    # Retain the original textures and finish on every new material.
    stocks={m['name']:i for i,m in enumerate(document['materials'])}
    assigned=[]
    for m in extra['materials']:
        name=m['name']
        if name in stocks:
            assigned.append(stocks[name])
        else:
            original,tint=variants[name]
            stock=copy.deepcopy(document['materials'][stocks[original]])
            stock['name']=name
            stock['pbrMetallicRoughness']['baseColorFactor']=[*srgb(tint),1]
            assigned.append(len(document['materials']))
            document['materials'].append(stock)
    mineral_lustre(document)
    for v in extra['bufferViews']:
        v['byteOffset']=v.get('byteOffset',0)+len(body)
        document['bufferViews'].append(v)
    for a in extra['accessors']:
        a['bufferView']+=STOCK_COUNTS['bufferViews']
        document['accessors'].append(a)
    for mesh in extra['meshes']:
        for p in mesh['primitives']:
            p['indices']+=STOCK_COUNTS['accessors']
            p['attributes']={k:v+STOCK_COUNTS['accessors'] for k,v in p['attributes'].items()}
            p['material']=assigned[p['material']]
        document['meshes'].append(mesh)
    joints={node['name']:node for node in document['nodes']}
    for node in extra['nodes']:
        if 'mesh' not in node:
            continue
        node['mesh']+=STOCK_COUNTS['meshes']
        parent,_,label=node['name'].partition(' - ')
        index=len(document['nodes'])
        if label:
            joints[parent]['children'].append(index)
        else:
            document['scenes'][0]['nodes'].append(index)
        document['nodes'].append(node)
    body+=raw[28+length:]
    source['byteLength']=len(body)
    source['uri']=prefix+','+base64.b64encode(body).decode()


if __name__=='__main__':
    stock=Path(__file__).with_name('part.gltf')
    parser=ArgumentParser()
    parser.add_argument('--source',type=Path,default=stock)
    parser.add_argument('--out',type=Path,default=stock)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    doc=json.loads(args.source.read_text(encoding='utf-8'))
    fit(doc)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(doc,separators=(',',':')),encoding='utf-8')
