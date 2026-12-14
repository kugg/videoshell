"""Run with Blender on an editable Videoshell scene; see docs/saves.md."""
import math
import os
from pathlib import Path
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Vector


# The add-on maps Blender (x,y,z) to POV-Ray (x,z,-y). Orbit the actual
# bounds, rather than assuming an object's origin is at the center.
STUDIO = '''
camera {
  location <0,1.42,3.55>*Radius
  right -x*image_width/image_height up y angle 46
  look_at 0 rotate y*(360*clock+24) translate Center
}
light_source { Center+<-3,5,3>*Radius color rgb <1.4,1.1,0.82> }
light_source { Center+<3,2,-3>*Radius color rgb <0.22,0.7,1.4> }
light_source { Center+<-1,1,-1>*Radius color rgb <0.54,0.21,0.48> shadowless }
plane { y, FloorY
  pigment { checker color rgb <0.025,0.052,0.106>, color rgb <0.055,0.11,0.17> scale Radius/4 }
  finish { diffuse 0.83 reflection 0.12 }
}
fog { fog_type 1 distance Radius*10 color rgb <0.042,0.016,0.098> }
'''


def main():
    dest, = sys.argv[sys.argv.index('--')+1:]
    dest = Path(dest).absolute()
    if dest.suffix != '.pov' or os.path.lexists(dest):
        raise ValueError('choose a new .pov output')
    # Register preferences for this process only. The exporter looks them up
    # by package name; --addons alone does not populate that entry in 4.4.
    if not addon_utils.enable('bl_ext.blender_org.povable',default_set=True):
        raise RuntimeError('install the POV@Ble Blender extension for this example')
    from bl_ext.blender_org.povable import render

    scene = bpy.context.scene
    meshes = [obj for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render]
    if not meshes or len(meshes) != len(scene.objects):
        raise ValueError('use a mesh-only scene from save auto')
    points = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    lo = Vector(map(min,zip(*points)))
    hi = Vector(map(max,zip(*points)))
    center = (lo+hi)/2
    radius = (hi-lo).length/2
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError('empty scene bounds')
    # Use hard facets and diffuse colors for a self-contained, texture-free
    # preview. Only this in-memory copy changes, never the artist's .blend.
    colors = [(0.96,0.24,0.08),(0.06,0.86,0.68),(0.95,0.65,0.12)]
    for i, obj in enumerate(meshes):
        mat = bpy.data.materials.new(f'Enamel_{i}')
        mat.diffuse_color = (*colors[i%len(colors)],1)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        for face in obj.data.polygons:
            face.use_smooth = False
    scene.world = bpy.data.worlds.new('Studio')
    scene.pov.radio_enable = False
    bpy.ops.object.camera_add(location=(0,-6,3),rotation=(1.1,0,0))
    scene.camera = bpy.context.object
    bpy.context.view_layer.update()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        path = Path(tmp)/'mesh.pov'
        render.write_pov(str(path),scene)
        with path.open('a',encoding='utf-8') as f:
            f.write(f'\n#declare Center = <{center.x},{center.z},{-center.y}>;\n')
            f.write(f'#declare Radius = {radius};\n#declare FloorY = {lo.z-radius*0.005};\n')
            f.write(STUDIO)
        os.link(path,dest)
    print(dest)


if __name__ == '__main__':
    main()
