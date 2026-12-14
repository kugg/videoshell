"""Exercise the external-input HD120 builder and its no-clobber output."""

import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'bin/videoshell'
sys.path.insert(0, str(ROOT))
from brightsign.brs_data import compile_brs


class BrightSignBuild(unittest.TestCase):
    def test_bad_layout_does_not_compile(self):
        engine = 'Sub Main()\n    a = BuildPacks() : b = BuildPlans()\nEnd Sub\n'
        content = {'tickets': [self.ticket(n) for n in range(1, 5)]}
        with self.assertRaisesRegex(ValueError, 'permutation'):
            compile_brs(engine, content, {'layouts': [[[1], [2], [3], [3]]]} )

    @staticmethod
    def ticket(number):
        return {'id': number, 'title': f'Ticket {number}', 'question': 'Go or no?',
                'yes': {'company_value_delta_millions': 10, 'outcome': 'Gain'},
                'no': {'company_value_delta_millions': -10, 'outcome': 'Loss'}}

    @unittest.skipUnless(shutil.which('rsvg-convert') and shutil.which('ffmpeg'),
                         'HD120 raster and video tools unavailable')
    def test_archive_has_complete_sd_root_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory(prefix='vs hd120 test ') as folder:
            work = Path(folder)
            engine = work / 'engine.brs'
            engine.write_text('Sub Main()\n    a = BuildPacks() : b = BuildPlans()\nEnd Sub\n')
            content = work / 'content.json'
            tickets = [self.ticket(n) for n in range(1, 5)]
            tickets[0].update(power_question=True, title='Round\r\n"A"')
            content.write_text(json.dumps({'tickets': tickets}))
            plans = work / 'plans.json'
            plans.write_text(json.dumps({'layouts': [[[1], [2], [3], [4]]]}))
            logo = work / 'logo.png'
            logo.write_bytes(sp.check_output(['rsvg-convert', '-f', 'png'], input=(
                '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">'
                '<rect width="8" height="8" fill="white"/></svg>').encode()))
            video = work / 'background.mp4'
            sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                    'color=c=black:s=64x64:r=10:d=0.5', '-c:v', 'libx264',
                    video], check=True)
            archive = work / 'card.zip'
            command = [str(CLI), 'brightsign', 'hd120-game', '--engine', str(engine),
                       '--content', str(content), '--plans', str(plans), '--logo',
                       str(logo), '--background', str(video), '-o', str(archive)]
            result = sp.run(command, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            with ZipFile(archive) as package:
                names = set(package.namelist())
                self.assertTrue({'autorun.brs', 'logo.png', 'cityscape.mp4',
                                 'fx/gain-panel.png', 'fx/loss-panel.png',
                                 'fx/amount_p10.png', 'fx/amount_n10.png',
                                 'fx/amount_p160.png', 'fx/amount_n160.png'} <= names)
                script = package.read('autorun.brs').decode()
                self.assertIn('Function BuildPlans()', script)
                self.assertIn('t.title = "Round ""A"""', script)
                self.assertEqual(package.read('logo.png'), logo.read_bytes())
                self.assertEqual(package.read('cityscape.mp4'), video.read_bytes())
                self.assertIsNone(package.testzip())
            before = archive.read_bytes()
            result = sp.run(command, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('already exists', result.stderr)
            self.assertEqual(archive.read_bytes(), before)
            self.assertFalse(list(work.glob('.videoshell-hd120-*')))


if __name__ == '__main__':
    unittest.main()
