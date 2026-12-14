"""Compile external game files into an HD120 SD-root ZIP."""

import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from brightsign.brs_data import compile_brs
from media import probe, source_stamp

RASTERIZER = Path(__file__).with_name('money_fx.py')


def input_file(path):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f'expected a local file: {path}')
    return resolved


def expected_effects(content):
    names = {f'{tone}-panel.png' for tone in ('gain', 'loss')}
    names.update(f'power-{tone}-panel.png' for tone in ('gain', 'loss'))
    names.update(('bankrupt-banner.png', 'round-clear-banner.png', 'final-clear-banner.png'))
    names.update(f'glyph-{n}.png' for n in [*map(str, range(10)), 'dollar', 'minus', 'm'])
    for ticket in content['tickets']:
        power = ticket.get('power_multiplier', 2) if ticket.get('power_question') else 1
        for branch in (ticket['yes'], ticket['no']):
            for item in (branch, branch.get('delayed_consequence')):
                if item is None:
                    continue
                for audience in (1, 2, 4, 8):
                    delta = item['company_value_delta_millions'] * power * audience
                    names.add(f'amount_{"p" if delta >= 0 else "n"}{abs(delta)}.png')
    return names


def run(args):
    output = args.output.absolute()
    if output.suffix.lower() != '.zip':
        raise ValueError('HD120 output must be a .zip archive')
    if not output.parent.is_dir():
        raise ValueError(f'output folder does not exist: {output.parent}')
    if os.path.lexists(output):
        raise FileExistsError(f'already exists: {output}')

    engine = input_file(args.engine)
    content_path = input_file(args.content)
    plans_path = input_file(args.plans)
    logo = input_file(args.logo)
    background = input_file(args.background)
    if background.suffix.lower() != '.mp4':
        raise ValueError('HD120 background must use H.264 in MP4')
    if not shutil.which('rsvg-convert'):
        raise RuntimeError('rsvg-convert is required for the HD120 raster effects')

    sources = (engine, content_path, plans_path, logo, background)
    before = [source_stamp(path) for path in sources]
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.videoshell-hd120-') as name:
        work = Path(name)
        snapshots = [work / name for name in ('engine.brs', 'content.json', 'plans.json',
                                               'logo.png', 'cityscape.mp4')]
        for source, snapshot in zip(sources, snapshots):
            shutil.copyfile(source, snapshot)
        engine_copy, content_copy, plans_copy, logo_copy, background_copy = snapshots
        content = json.loads(content_copy.read_text(encoding='utf-8'))
        plans = json.loads(plans_copy.read_text(encoding='utf-8'))
        brs = compile_brs(engine_copy.read_text(encoding='utf-8'), content, plans)
        if logo_copy.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
            raise ValueError('logo must be a PNG')
        if probe(background_copy)['codec_name'] != 'h264':
            raise ValueError('HD120 background must use H.264 in MP4')
        (work / 'autorun.brs').write_text(brs, encoding='utf-8')
        fx = work / 'fx'
        result = sp.run([sys.executable, '-I', '-B', RASTERIZER,
                         '--content', content_copy, '--output-dir', fx],
                        timeout=180, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError('raster generation failed: ' + (result.stderr or result.stdout).strip())
        expected = expected_effects(content)
        actual = {p.name for p in fx.iterdir()}
        if actual != expected:
            raise RuntimeError(f'raster output mismatch: {len(actual)} actual, {len(expected)} expected')
        for path in fx.iterdir():
            if path.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
                raise RuntimeError(f'invalid generated PNG: {path.name}')
        required = [work / name for name in ('autorun.brs', 'logo.png', 'cityscape.mp4')]
        required.extend(sorted(fx.glob('*.png')))
        staged = work / 'sd-root.zip'
        with ZipFile(staged, 'w', ZIP_DEFLATED) as archive:
            for path in required:
                archive.write(path, path.relative_to(work).as_posix())
        with ZipFile(staged) as archive:
            if archive.testzip() is not None:
                raise RuntimeError('SD-root archive failed its CRC check')
            if set(archive.namelist()) != {p.relative_to(work).as_posix() for p in required}:
                raise RuntimeError('SD-root archive is missing a generated file')
        if before != [source_stamp(path) for path in sources]:
            raise ValueError('an input changed during the HD120 build')
        # Publish only a complete archive. link(2) refuses to replace a file
        # that appeared after the initial existence check.
        os.link(staged, output)
    print(f'{output} ({len(required)} SD-root files, {len(content["tickets"])} tickets, {len(plans["layouts"])} layouts)')
