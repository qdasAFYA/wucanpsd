"""Create an original test card and a matching, editable layer plan, then export offline."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1] if len(sys.argv) > 1 else 'result-demo').resolve()
out.mkdir(parents=True, exist_ok=False)
background, ink, accent = '#F4EFE3', '#173854', '#DF6742'
im = Image.new('RGB', (800, 500), background)
draw = ImageDraw.Draw(im)
file, index, name = subprocess.check_output(
    ['fc-match', '-f', '%{file}|%{index}|%{postscriptname}', 'sans-serif:bold'], text=True
).split('|')
font = ImageFont.truetype(file, 80, index=int(index))
title = 'WUCAN'
box = draw.textbbox((62, 170), title, font=font)
draw.text((62, 170), title, font=font, fill=ink)
draw.ellipse((560, 157, 732, 329), fill=accent)
draw.rectangle((65, 357, 735, 363), fill=ink)
im.save(out / 'card.png')
layout = dict(profile='poster', canvas=list(im.size),
              background=dict(mode='gradient', top=background, bottom=background),
              layers=[
                  dict(name='Title', kind='text', role='title', text=title, pixels=box,
                       font='bold', postscript=name, color=ink, size=80, alignment='left'),
                  dict(name='Sun', kind='ellipse', pixels=[560, 157, 733, 330], color=accent),
                  dict(name='Rule', kind='rectangle', pixels=[65, 357, 736, 364], color=ink),
              ])
plan = out / 'layout.json'
plan.write_text(json.dumps(layout, indent=2), encoding='utf-8')
subprocess.run([sys.executable, '-B', str(root / 'scripts/studio/studio_cli.py'),
                str(out / 'card.png'), str(out / 'export'), '--offline', '--plan', str(plan)],
               check=True)
folder = out / 'export/general'
proof = json.loads((folder / 'proof.json').read_text())
if proof['editableText'] != 1 or proof['vectorShapes'] != 2:
    raise RuntimeError('Expected one text layer and two vector shapes')
print(folder / 'design.psd')
