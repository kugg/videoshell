import subprocess as sp

from media import FF, H264, input_args, output, probe, rate, raw_input, process, size
from loops.pipeline import frames, read_frame


def encode(args):
    if args.preset == 'p10-pal':
        ext = '.avi'
        opts = ['-vf','fps=25,scale=640:480:out_range=full,setsar=1','-c:v','mjpeg','-q:v','3',
                '-pix_fmt','yuvj422p','-tag:v','MJPG','-g','1','-c:a','pcm_s16le','-ar','44100','-ac','2']
    else:
        ext = '.mp4'
        opts = H264 + ['-c:a','aac']
    with output(args, (ext,), sources=[args.source]) as (dest, _):
        sp.run(FF + input_args(args.source) + ['-map','0:v:0','-map','0:a:0?'] + opts + [str(dest)], check=True)


def stutter(args):
    info = probe(args.source, count=True)
    w,h = size(f"{info['width']}x{info['height']}")
    total = int(info['nb_read_frames'])
    stride = 3*w*h
    if not 1 <= args.repeat <= 32 or not 1 <= args.frames <= 256 or stride*args.frames > 256*1024**2:
        raise ValueError('use 1–32 repeats and 1–256 frames, up to 256 MiB per block')
    with output(args, ('.mp4',), sources=[args.source]) as (dest, details):
        details.update(expected_frames=total*args.repeat)
        encode = FF + raw_input(w,h,rate(info),'rgb24') + H264 + [str(dest)]
        with frames(args.source,w,h,0,total) as reader, process(encode,stdin=sp.PIPE) as writer:
            for index in range(0,total,args.frames):
                block = read_frame(reader, stride*min(total-index,args.frames))
                for _ in range(args.repeat):
                    writer.stdin.write(block)
