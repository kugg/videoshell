"""Reconstruct view-dependent meshes from an intact reverse PS1 ordering table."""
from array import array
from collections import defaultdict
from statistics import median
import sys

END = 0xffffff
MAX_BUCKETS = 16384
MAX_PACKETS = 32768
MAX_POLYGONS = 8192


def display(words, registers):
    # A DrawEnv tag points at the far end of the ordering table. Match the
    # display origin, not the current draw target (usually the other buffer).
    x = registers.get(b'DisplayFB_XStart')
    y = registers.get(b'DisplayFB_YStart')
    if x is None or y is None or x >= 1024 or y >= 512:
        raise ValueError('missing or invalid PS1 framebuffer origin')
    top_left = 0xe3000000 | (y << 10) | x
    candidates = set()
    for i in range(1,len(words)-2):
        if words[i] != top_left:
            continue
        tag, end, offset = words[i-1], words[i+1], words[i+2]
        n = tag >> 24
        if (not 3 <= n <= 16 or i+n > len(words) or end >> 24 != 0xe4
                or offset >> 24 != 0xe5):
            continue
        w, h = (end & 1023)-x+1, ((end >> 10) & 511)-y+1
        head = tag & END
        if (w >= 128 and h >= 100 and 0 < head < 4*len(words) and not head%4
                and words[head//4] >> 24 == 0):
            candidates.add((head,w,h,signed(offset)-x,signed(offset >> 11)-y))
            if len(candidates) > 8:
                raise ValueError('too many potential PS1 draw lists')
    if not candidates:
        raise ValueError('no supported PS1 DrawEnv for the displayed frame; try another quicksave or --layout')
    # Copies of DrawEnv can point at unrelated memory. Require a complete
    # chain, and only accept an unambiguous largest active ordering table.
    match = None
    ambiguous = False
    for head,w,h,dx,dy in sorted(candidates):
        try:
            count, polygons = draw_list(words,head,dx,dy)
        except ValueError:
            if len(candidates) == 1:
                raise
            continue
        if not polygons:
            continue
        if match is None or count > match[0]:
            match = count,polygons,w,h
            ambiguous = False
        elif count == match[0]:
            ambiguous = True
    if ambiguous or not match:
        raise ValueError('no unique intact PS1 draw list; try another quicksave or --layout')
    return match


def signed(value):
    return ((value+1024) & 2047)-1024


def polygon(packet, dx, dy):
    # GP0(20h..3Fh): flat/Gouraud, untextured/textured, triangles/quads.
    code = packet[0] >> 24
    if not 0x20 <= code <= 0x3f:
        return None
    size = 4 if code & 8 else 3
    shaded, textured = bool(code & 16), bool(code & 4)
    if len(packet) != 1+size*(1+textured)+(size-1)*shaded:
        return None  # Batched commands aren't single polygon packets.
    points, tints = [], []
    i = 0
    for j in range(size):
        if j == 0 or shaded:
            rgb = packet[i]
            i += 1
        xy = packet[i]
        i += 1+textured
        points.append((signed(xy)+dx,signed(xy >> 16)+dy))
        tints.append(tuple(((rgb >> shift) & 255)/255 for shift in (0,8,16)))
    return points, tints


def draw_list(words, head, dx, dy):
    # An empty DMA tag marks a bucket; its nonempty tags must link back to
    # the preceding table entry. Validate the entire list before using it.
    address = head
    visited = set()
    polys = []
    buckets = 0
    while address != END:
        if (address % 4 or not 0 < address < len(words)*4 or address in visited
                or len(visited) >= MAX_PACKETS):
            raise ValueError('invalid, cyclic or excessive PS1 DMA chain')
        visited.add(address)
        i = address//4
        tag = words[i]
        n = tag >> 24
        if i+1+n > len(words):
            raise ValueError('truncated PS1 drawing packet')
        if n == 0:
            if address != head-4*buckets or buckets >= MAX_BUCKETS:
                raise ValueError('unsupported PS1 ordering table')
            buckets += 1
        else:
            face = polygon(words[i+1:i+1+n],dx,dy)
            if face:
                polys.append((buckets,face))
                if len(polys) > MAX_POLYGONS:
                    raise ValueError('too many PS1 polygons')
        address = tag & END
    if buckets < 8:
        raise ValueError('no intact reverse PS1 ordering table')
    return buckets, [(buckets-i,face) for i,face in polys]


def clipped_vertices(faces, w, h):
    # Flood from offscreen vertices, dropping whole islands rather than
    # introducing artificial cuts through connected geometry at the border.
    links = defaultdict(set)
    for face in faces:
        for point in face:
            links[point].update(face)
    outside = {(x,y) for x,y in links if not (0 <= x <= w and 0 <= y <= h)}
    pending = list(outside)
    while pending:
        for point in links[pending.pop()]:
            if point not in outside:
                outside.add(point)
                pending.append(point)
    return outside


def mesh(band, w, h, focal, unit, in_frame):
    # GP0 has no vertex Z. Treat the sort key as a per-face depth estimate,
    # and share the median depth at matching screen coordinates to avoid cracks.
    depths = defaultdict(list)
    faces, colors, seen = [], [], set()
    for depth, (points, tints) in band:
        for indices in [(0,1,2),(2,1,3)] if len(points)==4 else [(0,1,2)]:
            a,b,c = (points[i] for i in indices)
            area = (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
            key = tuple(sorted((a,b,c)))
            if not area or key in seen:
                continue
            seen.add(key)
            if area > 0:
                indices = indices[::-1]
            face = [points[i] for i in indices]
            faces.append(face)
            colors.extend(tints[i] for i in indices)
            for point in face:
                depths[point].append(depth+1)
    if in_frame:
        outside = clipped_vertices(faces,w,h)
        colors = [c for i,c in enumerate(colors) if faces[i//3][0] not in outside]
        faces = [f for f in faces if f[0] not in outside]
        for point in outside:
            del depths[point]
    if not faces:
        return None
    ids, vertices = {}, []
    for (x,y), values in depths.items():
        ids[x,y] = len(vertices)
        distance = median(values)*unit
        vertices.append(((x-w/2)*distance/focal,distance,(h/2-y)*distance*w/(focal*h*4/3)))
    center = [(min(axis)+max(axis))/2 for axis in zip(*vertices)]
    lo, hi = band[0][0],band[-1][0]
    return dict(name=f'PS1_view_{lo}_{hi}',location=center,colors=colors,
                vertices=[[v[i]-center[i] for i in range(3)] for v in vertices],
                faces=[[ids[p] for p in face] for face in faces])


def reconstruct(ram, registers, bounds, in_frame):
    words = array('I')
    words.frombytes(ram)
    if sys.byteorder != 'little':
        words.byteswap()
    count,polygons,w,h = display(words,registers)
    low,high = bounds or (0,count-1)
    if not 0 <= low <= high < count:
        raise ValueError(f'expected ordered --buckets within 0..{count-1}')
    selected = sorted((p for p in polygons if low <= p[0] <= high),key=lambda p:p[0])
    if not selected:
        raise ValueError('no supported polygons in this PS1 draw range')
    # Keep separated depth bands independently editable. These are groups of
    # visible surfaces, not the game's original object identifiers.
    bands = []
    previous = None
    for item in selected:
        if previous is None or item[0]-previous > max(3,previous/8):
            bands.append([])
        bands[-1].append(item)
        previous = item[0]
    focal = registers.get(b'H') or w
    unit = 4/median([d+1 for d,_ in selected])
    objects = [obj for band in bands if (obj := mesh(band,w,h,focal,unit,in_frame))]
    if not objects:
        raise ValueError('PS1 polygons have no visible area')
    return objects, dict(framebuffer=[w,h],bucket_count=count,buckets=[low,high],view={'focal_ratio':focal/w},
                         depth='estimated from draw order',polygon_packets=len(selected))
