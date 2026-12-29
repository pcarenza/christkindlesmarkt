import bpy, sys, os
from mathutils import Vector, Matrix
src, out = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=src); bpy.context.view_layer.update()
ms = [o for o in bpy.data.objects if o.type == 'MESH']
def bounds():
    lo = Vector((1e9,)*3); hi = Vector((-1e9,)*3)
    for m in ms:
        for v in m.data.vertices:
            w = m.matrix_world @ v.co
            for i in range(3): lo[i] = min(lo[i], w[i]); hi[i] = max(hi[i], w[i])
    return lo, hi
lo, hi = bounds()
# where the plinth ends and the figure begins: the narrowest slice above the base
import collections
sl = collections.defaultdict(lambda: [1e9, -1e9])
for m in ms:
    for v in m.data.vertices:
        w = m.matrix_world @ v.co; k = round(w.z / .02); sl[k][0] = min(sl[k][0], w.x); sl[k][1] = max(sl[k][1], w.x)
prof = sorted((k * .02, b - a) for k, (a, b) in sl.items())
print('PROFILE', [(round(z, 2), round(w, 2)) for z, w in prof[::4]])
S = .955
root = bpy.data.objects.new('WinterFigure', None); bpy.context.scene.collection.objects.link(root)
for o in [o for o in bpy.data.objects if o.parent is None and o is not root]: o.parent = root
root.scale = (S, S, S); root.location = (-(lo.x + hi.x) / 2 * S, -(lo.y + hi.y) / 2 * S, -lo.z * S)
# colour map only, at full size: the atlas is a patchwork of small islands that smear when shrunk
for m in ms:
    for sl_ in m.material_slots:
        mt = sl_.material; img = None; b_ = mt.node_tree.nodes.get('Principled BSDF')
        if b_ and b_.inputs['Base Color'].links:
            n_ = b_.inputs['Base Color'].links[0].from_node
            if n_.type == 'TEX_IMAGE': img = n_.image
        nm = bpy.data.materials.new('still_' + mt.name); nm.use_nodes = True; nb = nm.node_tree.nodes['Principled BSDF']; nb.inputs['Roughness'].default_value = .8
        if img: t = nm.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img; nm.node_tree.links.new(t.outputs['Color'], nb.inputs['Base Color'])
        nm.use_backface_culling = False; sl_.material = nm
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animations=False, export_image_format='WEBP', export_image_quality=88, export_yup=True, export_tangents=False, export_cameras=False, export_lights=False)
bpy.context.view_layer.update(); lo, hi = bounds()
print('RESULT', os.path.getsize(out), [round(v, 3) for v in lo], [round(v, 3) for v in hi], [(m.name, [s.material.name for s in m.material_slots]) for m in ms], [(i.name, i.size[0]) for i in bpy.data.images])
