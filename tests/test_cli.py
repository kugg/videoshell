"""Exercise the executable and real codecs in a fresh directory for each case."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/'bin/videoshell'
FF = ['ffmpeg','-nostdin','-v','error','-n']


class Workflows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='vs test Ω ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work/'sample 🎛 01.mp4'

    def invoke(self, *args, success=True):
        result = sp.run([CLI, *args], cwd=self.work, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertFalse(list(self.work.glob('.videoshell-*')))
        return result.stdout

    def clip(self):
        sp.run(FF+['-f','lavfi','-i','testsrc2=s=96x64:r=12:d=3','-c:v','libx264',self.source], check=True)
        self.original = self.source.read_bytes()

    def check_output(self, name, frames):
        result = self.work/name
        recipe = json.loads((self.work/(name+'.vs.json')).read_text())
        self.assertEqual(recipe['output_sha256'],sha256(result.read_bytes()).hexdigest())
        self.assertEqual(int(recipe['video']['nb_read_frames']), frames)
        if self.source.exists():
            self.assertEqual(self.original,self.source.read_bytes())
        self.assertFalse(any(f.suffix in ('.jpg','.flo','.rgb','.rgba') for f in self.work.rglob('*')))
        return recipe

    def test_auto_and_explicit_deepflow_agree(self):
        self.clip()
        opts = [self.source,'--duration','1','--window','2','--count','3']
        ranks = json.loads(self.invoke('loop','suggest',*opts))
        self.assertEqual(len(ranks),3)
        self.assertEqual(ranks,sorted(ranks, key=lambda x:x['score']))
        ranges = self.invoke('loop','suggest',*opts,'--format','csv')
        a,b = map(int,ranges.splitlines()[0].split(','))
        self.assertEqual([a,b],[ranks[0]['start'],ranks[0]['end']])
        self.invoke('loop','auto',*opts,'-o','auto.mp4')
        self.invoke('loop','render',self.source,'--start',str(a),'--end',str(b),
                    '--window','2','-o','manual.mp4')
        for name in ('auto.mp4','manual.mp4'):
            rec = self.check_output(name,b-a)
            self.assertEqual((rec['start'],rec['end']),(a,b))
        def decode(file):
            return sp.check_output(FF+['-i',self.work/file,'-f','rawvideo','-pix_fmt','gray','pipe:1'])
        self.assertEqual(decode('auto.mp4'), decode('manual.mp4'))

    def test_motion_methods(self):
        self.clip()
        for method in ('blend','farneback'):
            self.invoke('loop','render',self.source,'--start','8','--end','26','--window','3',
                        '--method',method,'-o',method+'.mp4')
            self.check_output(method+'.mp4',18)

    def test_loop_with_exactly_one_window_on_each_side(self):
        # Six frames at 10 fps, plus one frame of context at each end.
        sp.run(FF+['-f','lavfi','-i','testsrc2=s=96x64:r=10','-frames:v','8',
                   '-c:v','libx264',self.work/'short.mp4'],check=True)
        opts = ['short.mp4','--duration','0.6','--window','1']
        self.assertEqual(self.invoke('loop','suggest',*opts,'--format','csv'), '1,7\n')
        self.invoke('loop','auto',*opts,'--method','blend','-o','six.mp4')
        self.check_output('six.mp4',6)

    def test_short_input_cannot_publish(self):
        self.clip()
        self.invoke('loop','render',self.source,'--start','4','--end','100','--window','2',
                    '-o','bad.mp4',success=False)
        self.invoke('loop','suggest',self.source,'--duration','10',success=False)
        self.assertEqual(list(self.work.iterdir()), [self.source])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_refuses_overwrite_including_sidecar_or_dangling_link(self):
        self.clip()
        target = self.work/'taken.mp4'
        target.symlink_to(self.work/'uncreated')
        (self.work/'new.mp4.vs.json').write_text('keep')
        for dest in (self.source, target, 'new.mp4'):
            self.invoke('encode',self.source,'-o',dest,success=False)
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertTrue(target.is_symlink())
        self.assertFalse((self.work/'uncreated').exists())
        self.assertFalse((self.work/'new.mp4').exists())
        self.assertEqual((self.work/'new.mp4.vs.json').read_text(),'keep')

    def test_stutter_includes_last_partial_block(self):
        self.clip()
        self.invoke('effect','stutter',self.source,'--frames','5','--repeat','3','-o','stutter.mp4')
        self.check_output('stutter.mp4',108)

    def test_pal_encoding(self):
        self.clip()
        self.invoke('encode',self.source,'--preset','p10-pal','-o','pal.avi')
        video = self.check_output('pal.avi',75)['video']
        self.assertEqual((video['width'],video['height'],video['codec_name']),(640,480,'mjpeg'))

    def test_cut_has_measurable_timestamp(self):
        graph = 'color=black:s=96x64:r=12:d=1[a];color=white:s=96x64:r=12:d=1[b];[a][b]concat=n=2:v=1:a=0'
        sp.run(FF+['-f','lavfi','-i',graph,'-c:v','libx264',self.source],check=True)
        cuts = json.loads(self.invoke('scenes',self.source))
        self.assertEqual(len(cuts),1)
        self.assertAlmostEqual(cuts[0]['seconds'],1.)

    def test_palette_and_bad_title(self):
        palette = self.invoke('povray','palette','--colors','#000000,FF0000,#FFFFFF')
        self.assertIn('[0.500000 color rgb <1.000000,0.000000,0.000000>]',palette)
        self.invoke('povray','palette','--colors','not a color',success=False)
        self.invoke('povray','text','bad"title','-o','title.mp4',success=False)
        self.assertFalse(list(self.work.iterdir()))

    @unittest.skipUnless(shutil.which('povray'), 'optional POV-Ray unavailable')
    def test_raytracer_text_and_scene(self):
        for mode, source in [('text','Demo 42'),('render',ROOT/'examples/orbit.pov')]:
            self.invoke('povray',mode,source,'--duration','1','--fps','3','--size','128x96','-o',mode+'.mp4')
            self.check_output(mode+'.mp4',3)
            raw = sp.check_output(FF+['-i',self.work/(mode+'.mp4'),'-pix_fmt','gray','-f','rawvideo','pipe:1'])
            self.assertGreater(max(raw)-min(raw),30)
            self.assertNotEqual(raw[:128*96],raw[128*96:2*128*96])

    @unittest.skipUnless(sys.platform == 'darwin','CGL requires macOS')
    def test_alpha_channels_dither_and_composition(self):
        self.clip()
        for mode, file in [('render','relay.frag'),('logo','notch.svg')]:
            self.invoke('shader',mode,ROOT/'examples'/file,'--size','96x64','--fps','12','--duration','1',
                        '-o',mode+'.mov')
            self.check_output(mode+'.mov',12)
            alpha = sp.check_output(FF+['-i',self.work/(mode+'.mov'),'-vf','alphaextract','-frames:v','1',
                                        '-pix_fmt','gray','-f','rawvideo','pipe:1'])
            self.assertLess(min(alpha),32)
            self.assertGreater(max(alpha),220)
        self.invoke('compose','overlay',self.source,'render.mov','--fps','12','-o','mixed.mp4')
        self.check_output('mixed.mp4',36)
        self.invoke('shader','dither','mixed.mp4','-o','dither.mp4')
        self.check_output('dither.mp4',36)

    @unittest.skipUnless(sys.platform == 'darwin','CGL requires macOS')
    def test_mp4_shader_flattens_alpha_over_black(self):
        # White stripes with zero, half and full opacity, respectively.
        (self.work/'stripes.frag').write_text('''#version 330 core
out vec4 color;
void main() { color = vec4(1., 1., 1., floor(gl_FragCoord.x / 32.) * 0.5); }
''')
        self.invoke('shader','render','stripes.frag','--size','96x64','--fps','1',
                    '--duration','1','-o','stripes.mp4')
        self.check_output('stripes.mp4',1)
        gray = sp.check_output(FF+['-i',self.work/'stripes.mp4','-pix_fmt','gray','-f','rawvideo','pipe:1'])
        for x, expected in [(16,0),(48,128),(80,255)]:
            self.assertAlmostEqual(gray[32*96+x],expected,delta=5)

    @unittest.skipUnless(sys.platform == 'darwin','CGL requires macOS')
    def test_invalid_shader_cannot_publish(self):
        (self.work/'bad.frag').write_text('bad GLSL')
        self.invoke('shader','render','bad.frag','-o','failed.mp4',success=False)
        self.assertEqual(list(self.work.iterdir()),[self.work/'bad.frag'])
