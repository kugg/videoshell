"""Read individual save files. Never unpack archive entries to disk."""
from hashlib import sha256
import os
import re
import stat
import struct

from media import source_stamp

BLOCK = 8192
MAX_SAVE = 16 * 1024**2


def member(name):
    # Only references *inside* a save or layout are relative to its directory.
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_. +()-]{0,62}', name):
        raise ValueError('expected a plain save or model filename')
    return name


class Inputs:
    def __init__(self):
        self.stamps = {}
        self.hashes = {}
        self.remaining = 32 * 1024**2

    def read(self, path, limit=MAX_SAVE):
        limit = min(limit, self.remaining)
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError('expected a regular file, not a link or device')
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise ValueError('invalid or oversized save input')
            data = f.read(info.st_size + 1)
        stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if len(data) != info.st_size or self.stamps.setdefault(path, stamp) != stamp:
            raise ValueError('input changed while reading')
        self.remaining -= len(data)
        self.hashes[path] = sha256(data).hexdigest()
        return data

    def check(self):
        if any(path.is_symlink() or source_stamp(path) != stamp for path, stamp in self.stamps.items()):
            raise ValueError('save input changed during processing')


class ChooseSlot(ValueError):
    def __init__(self, slots):
        self.slots = slots
        super().__init__(f'multiple PS1 saves: choose --slot from {slots}')


def card(data, slot):
    if len(data) != 16*BLOCK:
        raise ValueError('expected a 128 KiB PS1 card')
    entries = [struct.unpack_from('<IIH', data, i*128) for i in range(16)]
    starts = [i for i in range(1,16) if entries[i][0] == 0x51]
    if slot is None and len(starts) > 1:
        raise ChooseSlot(starts)
    if not starts or (slot is not None and slot not in starts):
        raise ValueError(f'no live PS1 save at that slot; available first blocks: {starts}')
    first = i = slot or starts[0]
    length = entries[first][1]
    blocks = []
    seen = set()
    while True:
        if not 1 <= i <= 15 or i in seen:
            raise ValueError('invalid PS1 block chain')
        seen.add(i)
        state, _, link = entries[i]
        if i != first and state != (0x53 if link == 0xffff else 0x52):
            raise ValueError('unexpected PS1 block state')
        blocks.append(data[i*BLOCK:(i+1)*BLOCK])
        if link == 0xffff:
            break
        i = link+1
    if length != len(blocks)*BLOCK:
        raise ValueError('PS1 directory length disagrees with block chain')
    return first, b''.join(blocks)


def psu(data):
    # EMS: the root count includes the two directory entries, not the root.
    def entry(offset):
        if offset+512 > len(data):
            raise ValueError('truncated PSU directory')
        mode, size = struct.unpack_from('<H2xI', data, offset)
        name = data[offset+64:offset+96].split(b'\0',1)[0].decode('ascii')
        return mode, size, name

    mode, count, _ = entry(0)
    if not mode & 0x20 or not 3 <= count <= 258:
        raise ValueError('invalid PSU directory')
    files = {}
    pos = 512
    for index in range(count):
        mode, size, name = entry(pos)
        pos += 512
        if index < 2:
            if not mode & 0x20 or name != ('.','..')[index]:
                raise ValueError('missing PSU directory entries')
            continue
        name = member(name).lower()
        padded = (size+1023)//1024*1024
        if mode & 0x30 != 0x10 or name in files or pos+padded > len(data):
            raise ValueError('invalid, duplicate or truncated PSU member')
        files[name] = data[pos:pos+size]
        pos += padded
    if pos != len(data):
        raise ValueError('unexpected trailing PSU data')
    return files


def load(args, inputs):
    """Return format, PS1 slot, and a bounded reader for the chosen save."""
    path = args.source
    if path.is_symlink():
        raise ValueError('use a save file or directory, not a symlink')
    if path.is_dir() or path.name.lower() == 'icon.sys':
        if args.slot is not None:
            raise ValueError('--slot requires a PS1 card')
        folder = path if path.is_dir() else path.parent
        index = folder/'icon.sys' if path.is_dir() else path
        def read(name):
            return inputs.read(index if name == 'icon.sys' else folder/member(name))
        return 'ps2-folder', None, read

    data = inputs.read(path)
    kind, slot = 'ps1-sc', None
    if data.startswith(b'MC'):
        slot, data = card(data, args.slot)
        kind = 'ps1-card'
    elif args.slot is not None:
        raise ValueError('--slot requires a PS1 card')
    elif data.startswith(b'Sony PS2 Memory Card Format'):
        raise ValueError('export one PS2 save as .psu or a folder first')
    elif data[128:130] == b'SC' and len(data) % BLOCK == 128:
        if struct.unpack_from('<I',data,4)[0] != len(data)-128:
            raise ValueError('invalid MCS file size')
        kind, data = 'ps1-mcs', data[128:]
    elif not data.startswith(b'SC') and (path.suffix.lower() == '.psu' or data[576:578] == b'.\0'):
        members = psu(data)
        def read(name):
            if member(name).lower() not in members:
                raise FileNotFoundError('referenced file missing from PSU')
            return members[name.lower()]
        return 'ps2-psu', None, read
    if not data.startswith(b'SC') or not BLOCK <= len(data) <= 15*BLOCK or len(data) % BLOCK:
        raise ValueError('expected a PS1 SC/MCS save, raw PS1 card, PS2 folder or EMS .psu')
    return kind, slot, lambda _: data
