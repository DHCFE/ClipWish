"""Import inside Blender. All helpers create new datablocks, never render or save."""
import json
import math
from pathlib import Path

import bpy


def _asset(path):
    manifest = Path(path).resolve(strict=True)
    doc = json.loads(manifest.read_text(encoding='utf-8'))
    files = {}
    for channel, name in doc['maps'].items():
        target = (manifest.parent / name).resolve(strict=True)
        if not target.is_relative_to(manifest.parent) or not target.is_file():
            raise ValueError(f'Invalid asset path: {name}')
        files[channel] = str(target)
    return doc['id'], files


def surface(manifest, repeat=(1, 1), normal_strength=1):
    """Return a new Principled UV material. Repeat is the number of tiles across UV 0..1."""
    ident, files = _asset(manifest)
    if 'Diffuse' not in files or len(repeat) != 2 or min(repeat) <= 0 or normal_strength < 0:
        raise ValueError('Expected Diffuse and two positive UV repeat counts')
    mat = bpy.data.materials.new(ident)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.location = (340, 300)
    next(n for n in nodes if n.type == 'OUTPUT_MATERIAL').location = (700, 300)
    uv = nodes.new('ShaderNodeTexCoord')
    uv.location = (-1100, 280)
    mapping = nodes.new('ShaderNodeMapping')
    mapping.location = (-885, 280)
    mapping.inputs['Scale'].default_value = (*repeat, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    channels = {'Diffuse': 'Base Color', 'Rough': 'Roughness', 'Metallic': 'Metallic', 'nor_gl': 'Normal'}
    for i, (key, socket) in enumerate(channels.items()):
        if key not in files:
            continue
        tex = nodes.new('ShaderNodeTexImage')
        tex.location = (-580, 450 - 310 * i)
        tex.label = key
        tex.image = bpy.data.images.load(files[key], check_existing=False)
        tex.image.colorspace_settings.name = 'sRGB' if key == 'Diffuse' else 'Non-Color'
        links.new(mapping.outputs['Vector'], tex.inputs['Vector'])
        signal = tex.outputs['Color']
        if key == 'nor_gl':
            normal = nodes.new('ShaderNodeNormalMap')
            normal.location = (-160, 450 - 310 * i)
            normal.inputs['Strength'].default_value = normal_strength
            links.new(signal, normal.inputs['Color'])
            signal = normal.outputs['Normal']
        links.new(signal, bsdf.inputs[socket])
    return mat


def sky(manifest, rotation_deg=0, strength=1):
    """Return a new lat-long HDR world. The caller assigns it to a scene."""
    ident, files = _asset(manifest)
    if 'hdri' not in files or strength < 0:
        raise ValueError('Expected hdri and a nonnegative strength')
    world = bpy.data.worlds.new(ident)
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    bg = next(n for n in nodes if n.type == 'BACKGROUND')
    bg.inputs['Strength'].default_value = strength
    coords = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    env = nodes.new('ShaderNodeTexEnvironment')
    coords.location, mapping.location, env.location = (-1030, 0), (-780, 0), (-520, 0)
    env.image = bpy.data.images.load(files['hdri'], check_existing=True)
    mapping.inputs['Rotation'].default_value[2] = math.radians(rotation_deg)
    links.new(coords.outputs['Generated'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], env.inputs['Vector'])
    links.new(env.outputs['Color'], bg.inputs['Color'])
    return world


def camera(scene, position, target, lens_mm, sensor_mm=36, fstop=None):
    """Create an unparented perspective camera aimed at a world point, no tracking constraint."""
    from mathutils import Vector
    direction = Vector(target) - Vector(position)
    if direction.length < 1e-6 or min(lens_mm, sensor_mm) <= 0 or (fstop is not None and fstop <= 0):
        raise ValueError('Invalid camera parameters')
    data = bpy.data.cameras.new('Shot')
    data.lens, data.sensor_width, data.sensor_fit = lens_mm, sensor_mm, 'HORIZONTAL'
    if fstop is not None:
        data.dof.use_dof = True
        data.dof.aperture_fstop = fstop
        data.dof.focus_distance = direction.length
    camera_obj = bpy.data.objects.new('Shot', data)
    scene.collection.objects.link(camera_obj)
    camera_obj.location = position
    camera_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    return camera_obj
