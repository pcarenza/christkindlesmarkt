# blender --background --factory-startup --python lod.py -- <in.glb> <out.glb> <target tris>
# A light copy of a converted character for the far crowd: same skeleton, no clips, no textures (the page reuses the full model's).
import bpy, sys
a = sys.argv[sys.argv.index('--') + 1:]; src, out, target = a[0], a[1], int(a[2])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for act in list(bpy.data.actions): bpy.data.actions.remove(act)
for o in bpy.data.objects:
    if o.animation_data: o.animation_data_clear()
    if o.type == 'ARMATURE':
        for pb in o.pose.bones: pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
tris = lambda o: sum(len(p.vertices) - 2 for p in o.data.polygons)
tot = sum(tris(o) for o in meshes); r = target / tot
for o in meshes:
    n = tris(o)
    if n < 200: continue
    hair = any(s.material and s.material.blend_method != 'OPAQUE' for s in o.material_slots)
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new('lod', 'DECIMATE'); m.ratio = min(1, r * (1.6 if hair else 1)); m.use_collapse_triangulate = True
    bpy.ops.object.modifier_move_to_index(modifier='lod', index=0)
    bpy.ops.object.modifier_apply(modifier='lod')
print('LOD', src, tot, '->', sum(tris(o) for o in meshes))
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animations=False, export_materials='EXPORT', export_image_format='NONE', export_skins=True, export_yup=True)
