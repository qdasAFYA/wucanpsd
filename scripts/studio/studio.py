"""Deterministic render from a reviewed editable project. Network access is injected by worker."""
import io, json, re, zipfile, shutil, subprocess
from pathlib import Path
from PIL import Image,ImageOps
from reconstruct import build,text_preview
import rebuild_poster_layers as skill
from audit import PROFILES
import hd_sign
ROOT=Path(__file__).resolve().parent
def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def load(path):return json.loads(path.read_text())
def protected(name):
    return re.search('二维码|条码|商标|标志|婚纱|合影|亲子|人脸|人物|认证|logo|barcode|qr.?code|肖像|人像|新郎|新娘|证件',name,re.I)
def available(m):
    return {str(i):l for i,l in enumerate(m['layers']) if l.get('visible') and l.get('text') is None and not l.get('geometry') and l.get('role') in (None,'subject','photo') and l['name']!='重建背景' and not protected(l['name'])}
def open_project(raw,folder):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.infolist()
        if len(names)>516 or sum(i.file_size for i in names)>104857600:raise ValueError('oversize')
        for member in names:
            if not re.fullmatch(r'(source\.png|state\.json|asset[0-9]{1,3}\.png)',member.filename):raise ValueError('unknown asset')
            (folder/member.filename).write_bytes(z.read(member))
    return load(folder/'state.json')
def fit_subject(subject,raw):
    with Image.open(io.BytesIO(raw)) as result:
        if result.width*result.height>12000000 or result.format!='PNG':raise ValueError('size')
        obj=result.convert('RGBA')
    box=obj.getchannel('A').point(lambda v:255 if v>22 else 0).getbbox()
    if not box or obj.getchannel('A').getextrema()[0]>10:raise ValueError('no transparent background')
    obj=obj.crop(box)
    ratio=(obj.width/obj.height)/(subject.width/subject.height)
    if not .57<=ratio<=1.75:raise ValueError('subject proportions changed')
    return obj
def update_subjects(job,folder,out,m,report,enhance):
    candidates=available(m)
    targets=job.get('targets')
    def area(k):
        with Image.open(out/candidates[k]['file']) as im:
            l,t,r,b=im.getbbox() or (0,0,0,0)
            return (r-l)*(b-t)
    if targets is None:targets=sorted(candidates,key=area,reverse=True)[:job.get('limit',0)]
    count=0
    for k,l in candidates.items():
        path=out/l['file']
        with Image.open(path) as im:
            bounds=im.getbbox()
            if not bounds:continue
            patch=im.crop(bounds)
            original_size=im.size
        rawfile=folder/('asset'+k+'.png')
        if k in targets and job.get('image'):
            try:
                buf=io.BytesIO()
                patch.thumbnail((2048,2048),Image.Resampling.LANCZOS)
                patch.save(buf,'PNG')
                raw=enhance(targets.index(k),buf.getvalue())
                fit_subject(patch,raw)
                rawfile.write_bytes(raw)
                count+=1
            except Exception as exc:
                report['warnings'].append('重绘未通过或接口未完成，保留上一版素材 · '+l['name'][:32])
        if rawfile.exists():
            obj=fit_subject(patch,rawfile.read_bytes())
            x,y,r,b=bounds
            obj=ImageOps.contain(obj,(r-x,b-y),Image.Resampling.LANCZOS)
            canvas=skill.rgba(*original_size) if 'x' in l else skill.rgba(m['width'],m['height'])
            canvas.alpha_composite(obj,((x+r-obj.width)//2,(y+b-obj.height)//2))
            canvas.save(path)
            shutil.copy2(rawfile,out/rawfile.name)
    if job.get('image') and not targets:report['warnings'].append('未识别到可重绘主体，未调用付费生图')
    return count
def apply_general(out,m,edits):
    for i,l in enumerate(m['layers']):
        delta=edits.get('g'+str(i),{})
        if l['name']=='reference_hidden':continue
        if 'visible' in delta:l['visible']=delta['visible']
        if 'text' in delta and l.get('text'):
            old=l['text']
            if m.get('quality'):
                from lettering import edit
                glyph,spec=edit(m,l,delta['text'],m.setdefault('warnings',[]))
                glyph.save(out/l['file'])
                l.update(text=spec,x=spec['box'][0],y=spec['box'][1],bounds=spec['box'])
                continue
            with Image.open(out/l['file']) as img:
                box=img.getbbox() or old['box']
            patch,t=text_preview(delta['text'],box,(tuple(old['color']),tuple(old['outline']) if old['outline'] else None,old['stroke'],old['style']))
            canvas=skill.rgba(m['width'],m['height'])
            canvas.paste(patch,box[:2])
            canvas.save(out/l['file'])
            l['text']={**old,**t}
    dump(out/'layer_manifest.json',m)
    skill.compose(out,m).convert('RGB').save(out/'preview.png')
    subprocess.run(['node',str(ROOT/'write_layered_psd.js'),str(out/'layer_manifest.json'),str(out/'design.psd')],check=True,timeout=170,stdout=subprocess.DEVNULL)
def collect(out,hd,allowed,report):
    m=load(out/'layer_manifest.json')
    rows=[]
    (out/'web').mkdir(exist_ok=True)
    photos=list(allowed)
    for i,l in enumerate(m['layers']):
        kind=l.get('kind') or ('text' if l.get('text') else 'shape' if l.get('geometry') else 'raster')
        if l['name']=='reference_hidden':kind='reference'
        istext=kind=='text'
        text=(l.get('text') or '') if hd else l.get('text',{}).get('text','')
        subject=''
        if hd and kind=='raster' and ' · 透明素材' in l['name']:
            for k in photos:
                if l['name'].startswith(allowed[k]['name'][:54]+' ·'):
                    subject=k;photos.remove(k);break
        elif not hd and str(i) in allowed:subject=str(i)
        with Image.open(out/l['file']) as im:
            box=im.getbbox()
            if box is None:
                report['warnings'].append('请检查空白图层 '+l['name'][:32])
                continue
            img=im.crop(box)
        x,y=box[0]+l.get('left',l.get('x',0)),box[1]+l.get('top',l.get('y',0))
        if istext and (x<0 or y<0 or x+img.width>m['width'] or y+img.height>m['height']):
            report['warnings'].append('文字超出画布，请缩短 · '+text[:24])
        bounds=[x,y,img.width,img.height]
        img.thumbnail((1440,1440),Image.Resampling.LANCZOS)
        img.save(out/'web'/f'{len(rows)}.png')
        if hd:group=' / '.join(l['group'])
        else:group=l.get('group','')
        rows.append(dict(id=('h' if hd else 'g')+str(i),name=l['name'],kind=kind,text=text,group=group,
            box=bounds,visible=l['visible'],opacity=l.get('opacity',1),subject=subject,file=l['file']))
    if not any(l['kind']=='reference' and not l['visible'] for l in rows):raise ValueError('reference missing')
    if not any(l['visible'] for l in rows):raise ValueError('no visible content')
    return dict(width=m['width'],height=m['height'],layers=rows,report=report,category=PROFILES[report['profile']][0],sign=hd)
def render(folder,state,job,enhance=None,progress=lambda s:None):
    progress('layout')
    out=folder/'general'
    plan=state['plan']
    dump(folder/'plan.json',plan)
    build(folder/'source.png',folder/'plan.json',out)
    report=json.loads(json.dumps(state['report']))
    m=load(out/'layer_manifest.json')
    eligible=available(m)
    if job.get('image'):progress('redraw')
    n=update_subjects(job,folder,out,m,report,enhance)
    edits=state.setdefault('edits',{})
    for k,v in job.get('edits',{}).items():edits.setdefault(k,{}).update(v)
    progress('write')
    hd=False
    if state.get('sign'):
        try:
            result=hd_sign.render(out,folder/'hd',edits)
            if (result/'design.psd').stat().st_size>98*1024**2:raise ValueError('oversized')
            out=result;hd=True
        except Exception:
            if job.get('parent'):raise
            report['warnings'].append('高清版式未完成，已保留通用分层')
            state['sign']=False
    if not hd:apply_general(out,m,edits)
    progress('check')
    checklist=out/'design.psd.check.txt'
    if not hd and checklist.is_file():
        lines=checklist.read_text().splitlines()
        report['warnings'].extend(m.get('warnings',[]))
        report['warnings'].extend(line for line in lines if line.startswith(('越界 ','空层 ','字宽 ','小字 ','疑似底板残字','缺少隐藏参考层')))
    if not hd and m.get('quality')=='designer':
        from proof import verify
        report['proof']=verify(out,m,not edits and not job.get('image'))
        report['warnings'].extend(report['proof']['flags'])
    report['warnings']=list(dict.fromkeys(report['warnings']))
    studio=collect(out,hd,eligible,report)
    if set(edits)-{l['id'] for l in studio['layers']}:raise ValueError('unknown edit layer')
    for layer in studio['layers']:
        delta=edits.get(layer['id'],{})
        if any(layer[key]!=v for key,v in delta.items()):raise ValueError('edit not applied')
    studio['enhanced']=n
    studio['targets']=len(list(folder.glob('asset*.png')))
    dump(out/'studio.json',studio)
    dump(folder/'state.json',state)
    with (out/'图层说明.txt').open('a') as note:
        note.write('分类 · '+studio['category']+'\n本次重绘成功 '+str(n)+' 个主体。\n')
        note.write('\n'.join(report['fixes']+report['warnings'])+'\n')
    rawfiles=sorted(folder.glob('asset*.png'))
    with zipfile.ZipFile(out/'project.zip','w') as z:
        for f in [folder/'source.png',folder/'state.json',*rawfiles]:z.write(f,f.name)
    with zipfile.ZipFile(out/'layers.zip','w') as z:
        for f in [*sorted((out/'layers').rglob('*.png')),*sorted((out/'web').glob('*.png')),out/'图层说明.txt',out/'layer_manifest.json',out/'studio.json',out/'preview.png']:
            z.write(f,f.relative_to(out).as_posix())
        if not hd and checklist.is_file():z.write(checklist,'交付校对单.txt')
        if not hd and m.get('quality')=='designer':
            for proof in ['proof.json','design.psd.no-text.png','design.psd.no-main.png','design.psd.edit.png']:
                if (out/proof).is_file():z.write(out/proof,proof)
        for f in rawfiles:z.write(f,'重绘原件/'+f.name)
    return out,studio
