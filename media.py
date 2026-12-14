"""Local media I/O, bounded pipelines, and no-clobber publication."""
from contextlib import contextmanager, suppress
from fractions import Fraction
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import stat
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parent
MAX_PIXELS = 16777216
FF = ['ffmpeg', '-hide_banner', '-nostdin', '-loglevel', 'error', '-xerror', '-n']
H264 = ['-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']
PRORES = ['-c:v', 'prores_ks', '-profile:v', '4', '-alpha_bits', '16', '-pix_fmt', 'yuva444p10le']


def input_args(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('expected a local file')
    # Limit decoder allocations even during the first probe or frame count.
    return ['-protocol_whitelist', 'file', '-max_pixels', str(MAX_PIXELS), '-i', str(path)]


def probe(path, count=False):
    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
           'stream=width,height,codec_name,pix_fmt,avg_frame_rate,r_frame_rate,nb_frames,nb_read_frames',
           '-of', 'json']
    if count:
        cmd += ['-count_frames', '-err_detect', 'explode']
    result = sp.run(cmd + input_args(path), capture_output=True, check=True)
    streams = json.loads(result.stdout)['streams']
    if result.stderr or not streams:
        raise ValueError(f'no cleanly decodable video in {path.name}')
    return streams[0]


def rate(stream):
    fps = Fraction(stream['avg_frame_rate'])
    if not 0 < fps <= 240:
        raise ValueError('unsupported frame rate')
    return fps


def size(text):
    w, h = map(int, text.lower().split('x'))
    if not (16 <= w <= 8192 and 16 <= h <= 8192 and w*h <= MAX_PIXELS and not (w%2 or h%2)):
        raise ValueError('use even dimensions, at least 16 and at most 16 megapixels')
    return w, h


def sha(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def source_stamp(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('expected a local file')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@contextmanager
def output(args, suffixes, *, sources=(), video=True):
    """Use a same-volume private stage. Only publish complete, decoded results."""
    dest = args.output.absolute()
    sidecar = dest.with_name(dest.name + '.vs.json')
    if dest.suffix.lower() not in suffixes:
        raise ValueError('expected output extension: ' + ', '.join(suffixes))
    for path in (dest, sidecar):
        if os.path.lexists(path):
            raise FileExistsError(f'already exists: {path.name}')
    sources = [Path(p) for p in sources]
    before = [source_stamp(p) for p in sources]
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.videoshell-') as tmp:
        staged = Path(tmp) / ('result' + dest.suffix.lower())
        details = {}
        yield staged, details
        if video:
            info = probe(staged, count=True)
            actual = int(info.get('nb_read_frames', '0'))
            if not actual or actual != details.get('expected_frames', actual):
                raise ValueError(f'unexpected number of decoded frames ({actual})')
            if details.get('alpha') and not info['pix_fmt'].startswith('yuva'):
                raise ValueError('missing alpha channel')
            details['video'] = info
        # Bounded importers can fingerprint the bytes they actually parsed.
        if 'sources' not in details:
            details['sources'] = [{'name': p.name, 'sha256': sha(p)} for p in sources]
        if before != [source_stamp(p) for p in sources]:
            raise ValueError('source changed during render')
        details['settings'] = {k: v for k,v in vars(args).items()
                               if isinstance(v, (int,float,str,bool)) and k != 'text'}
        details['output_sha256'] = sha(staged)
        details['python'] = platform.python_version()
        if video:
            details['ffmpeg'] = sp.check_output(['ffmpeg','-version'], text=True).splitlines()[0]
        if args.command in ('loop', 'shader'):
            helper = ROOT/'build'/('vs-flow' if args.command == 'loop' else 'vs-gl')
            details['helper_sha256'] = sha(helper)
        details['schema'] = 1
        recipe = Path(tmp) / 'recipe.json'
        recipe.write_text(json.dumps(details, indent=2, sort_keys=True) + '\n')
        # link(2) fails atomically on existing destinations, including symlinks.
        os.link(staged, dest)
        try:
            os.link(recipe, sidecar)
        except OSError as exc:
            raise RuntimeError(f'output saved; could not publish recipe for {dest.name}') from exc
    print(dest)


@contextmanager
def process(cmd, **kwargs):
    """Terminate siblings on pipeline failure. Never accept partial decoder output."""
    child = sp.Popen(cmd, **kwargs)
    try:
        yield child
        if child.stdin:
            child.stdin.close()
        if child.wait():
            raise RuntimeError(f'{Path(cmd[0]).name} failed ({child.returncode})')
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        if child.stdout:
            child.stdout.close()
        if child.stdin and not child.stdin.closed:
            # A flush to a killed child must not hide the original error.
            with suppress(BrokenPipeError):
                child.stdin.close()


def raw_input(w, h, fps, fmt):
    return ['-f', 'rawvideo', '-pix_fmt', fmt, '-s:v', f'{w}x{h}', '-framerate', str(fps), '-i', 'pipe:0']


def emit(records, fmt, columns):
    if fmt == 'csv':
        for r in records:
            print(','.join(str(r[key]) for key in columns))
    else:
        print(json.dumps(records, indent=2))
