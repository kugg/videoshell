"""Choose an adapter, plan the objects, and publish only a verified Blender round trip."""
import json
from pathlib import Path
import shutil
import subprocess as sp

from media import output
from . import openemu, psx
from .containers import ChooseSlot, Inputs, card, load
from .icons import icons, reliefs
from .placements import placements, select


def plan(args, inputs):
    path = openemu.quicksave(args.openemu) if args.openemu is not None else args.source
    projected = args.buckets is not None or args.in_frame
    if projected and (args.card or args.layout):
        raise ValueError('use --buckets and --in-frame only for projected polygons')
    if path.suffix.lower() == '.oesavestate':
        ram, registers, cards = openemu.snapshot(path,inputs,getattr(args,'output',None))
        if args.card:
            if args.card not in cards:
                raise ValueError(f'no such embedded card; available ports: {sorted(cards)}')
            slot, data = card(cards[args.card],args.slot)
            if not data.startswith(b'SC'):
                raise ValueError('expected a PS1 SC save on this card')
            kind = 'ps1-openemu-card'
        else:
            if args.slot is not None:
                raise ValueError('select an embedded --card before using --slot')
            kind, slot, data = 'ps1-openemu', None, bytes(ram) if args.layout else ram
        def read(_):
            return data
    else:
        if args.card or projected:
            raise ValueError('--card, --buckets and --in-frame require an OpenEmu save state')
        kind, slot, read = load(args,inputs)
    report = dict(container=kind,slot=slot)
    if args.layout:
        adapter = 'placements'
        match = select(args.layout,inputs,kind,read)
        report['layout'] = match[0].name
        objects = list(placements(inputs,*match))
    elif kind == 'ps1-openemu':
        adapter = 'projected-polygons'
        objects, view = psx.reconstruct(ram,registers,args.buckets,args.in_frame)
        report.update(view,card_ports=sorted(cards))
    elif kind.startswith('ps1'):
        adapter = 'sprite-relief'
        objects = list(reliefs(read(None)))
    else:
        adapter = 'browser-model'
        objects = list(icons(read))
    if not objects:
        raise ValueError('no usable save artwork; supply a placement layout for player-built geometry')
    inputs.check()
    summary = []
    for obj in objects:
        summary.append(dict(name=obj['name'], triangles=sum(len(f)-2 for f in obj['faces']),
                            location=obj['location'], yaw=obj.get('yaw',0),
                            morphs=len(obj.get('morphs',[])), textured='texture' in obj))
    return dict(report,adapter=adapter,objects=summary), objects


def blender():
    exe = shutil.which('blender') or shutil.which('/Applications/Blender.app/Contents/MacOS/Blender')
    if not exe:
        raise RuntimeError('install Blender 4.4+ on PATH or in /Applications; save inspect works without it')
    return Path(exe).resolve(strict=True)


def run(args):
    inputs = Inputs()
    try:
        report, objects = plan(args,inputs)
    except ChooseSlot as choice:
        if args.action != 'inspect':
            raise
        print(json.dumps(dict(container='ps1-card',requires='--slot',slots=choice.slots)))
        return
    if args.action == 'inspect':
        print(json.dumps(report,indent=2))
        return
    with output(args,('.blend','.glb'),video=False) as (dest,details):
        work = dest.parent
        scene = work/'scene.json'
        scene.write_text(json.dumps(dict(objects=objects,view=report.get('view')), allow_nan=False))
        worker = Path(__file__).resolve().with_name('blender_worker.py')
        command = [blender(),'--background','--factory-startup','--disable-autoexec',
                   '--python-exit-code','1','--python',worker,'--',scene.resolve(),dest.resolve()]
        env = {'HOME':str(work),'TMPDIR':str(work),'PATH':'/usr/bin:/bin',
               'BLENDER_USER_RESOURCES':str(work/'preferences')}
        result = sp.run(command, cwd=work, env=env, stdin=sp.DEVNULL, stdout=sp.DEVNULL,
                        stderr=sp.DEVNULL, timeout=120, shell=False)
        receipt = work/'verified.json'
        if result.returncode or not receipt.is_file() or not dest.is_file():
            raise RuntimeError('Blender could not export and reopen this scene; check Blender 4.4+ and mesh data')
        verified = json.loads(receipt.read_text())
        expected = {o['name']:o['triangles'] for o in report['objects']}
        if verified.get('triangles') != expected:
            raise ValueError('Blender round trip changed object names or triangle counts')
        inputs.check()
        details['sources'] = [dict(name=p.name,sha256=digest) for p,digest in inputs.hashes.items()]
        details.update(report,blender=verified['version'],round_trip=True)
