"""Measure visible ink and reflow local edits without distorting letters."""
import math
import re
import shutil
import subprocess
from functools import lru_cache
from PIL import Image, ImageFont, ImageDraw, ImageChops

FACES = {
    'sans': ('PingFangSC-Regular', 'PingFangSC-Medium'),
    'bold': ('PingFangSC-Semibold', 'STHeitiSC-Medium'),
    'serif': ('STSongti-SC-Regular', 'STSongti-SC-Bold'),
    'kaiti': ('STKaiti', 'STKaitiSC-Regular'),
    'calligraphy': ('STXingkaiSC-Light', 'STKaiti'),
    'script': ('SnellRoundhand', 'SnellRoundhand-Bold'),
    'hand': ('Noteworthy-Light', 'Noteworthy-Bold'),
    'italic': ('TimesNewRomanPS-ItalicMT', 'Georgia-Italic'),
}

@lru_cache(1)
def catalog():
    cmd = shutil.which('fc-list') or 'fc-list'
    rows = subprocess.check_output([cmd, '-f', '%{file}|%{index}|%{postscriptname}\n'], text=True)
    return {n:(p,int(i)) for p,i,n in (line.rsplit('|',2) for line in rows.splitlines()) if n}

@lru_cache(64)
def face(name, size=96):
    path,index = catalog()[name]
    return ImageFont.truetype(path, size, index=index)

def measure(font, text):
    # getbbox can include side bearings or trailing advance, getmask omits them.
    rect=font.getmask(text).getbbox()
    if not rect:raise ValueError('没有可用字形')
    dx,dy=font.getbbox(text,anchor='ls')[:2]
    return tuple(v+(dy if i%2 else dx) for i,v in enumerate(rect))

def choose(text, style, target, exact=None):
    if exact and exact in catalog():return exact
    cjk=bool(re.search('[\u3400-\u9fff]',text))
    pool=FACES.get(style,FACES['sans'])
    if cjk and style in ('script','hand','italic'):pool=FACES['calligraphy']
    pool=list(dict.fromkeys(pool+(('STKaiti','STSongti-SC-Regular','PingFangSC-Regular') if cjk else ('TimesNewRomanPSMT','Helvetica'))))
    sample=target.resize((128,32),Image.Resampling.BOX)
    scores=[]
    for i,name in enumerate(pool):
        if name not in catalog():continue
        f=face(name,48)
        mask=f.getmask(text,mode='L')
        if not mask.getbbox():continue
        raw=Image.frombytes('L',mask.size,bytes(mask)).crop(mask.getbbox())
        ratio=raw.width*target.height/(raw.height*target.width)
        diff=ImageChops.difference(raw.resize(sample.size,Image.Resampling.BOX),sample)
        error=sum(j*v for j,v in enumerate(diff.histogram()))/(128*32*255)
        scores.append((error+.065*abs(math.log(ratio))+.012*i,name))
    if not scores:raise ValueError('未找到可用字体，请安装对应语种的字体或指定 postscript')
    return min(scores)[1]

def metadata(text, layer, box, alpha, color, warnings):
    style=layer.get('font','sans')
    exact=layer.get('postscript')
    name=choose(text,style,alpha,exact)
    if exact and name!=exact:warnings.append('字体替代 '+exact+' → '+name)
    x,y,r,b=box
    align=layer.get('alignment','left')
    f=face(name)
    a,t,c,d=measure(f,text)
    size=layer.get('size') or (b-y)*f.size/(d-t)
    scale=(r-x)*f.size/(size*(c-a))
    tracking=0
    if scale>1.26 and len(text)>1:
        tracking=round(1000*((r-x)/(size*1.18)-(c-a)/f.size)/(len(text)-1))
        scale=(r-x)/(size*((c-a)/f.size+tracking*(len(text)-1)/1000))
    anchor={'center':.5,'right':1,'left':0}[align]
    advance=(f.getlength(text)/f.size+tracking*(len(text)-1)/1000)*size
    tx=x+scale*(advance*anchor-a*size/f.size)
    slope=layer.get('slope',0)
    ty=(y+b)/2-(t+d)*size/(2*f.size)+slope*(tx-(x+r)/2)/scale
    return dict(text=text,font=name,fontSize=round(size,3),alignment=align,style=style,
                scale=round(scale,6),tracking=tracking,color=color,x=round(tx,3),y=round(ty,3),
                slope=slope,box=box,outline=None,stroke=0)

def bounds(layer):
    if layer.get('text'):return layer['text']['box']
    return layer.get('bounds')

def edit_region(m, layer):
    t=layer['text']
    if t.get('region'):return t['region']
    x,y,r,b=t['box']
    gap=max(3,round((b-y)*.28))
    left,right=min(x,gap),max(r,m['width']-gap)
    for other in m['layers']:
        if other is layer or not other.get('visible',True) or not bounds(other):continue
        u,v,j,k=bounds(other)
        if min(b,k)<=max(y,v):continue
        if j<=x:left=max(left,min(x,j+gap))
        if u>=r:right=min(right,max(r,u-gap))
    if layer.get('role')=='cell':return [x,y,r,b]
    if t.get('alignment')=='right':right=r
    elif t.get('alignment')=='center':
        half=min((x+r)/2-left,right-(x+r)/2)
        left,right=round((x+r)/2-half),round((x+r)/2+half)
    else:left=x
    return [left,y,right,b]

def edit(m, layer, text, warn):
    """Prefer free space, then smaller type. Wrap only within an explicit paragraph region."""
    if not text.strip() or len(text)>2048:raise ValueError('请填写有效文字，长文请分段')
    orig=layer['text']
    name=orig['font']
    region=edit_region(m,layer)
    x,y,r,b=region
    if not (0<=x<r<=m['width'] and 0<=y<b<=m['height']):raise ValueError('文字编辑区超出画布')
    align=orig.get('alignment','left')
    ratio={'left':0,'center':.5,'right':1}[align]
    size=orig['fontSize']
    ink=tuple(orig['color'])
    paragraph=bool(orig.get('paragraph'))
    if '\n' in text and not paragraph:raise ValueError('多行文字需指定段落范围')
    if re.search('[\u3400-\u9fff]',text) and name in sum((FACES[k] for k in ('script','hand','italic')),()):
        name='STKaiti'
        warn.append('中文改字采用楷体 '+layer['name'])
    stroke=orig.get('stroke',0)
    up=3
    if size<=0 or size>4096:raise ValueError('无效字号')
    for percent in range(100,44,-2):
        sz=round(size*percent/100*up)
        if sz<max(6,min(10,size)*up):break
        font=face(name,sz)
        lines=[]
        for segment in text.split('\n'):
            if paragraph:
                row=''
                length=0
                for ch in segment:
                    advance=font.getlength(ch)
                    if row and length+advance>(r-x-2*stroke)*up:
                        lines.append(row)
                        row=''
                        length=0
                    row+=ch
                    length+=advance
                lines.append(row)
            else:lines.append(segment)
        leading=round(sz*1.24)
        if (len(lines)-1)*leading>(b-y)*up+sz:continue
        if any(font.getlength(line)>(r-x)*up+sz*2 for line in lines):continue
        rects=[measure(font,row) if row.strip() else (0,0,0,0) for row in lines]
        top=min(box[1]+i*leading for i,box in enumerate(rects))
        bot=max(box[3]+i*leading for i,box in enumerate(rects))
        width=max(q[2]-q[0] for q in rects)
        if width+2*stroke*up>(r-x)*up or bot-top+2*stroke*up>(b-y)*up+1:continue
        im=Image.new('RGBA',((r-x)*up,(b-y)*up))
        base=round((im.height-(bot-top))*(0 if paragraph else .5))-top+(stroke*up if paragraph else 0)
        for i,(line,rect) in enumerate(zip(lines,rects)):
            origin=round((im.width-(rect[2]-rect[0])-2*stroke*up)*ratio)+stroke*up-rect[0]
            ImageDraw.Draw(im).text((origin,base+i*leading),line,font=font,anchor='ls',fill=ink,
                stroke_width=stroke*up,stroke_fill=tuple(orig.get('outline') or ink))
        im=im.resize((r-x,b-y),Image.Resampling.LANCZOS)
        bb=im.getbbox()
        if not bb:break
        spec=dict(orig,text=text,font=name,scale=1,horizontalScale=1,slope=0,tracking=0,
            fontSize=sz/up,x=x+(origin+font.getlength(lines[0])*ratio)/up,y=y+base/up,
            box=[x+bb[0],y+bb[1],x+bb[2],y+bb[3]],region=region)
        if paragraph:
            spec.update(x=x,y=y,leading=leading/up,boxBounds=[0,0,r-x,b-y])
        if percent<76:warn.append('较长文字已调整字号，请复核 '+layer['name'])
        if orig.get('slope'):warn.append('替换后的文字已改为水平排版 '+layer['name'])
        return im.crop(bb),spec
    raise ValueError('文字超出可用区域，请扩大排版范围或分行 · '+layer['name'])

