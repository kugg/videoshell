"""Read one OpenEmu/Mednafen PS1 snapshot, without launching OpenEmu."""
from pathlib import Path
import struct
import zlib

from .containers import MAX_SAVE


def quicksave(game):
    if not game or game in ('.','..') or '/' in game or not game.isprintable():
        raise ValueError('use one OpenEmu game folder name, or pass a .oesavestate path')
    folder = Path.home()/'Library/Application Support/OpenEmu/Save States/PlayStation'/game
    if folder.is_symlink():
        raise ValueError('pass the actual .oesavestate path instead of a linked folder')
    return folder/'Quick Save State.oesavestate'


def unpack(data):
    if data.startswith(b'\x1f\x8b'):
        decoder = zlib.decompressobj(wbits=31)
        try:
            data = decoder.decompress(data, MAX_SAVE+1)
        except zlib.error as exc:
            raise ValueError('corrupt Mednafen gzip stream') from exc
        if len(data) > MAX_SAVE or not decoder.eof or decoder.unused_data:
            raise ValueError('oversized, incomplete or trailing Mednafen gzip data')
    if len(data) < 32 or not data.startswith(b'MDFNSVST'):
        raise ValueError('expected a Mednafen MDFNSVST save state')
    version, size, w, h = struct.unpack_from('<4I',data,16)
    # Little-endian states only. The high bit of size flags a big-endian writer.
    start = 32 + 3*w*h
    if not version or size != len(data) or start >= size or max(w,h) > 4096:
        raise ValueError('invalid Mednafen state length, version or preview')
    return memoryview(data)[start:]


def fields(data):
    # Mednafen state.cpp: fixed-size section names, byte-counted field names.
    sections = set()
    pos = count = 0
    while pos < len(data):
        if pos+36 > len(data) or len(sections) >= 256:
            raise ValueError('truncated or excessive Mednafen sections')
        raw, length = struct.unpack_from('<32sI',data,pos)
        section = raw.partition(b'\0')[0]
        pos += 36
        end = pos+length
        if not section or section in sections or end > len(data):
            raise ValueError('invalid Mednafen section')
        sections.add(section)
        names = set()
        while pos < end:
            n = data[pos]
            pos += 1
            count += 1
            if not n or pos+n+4 > end or count > 16384:
                raise ValueError('invalid or excessive Mednafen fields')
            name = bytes(data[pos:pos+n])
            size, = struct.unpack_from('<I',data,pos+n)
            pos += n+4
            if name in names or pos+size > end:
                raise ValueError('duplicate or truncated Mednafen field')
            names.add(name)
            yield section, name, data[pos:pos+size]
            pos += size


def snapshot(path, inputs, output):
    if path.is_symlink() or not path.is_dir():
        raise ValueError('expected an OpenEmu .oesavestate directory')
    if output and path.resolve() in output.resolve().parents:
        raise ValueError('choose an output outside the OpenEmu save')
    # Only use the fixed State member; no paths or metadata supplied by the bundle.
    data = unpack(inputs.read(path/'State'))
    ram = vram = None
    registers, cards = {}, {}
    ports = {f'FIOMC{i}_DT'.encode():i+1 for i in range(8)}
    for section, name, value in fields(data):
        if (section,name) == (b'MAIN',b'MainRAM.data8'):
            ram = value
        elif (section,name) == (b'GPU',b'&GPURAM[0][0]'):
            vram = value
        elif section in ports and name == b'card_data':
            if len(value) != 131072 or value[:2] != b'MC':
                raise ValueError('invalid embedded PS1 memory card')
            cards[ports[section]] = bytes(value)
        elif section == b'GPU' and name in (b'DisplayFB_XStart', b'DisplayFB_YStart'):
            if len(value) != 4:
                raise ValueError('invalid PS1 display register')
            registers[name] = int.from_bytes(value,'little')
        elif section == b'GTE' and name == b'H' and len(value) == 2:
            registers[name] = int.from_bytes(value,'little')
    if ram is None or len(ram) != 2**21 or vram is None or len(vram) != 2**20:
        raise ValueError('expected a PlayStation Mednafen snapshot with 2 MiB RAM and 1 MiB VRAM')
    return ram, registers, cards
