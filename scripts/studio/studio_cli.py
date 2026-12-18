"""Local wucanpsd entry point. No image generation or network publishing."""
import argparse
from pathlib import Path
from PIL import Image,ImageOps
from audit import plan_image,check,PROFILES
from studio import render,load,open_project
def prepare(src,folder,opts,progress=print):
    if (opts.get('offline') or not opts.get('analyze')) and not opts.get('plan'):raise ValueError('离线模式需要 --plan 或本地 project.zip')
    with Image.open(src) as im:
        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>16000000:raise ValueError('unsupported image')
        pic=ImageOps.exif_transpose(im).convert('RGBA')
    if opts.get('sign') or opts.get('quality')=='quick':
        pic.thumbnail((4096,4096),Image.Resampling.LANCZOS)
    pic.save(folder/'source.png')
    pic.thumbnail((2300,2300),Image.Resampling.LANCZOS)
    pic.save(folder/'analysis.png')
    if opts.get('plan'):
        plan=load(Path(opts['plan']))
        if opts.get('profile') in PROFILES:plan['profile']=opts['profile']
        else:plan.setdefault('profile','poster')
        rows=[]
        if opts.get('ocr'):
            from audit import ocr
            rows=ocr(folder/'analysis.png')
        changes,warnings=check(plan,rows)
        if opts.get('ocr') and not rows:warnings.append('本机 OCR 未返回文字')
        report={'ocr':len(rows),'profile':plan['profile'],'reviewed':False,'fixes':changes,'warnings':warnings}
    else:
        plan,report=plan_image(folder/'analysis.png',folder,opts.get('profile','auto'),opts.get('review',True),progress,quality='quick' if opts.get('sign') else opts.get('quality') or 'designer')
    plan['quality']='quick' if opts.get('sign') else opts.get('quality') or plan.get('quality','designer')
    plan['edge']=0 if opts.get('sign') else opts.get('edge',0)
    return dict(plan=plan,report=report,edits={},sign=opts.get('sign',False))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--profile',choices=['auto',*PROFILES],default='auto')
    p.add_argument('--edge',type=int,choices=[0,2048,4096],default=0)
    p.add_argument('--quality',choices=['quick','standard','designer'])
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--analyze',action='store_true',help='通过 Codex CLI 发送图片进行分析，可能消耗额度')
    mode.add_argument('--offline',action='store_true',help='禁止模型调用，仅接受已有方案或项目包')
    p.add_argument('--ocr',action='store_true',help='对给定方案做本地文字比对')
    p.add_argument('--sign',action='store_true');p.add_argument('--plan')
    p.add_argument('--edits',type=Path);p.add_argument('--no-review',action='store_true')
    a=p.parse_args()
    if a.analyze and (a.plan or a.source.suffix=='.zip'):
        p.error('--analyze 仅用于未提供方案的原图')
    if not a.analyze and not a.plan and a.source.suffix!='.zip':
        p.error('离线模式需要 --plan 或本地 project.zip')
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    if a.source.suffix=='.zip':state=open_project(a.source.read_bytes(),out)
    else:state=prepare(a.source,out,dict(vars(a),review=not a.no_review))
    result,studio=render(out,state,{'edits':load(a.edits) if a.edits else {}},progress=print)
    print(result,len(studio['layers']),studio['report'])
