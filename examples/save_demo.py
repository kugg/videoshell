"""Make original small homebrew PS1 / PS2 saves, plus an example level binding."""
import json
from pathlib import Path
from struct import pack, pack_into
import sys


def sprite():
    save = bytearray(8192)
    save[:4] = b'SC\x11\x01'
    save[4:9] = b'Kites'
    pack_into('<4H',save,96,0,0x535f,0x6327,0x7fff)
    for i in range(256):
        x,y = i%16,i//16
        if abs(2*x-15)+abs(2*y-13) <= 12:
            color = 3 if x in (7,8) else 1 + ((x<8) ^ (y<7))
            save[128+i//2] |= color << (4*(i%2))
    return bytes(save)


def crystal():
    # Six vertices, two poses, eight triangles and a two-tone striped texture.
    ring = [(2800,0,0),(0,0,2800),(-2800,0,0),(0,0,-2800)]
    data = bytearray(pack('<IIIfI',0x10000,2,7,1,24))
    for sign in (-1,1):
        for i in range(4):
            a,b = ring[i], ring[(i+1)%4]
            points = [(0,sign*4096,0),a,b] if sign == -1 else [(0,sign*4096,0),b,a]
            for (x,y,z),(u,v) in zip(points,[(2048,0),(0,4096),(4096,4096)]):
                data += pack('<4h4h4h2h4B',x,y,z,0,x,y//2,z,0,0,0,0,0,u,v,128,128,128,128)
    data += pack('<IIfII',1,30,1,0,2)
    for i in (0,1):
        data += pack('<IIffff',i,2,0,1-i,30,i)
    for row in range(128):
        data += pack('<H',0x635f if 65 <= row < 80 else 0x6f26)*128
    return bytes(data)


def make(root):
    root.mkdir(mode=0o700)
    (root/'kite.sav').write_bytes(sprite())
    folder = root/'garden'
    folder.mkdir()
    index = bytearray(964)
    index[:4] = b'PS2D'
    index[192:198] = b'Garden'
    for pos in (260,324,388):
        index[pos:pos+8] = b'gem.icn\0'
    (folder/'icon.sys').write_bytes(index)
    (folder/'gem.icn').write_bytes(crystal())
    # Three separately editable player-placed pieces, in 1/100 world units.
    level = pack('<4sH',b'PLOT',3)
    for x,y,turn in [(-200,0,0),(0,100,8192),(200,0,16384)]:
        level += pack('<HhhhH',1,x,y,0,turn)
    (folder/'level.dat').write_bytes(level)
    (root/'layout.json').write_text(json.dumps(dict(member='level.dat',magic='PLOT',
                                        units=100,models={'1':'pavilion.obj'}),indent=2))
    (root/'pavilion.obj').write_text('''v -0.75 -0.5 0
v 0.75 -0.5 0
v 0.75 0.5 0
v -0.75 0.5 0
v 0 0 1.5
f 4 3 2 1
f 1 2 5
f 2 3 5
f 3 4 5
f 4 1 5
''')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python3 examples/save_demo.py NEW_DIRECTORY')
    make(Path(sys.argv[1]))
