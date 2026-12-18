"""Geometry checks for tightly adjacent subjects and double-stroked type."""
from PIL import Image
def refine(out,manifest):
    masks=[]
    seen={}
    for layer in manifest["layers"]:
        if not layer['visible'] or layer.get('geometry') or layer.get('text') or layer['name']=='重建背景': continue
        with Image.open(out/layer['file']) as subject:
            masks.append(subject.getchannel("A").point(lambda a:255 if a>100 else 0))
    for layer in manifest['layers'][:]:
        spec=layer.get('text')
        if not spec: continue
        path=out/layer['file']
        with Image.open(path) as im:
            img=im.copy()
        bounds=img.getbbox()
        if not bounds: continue
        left,top,right,bottom=bounds
        width,height=right-left,bottom-top
        candidates=seen.setdefault(spec['text'],[])
        match=next((item for rect,item in candidates
                    if max(abs(a-b) for a,b in zip(rect,bounds))<=max(2,height*.12)),None)
        if match:
            if spec.get('outline') and spec['stroke']>match['text']['stroke']:
                match['text']['outerStroke']={'outline':spec['outline'],'stroke':spec['stroke']}
                dst=out/match['file']
                with Image.open(dst) as main:
                    img.alpha_composite(main)
                img.save(dst)
            manifest['layers'].remove(layer)
            path.unlink()
            continue
        candidates.append((bounds,layer))
        if width < height*2.8: continue
        limit=right
        for mask in masks:
            stripe=mask.crop((0,top,mask.width,bottom)).getbbox()
            if not stripe: continue
            edge=stripe[0]
            if 0<right-edge < .13*width and stripe[2]>right+height:
                limit=min(limit,edge-max(3,round(.2*height)))
        if limit<right and limit-left>.8*width:
            scale=(limit-left)/width
            patch=img.crop(bounds).resize((limit-left,height),Image.Resampling.LANCZOS)
            img.paste((0,0,0,0),(0,0,img.width,img.height))
            img.paste(patch,(left,top))
            img.save(path)
            spec['horizontalScale']*=scale
            spec['x']=left+(spec['x']-left)*scale
