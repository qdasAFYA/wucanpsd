from pathlib import Path
import subprocess, json, shutil
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parent
def render(out,hd,edits=None):
    hd.mkdir(exist_ok=True)
    m=json.loads((out/'layer_manifest.json').read_text())
    scale=min(4284/max(m['width'],m['height']),(8800000/(m['width']*m['height']))**.5)
    w,h=[round(m[k]*scale) for k in ('width','height')]
    if w<h or h<360: raise ValueError('unsupported sign ratio')
    layers=[]
    photos=[]
    for idx,l in enumerate(m['layers']):
        if l['name']=='重建背景': continue
        with Image.open(out/l['file']) as im:
            if not l['visible']:
                im.resize((w,h),Image.Resampling.LANCZOS).save(hd/'reference.png')
                continue
            box=im.getbbox()
            if not box: continue
            x,y,r,b=[round(a*scale) for a in box]
            row=dict(x=x,y=y,w=r-x,h=b-y,cx=round((x+r)/2),cy=round((y+b)/2),name=l['name'][:54])
            if l.get('text'):
                row['text']=l['text']['text']
            elif l.get('geometry'):
                row['geometry']=dict(l['geometry'],stroke=round(l['geometry']['stroke']*scale))
            else:
                row['asset']='asset'+str(idx)
                photos.append((row,im.crop(box)))
            layers.append(row)
    if not any('text' in l for l in layers): raise ValueError('no type')
    for j,(row,asset) in enumerate(sorted(photos,key=lambda p:p[0]['w']*p[0]['h'],reverse=True)):
        if (out/(row['asset']+'.png')).exists():
            with Image.open(out/(row['asset']+'.png')) as im: asset=im.crop(im.getbbox())
        elif j==0 and (out/'主体重绘原尺寸.png').is_file():
            with Image.open(out/'主体重绘原尺寸.png') as im: asset=im.crop(im.getbbox())
        asset=ImageOps.contain(asset,(row['w'],row['h']),Image.Resampling.LANCZOS)
        row['cy']=min(row['cy'],h-asset.height//2-8)
        asset.save(hd/(row['asset']+'.png'))
    (hd/'poster.json').write_text(json.dumps(dict(width=w,height=h,layers=layers,edits=edits or {}),ensure_ascii=False))
    for script in ['texture.js','sign.js','export_sign.js']:
        subprocess.run(['node',str(ROOT/script),'design.psd','.'],cwd=hd,check=True,timeout=180,
                       stdout=subprocess.DEVNULL)
    (hd/'图层说明.txt').write_text('红金招牌精修版。文字及图层样式可编辑，店标边框为形状，底纹与主体为独立位图。\n'+
                               (out/'图层说明.txt').read_text())
    if (out/'主体重绘原尺寸.png').exists():shutil.copy2(out/'主体重绘原尺寸.png',hd)
    return hd
