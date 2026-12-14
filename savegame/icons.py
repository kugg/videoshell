"""Convert supplied memory-card artwork to indexed meshes, in Blender's Z-up axes."""
import struct

from .containers import member


def rgb(word):
    return tuple(((word >> shift) & 31)/31 for shift in (0,5,10))


def reliefs(data):
    count = data[2] - 0x10
    if not 1 <= count <= 3:
        raise ValueError('invalid PS1 icon frame count')
    palette = struct.unpack_from('<16H', data, 96)
    for frame in range(count):
        image = data[128*(frame+1):128*(frame+2)]
        cells = {}
        for i in range(256):
            word = palette[(image[i//2] >> (4*(i%2))) & 15]
            if word:  # Transparent is a zero *color*, not necessarily index zero.
                cells[i%16, 15-i//16] = rgb(word)
        if not cells:
            continue
        points, faces, colors = {}, [], []
        for (x,z), color in cells.items():
            # Front, back, then the four exposed sides. Weld grid intersections.
            corners = [((x+dx-8)/8, (dy-0.5)/8, (z+dz-8)/8)
                       for dy in (0,1) for dx,dz in ((0,0),(1,0),(1,1),(0,1))]
            quads = [[0,1,2,3], [7,6,5,4]]
            for a, neighbor in enumerate(((x,z-1),(x+1,z),(x,z+1),(x-1,z))):
                if neighbor not in cells:
                    b = (a+1)%4
                    quads.append([b,a,a+4,b+4])
            for quad in quads:
                faces.append([points.setdefault(corners[j], len(points)) for j in quad])
                colors.extend([color]*4)
        yield dict(name=f'PS1_relief_{frame+1}', vertices=list(points), faces=faces,
                   colors=colors, location=(frame*2.25,0,0))


def texture(data, kind):
    pixels = 128*128
    if kind == 7 and len(data) == pixels*2:
        return struct.unpack('<16384H', data)
    if kind != 15 or len(data) < 4 or len(data) > 65540:
        raise ValueError('unsupported PS2 texture or wrong texture size')
    length, = struct.unpack_from('<I',data)
    if length != len(data)-4 or length%2:
        raise ValueError('invalid PS2 texture length')
    # Positive runs repeat one word. Negative runs copy that many literal words.
    result = []
    pos = 4
    while pos < len(data):
        run, = struct.unpack_from('<h',data,pos)
        pos += 2
        words = 1 if run > 0 else -run
        if not run or len(result)+abs(run) > pixels or pos+2*words > len(data):
            raise ValueError('invalid PS2 texture run')
        values = struct.unpack_from(f'<{words}H',data,pos)
        result.extend(values*run if run > 0 else values)
        pos += 2*words
    if len(result) != pixels:
        raise ValueError('incomplete PS2 texture')
    return result


def model(data, role):
    if len(data) < 20:
        raise ValueError('truncated PS2 model')
    tag, shapes, kind, _, count = struct.unpack_from('<5I',data)
    stride = 8*shapes+16
    end = 20 + count*stride
    if (tag != 0x10000 or not 1 <= shapes <= 16 or not 3 <= count <= 30000
            or count%3 or count*shapes > 100000 or end+20 > len(data)):
        raise ValueError('invalid PS2 model header or vertex count')

    # The key tracks delimit the texture. Keep editable shapes, not playback timing.
    anim, _, _, _, tracks = struct.unpack_from('<5I',data,end)
    if anim != 1 or tracks > 256:
        raise ValueError('invalid PS2 animation header')
    pos = end+20
    for _ in range(tracks):
        if pos+8 > len(data):
            raise ValueError('truncated PS2 shape track')
        shape, keys = struct.unpack_from('<II',data,pos)
        pos += 8 + keys*8
        if shape >= shapes or keys > 4096 or pos > len(data):
            raise ValueError('invalid PS2 shape track')
    pixels = texture(data[pos:],kind)

    # Preserve seams on face corners, and weld only if *all* morphs coincide.
    points, corners, uv, colors = {}, [], [], []
    for base in range(20,end,stride):
        positions = []
        for i in range(shapes):
            x,y,z = struct.unpack_from('<3h',data,base+8*i)
            positions.append((x/4096,z/4096,-y/4096))
        corners.append(points.setdefault(tuple(positions), len(points)))
        u,v,r,g,b,_ = struct.unpack_from('<hh4B',data,base+stride-8)
        uv.append((u/4096,1-v/4096))
        colors.append(tuple(min(1,c/128) for c in (r,g,b)))
    faces = [corners[i:i+3] for i in range(0,count,3)]
    if any(len(set(face)) != 3 for face in faces):
        raise ValueError('degenerate PS2 icon triangle')
    vertices, *morphs = zip(*points)
    return dict(name=f'PS2_{role}',vertices=vertices,faces=faces,uv=uv,colors=colors,
                texture=pixels,morphs=morphs)


def icons(read):
    index = read('icon.sys')
    if len(index) != 964 or index[:4] != b'PS2D':
        raise ValueError('expected a PS2D icon.sys')
    seen = set()
    for role, pos in [('view',260),('copy',324),('delete',388)]:
        name = index[pos:pos+64].split(b'\0',1)[0].decode('ascii')
        if not name or name in seen:
            continue
        obj = model(read(member(name)),role)
        obj['location'] = (len(seen)*3,0,0)
        seen.add(name)
        yield obj
