"""Parallax • observatory for Ring Station m030.
Rebuild with Blender 5.3, no add-ons required:
    blender -b -t 2 -P build.py -- --out part.gltf
Metres, Blender Z up. Flange faces at x = +/-12. Exported glTF uses Y up.
"""
UNIT = 1.
TILE = 1.72
MAPSIZE = 80
FRAMES = 0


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
scene.world = bpy.data.worlds.new('Workshop')
scene.world.use_nodes = True
scene.render.engine = 'CYCLES'
scene.render.threads_mode = 'FIXED'
scene.render.threads = 2
scene.cycles.samples = 16
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False
scene.render.fps = 30
scene.frame_start = 0
scene.frame_end = FRAMES
scene.render.resolution_x = 1920
scene.render.resolution_y = 1440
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


def joint(name, pos, parent=None):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_size = .01
    scene.collection.objects.link(ob)
    ob.parent = parent
    pivots[ob] = V(pos)
    ob.location = (V(pos) - pivots[parent]) * UNIT
    return ob


def attach(ob=None):
    global rig
    rig = ob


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


def loop(mat, c, radius, thickness, axis=Z, n=40, seg=6, scale=(1,1)):
    u,v,w = frame(axis)
    pts = [V(c)+radius*(u*cos(tau*j/n)*scale[0]+v*sin(tau*j/n)*scale[1]) for j in range(n)]
    tube(mat,pts,thickness,seg,ref=w,close=True)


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


def shadow_bake():
    """Cycles vertex AO, gently limited to simulate darkening at sockets and seams."""
    scene.frame_set(0)
    bpy.context.view_layer.update()
    # Bake the assembled pose once, so every material sees the same occluders.
    vs,fs,offsets = [],[],[]
    for ob in objects:
        off = len(vs)
        offsets.append(off)
        vs.extend([ob.matrix_world@v.co for v in ob.data.vertices])
        fs.extend([tuple(off+i for i in f.vertices) for f in ob.data.polygons])
        ob.hide_render=True
    mesh = bpy.data.meshes.new('Cavity cast')
    mesh.from_pydata(vs,[],fs)
    mesh.update()
    mesh.materials.append(objects[0].data.materials[0])
    temp = bpy.data.objects.new('Cast',mesh)
    scene.collection.objects.link(temp)
    attrs = mesh.color_attributes
    attrs.active_color = attrs.new(name='Recesses',type='FLOAT_COLOR',domain='POINT')
    temp.select_set(True)
    bpy.context.view_layer.objects.active=temp
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
    raw = np.empty(len(vs)*4, dtype='f')
    attrs.active_color.data.foreach_get('color',raw)
    a = raw[::4].copy()
    # Diffuse MC sampling noise without blurring across separately modelled pieces.
    edges = np.empty(len(mesh.edges)*2,dtype='i')
    mesh.edges.foreach_get('vertices',edges)
    src,dst = np.concatenate((edges[::2],edges[1::2])),np.concatenate((edges[1::2],edges[::2]))
    for _ in range(2):
        a = (a*2 + np.bincount(src,a[dst],minlength=len(vs)))/(2+np.bincount(src,minlength=len(vs)))
    bpy.data.objects.remove(temp,do_unlink=True)
    bpy.data.meshes.remove(mesh)
    for ob,off in zip(objects,offsets):
        ob.hide_render=False
        attrs=ob.data.color_attributes
        col=attrs.new(name='Cavity',type='BYTE_COLOR',domain='POINT')
        attrs.active_color=col
        rgba=np.ones((len(col.data),4),dtype='f')
        rgba[:,:3]=(.55+.45*np.clip(a[off:off+len(col.data)],0,1))[:,None]
        col.data.foreach_set('color',rgba.reshape(-1))
    print('Cycles AO coverage:',round(float(a.mean()),4))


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


def camera(pos,target,lens=53):
    data=bpy.data.cameras.new('Exhibition lens')
    data.lens=lens
    data.clip_start=.002
    ob=bpy.data.objects.new('Exhibition lens',data)
    ob.location=V(pos)*UNIT
    ob.rotation_euler=(V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
    scene.collection.objects.link(ob)
    scene.camera=ob


def export():
    args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    path=Path(args[args.index('--out')+1] if '--out' in args else
              args[0] if args else Path(__file__).with_name('part.gltf')).resolve()
    path.parent.mkdir(exist_ok=True,parents=True)
    mesh_objects()
    shadow_bake()
    # Repeat subassemblies by sharing mesh data rather than re-serializing it.
    for source, replicas in links.items():
        for destination in replicas:
            for ob in source.children:
                dup=ob.copy()
                dup.parent=destination
                scene.collection.objects.link(dup)
    scene.frame_set(0)
    with tempfile.TemporaryDirectory() as directory:
        glb=Path(directory)/'piece.glb'
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB',
            export_materials='EXPORT', export_yup=True, export_texcoords=True,
            export_normals=True, export_vertex_color='ACTIVE', export_cameras=bool(FRAMES),
            export_lights=bool(FRAMES), export_skins=False, export_morph=False,
            export_animations=bool(FRAMES), export_animation_mode='SCENE',
            export_frame_range=True, export_optimize_animation_size=True,
            export_current_frame=True)
        raw=glb.read_bytes()
    n=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+n])
    if FRAMES:
        # Hand the player a single synchronized take, including on clients
        # that load only the first animation in a model.
        take=dict(name=LOOP,channels=[],samplers=[])
        for clip in doc['animations']:
            offset=len(take['samplers'])
            for channel in clip['channels']:
                channel['sampler']+=offset
                take['channels'].append(channel)
            take['samplers'].extend(clip['samplers'])
        doc['animations']=[take]
    blob=raw[n+28:]
    doc['buffers'][0].update(uri='data:application/octet-stream;base64,'+base64.b64encode(blob).decode(),
                              byteLength=len(blob))
    add_maps(doc)
    # Stage the finished file atomically so an interrupted rebuild is harmless.
    tmp=path.with_suffix('.staging')
    try:
        tmp.write_text(json.dumps(doc,separators=(',',':'))+'\n',encoding='utf-8')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    print('Wrote',path,path.stat().st_size,'bytes')

# A standardized two-face pressure collar on the berth datum line.
alloy=material('Anodised aluminium','b0bac0',.51,.37,'brushed',coat=.23,glow=('9eb7cc',.149))
ceramic=material('Spun ceramic cladding','dddbc8',.07,.58,'ceramic',glow=('9fb4cf',.124))
steel=material('Nitrided titanium','617583',.61,.33,'brushed',glow=('527685',.181))
gasket=material('Viton and basalt','26313f',.12,.69,'enamel',glow=('294158',.046))
copper=material('Aged copper','cd7744',.69,.29,'hammered',coat=.27,glow=('ce5b2a',.061))
foil=material('Gold thermal blanket','e2a344',.71,.31,'hammered',coat=.18,glow=('e5a64e',.078))
amber=material('Amber marker','f69534',.12,.21,'glass',glow=('ff8632',3.1))
cool=material('Ice marker','64ccf0',.15,.22,'glass',glow=('67dbff',2.1))

def collar(s):
    """Mating surface at x ±12. Sixteen indexed fixtures circle the inner hatch."""
    c=V((s*12,0,1.12))
    n=X*s
    turn(steel,c,[(-1.42,1.94),(-1.09,2.54),(-.62,2.54),(-.54,2.68),
                  (-.20,2.68),(-.11,2.56),(-.11,1.46),(-.29,1.35)],32,n)
    turn(alloy,c,[(-.43,2.39),(-.11,2.39),(0,2.31),(0,1.84),(-.09,1.76),
                  (-.37,1.76)],32,n,closed=True)
    turn(gasket,c,[(-.31,1.68),(-.07,1.68),(-.07,1.47),(-.31,1.47)],32,n,closed=True)
    turn(foil,c,[(-.15,1.51),(-.04,1.51),(-.04,1.42),(-.15,1.42)],28,n,closed=True)
    turn(ceramic,c,[(-.45,1.43),(-.2,1.43),(-.14,1.32),(-.14,.55),(-.19,.49)],24,n)
    rod(steel,c-n*.28,c-n*.10,.48,10)
    for i in range(16):
        a=tau*i/16
        off=Y*cos(a)+Z*sin(a)
        if i%4==2:
            block(foil,c+off*2.55-n*.34,(.42,.39,.69),rot=(a,0,0))
            block(amber,c+off*2.55-n*.115,(.06,.22,.47),rot=(a,0,0))
        else:
            rod(gasket,c+off*2.51-n*.16,c+off*2.51-n*.045,.105,6,smooth=False)
    for d in [-1,1]:
        block(steel,(s*11.51,d*3.17,-.37),(.87,1.4,1.3),.12)
        block(cool,(s*11.91,d*3.19,-.32),(.10,.49,.14))

def rail(a,b,r=.053,posts=7,h=.83):
    a,b=V(a),V(b)
    for j in range(posts):
        p=a+(b-a)*(j/(posts-1))
        rod(steel,p-Z*.08,p+Z*h,r,6)
    for level,mat in ((.42,steel),(1.,foil)):
        rod(mat,a+Z*(h*level),b+Z*(h*level),r*.88,6)

indigo=material('Twilight anodising','303769',.54,.31,'brushed',coat=.52,glow=('5364a7',.17))
polar=material('Reflective ivory','f4eddb',.18,.39,'enamel',coat=.54,glow=('bfcee4',.176))
glass=material('Cobalt optical coating','2557df',.57,.14,'glass',coat=.97,glow=('185ced',.28))
marine=material('Optical depth','101c41',.21,.14,'glass',coat=.97,glow=('233a90',.41))
port=material('Panoramic glazing','286b8d',.38,.24,'glass',coat=.9,glow=('2576b2',.72))
wine=material('Alignment marks','d95433',.38,.34,'enamel',coat=.41,glow=('b5321a',.106))

# Station datum, pressure tunnel and bilateral docking collars.
for s in [-1,1]:
    collar(s)
rod(steel,(-11,0,1.12),(11,0,1.12),2.17,24)
for s in (-1,1):
    block(steel,(0,s*2.86,-.82),(22.82,3.8,.91),.17)
    block(alloy,(0,s*4.22,-.69),(22.26,1.52,.45),.1)
    block(indigo,(0,s*4.99,-.48),(21.93,.46,.61),.07)
    block(foil,(0,s*5.25,-.53),(21.83,.11,.13))
    rail((-10.8,s*5.11,-.17),(10.8,s*5.11,-.17),posts=17)
    rod(copper,(-10.59,s*1.42,-1.32),(10.59,s*1.42,-1.32),.29,12)
bays=[joint('Deck plate %02d'%(i+1),(-10+4*i,0,0)) for i in range(6)]
links[bays[0]]=bays[1:]
attach(bays[0])
for s in (-1,1):
    for x in [-10.]:
        block(steel,(x,s*2.01,-1.51),(.52,3.65,.64),.09)
        rod(alloy,(x,s*3.38,-1.63),(x,s*4.98,-.53),.13,8)
        block(cool,(x,s*5.25,-.32),(.95,.12,.17))
        block(amber,(x-.68,s*5.25,-.32),(.19,.12,.17))
        block(amber,(x+.68,s*5.25,-.32),(.19,.12,.17))

        block(alloy,(x,s*4.12,-.29),(3.95,1.72,.29),.08)
        for j in range(-4,5):
            block(steel,(x+j*.39,s*4.24,-.153),(.12,.89,.051))
        block(foil,(x,s*4.85,-.12),(3.63,.097,.081))
attach()

# Entire duplicated mounts share one draw mesh per stock, including
# the continuous double-wall spherical shell with a real central slot.
observatories=[joint('East observatory',(-6.53,0,0)),joint('West observatory',(6.53,0,0))]
links[observatories[0]]=[observatories[1]]
attach(observatories[0])
o=pivots[observatories[0]]
turn(indigo,o,[(-.68,2.93),(-.31,3.42),(.17,3.54),(.44,3.54),(.72,3.36),
               (3.82,3.36),(4.32,3.48),(4.71,3.48)],28)
turn(steel,o,[(4.48,3.28),(4.74,3.71),(4.98,3.71),(5.14,3.43),(5.57,3.43)],32)
turn(gasket,o,[(5.39,3.47),(5.73,3.47),(5.91,3.37)],32)
for z,r in [(1.,3.46),(4.04,3.55),(5.24,3.54)]:
    rod(foil,o+Z*z,o+Z*(z+.135),r,32)
# Twelve panel sets per drum. The radial joints deliberately share
# their mesh and only rotate the assembly, so all reveals align.
attach()
windows=[]
for group in observatories:
    for j in range(12):
        station=joint('Window %02d'%(len(windows)+1),pivots[group])
        station.rotation_euler.z=tau*j/12
        windows.append(station)
links[windows[0]]=windows[1:]
attach(windows[0])
for j in [0]:
    a=tau*j/12+pi/12
    u=V((cos(a),sin(a),0))
    p=o+u*3.36+Z*2.59
    block(steel,p,(.19,1.51,2.31),.06,rot=(0,0,a))
    block(ceramic,p+u*.12+Z*.13,(.14,1.33,1.9),rot=(0,0,a))
    block(gasket,p+u*.19+Z*.61,(.09,1.16,.67),rot=(0,0,a))
    block(port,p+u*.24+Z*.65,(.06,.99,.44),rot=(0,0,a))
    for dz in [-.51,-.28]:
        block(steel,p+u*.19+Z*dz,(.09,1.04,.134),rot=(0,0,a))
    block(cool,p+u*.148+Z*1.98,(.19,.57,.15),rot=(0,0,a))
    block(foil,p+u*.111+Z*(-1.06),(.104,.94,.13),rot=(0,0,a))
    block(steel,p-u*.028+Z*(-1.71),(.31,.28,.67),.052,rot=(0,0,a))
    block(amber,p+u*.247+Z*.493,(.047,.79,.067),rot=(0,0,a))
attach(observatories[0])
center=o+Z*5.78
radius=3.55

def arch(a):
    return -Y*cos(a)+Z*sin(a)
def surface(a,phi):
    return arch(a)*cos(phi)+X*sin(phi)
def ribs(theta,radius,t0,t1,steps):
    return [center+surface(t0+(t1-t0)*j/steps,theta)*radius for j in range(steps+1)]

# Polar arcs cut away to expose the optical tube. The bronze equator
# seal, sliding top shutter and slot guides follow the same geometry.
for side in [-1,1]:
    profile=[side*(.475+j*(1.556-.475)/11) for j in range(12)]
    rows=[]
    for j in range(25):
        a=pi*j/24
        rows.append([center+surface(a,f)*radius for f in profile]+
                    [center+surface(a,f)*(radius-.21) for f in profile[::-1]])
    loft(polar,rows)
    rod(alloy,center+X*side*1.03,center+X*side*3.59,.48,20)
    rod(indigo,center+X*side*3.45,center+X*side*3.65,.74,18,bevel=.06)
    rod(foil,center+X*side*3.61,center+X*side*3.69,.44,16)
    rod(steel,center+X*side*3.66,center+X*side*3.75,.28,10)
    for f,mat,r in [(.482,steel,.122),(.56,foil,.067),(1.08,alloy,.044)]:
        tube(mat,ribs(f*side,radius,.0,pi,28),r,7)
    for j in range(1,6):
        a=pi*j/6
        tube(alloy,[center+surface(a,f)*radius for f in profile],.043,6)
    tube(indigo,ribs(.642*side,radius,.05,.71,9),.142,8)
    tube(wine,ribs(.642*side,radius,.70,.80,3),.134,8)
rows=[]
for i in range(14):
    a=1.34+(pi-1.34)*i/13
    rows.append([center+X*x+arch(a)*r for x,r in
                 [(-1.64,2.97),(1.64,2.97),(1.64,3.16),(-1.64,3.16)]])
loft(indigo,rows)
for i in range(7):
    a=1.35+(pi-1.42)*i/6
    block(steel,center+arch(a)*3.16,(3.26,.19,.15),rot=(-a,0,0))
    for s in (-1,1):
        block(foil,center+arch(a)*3.27+X*.99*s,(.27,.13,.14),rot=(-a,0,0))
    block(cool,center+arch(a)*3.26,(1.14,.11,.098),rot=(-a,0,0))
block(foil,center+arch(1.34)*3.15,(3.32,.28,.19),rot=(-1.34,0,0))

# An exposed optical barrel with black baffles, cobalt objective and
# four spider struts. Both stations point along the same sightline.
direction=arch(.756)
u,v,w=frame(direction,X)
turn(indigo,center,[(-.72,1.11),(-.28,1.34),(1.95,1.34),(2.17,1.23),
                     (4.76,1.23),(4.91,1.41)],28,w)
for z,r,h,mat in [(1.54,1.41,.32,foil),(2.31,1.27,.69,ceramic),(3.26,1.31,.25,foil),
                  (4.31,1.34,.18,alloy),(4.62,1.41,.31,steel)]:
    rod(mat,center+w*z,center+w*(z+h),r,28,bevel=.059)
turn(gasket,center,[(4.81,1.38),(4.96,1.47),(5.6,1.47),(5.69,1.36),
                    (5.69,1.23),(5.55,1.19),(4.89,1.19)],32,w,closed=True)
turn(foil,center,[(5.42,1.46),(5.47,1.51),(5.7,1.51),(5.77,1.41),
                   (5.77,1.24),(5.67,1.22),(5.65,1.37)],32,w,closed=True)
turn(glass,center,[(4.88,1.25),(4.96,1.21),(5.12,.94),(5.2,.63),(5.22,.21)],32,w)
turn(marine,center,[(5.16,.78),(5.225,.64),(5.25,.46),(5.26,.20)],32,w)
loop(port,center+w*5.045,1.09,.028,w,n=32,seg=5)
for k in range(8):
    a=tau*k/8+pi/8
    u1=u*cos(a)+v*sin(a)
    rod(alloy,center+w*3.52+u1*1.23,center+w*4.45+u1*1.23,.081,7)
    rod(wine,center+w*5.12+u1*1.44,center+w*5.36+u1*1.44,.11,7)
    if k%2==0:
        rod(steel,center+w*5.82+u1*.11,center+w*5.63+u1*1.28,.045,7)
turn(steel,center,[(5.51,.19),(5.59,.26),(5.86,.26),(5.96,.18)],16,w)
rod(marine,center+w*5.94,center+w*5.98,.14,14)
attach()

# The curved bridge has one continuous dark-banded panoramic window.
# External mullions and sill lights sit on the actual ellipse.
oval=(1.,1.48)
hall=V((0,-.32,0))
turn(indigo,hall,[(-.64,2.46),(.07,2.69),(.58,2.53),(3.73,2.55),(4.21,2.78)],32,scale=oval)
turn(foil,hall,[(.37,2.64),(.71,2.66),(.82,2.57)],32,scale=oval)
turn(ceramic,hall,[(1.,2.55),(1.24,2.62),(3.38,2.62),(3.69,2.55)],32,scale=oval)
turn(alloy,hall,[(3.58,2.54),(3.92,2.91),(4.17,2.91),(4.28,2.72)],32,scale=oval)
turn(port,hall,[(4.12,2.54),(4.33,2.66),(5.79,2.82),(6.03,2.78)],32,scale=oval)
turn(indigo,hall,[(5.85,2.72),(5.96,2.91),(6.21,2.99),(6.37,2.78)],32,scale=oval)
turn(polar,hall,[(6.33,2.83),(6.53,2.56),(6.74,1.72),(6.76,.97)],32,scale=oval)
turn(foil,hall,[(6.61,1.78),(6.83,1.78),(6.87,1.67)],24,scale=oval)
turn(marine,hall,[(6.83,1.61),(7.02,1.37),(7.14,.76),(7.19,.31)],24,scale=oval)
for j in range(16):
    a=tau*j/16
    d=V((cos(a),sin(a)*oval[1],0))
    rod(steel,hall+d*2.66+Z*4.17,hall+d*2.87+Z*6.11,.096,7)
    rod(amber,hall+d*2.69+Z*4.35,hall+d*2.69+Z*4.53,.14,8)
    rod(foil,hall+d*2.87+Z*5.92,hall+d*2.87+Z*6.23,.16,8)
    block(indigo,hall+d*2.59+Z*2.31,(.19,.31,2.24),rot=(0,0,a))
for i in range(4):
    a=tau*i/4
    d=X*cos(a)+Y*1.48*sin(a)
    tube(foil,[hall+d*r+Z*z for r,z in [(1.71,6.83),(1.37,7.025),(.76,7.14),(.25,7.19)]],.051,6)
rod(steel,hall+Z*7.11,hall+Z*7.28,.43,20)
rod(cool,hall+Z*7.245,hall+Z*7.35,.28,16)
for s in (-1,1):
    p=hall+Y*s*3.78+Z*1.65
    block(steel,p,(1.74,.45,2.87),.12)
    block(gasket,p+Y*s*.22,(1.48,.23,2.44),.09)
    block(wine,p+Y*s*.33,(1.32,.19,2.28),.065)
    rod(foil,p+Y*s*.34+Z*.39,p+Y*s*.51+Z*.39,.51,16)
    rod(marine,p+Y*s*.49+Z*.39,p+Y*s*.55+Z*.39,.39,16)
    block(amber,p+Y*s*.25+Z*1.36,(.79,.19,.22))
    for x in [-.64,.64]:
        block(steel,(x,s*4.05-.32,.12),(.11,.92,.85))
    for j in range(3):
        block(alloy,(0,s*(4.02+j*.21)-.32,.51-j*.28),(1.41,.36,.18))
# Raised optical-link heads on elbowed booms along the back of the hall.
masts=[joint('West link',(-9.26,4.04,0)),joint('East link',(9.26,4.04,0))]
links[masts[0]]=[masts[1]]
attach(masts[0])
root=pivots[masts[0]]
turn(steel,root,[(-.61,.74),(.52,.93),(.81,.75),(1.3,.48),(3.05,.38)],16)
rod(foil,root+Z*.66,root+Z*.95,.92,16)
elbow=root+V((0,1.44,6.71))
apex=root+V((0,.52,9.69))
for i,(a,b) in enumerate([(root+Z*2.74,elbow),(elbow,apex)]):
    for s in (-1,1):
        rod(indigo,a+X*s*.28,b+X*s*.28,.14,10)
        for j in range(5):
            start=a.lerp(b,j/5)
            end=a.lerp(b,(j+1)/5)
            rod(alloy,start+X*s*.28,end-X*s*.28,.058,6)
    rod(copper,a+Y*.13,b+Y*.13,.113,8)
    for j in range(4):
        p=a.lerp(b,(j+.5)/4)
        rod(foil,p-X*.32,p+X*.32,.084,6)
for p in [root+Z*2.8,elbow,apex]:
    rod(steel,p-X*.49,p+X*.49,.49,16,bevel=.06)
    rod(wine,p-X*.29,p+X*.29,.532,16)
    rod(amber,p-X*.06,p+X*.06,.542,12)
    for s in (-1,1):
        rod(foil,p+X*s*.45,p+X*s*.54,.37,14)
        rod(indigo,p+X*s*.52,p+X*s*.57,.24,12)
axis=V((.51,.49,.75)).normalized()
turn(alloy,apex,[(-.24,.51),(.48,.53),(.85,.39),(1.02,.78),(1.17,.81)],20,axis)
turn(indigo,apex,[(1.04,.78),(1.26,.83),(1.38,.66)],20,axis)
rod(glass,apex+axis*1.32,apex+axis*1.41,.55,18)
rod(cool,apex+axis*1.36,apex+axis*1.44,.21,14)
rod(steel,apex,apex+Z*1.55,.066,8)
rod(amber,apex+Z*1.49,apex+Z*1.73,.116,10)
export()
