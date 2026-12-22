"""Read an open Blender scene, sample animated marks and lens settings, write JSON only."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view


def material_checks(scene):
    """Flag shared coordinates for review, without treating instancing itself as an error."""
    meshes, materials, groups = {}, {}, {}
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        for mat in {slot.material for slot in obj.material_slots if slot.material}:
            if not mat.node_tree:
                continue
            if mat not in materials:
                nodes = mat.node_tree.nodes
                coords = sorted({socket.name for n in nodes if n.type == 'TEX_COORD'
                                 for socket in n.outputs if socket.is_linked and
                                 (socket.name == 'Generated' or (socket.name == 'Object' and not n.object))})
                random = any(n.type == 'OBJECT_INFO' and n.outputs['Random'].is_linked for n in nodes)
                roughness = [node.inputs['Roughness'].default_value for node in nodes
                             if node.type == 'BSDF_PRINCIPLED' and not node.inputs['Roughness'].is_linked]
                materials[mat] = dict(local_coordinates=coords, object_random=random,
                                      fixed_roughness=roughness, shader_groups=any(n.type=='GROUP' for n in nodes))
            if not materials[mat]['local_coordinates'] or materials[mat]['object_random']:
                continue
            mesh = obj.data
            if mesh not in meshes:
                positions = array('f', [0]) * (len(mesh.vertices)*3)
                mesh.vertices.foreach_get('co', positions)
                meshes[mesh] = hashlib.sha256(positions).digest()
            scale = tuple(round(s, 5) for s in obj.matrix_world.to_scale())
            groups.setdefault((mat,meshes[mesh],scale), []).append(obj.name)
    return [dict(material=mat.name_full, **materials[mat], count=len(names), examples=sorted(names)[:16])
            for (mat,_,_),names in groups.items() if len(names)>1]


def inspect(scene, frames, marks, pairs):
    unit = scene.unit_settings
    scale = None if unit.system == 'NONE' else unit.scale_length
    rate = scene.render.fps / scene.render.fps_base
    missing = [bpy.path.abspath(i.filepath, library=i.library) for i in bpy.data.images
               if i.source == 'FILE' and i.filepath and not i.packed_file
               and not Path(bpy.path.abspath(i.filepath, library=i.library)).is_file()]
    requested = set(marks).union(*(set(pair) for pair in pairs))
    unknown = requested.difference(scene.objects.keys())
    if unknown:
        raise ValueError(f'Unknown object or marker: {sorted(unknown)}')
    rows = []
    for f in frames:
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        if not scene.camera:
            raise ValueError(f'No active camera at frame {f}')
        cam = scene.camera.evaluated_get(graph)
        data = cam.data
        if data.type not in ('PERSP','ORTHO'):
            raise ValueError('Projection checks require perspective or orthographic camera')
        positions = {key: scene.objects[key].evaluated_get(graph).matrix_world.translation.copy()
                     for key in sorted(requested)}
        observations = {}
        for key, pos in positions.items():
            u,v,z = world_to_camera_view(scene, cam, pos)
            if not all(map(math.isfinite, (u,v,z,*pos))):
                raise ValueError(f'Invalid transform {key} F{f}')
            observations[key] = dict(world=list(pos), uv_top_left=[u,1-v], depth=z,
                inside_frustum=bool(data.clip_start<=z<=data.clip_end and 0<=u<=1 and 0<=v<=1))
        distances = []
        for a,b in pairs:
            d = (positions[a]-positions[b]).length
            distances.append(dict(a=a,b=b,units=d,meters=None if scale is None else d*scale))
        focus = data.dof.focus_object
        rows.append(dict(frame=f,sec=(f-scene.frame_start)/rate,
            camera=dict(name=cam.name, type=data.type, matrix=[list(r) for r in cam.matrix_world],
                        lens_mm=data.lens if data.type=='PERSP' else None,
                        ortho_scale=data.ortho_scale if data.type=='ORTHO' else None,
                        sensor_fit=data.sensor_fit, sensor_mm=[data.sensor_width,data.sensor_height],
                        dof=data.dof.use_dof, focus_object=focus.name if focus else None,
                        focus_distance_setting=data.dof.focus_distance,
                        fstop=data.dof.aperture_fstop, shift=[data.shift_x,data.shift_y]),
            marks=observations, distances=distances))
    return dict(blender=bpy.app.version_string,engine=scene.render.engine, fps=rate,
                frame_start=scene.frame_start,frame_end=scene.frame_end,
                resolution=[scene.render.resolution_x,scene.render.resolution_y],
                percentage=scene.render.resolution_percentage, meters_per_unit=scale,
                view_transform=scene.view_settings.view_transform, missing_image_files=missing,
                frames=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('--frames', type=int, nargs='+')
    p.add_argument('--mark', action='append', default=[])
    p.add_argument('--pair', nargs=2, action='append', default=[])
    p.add_argument('--materials', action='store_true', help='Look for repeated local texture coordinates')
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    s = bpy.context.scene
    frames = sorted(set(args.frames or [s.frame_start,(s.frame_start+s.frame_end)//2,s.frame_end]))
    if frames[0]<s.frame_start or frames[-1]>s.frame_end:
        p.error('Frame outside scene range')
    before = s.frame_current, s.frame_subframe
    try:
        data = inspect(s, frames, args.mark, args.pair)
        if args.materials:
            data['material_sample_frame'] = frames[-1]
            data['repeat_candidates'] = material_checks(s)
    finally:
        s.frame_set(before[0], subframe=before[1])
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with args.out.open('x', encoding='utf-8') as out:
        out.write(payload)
    print(f"{args.out}: {len(frames)} samples, {len(data['missing_image_files'])} missing image files")


if __name__ == '__main__':
    main()
