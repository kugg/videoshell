from contextlib import ExitStack
import subprocess as sp

from media import ROOT, FF, H264, PRORES, input_args, output, probe, process, rate, raw_input, size


def run(args):
    mode = {'dither':'video', 'logo':'image', 'render':'none'}[args.action]
    shader = args.shader if mode == 'none' else ROOT/'shaders'/('turn.frag' if mode == 'image' else 'dither.frag')
    if mode == 'video':
        info = probe(args.source)
        w, h = size(f"{info['width']}x{info['height']}")
        fps = rate(info)
        if int(info.get('nb_frames', 0)) > 1000000:
            raise ValueError('unsupported frame count')
        n = int(probe(args.source, count=True).get('nb_read_frames', 0))
    else:
        w,h = size(args.size)
        fps = args.fps
        n = round(args.duration*fps)
    if not 1 <= n <= 1000000:
        raise ValueError('unsupported frame count')
    alpha = args.output.suffix.lower() == '.mov'
    sources = [shader] if mode == 'none' else [shader, args.source]
    with output(args, ('.mov','.mp4'), sources=sources) as (dest, details), ExitStack() as stack:
        details.update(expected_frames=n, alpha=alpha, fps=str(fps))
        texture = sp.DEVNULL
        if mode != 'none':
            source = args.source
            if mode == 'image' and source.suffix.lower() == '.svg':
                # Rasterize once at output resolution with the native macOS decoder.
                source = dest.parent/'logo.png'
                sp.run(['/usr/bin/sips','-s','format','png','-Z',str(max(w,h)),
                        args.source.resolve(strict=True),'--out',source], check=True, stdout=sp.DEVNULL)
            resize = f'scale={w}:{h}:force_original_aspect_ratio=decrease,format=rgba,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black@0,vflip'
            decode = FF + input_args(source) + ['-map','0:v:0','-vf',resize,
                '-fps_mode','passthrough','-frames:v',str(n if mode == 'video' else 1),'-f','rawvideo','pipe:1']
            texture = stack.enter_context(process(decode, stdout=sp.PIPE)).stdout
        cmd = [ROOT/'build/vs-gl', shader.resolve(strict=True), str(w),str(h),str(float(fps)),str(n),mode]
        gl = stack.enter_context(process(cmd, stdin=texture, stdout=sp.PIPE))
        if mode != 'none':
            texture.close()
        encode = FF + raw_input(w,h,fps,'rgba')
        if mode == 'video':
            encode += input_args(args.source) + ['-map','0:v:0','-map','1:a:0?','-c:a','aac']
        # H.264 drops alpha. Composite straight RGBA over black in RGB first.
        filters = 'vflip' if alpha else 'vflip,format=gbrap,premultiply=inplace=1'
        encode += ['-vf',filters] + (PRORES if alpha else H264) + [str(dest)]
        sp.run(encode, stdin=gl.stdout, check=True)
