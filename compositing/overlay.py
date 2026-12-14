from fractions import Fraction
import math
import subprocess as sp

from media import FF, H264, input_args, output, probe, rate


def timing(path):
    stream = probe(path, count=True)
    return int(stream['nb_read_frames']) / rate(stream)


def run(args):
    base, top = timing(args.background), timing(args.overlay)
    period = Fraction(math.lcm(base.numerator, top.numerator), math.gcd(base.denominator,top.denominator))
    duration = args.duration or period
    if not 0 < duration <= 600:
        raise ValueError('combined period exceeds 10 minutes; specify --duration in seconds')
    n = round(duration*args.fps)
    filters = (f'[0:v]setpts=PTS-STARTPTS,fps={args.fps}[bg];'
               f'[1:v]setpts=PTS-STARTPTS,fps={args.fps}[fg];'
               '[bg][fg]overlay=(W-w)/2:(H-h)/2:format=auto[v]')
    with output(args, ('.mp4',), sources=[args.background, args.overlay]) as (dest, details):
        details.update(expected_frames=n, common_period=str(period))
        cmd = FF + ['-stream_loop','-1'] + input_args(args.background) + ['-stream_loop','-1'] + input_args(args.overlay)
        cmd += ['-filter_complex',filters,'-map','[v]','-map','0:a:0?', '-c:a','aac',
                '-t',str(float(n/args.fps)), '-frames:v', str(n)]
        sp.run(cmd + H264 + [str(dest)], check=True)
