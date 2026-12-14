"""Generate private POV-Ray jobs; stream a PNG at a time into FFmpeg."""
from pathlib import Path
import re
import shutil
import subprocess as sp

from media import FF, H264, output, process, size


def palette(colors):
    values = colors.split(',')
    if not 2 <= len(values) <= 256 or any(not re.fullmatch('#?[a-fA-F0-9]{6}', v) for v in values):
        raise ValueError('use 2–256 comma-separated RRGGBB colors')
    lines = ['#declare CustomColorMap = color_map {']
    for i, value in enumerate(values):
        rgb = ','.join(f'{n/255:.6f}' for n in bytes.fromhex(value.lstrip('#')))
        lines.append(f'  [{i/(len(values)-1):.6f} color rgb <{rgb}>]')
    return '\n'.join(lines + ['}', ''])


def title(text, custom_font):
    if not text.strip() or not text.isprintable() or len(text) > 160 or any(c in text for c in '\\"'):
        raise ValueError('provide 1–160 printable characters without quotes or backslashes')
    font = 'title.ttf' if custom_font else 'timrom.ttf'
    return f'''#version 3.7;
global_settings {{ assumed_gamma 1.0 charset utf8 }}
camera {{ location <0,0,-6> look_at 0 right x*image_width/image_height angle 42 }}
background {{ color rgb <0.003,0.008,0.022> }}
light_source {{ <-3,4,-5> color rgb <1.0,0.7,0.45> }}
light_source {{ <4,-1,-2> color rgb <0.18,0.8,1> }}
#declare Words = text {{ ttf "{font}" "{text}" 0.18, 0
  pigment {{ color rgb <0.76,0.92,1> }} finish {{ diffuse 0.8 specular 0.8 }} }}
#declare Extent = max_extent(Words)-min_extent(Words);
object {{ Words translate -(max_extent(Words)+min_extent(Words))/2
  scale min(3.7/max(0.01,Extent.x), 3.0*image_height/image_width/max(0.01,Extent.y))
  rotate y*27*sin(2*pi*clock) translate y*0.12*cos(2*pi*clock) }}
'''


def run(args):
    if args.action == 'palette':
        result = palette(args.colors)
        if args.output is None:
            print(result, end='')
        else:
            with output(args, ('.inc',), video=False) as (dest, _):
                dest.write_text(result)
        return
    w, h = size(args.size)
    n = round(args.duration*args.fps)
    if not 1 <= n <= 36000:
        raise ValueError('request 1–36000 animation frames')
    sources = [args.source] if args.action == 'render' else ([args.font] if args.font else [])
    with output(args, ('.mp4',), sources=sources) as (dest, details):
        details.update(expected_frames=n)
        work = dest.parent
        scene = work/'scene.pov'
        libs = []
        if args.action == 'text':
            if args.font:
                shutil.copyfile(args.font, work/'title.ttf')
            scene.write_text(title(args.text, args.font), encoding='utf-8')
            details['text'] = args.text
        else:
            if args.source.suffix.lower() != '.pov':
                raise ValueError('supply a trusted .pov scene')
            shutil.copyfile(args.source, scene)
            libs = ['+L'+str(args.source.resolve().parent)]
        encode = FF + ['-f','image2pipe','-framerate',str(args.fps),'-c:v','png','-i','pipe:0'] + H264 + [str(dest)]
        with process(encode, stdin=sp.PIPE) as encoder:
            for i in range(n):
                cmd = ['povray','+Iscene.pov','+Oframe.png','+FN','-D','-V','-P','+WT2',
                       f'+W{w}', f'+H{h}', f'+K{i/n:.12f}'] + libs
                ray = sp.run(cmd, cwd=work, capture_output=True, timeout=300)
                if ray.returncode:
                    raise RuntimeError('POV-Ray failed: '+ray.stderr.decode(errors='replace')[-1000:])
                frame = work/'frame.png'
                with frame.open('rb') as image:
                    shutil.copyfileobj(image, encoder.stdin)
                frame.unlink()
