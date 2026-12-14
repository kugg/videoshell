"""Map a documented player-authored placement table to local, geometry-only OBJs."""
import json
import math
import struct

from .containers import member


def geometry(raw):
    vertices, faces = [], []
    for line in raw.decode('utf-8-sig').splitlines():
        parts = line.partition('#')[0].split()
        if not parts:
            continue
        tag, *values = parts
        if tag == 'v' and len(values) == 3:
            point = tuple(map(float,values))
            if not all(abs(v) <= 100000 for v in point) or len(vertices) >= 30000:
                raise ValueError('invalid OBJ position or vertex limit exceeded')
            vertices.append(point)
        elif tag == 'f' and len(values) in (3,4):
            face = [int(v.partition('/')[0])-1 for v in values]
            if min(face) < 0 or max(face) >= len(vertices) or len(set(face)) != len(face):
                raise ValueError('invalid OBJ face')
            if len(faces) >= 30000:
                raise ValueError('too many OBJ faces')
            faces.append(face)
        elif tag not in ('o','g','s','vn','vt','mtllib','usemtl'):
            raise ValueError('expected OBJ positions and triangular or quad faces')
    if not faces:
        raise ValueError('OBJ has no faces')
    return dict(vertices=vertices, faces=faces)


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'expected a layout integer between {low} and {high}')
    return value


def profile(layout, inputs, kind, read):
    try:
        spec = json.loads(inputs.read(layout,65536))
    except RecursionError as exc:
        raise ValueError('layout is too deeply nested') from exc
    allowed = {'member','magic','offset','count_at','start','units','stride','fields','models'}
    if not isinstance(spec,dict) or spec.keys()-allowed:
        raise ValueError('expected a placement layout object with known keys')
    magic = spec.get('magic')
    if not isinstance(magic,str) or not magic.isascii() or not magic.isprintable() or not 1 <= len(magic) <= 32:
        raise ValueError('expected a short ASCII layout magic string')
    models = spec.get('models')
    if not isinstance(models,dict) or not 1 <= len(models) <= 64:
        raise ValueError('expected 1–64 model bindings')
    for key, name in models.items():
        if str(integer(int(key),0,65535)) != key or not member(name).lower().endswith('.obj'):
            raise ValueError('bind numeric IDs to OBJ filenames')

    if kind.startswith('ps2'):
        if 'member' not in spec:
            return None
        try:
            data = read(member(spec['member']))
        except FileNotFoundError:
            return None
    else:
        if 'member' in spec:
            return None
        data = read(None)
    offset = integer(spec.get('offset',0),0,16*1024**2)
    if not data.startswith(magic.encode('ascii'),offset):
        return None
    return layout, spec, data, offset+len(magic)


def select(layout, inputs, kind, read):
    if layout.is_symlink():
        raise ValueError('expected a layout or catalog, not a symlink')
    if not layout.is_dir():
        candidates = [layout]
    else:
        candidates = []
        for i, path in enumerate(layout.iterdir()):
            if i >= 256:
                raise ValueError('use a catalog with at most 256 entries')
            if path.suffix.lower() == '.json' and not path.name.endswith('.vs.json'):
                candidates.append(path)
    match = None
    for path in sorted(candidates):
        candidate = profile(path,inputs,kind,read)
        if candidate:
            if match:
                raise ValueError('multiple layouts match; select one JSON file with --layout')
            match = candidate
    if not match:
        raise ValueError('no layout signature matches this save')
    return match


def placements(inputs, layout, spec, data, after_magic):
    models = spec['models']
    count_at = integer(spec.get('count_at',after_magic),0,len(data)-2)
    count, = struct.unpack_from('<H',data,count_at)
    start = integer(spec.get('start',count_at+2),0,len(data))
    units = integer(spec.get('units',1),1,65536)
    stride = integer(spec.get('stride',10),8,4096)
    fields = spec.get('fields',dict(id=0,x=2,y=4,z=6,yaw=8))
    if (not isinstance(fields,dict) or not {'id','x','y','z'} <= fields.keys() <= {'id','x','y','z','yaw'}
            or not 1 <= count <= 512 or start+stride*count > len(data)):
        raise ValueError('invalid layout fields, placement count or truncated table')
    for field in fields.values():
        integer(field,0,stride-2)
    cache = {}
    budget = 200000
    for i in range(count):
        base = start + i*stride
        def field(name):
            fmt = '<h' if name in ('x','y','z') else '<H'
            return struct.unpack_from(fmt,data,base+fields[name])[0]
        number = field('id')
        if str(number) not in models:
            raise ValueError(f'no model binding for placement ID {number}')
        name = models[str(number)]
        if name not in cache:
            cache[name] = geometry(inputs.read(layout.parent/name, 2*1024**2))
        mesh = cache[name]
        budget -= len(mesh['vertices']) + 2*len(mesh['faces'])
        if budget < 0:
            raise ValueError('level exceeds the geometry budget')
        yield dict(**mesh,name=f'Piece_{number}_{i+1}',
                   location=[field(k)/units for k in ('x','y','z')],
                   yaw=field('yaw')*math.tau/65536 if 'yaw' in fields else 0)
