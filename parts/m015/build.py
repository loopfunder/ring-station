"""Lucent • vaulted gallery for Ring Station m015.
Rebuild with Blender 5.3, no add-ons required:
    blender -b -t 2 -P build.py -- --out part.gltf
Metres, Blender Z up. Flange faces at x = +/-12. Exported glTF uses Y up.
"""
UNIT = 1.
TILE = 1.72
MAPSIZE = 88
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
alloy=material('Anodised aluminium','b0bac0',.51,.37,'brushed',coat=.23,glow=('8ea6bb',.093))
ceramic=material('Spun ceramic cladding','dddbc8',.07,.58,'ceramic',glow=('93b4b0',.129))
steel=material('Nitrided titanium','617583',.61,.33,'brushed',glow=('527685',.148))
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


teal=material('Petrol lacquer','0d4c55',.43,.32,'enamel',coat=.62,glow=('1d6260',.143))
petal=material('Satin sunshade','7895a6',.48,.43,'brushed',coat=.27,glow=('597792',.12))
moss=material('Marbled jade','29b67c',.17,.21,'jade',coat=.92,glow=('19ff8c',.97))
lime=material('Opaline rim','a7e597',.14,.19,'glass',coat=.8,glow=('91ff98',1.6))

# Swirls and tiny flecks suspended in the light. A single seamless map
# drives tint and emission, so the marbling survives the orbital night side.
standard_stocks=stocks
standard_maps=add_maps

def stocks(kind):
    if kind!='jade':
        return standard_stocks(kind)
    n=192
    y,x=np.mgrid[:n,:n]/n
    rng=np.random.default_rng(715)
    phase=x*tau+.49*np.sin(tau*y+.55*np.cos(tau*x*2))+.19*np.sin(2*tau*y-tau*x)
    haze=.45*np.sin(phase*4+np.cos(y*tau))+.37*np.cos(phase*9-y*tau*3)
    haze+=.24*np.sin(phase*15+2*np.cos(y*tau))+.17*np.sin(y*14*tau+3*np.sin(x*tau*5))
    haze+=.31*np.cos(tau*y*2)
    flecks=.05*rng.normal(size=(n,n))
    for i in range(167):
        u,v=rng.random(2)
        d2=((x-u+.5)%1-.5)**2+((y-v+.5)%1-.5)**2
        flecks+=np.exp(-d2/rng.uniform(.000014,.0001))*rng.uniform(.23,.91)
    f=np.clip(.52+.27*haze+flecks,.14,1.3)
    depth=np.stack([75+f*130,255*f,61+f*127],axis=-1)
    _,packed,normal=standard_stocks('glass')
    return png(depth),packed,normal

def add_maps(doc):
    standard_maps(doc)
    jade=next(m for m in doc['materials'] if m['name']==moss)
    jade['emissiveTexture']=jade['pbrMetallicRoughness']['baseColorTexture']

# The bridge rests on the central pressure hull. Narrow sills at each
# shell joint break up the long reflections on the spine.
rod(gasket,(-11.26,0,1.12),(11.26,0,1.12),2.04,24)
for s in (-1,1):
    collar(s)
    block(steel,(0,s*3.61,-.79),(22.49,4.97,.43),.13)
    block(teal,(0,s*4.47,-.41),(20.63,2.94,.38),.07)
    block(alloy,(0,s*5.99,-.29),(21.52,1.6,.57),.09)
    block(steel,(0,s*6.67,-.50),(21.31,.35,.61),.064)
    rail((-10.5,s*6.69,-.03),(10.5,s*6.69,-.03),posts=15)
    block(foil,(0,s*6.86,-.64),(20.92,.08,.13))
    for x in (-10,-7,-4,-1,2,5,8):
        block(amber,(x,s*6.86,-.36),(.63,.081,.16))
    for x in (-9,-5.4,-1.8,1.8,5.4,9):
        block(steel,(x,s*3.65,-1.08),(.42,5.64,.45),.075)
        rod(alloy,(x,s*1.33,-1.72),(x,s*6.51,-.74),.16,8)
    rod(steel,(-10.8,s*1.26,-1.49),(10.8,s*1.26,-1.49),.37,12)
    rod(copper,(-10.36,s*3.58,-1.45),(10.36,s*3.58,-1.45),.23,12)
    for x in [-10.27,10.27]:
        block(steel,(x,s*3.29,-.37),(1.98,1.58,.82),.09)
        block(steel,(x,s*1.82,-1.21),(.72,2.95,.62),.08)
        block(alloy,(x,s*4.81,.25),(.22,2.4,.52),.06)
        block(amber,(x+(.13 if x>0 else -.13),s*4.88,.27),(.09,.92,.22))
for x in [-9,-5.4,-1.8,1.8,5.4,9]:
    rod(ceramic,(x-1.72,0,1.12),(x+1.72,0,1.12),2.17,24,bevel=.12)
    rod(foil,(x-1.78,0,1.12),(x-1.58,0,1.12),2.21,24)
block(steel,(0,0,3.32),(20.88,2.56,.35),.08)
for s in (-1,1):
    rail((-10.25,s*1.09,3.44),(10.25,s*1.09,3.44),posts=11)
for x in range(-10,11):
    block(alloy,(x,0,3.53),(.79,2.03,.14))

# Linked capsules. The secondary row is phase-shifted by a half turn
# to maintain the view from the far promenade.
pods=[]
for i in range(10):
    x=-7.2+3.6*(i%5)
    ob=joint('Jade lantern %02d'%(i+1),(x,3.82*(-1 if i<5 else 1),0))
    ob.rotation_euler.z=pi*((i%5+i//5)%2)
    pods.append(ob)
links[pods[0]]=pods[1:]
attach(pods[0])
c=pivots[pods[0]]
turn(teal,c,[(-.42,1.24),(-.02,1.44),(.54,1.44),(.86,1.36)],16)
loft(moss,[[c+Z*z+r*(X*cos(a*tau/24)+Y*sin(a*tau/24)) for a in range(24)]
           for z,r in [(.64,1.19),(.98,1.28),(5.72,1.28),(6.01,1.2)]],uv=5.4)
turn(teal,c,[(5.79,1.31),(5.93,1.41),(6.44,1.41),(6.8,1.19)],16)
turn(ceramic,c,[(6.61,1.28),(6.88,1.21),(7.19,.82),(7.25,.44)],16)
for z in [.82,5.88]:
    rod(copper,c+Z*(z-.14),c+Z*(z+.14),1.42,16)
    rod(lime,c+Z*(z-.036),c+Z*(z+.036),1.46,16)
for s in [-1,1]:
    block(alloy,c+X*s*1.28+Z*3.43,(.19,.28,5.22))
    block(teal,c+Y*-.97+X*s*.93+Z*3.35,(.18,.25,5.16),rot=(0,0,s*.74))
    for z in [1.18,5.52]:
        block(foil,c+Y*-1.02+X*s*.96+Z*z,(.25,.28,.36),rot=(0,0,s*.74))
for s in (-1,1):
    block(gasket,c+V((0,s*1.41,.27)),(.83,.11,.43))
    block(lime,c+V((0,s*1.47,.27)),(.58,.04,.17))
attach()

# Paired C-section ribs sweep into the crown. The exposed ends and the
# open clerestory give a view down to the pressure-shell walkway.
ribs=[joint('Vault rib %02d'%(i+1),(-9+3.6*i,0,0)) for i in range(6)]
links[ribs[0]]=ribs[1:]
attach(ribs[0])
def vault_strip(mat,x,lo,hi,w,t,offset,n):
    rows=[]
    for j in range(n+1):
        a=lo+(hi-lo)*j/n
        d=V((0,sin(a),cos(a)))
        c=V((x,0,5.12))+d*(5.99+offset)
        rows.append([c+X*dx+d*dz for dx,dz in [(-w,-t),(w,-t),(w,t),(-w,t)]])
    loft(mat,rows)
vault_strip(steel,-9,-pi/2,pi/2,.18,.31,0,24)
vault_strip(alloy,-9,-pi/2,pi/2,.31,.09,.32,24)
vault_strip(alloy,-9,-pi/2,pi/2,.27,.10,-.32,24)
for s in [-1,1]:
    block(steel,(-9,s*5.99,2.49),(.38,.66,5.40))
    block(alloy,(-9,s*6.31,2.55),(.62,.17,5.37))
    block(teal,(-9,s*5.99,4.74),(.66,.93,1.17))
    block(foil,(-9,s*6.48,4.71),(.50,.15,.79))
    block(amber,(-9,s*6.58,4.71),(.19,.10,.57))
    rod(steel,(-9,s*5.82,3.62),(-9,s*3.6,.25),.16,8)
attach()

for s in [-1,1]:
    for a in [.19,.63,.98]:
        d=V((0,s*sin(a),cos(a)))
        origin=Z*5.12+d*6.05
        rod(foil if a==.19 else teal,origin-X*9.29,origin+X*9.29,.18,12)
    rod(copper,(-9.1,s*6.0,5.51),(9.1,s*6.,5.51),.14,12)
    for x in (-9.,9.):
        rod(steel,(x,s*5.9,3.75),(x,s*.38,10.85),.11,8)
        rod(foil,(x,s*5.8,3.88),(x,s*4.52,5.53),.145,8)
for i in range(5):
    x=-7.2+i*3.6
    for sign in (-1,1):
        vault_strip(petal,x,sign*.194,sign*.635,1.68,.076,.10,5)
        vault_strip(ceramic,x,sign*.646,sign*.979,1.68,.083,.10,4)
        vault_strip(teal,x,sign*.994,sign*1.11,1.68,.13,.13,2)
# Heatsink fins, diagonal crown ties and amber wayfinding studs.
for i in range(5):
    x=-7.2+3.6*i
    for s in [-1,1]:
        normal=V((0,s*sin(.42),cos(.42)))
        tangent=V((0,s*cos(.42),-sin(.42)))
        center=X*x+Z*5.12+normal*6.23
        block(steel,center,(2.36,1.78,.21),.066,rot=(-s*.42,0,0))
        block(gasket,center+normal*.105,(2.07,1.52,.12),rot=(-s*.42,0,0))
        for j in range(-3,4):
            block(alloy,center+normal*.17+tangent*j*.187,(1.83,.102,.126),rot=(-s*.48,0,0))
        for j in [-1,1]:
            block(foil,center+normal*.127+X*j*1.105,(.14,.54,.119),rot=(-s*.42,0,0))
        block(teal,(x,s*6.8,-.59),(1.39,.22,.33))
        block(amber,(x,s*6.91,-.59),(.99,.06,.12))
        # Low protective arch over the ceramic caps.
        c=V((x,s*3.81,7.11))
        rod(teal,c-Z*.14,c+Z*.41,.54,12)
        rod(foil,c+Z*.27,c+Z*.48,.57,12)
        rod(steel,c+Z*.42,c+Z*1.27,.21,8)
        rod(alloy,c+Z*1.21,c+Z*1.65,.28,10)
    rod(steel,(x-1.8,-1.13,11.12),(x+1.8,1.13,11.12),.10,8)
    rod(copper,(x-1.8,1.13,11.17),(x+1.8,-1.13,11.17),.085,8)
    rod(teal,(x,0,11.02),(x,0,11.38),.28,12)
    rod(cool,(x,0,11.34),(x,0,11.43),.16,10)
for s in [-1,1]:
    rod(teal,(-9.21,s*3.81,8.57),(9.21,s*3.81,8.57),.18,14)
    for x in (-9.16,9.16):
        rod(foil,(x-.098,s*3.81,8.57),(x+.098,s*3.81,8.57),.23,12)
    for x in (-9,9):
        n=X*(x/9)
        for i in range(5):
            a=.33+.19*i
            p=X*x+Z*5.12+V((0,s*sin(a),cos(a)))*6.01
            block(copper,p+n*.2,(.16,.51,.55),rot=(-s*a,0,0))
            block(cool,p+n*.291,(.076,.27,.18),rot=(-s*a,0,0))
    for i in range(20):
        block(teal,(-9.5+i,s*6.13,.006),(.083,1.1,.067))
    # Gilt rungs from the lower platform to the central service bridge.
    for x in [-10.24,10.24]:
        for side in [-1,1]:
            rod(foil,(x+.31*side,s*3.1,-.06),(x+.31*side,s*1.26,3.88),.063,8)
        for j in range(10):
            c=V((x,s*(3.1-1.84*j/10),-.06+3.94*j/10))
            rod(alloy,c-X*.34,c+X*.34,.065,7)
        block(steel,(x,s*3.13,-.036),(1.03,.74,.29),.048)
export()
