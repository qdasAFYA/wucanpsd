"""Independent PSD read-back and visual review proofs, without external services."""
import io
import json
import re
from pathlib import Path
from PIL import Image,ImageChops
import numpy as np
from lettering import edit

def require(ok,reason):
    if not ok:raise ValueError('PSD 复核失败 · '+reason)

def difference(a,b):
    require(a.size==b.size,'画布或素材尺寸不一致')
    delta=ImageChops.difference(a.convert('RGB'),b.convert('RGB'))
    return max(channel[1] for channel in delta.getextrema())

def trial(m,flags):
    candidates=[l for l in m['layers'] if l.get('visible') and l.get('text')]
    if not candidates:return None
    layer=max(candidates,key=lambda l:(l.get('role')=='title',l['text']['fontSize']))
    original=layer['text']['text']
    replacement=original+(' · 新版' if re.search('[\u3400-\u9fff]',original) else ' II')
    try:
        glyph,meta=edit(m,layer,replacement,flags)
    except ValueError as exc:
        flags.append('加长标题试排失败 '+str(exc))
        return None
    return layer,glyph,meta

def verify(out,m,compare=True):
    from psd_tools import PSDImage
    doc=PSDImage.open(out/'design.psd')
    all_layers=list(doc.descendants())
    leaves=[q for q in all_layers if not q.is_group()][::-1]
    specs=m['layers']
    require(doc.size==(m['width'],m['height']) and len(leaves)==len(specs),'图层数量或画布')
    require(doc.has_preview(),'缺合成预览')
    require(leaves[0].name=='reference_hidden' and not leaves[0].is_visible(),'参考层')
    ref=leaves[0].topil().convert('RGB')
    require(difference(ref,Image.open(out/specs[0]['file']))==0,'原稿像素')
    flags=[]
    trial_edit=trial(m,flags)
    sheet=Image.new('RGBA',doc.size)
    blank=sheet.copy()
    bare=sheet.copy()
    altered=sheet.copy()
    texts=hidden=masks=objects=vectors=0
    for info,layer in reversed(list(zip(specs,leaves))):
        name=info['name']
        require(layer.name==name and layer.is_visible()==info.get('visible',True),'顺序或显隐 '+name)
        if info.get('group'):
            groups=info['group']
            group=groups[-1] if isinstance(groups,list) else groups
            require(layer.parent.name==group,'分组 '+name)
        require(0<=layer.left<layer.right<=doc.width and 0<=layer.top<layer.bottom<=doc.height,'越界 '+name)
        if info.get('text'):
            txt=info['text']
            require(layer.kind=='type' and layer.text.replace('\r','\n')==txt['text'].replace('\r','\n'),'文字 '+name)
            require(abs(layer.transform[0]-txt.get('scale',1))<.0001,'文字宽度 '+name)
            texts+=1
            hidden+=int(not layer.is_visible())
        if info.get('geometry'):
            require(layer.kind=='shape' and layer.has_vector_mask(),'矢量路径 '+name)
            vectors+=1
        tile=layer.topil().convert('RGBA')
        if info.get('smartObject'):
            require(layer.kind=='smartobject' and layer.smart_object.kind=='data','照片未嵌入 '+name)
            embedded=Image.open(io.BytesIO(layer.smart_object.data))
            require(difference(embedded,tile)==0,'嵌入照片与图层不符 '+name)
            objects+=1
        if info.get('editableMask'):
            require(layer.has_mask() and layer.mask.bbox==layer.bbox,'蒙版 '+name)
            tile.putalpha(layer.mask.topil())
            masks+=1
        require(abs(layer.opacity-255*info.get('opacity',1))<=1,'图层透明度 '+name)
        with Image.open(out/info['file']) as file:
            bb=file.getbbox()
            original=file.crop(bb).convert('RGBA')
        require((layer.left,layer.top)==(bb[0]+info.get('x',0),bb[1]+info.get('y',0)),'素材位置 '+name)
        require(original.size==tile.size and original.tobytes()==tile.tobytes(),'透明边缘或图层像素 '+name)
        if not layer.is_visible():continue
        if layer.opacity<255:tile.putalpha(tile.getchannel('A').point(lambda v:round(v*layer.opacity/255)))
        pos=(layer.left,layer.top)
        sheet.alpha_composite(tile,pos)
        if layer.kind!='type':blank.alpha_composite(tile,pos)
        if not info.get('main'):bare.alpha_composite(tile,pos)
        if trial_edit and info is trial_edit[0]:
            altered.alpha_composite(trial_edit[1],tuple(trial_edit[2]['box'][:2]))
        else:altered.alpha_composite(tile,pos)
    error=difference(sheet,Image.open(out/'preview.png'))
    require(error<=2 and difference(sheet,doc.topil())<=2,'合成预览')
    if texts:require(difference(blank,Image.open(out/'design.psd.no-text.png'))<=2,'隐藏文字')
    if any(l.get('main') for l in specs):
        require(difference(bare,Image.open(out/'design.psd.no-main.png'))<=2,'隐藏主体')
    report=dict(width=doc.width,height=doc.height,layers=len(leaves),groups=len(all_layers)-len(leaves),
                editableText=texts,hiddenText=hidden,smartObjects=objects,vectorShapes=vectors,masks=masks,
                previewMaxError=error,flags=flags,photoshopTested=False)
    if trial_edit:
        altered.save(out/'design.psd.edit.png')
        report['editTrial']={k:trial_edit[2][k] for k in ('text','fontSize','box','scale')}
    if compare:
        a=np.asarray(ref).astype('int16')
        b=np.asarray(sheet.convert('RGB')).astype('int16')
        delta=np.abs(a-b)
        report['meanAbsoluteRGBError']=round(float(delta.mean()),3)
        report['changedOver48']=round(float((delta.max(2)>48).mean()),5)
        if report['meanAbsoluteRGBError']>10 or report['changedOver48']>.05:
            flags.append('合成与原图差异较大，请检查漏字、蒙版及底色')
        # Whole-photo similarity can conceal an omitted label. Check isolated text patches too.
        for spec in specs:
            if not spec.get('text') or not spec.get('visible'):continue
            x,y,r,z=spec['text']['box']
            region=delta[y:z,x:r]
            if region.size and (region.max(2)>65).mean()>.15:
                flags.append('局部差异较大，请核对 '+spec['name'])
    (out/'proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report

