"""Run only in headless Blender. Input is normalized mesh data, never a save."""
import json
import math
from pathlib import Path
import sys

import bpy


def material(mesh, spec):
    mat = bpy.data.materials.new(spec['name'])
    mesh.materials.append(mat)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    base = nodes.get('Principled BSDF').inputs['Base Color']
    if 'texture' in spec:
        uv = mesh.uv_layers.new()
        for loop, pair in zip(uv.data,spec['uv'],strict=True):
            loop.uv = pair
        image = bpy.data.images.new(spec['name'],width=128,height=128,alpha=False)
        # A generated image stores linear floats. The card's first row is the top.
        rgb = [(v/31/12.92 if v/31 <= .04045 else ((v/31+.055)/1.055)**2.4) for v in range(32)]
        pixels = []
        for row in reversed(range(128)):
            for word in spec['texture'][128*row:128*(row+1)]:
                pixels.extend((rgb[word&31],rgb[(word>>5)&31],rgb[(word>>10)&31],1.0))
        image.pixels[:] = pixels
        image.pack()
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = image
        tex.interpolation = 'Closest'
        links.new(tex.outputs['Color'],base)
    if 'colors' in spec:
        colors = mesh.color_attributes.new(name='Tint',type='BYTE_COLOR',domain='CORNER')
        for item, color in zip(colors.data,spec['colors'],strict=True):
            item.color_srgb = (*color,1)
        if 'texture' not in spec:
            vertex = nodes.new('ShaderNodeVertexColor')
            vertex.layer_name = 'Tint'
            links.new(vertex.outputs['Color'],base)


def create(spec):
    mesh = bpy.data.meshes.new(spec['name'])
    mesh.from_pydata(spec['vertices'],[],spec['faces'])
    if mesh.validate():
        raise ValueError('invalid mesh')
    mesh.update()
    obj = bpy.data.objects.new(spec['name'],mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = spec['location']
    obj.rotation_euler.z = spec.get('yaw',0)
    if spec.get('morphs'):
        obj.shape_key_add(name='Basis')
        for i, shape in enumerate(spec['morphs'],1):
            key = obj.shape_key_add(name=f'Pose_{i}',from_mix=False)
            for v, point in zip(key.data,shape,strict=True):
                v.co = point
    if 'colors' in spec:
        material(mesh,spec)


def main():
    source, dest = map(Path,sys.argv[sys.argv.index('--')+1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    job = json.loads(source.read_text())
    specs = job['objects']
    for spec in specs:
        create(spec)
    bpy.context.view_layer.update()
    if dest.suffix == '.blend':
        if job['view']:
            # Start in the projection used by the adapter. Keep the scene
            # mesh-only for the POV@Ble exporter; no extra camera object.
            from mathutils import Quaternion
            for area in bpy.context.screen.areas:
                if area.type == 'VIEW_3D':
                    space = area.spaces.active
                    space.shading.color_type = 'VERTEX'
                    space.overlay.show_overlays = False
                    space.lens = 36*job['view']['focal_ratio']
                    view = space.region_3d
                    view.view_rotation = Quaternion((1,0,0),math.pi/2)
                    view.view_location = (0,4,0)
                    view.view_distance = 4
                    view.view_perspective = 'PERSP'
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),check_existing=False)
        bpy.ops.wm.open_mainfile(filepath=str(dest),load_ui=False,use_scripts=False)
    else:
        bpy.ops.export_scene.gltf(filepath=str(dest),export_format='GLB',export_animations=False,
                                  export_vertex_color='ACTIVE')
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(dest))
    counts = {}
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH':
            obj.data.calc_loop_triangles()
            counts[obj.name] = len(obj.data.loop_triangles)
    for spec in specs:
        obj = bpy.context.scene.objects[spec['name']]
        mesh = obj.data
        if any(not math.isclose(a,b,abs_tol=1e-4,rel_tol=1e-6) for a,b in zip(obj.location,spec['location'])):
            raise ValueError('object position changed')
        if 'colors' in spec and not mesh.color_attributes:
            raise ValueError('lost vertex colors')
        if spec.get('morphs') and (not mesh.shape_keys or len(mesh.shape_keys.key_blocks) != len(spec['morphs'])+1):
            raise ValueError('lost shape keys')
        if 'texture' in spec and (not mesh.uv_layers or not any(
                n.type == 'TEX_IMAGE' and n.image and n.image.packed_file
                for n in mesh.materials[0].node_tree.nodes)):
            raise ValueError('lost UVs or packed texture')
    source.with_name('verified.json').write_text(json.dumps({
        'version':bpy.app.version_string, 'triangles':counts}))


if __name__ == '__main__':
    main()
