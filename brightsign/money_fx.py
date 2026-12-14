#!/usr/bin/env python3
"""Raster money effects for a legacy BrightSign roCanvasWidget game.

All monetary deltas in the content pack are rendered as PNGs so the large
gain/loss readout has the intended color even on older canvas firmware.
"""

import argparse
import json
import subprocess
from html import escape
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--content', required=True, type=Path, help='ticket JSON')
parser.add_argument('--output-dir', required=True, type=Path, help='new PNG directory')
args = parser.parse_args()
TICKETS = args.content
OUT = args.output_dir
OUT.mkdir()


def render(name, width, height, body):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
           f'height="{height}" viewBox="0 0 {width} {height}">{body}</svg>')
    with (OUT / name).open("wb") as result:
        subprocess.run(["rsvg-convert", "-f", "png"], input=svg.encode(),
                       stdout=result, check=True)


def panel(name, positive, power):
    accent = "#3DFF9E" if positive else "#FF4268"
    deep = "#063D2C" if positive else "#471027"
    secondary = "#0ACF80" if positive else "#FF6D44"
    label = "GAIN" if positive else "LOSS"
    if power:
        accent = "#FFE066"
        label = "POWER " + label
    direction = ('<path d="M512 37 L575 0 L638 37 M512 54 L575 17 L638 54" '
                 'fill="none" stroke="#C9FFDE" stroke-width="9"/>') if positive else (
                 '<path d="M512 0 L575 38 L638 0 M512 17 L575 55 L638 17" '
                 'fill="none" stroke="#FFD1D7" stroke-width="9"/>')
    body = f'''
      <defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="{deep}"/>
      <stop offset="0.55" stop-color="#07172C"/><stop offset="1" stop-color="{deep}"/></linearGradient></defs>
      <rect x="0" y="0" width="650" height="212" fill="url(#bg)"/>
      <path d="M0 0 H650 V212 H0 Z" fill="none" stroke="{accent}" stroke-width="8"/>
      <path d="M13 44 H637 M13 108 H637 M13 145 H637 M13 206 H637" fill="none" stroke="{secondary}" stroke-width="2"/>
      <path d="M6 205 L170 50 H227 L62 206 M393 206 L556 50 H612 L448 206"
            fill="{secondary}" opacity="0.16"/>
      <rect x="15" y="48" width="620" height="57" rx="7" fill="#030D17" opacity="0.88"/>
      <rect x="15" y="111" width="620" height="33" rx="5" fill="#020A13" opacity="0.85"/>
      <rect x="15" y="147" width="620" height="57" rx="5" fill="#020A13" opacity="0.85"/>
      <rect x="15" y="5" width="245" height="36" fill="{secondary}"/>
      <text x="28" y="32" font-family="Arial Narrow,Arial,sans-serif" font-weight="900"
            font-size="29" fill="#FFFFFF" letter-spacing="2">{label}</text>
      <text x="28" y="134" font-family="Arial Narrow,Arial,sans-serif" font-weight="bold"
            font-size="17" fill="#FFFFFF" letter-spacing="1.5">COMPANY VALUE</text>
      {direction}
      <rect x="267" y="8" width="220" height="4" fill="{accent}"/>
      <rect x="267" y="19" width="143" height="4" fill="{secondary}"/>
      <rect x="267" y="30" width="83" height="4" fill="{accent}"/>
    '''
    render(name, 650, 212, body)


for positive, tone in [(True, "gain"), (False, "loss")]:
    panel(f"{tone}-panel.png", positive, False)
    panel(f"power-{tone}-panel.png", positive, True)

render("bankrupt-banner.png", 650, 80, '''
  <rect width="650" height="80" fill="#6B061F"/>
  <path d="M4 4 H646 V76 H4 Z" fill="none" stroke="#FF4268" stroke-width="8"/>
  <path d="M10 15 L150 70 M162 8 L350 73 M416 9 L598 73" stroke="#FF9FB0"
        stroke-width="5" opacity="0.30"/>
  <rect x="16" y="11" width="618" height="58" fill="#2D0615"/>
  <text x="325" y="60" text-anchor="middle" font-family="Arial Narrow,Arial,sans-serif"
        font-weight="900" font-size="59" letter-spacing="4" fill="#FFFFFF"
        stroke="#FF315D" stroke-width="2" paint-order="stroke">BANKRUPT</text>
''')

clear_banner = '''
  <rect width="650" height="80" fill="#064333"/>
  <path d="M4 4 H646 V76 H4 Z" fill="none" stroke="#3DFF9E" stroke-width="8"/>
  <path d="M8 70 L200 9 H304 L112 70" fill="#0BCF83" opacity="0.26"/>
  <path d="M560 56 L585 25 L610 56 M590 56 L615 25 L640 56" fill="none"
        stroke="#C8FFE2" stroke-width="7"/>
  <text x="28" y="54" font-family="Arial Narrow,Arial,sans-serif" font-weight="900"
        font-size="46" fill="#FFFFFF" letter-spacing="2">ROUND CLEAR</text>
'''
render("round-clear-banner.png", 650, 80, clear_banner)
render("final-clear-banner.png", 650, 80, clear_banner.replace("ROUND CLEAR", "FINAL CLEAR"))

pack = json.loads(TICKETS.read_text())
deltas = set()
for ticket in pack["tickets"]:
    power = ticket.get("power_multiplier", 2) if ticket.get("power_question") else 1
    for branch in (ticket["yes"], ticket["no"]):
        for item in (branch, branch.get("delayed_consequence")):
            if item is None:
                continue
            base = item["company_value_delta_millions"]
            deltas.update(base * power * audience for audience in (1, 2, 4, 8))

for delta in sorted(deltas):
    positive = delta >= 0
    accent = "#49FFAA" if positive else "#FF5A72"
    light = "#E9FFF1" if positive else "#FFF1F3"
    value = f'{"+" if positive else "-"}${abs(delta)}M'
    filename = f'amount_{"p" if positive else "n"}{abs(delta)}.png'
    render(filename, 560, 68, f'''
      <text x="282" y="59" text-anchor="middle" font-family="Arial Narrow,Arial,sans-serif"
            font-weight="900" font-size="62" fill="#010C11" stroke="#010C11"
            stroke-width="10" paint-order="stroke">{escape(value)}</text>
      <text x="280" y="56" text-anchor="middle" font-family="Arial Narrow,Arial,sans-serif"
            font-weight="900" font-size="62" fill="{accent}" stroke="{light}"
            stroke-width="1.5" paint-order="stroke">{escape(value)}</text>
    ''')

for char, name in [(str(n), str(n)) for n in range(10)] + [("$", "dollar"), ("-", "minus"), ("M", "m")]:
    render(f"glyph-{name}.png", 36, 42, f'''
      <text x="18" y="35" text-anchor="middle" font-family="Arial Narrow,Arial,sans-serif"
            font-weight="900" font-size="39" fill="#FFFFFF" stroke="#03151D"
            stroke-width="4" paint-order="stroke">{escape(char)}</text>
    ''')

print(f"Built {len(deltas)} monetary readouts and 20 static/glyph assets in {OUT}")
