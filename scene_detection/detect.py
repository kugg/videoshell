import re
import subprocess as sp

from media import FF, emit, input_args


def run(args):
    if not 0 < args.threshold < 1:
        raise ValueError('threshold must be between zero and one')
    vf = f"select='gt(scene,{args.threshold})',metadata=mode=print:key=lavfi.scene_score:file=-"
    out = sp.check_output(FF + input_args(args.source) + ['-an','-vf',vf,'-f','null','-'], text=True)
    cuts = [{'seconds':float(t),'score':float(s)} for t,s in
            re.findall(r'pts_time:([^\s]+)\s+lavfi.scene_score=([^\s]+)', out)]
    emit(cuts, args.format, ('seconds','score'))
