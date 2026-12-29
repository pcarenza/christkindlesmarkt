# Dress a Mixamo character for winter, attach Idle and Walk, shrink it and export one .glb.
import bpy, bmesh, sys, os, re, json, math
from mathutils import Vector, Matrix
A = sys.argv[sys.argv.index('--') + 1:]
src, idle_f, walk_f, out, look, pv = A[0], A[1], A[2], A[3], json.loads(A[4]), (A[5] if len(A) > 5 else '')
strip = lambda n: re.sub(r'^mixamorig\d*:', 'mixamorig', n)
def lin(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c] + [1]
def flat(name, hexc, rough=.82):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = lin(hexc); b.inputs['Roughness'].default_value = rough; return m
def rename_bones(arm):
    for b in arm.data.bones: b.name = strip(b.name)
def load_clip(path, name):
    before = set(bpy.data.objects); acts = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]; arm = [o for o in new if o.type == 'ARMATURE'][0]
    rename_bones(arm)
    act = [a for a in bpy.data.actions if a not in acts][0]; act.name = name; act.use_fake_user = True
    arm.animation_data.action = None
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    return act
def fcurves(act):
    if hasattr(act, 'layers') and act.layers:
        out_ = []
        for L in act.layers:
            for s in L.strips:
                for cb in s.channelbags: out_ += list(cb.fcurves)
        return out_
    return list(act.fcurves)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src)
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
rename_bones(arm)
if arm.animation_data and arm.animation_data.action:
    a0 = arm.animation_data.action; arm.animation_data.action = None; bpy.data.actions.remove(a0)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
for o in list(meshes):
    if 'lash' in o.name.lower() or 'leash' in o.name.lower(): bpy.data.objects.remove(o, do_unlink=True); meshes.remove(o)
bpy.context.view_layer.update()
BW = lambda n: arm.matrix_world @ arm.data.bones['mixamorig' + n].head_local
hipz, neckz, headz = BW('LeftUpLeg').z, BW('Neck').z, BW('Head').z
hem = hipz - look.get('hem', .11)
TORSO = {'mixamorig' + n for n in ['Spine', 'Spine1', 'Spine2', 'LeftShoulder', 'RightShoulder', 'LeftArm', 'RightArm', 'LeftForeArm', 'RightForeArm', 'Neck']}
LOW = {'mixamorigHips', 'mixamorigLeftUpLeg', 'mixamorigRightUpLeg'}

def plane(bm, mw, co, no, clear=False):
    inv = mw.inverted(); g = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=g, dist=1e-5, plane_co=inv @ Vector(co), plane_no=(inv.to_3x3() @ Vector(no)).normalized(), clear_outer=clear, clear_inner=False)
def shell(srcs, pred, offset, name, smooth=0, cuts=(), paint=None, mats=()):
    made = []
    for s in srcs:
        names = [g.name for g in s.vertex_groups]
        bm = bmesh.new(); bm.from_mesh(s.data); dl = bm.verts.layers.deform.verify(); mw = s.matrix_world
        for co, no in cuts: plane(bm, mw, co, no, True)
        kill = [v for v in bm.verts if not pred(mw @ v.co, {names[k]: w for k, w in v[dl].items()})]
        bmesh.ops.delete(bm, geom=kill, context='VERTS')
        if not bm.faces: bm.free(); continue
        sc = mw.to_scale()[0]
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0004 / sc)
        for _ in range(smooth): bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary], factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.normal_update()
        for v in bm.verts: v.co += v.normal * (offset / sc)
        for f in bm.faces: f.smooth = True; f.material_index = 0
        if paint: paint(bm, mw)
        me = bpy.data.meshes.new(name)
        for m_ in mats: me.materials.append(m_)
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        for n in names: o.vertex_groups.new(name=n)
        o.parent = arm; o.matrix_world = mw.copy()
        md = o.modifiers.new('Armature', 'ARMATURE'); md.object = arm
        made.append(o)
    if not made: return None
    bpy.ops.object.select_all(action='DESELECT')
    for o in made: o.select_set(True)
    bpy.context.view_layer.objects.active = made[0]
    if len(made) > 1: bpy.ops.object.join()
    return made[0]

def wsum(w, keys): return sum(v for k, v in w.items() if k in keys)
def hand(w): return sum(v for k, v in w.items() if 'Hand' in k)
cloth = [o for o in meshes if 'hair' not in o.name.lower() and 'sneak' not in o.name.lower() and 'shoe' not in o.name.lower()]
# lighter meshes first: the originals are film-sized, and the winter layers are cut from them
def decimate(o, ratio):
    if ratio >= 1 or len(o.data.polygons) < 300: return
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    md = o.modifiers.new('Dec', 'DECIMATE'); md.ratio = ratio
    bpy.ops.object.modifier_move_to_index(modifier='Dec', index=0); bpy.ops.object.modifier_apply(modifier='Dec')
for o in meshes: decimate(o, look.get('dec_hair', .6) if 'hair' in o.name.lower() else look.get('dec', .34))
wx = abs(BW('LeftHand').x) - .004; ncol = Vector((0, BW('Neck').y, neckz))
# the jacket: everything on the trunk and arms, pushed out into a padded shell with a straight hem and cuffs
def paint_jacket(bm, mw):
    for co, no in [((0, 0, hem + .055), (0, 0, 1)), ((wx - .06, 0, 0), (1, 0, 0)), ((-wx + .06, 0, 0), (-1, 0, 0)), ((.012, 0, 0), (1, 0, 0)), ((-.012, 0, 0), (-1, 0, 0))]: plane(bm, mw, co, no)
    bm.normal_update()
    for f in bm.faces:
        c = mw @ f.calc_center_median(); n = (mw.to_3x3() @ f.normal).normalized()
        if c.z < hem + .055 or abs(c.x) > wx - .06 or (abs(c.x) < .012 and n.y < -.3 and c.z < neckz - .03): f.material_index = 1
mj, mt = flat('Jacket', look['jacket']), flat('Trim', look['trim'])
jacket = shell(cloth, lambda p, w: p.z < neckz + .03 and hand(w) < .7 and wsum(w, TORSO) + wsum(w, LOW) > .5, look.get('puff', .03), 'Jacket', smooth=2,
    cuts=[((0, 0, hem), (0, 0, -1)), ((wx, 0, 0), (1, 0, 0)), ((-wx, 0, 0), (-1, 0, 0))], paint=paint_jacket, mats=(mj, mt))
gloves = shell(cloth, lambda p, w: hand(w) > .3 and abs(p.x) > wx - .03, .006, 'Gloves', smooth=1, cuts=[((0, 0, 0), (0, 0, -1))])
if gloves: gloves.data.materials.clear(); gloves.data.materials.append(flat('Glove', look['glove']))
SHIN = {'mixamorigLeftLeg', 'mixamorigRightLeg', 'mixamorigLeftFoot', 'mixamorigRightFoot'}
boots = shell(cloth, lambda p, w: wsum(w, SHIN) > .5, .012, 'Boots', smooth=1, cuts=[((0, 0, .37), (0, 0, 1))])
mb = flat('Boot', look.get('boot', '#2a1d14'), .6)
if boots: boots.data.materials.clear(); boots.data.materials.append(mb)
for o in meshes:
    if 'sneak' in o.name.lower() or 'shoe' in o.name.lower(): o.data.materials.clear(); o.data.materials.append(mb)

# hat, scarf: simple knitted shapes that ride on the head and neck bones
def solid(name, build, mat, wts):
    bm = bmesh.new(); build(bm); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); me.materials.append(mat)
    for n, wv in wts.items(): o.vertex_groups.new(name=n).add(range(len(me.vertices)), wv, 'REPLACE')
    o.parent = arm; o.matrix_parent_inverse = arm.matrix_world.inverted()
    md = o.modifiers.new('Armature', 'ARMATURE'); md.object = arm; return o
body = [o for o in meshes if 'body' in o.name.lower()][0]
bn = [g.name for g in body.vertex_groups]
hv = [body.matrix_world @ v.co for v in body.data.vertices if sum(g.weight for g in v.groups if bn[g.group] == 'mixamorigHead') > .9]
top = max(p.z for p in hv); rim = top - look.get('hatdepth', .098)
up = [p for p in hv if p.z > rim - .01]
cx = (max(p.x for p in up) + min(p.x for p in up)) / 2; cy = (max(p.y for p in up) + min(p.y for p in up)) / 2
rx = (max(p.x for p in up) - min(p.x for p in up)) / 2; ry = (max(p.y for p in up) - min(p.y for p in up)) / 2
hair = [o for o in meshes if 'hair' in o.name.lower()]
extras = []
if look.get('hat'):
    pad = look.get('hatpad', .014)
    def hat(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -.02], context='VERTS')
        for v in bm.verts:
            tilt = -.012 * (v.co.y)          # sits a little lower at the back
            v.co = Vector((cx + v.co.x * (rx + pad), cy + v.co.y * (ry + pad), rim + tilt + v.co.z * (top - rim + pad + look.get('hatpeak', .01))))
    mh = flat('Hat', look['hat'], .9); extras.append(solid('Hat', hat, mh, {'mixamorigHead': 1}))
    def cuff(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=6, radius=1)
        for v in bm.verts: v.co = Vector((cx + v.co.x * (rx + pad + .009), cy + v.co.y * (ry + pad + .009), rim + .014 - .012 * v.co.y + v.co.z * .03))
    extras.append(solid('HatCuff', cuff, flat('HatCuff', look.get('hatcuff', look['hat']), .9), {'mixamorigHead': 1}))
    if look.get('bobble'):
        def bob(bm):
            bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=.04)
            for v in bm.verts: v.co += Vector((cx, cy + .01, top + pad + .035))
        extras.append(solid('Bobble', bob, flat('Bobble', look['bobble'], .95), {'mixamorigHead': 1}))
    for h in hair:      # hair under the hat would only poke through it
        bm = bmesh.new(); bm.from_mesh(h.data); mwh = h.matrix_world
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if (mwh @ v.co).z > rim + .004], context='VERTS'); bm.to_mesh(h.data); bm.free()
nv = [body.matrix_world @ v.co for v in body.data.vertices if sum(g.weight for g in v.groups if bn[g.group] == 'mixamorigNeck') > .6]
if nv:
    ncx = sum(p.x for p in nv) / len(nv); ncy = sum(p.y for p in nv) / len(nv); nr = max(math.hypot(p.x - ncx, p.y - ncy) for p in nv)
else: ncx, ncy, nr = 0, BW('Neck').y, .055
def ring(R_, rh, rv, z, tilt=.012, n=16, m=7):
    def f(bm):
        for i in range(n):
            for j in range(m):
                a_, b_ = i / n * math.tau, j / m * math.tau
                bm.verts.new((ncx + (R_ + rh * math.cos(b_)) * math.cos(a_), ncy + .004 + (R_ + rh * math.cos(b_)) * math.sin(a_) * .95, z + rv * math.sin(b_) - tilt * math.sin(a_)))
        bm.verts.ensure_lookup_table()
        for i in range(n):
            for j in range(m):
                bm.faces.new([bm.verts[i * m + j], bm.verts[((i + 1) % n) * m + j], bm.verts[((i + 1) % n) * m + (j + 1) % m], bm.verts[i * m + (j + 1) % m]])
    return f
extras.append(solid('Collar', ring(nr + .036, .017, .05, neckz + .012, -.012), mt, {'mixamorigNeck': .4, 'mixamorigSpine2': .6}))
if look.get('scarf'):
    ms = flat('Scarf', look['scarf'], .95); extras.append(solid('Scarf', ring(nr + .03, .04, .04, neckz + .052), ms, {'mixamorigNeck': .6, 'mixamorigSpine2': .4}))

# textures: one colour map each, at web size
for o in meshes:
    for i, s in enumerate(o.material_slots):
        m = s.material
        if not m or not m.use_nodes or m is mb: continue
        img = None; b = m.node_tree.nodes.get('Principled BSDF')
        if b and b.inputs['Base Color'].links: 
            n = b.inputs['Base Color'].links[0].from_node
            if n.type == 'TEX_IMAGE': img = n.image
        if not img: continue
        key = 'web_' + img.name
        nm = bpy.data.materials.get(key)
        if not nm:
            size = 512 if 'hair' in o.name.lower() else 1024
            if img.size[0] > size: img.scale(size, size)
            nm = bpy.data.materials.new(key); nm.use_nodes = True; nb = nm.node_tree.nodes['Principled BSDF']; nb.inputs['Roughness'].default_value = .78
            t = nm.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img; nm.node_tree.links.new(t.outputs['Color'], nb.inputs['Base Color'])
            if 'hair' in o.name.lower():
                nm.node_tree.links.new(t.outputs['Alpha'], nb.inputs['Alpha'])
                try: nm.blend_method = 'CLIP'; nm.alpha_threshold = .5
                except Exception: pass
                nm.use_backface_culling = False
        s.material = nm
for im in list(bpy.data.images):
    if im.users == 0: bpy.data.images.remove(im)

# clips: same skeleton on every Mixamo character once the bone prefixes agree
idle = load_clip(idle_f, 'Idle'); walk = load_clip(walk_f, 'Walk')
for fc in fcurves(walk):       # walk on the spot: the scene moves the figure
    if 'mixamorigHips' in fc.data_path and fc.data_path.endswith('location'):
        k = fc.keyframe_points; d = k[-1].co[1] - k[0].co[1]; t0, t1 = k[0].co[0], k[-1].co[0]
        if abs(d) > 15:
            for p in k:
                off = d * (p.co[0] - t0) / (t1 - t0); p.co[1] -= off; p.handle_left[1] -= off; p.handle_right[1] -= off
            fc.update()
ad = arm.animation_data or arm.animation_data_create()
def slot(x, act):
    try:
        if hasattr(x, 'action_slot') and not x.action_slot and act.slots: x.action_slot = act.slots[0]
    except Exception as e: print('slot', e)
if pv:
    s = bpy.context.scene
    w = bpy.data.worlds.new('w'); s.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.5, .5, .55, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 1.2
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 3; sun.rotation_euler = (.9, 0, .6); s.collection.objects.link(sun)
    s.render.engine = 'BLENDER_EEVEE'; s.render.resolution_x = 520; s.render.resolution_y = 700
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); s.collection.objects.link(cam); s.camera = cam; cam.data.lens = 60
    for nm_, act, fr, (dx, dy) in [('idle_front', idle, 40, (0, -1)), ('idle_back', idle, 40, (.5, .86)), ('walk_q', walk, 9, (.75, -.66)), ('walk_side', walk, 24, (1, 0))]:
        ad.action = act; slot(ad, act); s.frame_set(fr)
        c = Vector((0, 0, .92)); cam.location = c + Vector((dx * 4.4, dy * 4.4, .25)); cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        s.render.filepath = pv + '_' + nm_ + '.png'; bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(sun); bpy.data.objects.remove(cam)
ad.action = None
for act in (idle, walk):
    tr = ad.nla_tracks.new(); tr.name = act.name
    st = tr.strips.new(act.name, int(act.frame_range[0]), act); st.name = act.name; slot(st, act)
bpy.context.scene.frame_set(1)
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animations=True, export_animation_mode='NLA_TRACKS', export_image_format='WEBP', export_image_quality=82,
    export_skins=True, export_yup=True, export_apply=False, export_force_sampling=True, export_optimize_animation_size=True, export_tangents=False, export_cameras=False, export_lights=False)
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
print('RESULT', os.path.basename(out), os.path.getsize(out), 'tris', tris, 'hem', round(hem, 3), 'rim', round(rim, 3), 'top', round(top, 3), 'neck r', round(nr, 3))
