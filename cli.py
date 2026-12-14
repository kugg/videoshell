"""Videoshell: command-line tools for loops, shaders and procedural video."""
import argparse
import math
from pathlib import Path
import platform
import shutil
import signal
import subprocess as sp
import sys

if sys.version_info < (3, 11):
    sys.exit('Videoshell requires Python 3.11 or later')
sys.path.insert(0, str(Path(__file__).resolve().parent))

from media import ROOT
from compositing import overlay
from brightsign import build as brightsign
from encoding import pipeline as encoding
from loops import pipeline as loops
from povray import pipeline as pov
from savegame import pipeline as saves
from scene_detection import detect
from shaders import pipeline as shader


def doctor(args):
    apple = sys.platform == 'darwin' and platform.machine() == 'arm64'
    print('Python', platform.python_version(), platform.machine())
    failed = False
    checks = [('ffmpeg','-version'),('ffprobe','-version'),('cmake','--version'),
              ('povray','--version'),(ROOT/'build/vs-flow','--version')]
    if sys.platform == 'darwin':
        checks.append((ROOT/'build/vs-gl','--version'))
    for name, flag in checks:
        exe = shutil.which(str(name))
        if not exe:
            print(f'{Path(name).name}: missing')
            failed = True
            continue
        arch = ''
        if sys.platform == 'darwin':
            result = sp.run(['/usr/bin/lipo','-archs',exe],capture_output=True,text=True)
            arch = result.stdout.strip() or 'unknown'
            failed |= apple and 'arm64' not in arch
        result = sp.run([exe, flag],capture_output=True, text=True, timeout=15)
        failed |= result.returncode != 0
        lines = (result.stdout + result.stderr).splitlines()
        version = next((s for s in lines if s.startswith('POV-Ray ')), lines[0] if lines else 'no version')
        print(f'{version} [{arch or platform.machine()}] {exe}')
    if args.strict and failed:
        raise RuntimeError('missing, non-native or broken tools; see the report above')


def job_timeout(signum, frame):
    raise TimeoutError('job exceeded the 24-hour time limit')


def cli():
    root = argparse.ArgumentParser(prog='videoshell', description=__doc__)
    group = root.add_subparsers(dest='command', required=True)
    def command(parent, name, summary, fn):
        p = parent.add_parser(name, help=summary, description=summary)
        p.set_defaults(run=fn)
        return p

    def family(name, summary):
        return group.add_parser(name,help=summary).add_subparsers(dest='action',required=True)

    def destination(p, required=True):
        p.add_argument('-o','--output',type=Path,required=required,help='new output path')

    def source(p):
        p.add_argument('source',type=Path,help='local input file')

    def report(p):
        p.add_argument('--format',choices=('csv','json'),default='json')

    def timing(p):
        p.add_argument('--fps',type=int,default=30)
        p.add_argument('--size',default='1280x720',metavar='WIDTHxHEIGHT')
        p.add_argument('--duration',type=float,default=3,help='seconds')

    doctor_cmd = command(group, 'doctor','Inspect tools, versions and architectures',doctor)
    doctor_cmd.add_argument('--strict',action='store_true',help='fail on missing tools or Intel-only binaries on Apple Silicon')
    loop = family('loop','Find and render video loops')
    for name, desc in [('suggest','Rank seams by duration, image and motion'),
                       ('auto','Render just the highest-ranked loop'),
                       ('render','Render a zero-based [start, end) range')]:
        p = command(loop,name,desc,loops.run)
        source(p)
        p.add_argument('--window',type=int,help='half width of the transition in frames')
        if name == 'render':
            p.add_argument('--start',type=int,required=True)
            p.add_argument('--end',type=int,required=True)
        else:
            p.add_argument('--duration',type=float,default=5,help='target seconds')
            p.add_argument('--count',type=int,default=10)
        if name == 'suggest':
            report(p)
        else:
            p.add_argument('--method',choices=('deepflow','farneback','blend'),default='deepflow')
            destination(p)

    gl = family('shader','Render fragment shaders, moving logos and dithered videos')
    p = command(gl,'render','Render a trusted GLSL fragment shader',shader.run)
    p.add_argument('shader',type=Path)
    timing(p)
    destination(p)
    p = command(gl,'dither','Apply hue-preserving ordered dithering',shader.run)
    source(p)
    destination(p)
    p = command(gl,'logo','Extrude an SVG or transparent PNG; choose .mov to retain alpha',shader.run)
    source(p)
    timing(p)
    destination(p)

    ray = family('povray','Generate animation, titles and color maps')
    p = command(ray,'palette','Write a CustomColorMap include',pov.run)
    p.add_argument('--colors',required=True,help='comma-separated hex values; quote # characters')
    destination(p, False)
    p = command(ray,'render','Render a trusted clock-driven .pov scene',pov.run)
    source(p)
    timing(p)
    destination(p)
    p = command(ray,'text','Generate a rotating 3D title',pov.run)
    p.add_argument('text')
    p.add_argument('--font',type=Path,help='local TrueType font')
    timing(p)
    destination(p)

    effects = family('effect','Frame effects')
    p = command(effects,'stutter','Repeat consecutive blocks of frames',encoding.stutter)
    source(p)
    p.add_argument('--frames',type=int,default=5)
    p.add_argument('--repeat',type=int,default=3)
    destination(p)
    p = command(group,'encode','Encode for playback or PAL video sampling',encoding.encode)
    source(p)
    p.add_argument('--preset',choices=('h264','p10-pal'),default='h264')
    destination(p)
    p = command(group,'scenes','Print cuts as seconds and scores',detect.run)
    source(p)
    report(p)
    p.add_argument('--threshold',type=float,default=.3)
    compose = family('compose','Composite animation layers')
    p = command(compose,'overlay','Center a foreground over a repeating background',overlay.run)
    p.add_argument('background',type=Path)
    p.add_argument('overlay',type=Path)
    p.add_argument('--fps',type=int,default=60)
    p.add_argument('--duration',type=float,help='override the common period in seconds')
    destination(p)

    save = family('save','Build editable scenes from PS1 and PS2 saves')
    for action, description in [('inspect','Print the proposed objects as JSON'),
                                ('auto','Build and verify a new .blend or .glb with Blender')]:
        p = command(save,action,description,saves.run)
        src = p.add_mutually_exclusive_group(required=True)
        src.add_argument('source',type=Path,nargs='?',help='PS1 .oesavestate, save/card or PS2 folder, icon.sys or .psu')
        src.add_argument('--openemu',metavar='GAME',help='use the named PlayStation game’s OpenEmu quicksave')
        mode = p.add_mutually_exclusive_group()
        mode.add_argument('--buckets',nargs=2,type=int,metavar=('MIN','MAX'),
                          help='only reconstruct this inclusive range of PS1 draw-order buckets')
        mode.add_argument('--card',type=int,choices=range(1,9),help='read an embedded OpenEmu memory card instead')
        p.add_argument('--in-frame',action='store_true',help='keep only complete on-screen PS1 mesh islands')
        p.add_argument('--slot',type=int,help='first block of a PS1 card save (1–15)')
        p.add_argument('--layout',type=Path,help='placement JSON or catalog directory for player-built levels')
        if action == 'auto':
            destination(p)

    bs = family('brightsign','Build an SD-root archive for a legacy BrightSign player')
    p = command(bs,'hd120-game','Build an HD120 game from external engine and content',brightsign.run)
    p.add_argument('--engine',type=Path,required=True,help='BrightScript engine or existing autorun.brs')
    p.add_argument('--content',type=Path,required=True,help='ticket JSON')
    p.add_argument('--plans',type=Path,required=True,help='precomputed round-layout JSON')
    p.add_argument('--logo',type=Path,required=True,help='transparent PNG logo')
    p.add_argument('--background',type=Path,required=True,help='H.264 MP4 background')
    destination(p)

    args = root.parse_args()
    if not 1 <= getattr(args,'fps',30) <= 240:
        root.error('fps must be 1–240')
    duration = getattr(args, 'duration', None)
    if duration is not None and not (math.isfinite(duration) and 0 < duration <= 36000):
        root.error('duration must be positive, up to 36000 seconds')
    # Cover blocking pipe I/O as well as time spent waiting on renderers.
    signal.signal(signal.SIGALRM, job_timeout)
    signal.alarm(24 * 60 * 60)
    try:
        args.run(args)
    except sp.CalledProcessError as e:
        root.exit(1, f'videoshell: {Path(e.cmd[0]).name} failed ({e.returncode})\n')
    except (OSError, RuntimeError, ValueError, ZeroDivisionError, sp.TimeoutExpired) as e:
        root.exit(1, f'videoshell: {e}\n')
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    cli()
