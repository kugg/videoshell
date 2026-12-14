"""Exercise the full local save CLI with original inputs, including binary boundaries."""
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/'bin/videoshell'
BLENDER = shutil.which('blender') or shutil.which('/Applications/Blender.app/Contents/MacOS/Blender')


def archive(files):
    def header(mode, name, size=0):
        return struct.pack('<H2xI56x448s',mode,size,name.encode())
    data = header(0x8427,'Garden',len(files)+2) + header(0x8427,'.') + header(0x8427,'..')
    for name, blob in files:
        data += header(0x8497,name,len(blob)) + blob + b'\xff'*(-len(blob)%1024)
    return data


class Saves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='vs saves Ω ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)/'original'
        sp.run([sys.executable,'-I','-B',ROOT/'examples/save_demo.py',self.work],check=True)
        self.garden = self.work/'garden'

    def invoke(self, *args, error=None):
        result = sp.run([CLI,'save',*args],cwd=self.work,capture_output=True,text=True,timeout=140)
        self.assertNotIn('Traceback',result.stderr)
        self.assertFalse(list(self.work.glob('.videoshell-*')))
        if error is not None:
            self.assertNotEqual(result.returncode,0)
            self.assertIn(error,result.stderr)
            return
        self.assertEqual(result.returncode,0,result.stderr)
        if args[0] == 'inspect':
            return json.loads(result.stdout)
        dest = Path(result.stdout.strip())
        recipe = json.loads(dest.with_name(dest.name+'.vs.json').read_text())
        self.assertEqual(recipe['output_sha256'],sha256(dest.read_bytes()).hexdigest())
        self.assertTrue(recipe['round_trip'])
        return recipe

    def test_ps1_single_save_and_smallest_relief(self):
        sc = bytearray(8192)
        sc[:4] = b'SC\x12\1'
        struct.pack_into('<H',sc,98,0x8000)  # opaque black at index 1
        sc[128], sc[256] = 0x10,0x11
        header = struct.pack('<IIH118x',0x51,len(sc),0xffff)
        (self.work/'black.mcs').write_bytes(header+sc)
        report = self.invoke('inspect','black.mcs')
        self.assertEqual(report['container'],'ps1-mcs')
        # Two adjacent voxels have no hidden interior faces.
        self.assertEqual([o['triangles'] for o in report['objects']],[12,20])

    def test_ps1_card_choice_noncontiguous_level_and_cycle(self):
        data = bytearray(131072)
        data[:2] = b'MC'
        for i,state,length,link in [(1,81,16384,3),(2,81,8192,65535),(4,83,0,65535)]:
            struct.pack_into('<IIH',data,i*128,state,length,link)
        data[8192:16384] = (self.work/'kite.sav').read_bytes()
        data[16384:24576] = data[8192:16384]
        level = (self.garden/'level.dat').read_bytes()
        data[32768:32768+len(level)] = level
        card = self.work/'world.mcr'
        card.write_bytes(data)
        self.assertEqual(self.invoke('inspect',card)['slots'],[1,2])
        self.invoke('auto',card,'-o','bad.blend',error='--slot')
        self.invoke('inspect',card,'--slot','4',error='no live')
        layout = self.work/'ps1.json'
        layout.write_text('{"magic":"PLOT","offset":8192,"models":{"1":"pavilion.obj"},"units":100}')
        report = self.invoke('inspect',card,'--slot','1','--layout',layout)
        self.assertEqual(report['objects'][0]['location'],[-2,0,0])
        struct.pack_into('<H',data,128+8,0)
        card.write_bytes(data)
        self.invoke('inspect',card,'--slot','1',error='block chain')

    def test_psu_padded_entries_compressed_texture_and_deduplication(self):
        model = bytearray((self.garden/'gem.icn').read_bytes()[:-32768])
        struct.pack_into('<I',model,8,15)
        encoded = struct.pack('<hHHhH',-2,31,255,16382,0x7fff)
        model += struct.pack('<I',len(encoded))+encoded
        index = (self.garden/'icon.sys').read_bytes()
        save = self.work/'garden.psu'
        save.write_bytes(archive([('icon.sys',index),('gem.icn',model)]))
        report = self.invoke('inspect',save)
        self.assertEqual(report['objects'],self.invoke('inspect','garden/icon.sys')['objects'])
        self.assertEqual(len(report['objects']),1)
        self.assertEqual(report['objects'][0]['triangles'],8)
        self.assertEqual(report['objects'][0]['morphs'],1)
        struct.pack_into('<h',model,len(model)-4,16383)
        save.write_bytes(archive([('icon.sys',index),('gem.icn',model)]))
        self.invoke('inspect',save,error='texture run')
        save.write_bytes(save.read_bytes()[:-1])
        self.invoke('inspect',save,error='truncated PSU')

    def test_catalog_matches_once_and_preserves_state(self):
        catalog = self.work/'more.json'
        profile = json.loads((self.work/'layout.json').read_text())
        catalog.write_text(json.dumps(dict(profile,magic='DIFFERENT')))
        report = self.invoke('inspect','garden','--layout','.')
        self.assertEqual(report['layout'],'layout.json')
        self.assertAlmostEqual(report['objects'][1]['yaw'],math.pi/4)
        self.assertEqual(report['objects'][2]['location'],[2,0,0])
        catalog.write_text(json.dumps(profile))
        self.invoke('inspect','garden','--layout','.',error='multiple layouts')
        self.invoke('inspect','kite.sav','--layout','.',error='no layout signature')

    def test_rejects_bad_inputs_before_export(self):
        layout = self.work/'layout.json'
        spec = json.loads(layout.read_text())
        for changes, error in [({'offset':-1},'integer'),({'stride':float('inf')},'integer'),
                               ({'start':30},'truncated table'),({'script':'anything'},'known keys'),
                               ({'member':'../bad'},'filename'),({'models':{'1':'/tmp/bad.obj'}},'filename')]:
            layout.write_text(json.dumps(dict(spec,**changes)))
            self.invoke('auto','garden','--layout',layout,'-o','bad.glb',error=error)
        layout.write_text(json.dumps(spec))
        obj = self.work/'pavilion.obj'
        obj.write_text('v 0 0 0\nf 1 2 3\n')
        self.invoke('inspect','garden','--layout',layout,error='OBJ face')
        obj.write_text('v 0 nan 0\n')
        self.invoke('inspect','garden','--layout',layout,error='OBJ position')
        obj.unlink()
        obj.symlink_to(self.work/'kite.sav')
        self.invoke('inspect','garden','--layout',layout,error='regular file')
        (self.garden/'gem.icn').write_bytes(b'\0'*40)
        self.invoke('auto','garden','-o','bad.glb',error='model header')
        with (self.work/'big.sav').open('wb') as f:
            f.truncate(16*1024**2+1)
        self.invoke('inspect','big.sav',error='oversized')
        self.assertFalse(list(self.work.glob('bad.glb*')))

    def test_does_not_replace_outputs(self):
        for path in ('scene.blend.vs.json','taken.glb'):
            (self.work/path).write_text('keep')
            self.invoke('auto','garden','-o',path.removesuffix('.vs.json'),error='already exists')
            self.assertEqual((self.work/path).read_text(),'keep')
        self.assertFalse((self.work/'scene.blend').exists())

    @unittest.skipUnless(BLENDER,'Blender is optional')
    def test_verified_exports(self):
        original = (self.garden/'gem.icn').read_bytes()
        self.invoke('auto','garden','-o','gem.glb')
        binary = (self.work/'gem.glb').read_bytes()
        magic,version,length,size,kind = struct.unpack_from('<4sIII4s',binary)
        self.assertEqual((magic,version,length,kind),(b'glTF',2,len(binary),b'JSON'))
        doc = json.loads(binary[20:20+size])
        self.assertIn('bufferView',doc['images'][0])
        self.assertEqual(len(doc['meshes'][0]['primitives'][0]['targets']),1)
        recipe = self.invoke('auto','garden','--layout','layout.json','-o','my level.blend')
        self.assertEqual(len(recipe['objects']),3)
        self.assertEqual((self.garden/'gem.icn').read_bytes(),original)
        self.assertEqual(self.invoke('auto','kite.sav','-o','kite.glb')['adapter'],'sprite-relief')
