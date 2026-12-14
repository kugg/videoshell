"""Synthetic Mednafen snapshot with a small reverse ordering table."""
import gzip
import json
import os
from pathlib import Path
import shutil
from struct import pack, pack_into
import subprocess as sp
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1]/'bin/videoshell'


def section(name, fields):
    body = b''.join(bytes([len(key)])+key+pack('<I',len(value))+value for key,value in fields)
    return pack('<32sI',name,len(body))+body


def state(body):
    # One RGB preview pixel, then the named sections.
    return pack('<8s8x4I',b'MDFNSVST',1026001,len(body)+35,1,1)+b'rgb'+body


def scene(link=0x108, extra=b'', clip=False):
    ram = bytearray(2**21)
    # Environment pointing at bucket 15. Nonzero display origin in VRAM.
    pack_into('<4I',ram,32,0x0300013c,0xe303c000,0xe4000000 | (479<<10) | 319,0xe5078000)
    for i in range(16):
        pack_into('<I',ram,256+i*4,252+i*4 if i else 0xffffff)
    # Flat triangle at 3 and a textured Gouraud quad at 12.
    pack_into('<I',ram,0x10c,0x300)
    pack_into('<5I',ram,0x300,0x04000000 | link,0x200000ff,0xffff if clip else 10,20,10<<16)
    pack_into('<I',ram,0x130,0x400)
    pack_into('<I',ram,0x400,0x0c00012c)
    for i,xy in enumerate((0,100,100<<16,(100<<16)+100)):
        pack_into('<3I',ram,0x404+12*i,0x3c008080,xy,0)
    return state(section(b'MAIN',[(b'MainRAM.data8',ram)])+section(b'GPU',[
        (b'&GPURAM[0][0]',bytes(2**20)),(b'DisplayFB_XStart',bytes(4)),
        (b'DisplayFB_YStart',pack('<I',240))])+extra)


class OpenEmu(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bundle = self.home/'Library/Application Support/OpenEmu/Save States/PlayStation/Art Test/Quick Save State.oesavestate'
        self.bundle.mkdir(parents=True)
        self.payload = self.bundle/'State'

    def invoke(self, *args, error=None):
        result = sp.run([CLI,'save',*args],cwd=self.home,env=dict(os.environ,HOME=str(self.home)),
                        capture_output=True,text=True,timeout=140)
        self.assertNotIn('Traceback',result.stderr)
        if error:
            self.assertNotEqual(result.returncode,0)
            self.assertIn(error,result.stderr)
            self.assertFalse((self.home/'bad.blend').exists())
        else:
            self.assertEqual(result.returncode,0,result.stderr)
            if args[0]=='inspect':
                return json.loads(result.stdout)

    def test_quicksave_and_depth_selection(self):
        raw = scene()
        self.payload.write_bytes(gzip.compress(raw))
        plan = self.invoke('inspect','--openemu','Art Test')
        self.assertEqual(plan['framebuffer'],[320,240])
        self.assertEqual([o['triangles'] for o in plan['objects']],[1,2])
        self.payload.write_bytes(raw)
        selected = self.invoke('inspect',self.bundle,'--buckets','12','12')
        self.assertEqual([o['name'] for o in selected['objects']],['PS1_view_12_12'])
        self.invoke('inspect',self.bundle,'--buckets','12','16',error='within')
        self.invoke('inspect',self.bundle,'--buckets','5','6',error='no supported polygons')
        self.invoke('inspect','--openemu','../other',error='folder name')
        self.invoke('auto',self.bundle,'-o',self.bundle/'bad.blend',error='outside')
        self.assertEqual(self.payload.read_bytes(),raw)

    def test_in_frame_excludes_offscreen_islands(self):
        self.payload.write_bytes(scene(clip=True))
        plan = self.invoke('inspect',self.bundle,'--in-frame')
        self.assertEqual([o['name'] for o in plan['objects']],['PS1_view_12_12'])

    def test_embedded_card(self):
        card = bytearray(131072)
        card[:2] = b'MC'
        pack_into('<IIH',card,128,81,8192,65535)
        card[8192:8196] = b'SC\x11\x01'
        card[8192+98] = 31
        card[8192+128] = 1
        self.payload.write_bytes(scene(extra=section(b'FIOMC0_DT',[(b'card_data',card)])))
        obj = self.invoke('inspect',self.bundle,'--card','1')['objects'][0]
        self.assertEqual(obj['triangles'],12)
        self.invoke('inspect',self.bundle,'--card','2',error='no such embedded card')

    def test_rejects_malformed_and_oversized_states(self):
        compressed = gzip.compress(scene())
        for data, error in [(b'MDFNSVST','MDFNSVST'),(bytes(64),'MDFNSVST'),
                            (compressed[:-1],'gzip'),(compressed+b'junk','gzip'),
                            (gzip.compress(bytes(16*1024**2+1)),'gzip'),
                            (state(pack('<32sI',b'MAIN',0xffffffff)),'section'),
                            (state(pack('<32sI',b'A',6)+b'\1X\xff\xff\xff\xff'),'field'),
                            (state(b''.join(section(str(i).encode(),[]) for i in range(257))),'sections'),
                            (scene(link=0x300),'cyclic'),(scene(link=0x1ffffe),'invalid'),
                            (scene(link=0x200000),'invalid')]:
            self.payload.write_bytes(data)
            self.invoke('auto',self.bundle,'-o','bad.blend',error=error)
        with self.payload.open('wb') as f:
            f.truncate(20*1024**2)
        self.invoke('inspect',self.bundle,error='oversized')
        self.payload.unlink()
        self.payload.symlink_to(CLI)
        self.invoke('inspect',self.bundle,error='regular file')

    @unittest.skipUnless(shutil.which('blender') or shutil.which('/Applications/Blender.app/Contents/MacOS/Blender'),
                         'Blender is optional')
    def test_verified_blender_mesh(self):
        self.payload.write_bytes(gzip.compress(scene()))
        self.invoke('auto',self.bundle,'-o','scene.blend')
        recipe = json.loads((self.home/'scene.blend.vs.json').read_text())
        self.assertTrue(recipe['round_trip'])
        self.assertEqual(recipe['adapter'],'projected-polygons')
        self.assertEqual(len(recipe['objects']),2)
