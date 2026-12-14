"""Build and exercise just the proposed distribution, away from the worktree."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = '''
.gitignore LICENSE README.md THIRD_PARTY_NOTICES.md docs/build.md
CMakeLists.txt CMakePresets.json Makefile bin/videoshell cli.py media.py
brightsign/__init__.py brightsign/brs_data.py brightsign/build.py brightsign/money_fx.py
compositing/overlay.py encoding/pipeline.py loops/flow.cpp loops/pipeline.py
povray/pipeline.py scene_detection/detect.py shaders/dither.frag shaders/turn.frag
shaders/pipeline.py shaders/render.cpp scripts/opencv.sh scripts/rehearse.py
examples/demo.sh examples/orbit.pov examples/notch.svg examples/relay.frag
savegame/blender_worker.py savegame/containers.py savegame/icons.py
savegame/openemu.py savegame/psx.py tests/test_openemu.py
savegame/pipeline.py savegame/placements.py examples/save_demo.py examples/povable_turntable.py
tests/test_cli.py tests/test_saves.py docs/saves.md
docs/brightsign-hd120.md tests/test_brightsign.py
'''.split()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pinned',action='store_true',help='fetch and build OpenCV in the temporary tree')
    args = parser.parse_args()
    files = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others',
                                     '--exclude-standard'], cwd=ROOT)
    diff = set(SOURCES).symmetric_difference(os.fsdecode(files).rstrip('\0').split('\0'))
    if diff:
        raise SystemExit(f'Review the source list; {len(diff)} paths differ from the expected distribution')
    with tempfile.TemporaryDirectory(prefix='vs-release-') as name:
        tmp = Path(name)
        for item in SOURCES:
            path = ROOT/item
            if not path.is_file() or path.resolve() != path or path.stat().st_size > 512*1024:
                raise SystemExit(f'Review source type or size: {item}')
            (tmp/item).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(path,tmp/item)
        print(f'Isolated source tree: {len(SOURCES)} files',flush=True)
        env = {'PATH':os.environ['PATH'], 'HOME':name, 'TMPDIR':name, 'GIT_TERMINAL_PROMPT':'0',
               'GIT_CONFIG_NOSYSTEM':'1', 'LC_ALL':'C', 'PYTHONUTF8':'1'}
        build = ['make','test']
        if args.pinned:
            if shutil.disk_usage(tmp).free < 12*1024**3:
                raise SystemExit('Leave at least 12 GiB free before rebuilding dependencies')
            subprocess.run(['sh','scripts/opencv.sh'],check=True,cwd=tmp,env=env,timeout=1800)
        subprocess.run(build,check=True,cwd=tmp,env=env,timeout=360)


if __name__ == '__main__':
    main()
