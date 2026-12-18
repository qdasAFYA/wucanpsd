"""Offline, plan-driven layered reconstruction. Source assets stay in the task directory."""
import json
import re
import cv2 as cv
import numpy as np
from PIL import Image,ImageOps,ImageDraw,ImageChops
import rebuild_poster_layers as tools
from reconstruct import rgb
from lettering import metadata,edit
from surfaces import separate,substrate,ink,rgba

def role_of(l):
    role=l.get('role','auto')
    if role!='auto':return role
    name=l['name']
    if l['kind']=='text':
        return 'title' if re.search('主标题|headline',name,re.I) else 'body'
    if re.search('二维码|条码|qr.?code|barcode|认证',name,re.I):return 'protected'
    if re.search('相片|照片|婚纱照|实景图|效果图|平面图|实拍图|photo|地图|插图|建筑图',name,re.I):return 'photo'
    if re.search('线稿|藤蔓|墨迹|手绘线|花边',name):return 'lineart'
    return 'subject'

def shape(layer,box,color,border,stroke,points):
    x,y,r,b=box
    kind=layer['kind']
    left,top=min(x,r),min(y,b)
    pad=stroke if kind=='line' else 0
    left=max(0,left-pad)
    top=max(0,top-pad)
    im=Image.new('RGBA',(max(x,r)-left+pad+1,max(y,b)-top+pad+1))
    draw=ImageDraw.Draw(im)
    coords=(x-left,y-top,r-left,b-top)
    g=dict(kind=kind,box=box,fill=color,outline=border,stroke=stroke)
    if layer.get('curves'):
        # Control-in, anchor, control-out. Raster and native vector consume the same knots.
        knots=layer['curves']
        if kind!='path' or len(knots)<3 or len(knots)>512 or any(len(k)!=6 for k in knots):
            raise ValueError('无效贝塞尔路径')
        g['curves']=knots
        t=np.linspace(0,1,48)[:,None]
        pieces=[]
        for a,z in zip(knots,knots[1:]+knots[:1]):
            pieces.append((1-t)**3*np.array(a[2:4])+3*t*(1-t)**2*np.array(a[4:6])+
                          3*t*t*(1-t)*np.array(z[:2])+t**3*np.array(z[2:4]))
        path=np.vstack(pieces)-[left,top]
        if (path<0).any() or (path>[r-x,b-y]).any():raise ValueError('曲线超出图形边界')
        factor=4 if im.width*im.height<1500000 else 1
        tmp=Image.new('L',(im.width*factor,im.height*factor))
        ImageDraw.Draw(tmp).polygon([tuple(q) for q in path*factor],fill=255)
        im=Image.new('RGBA',im.size,color)
        im.putalpha(tmp.resize(im.size,Image.Resampling.LANCZOS))
    elif kind=='line':
        draw.line(coords,fill=border or color or (222,222,222),width=stroke)
    elif kind=='path':
        if len(points)<3:raise ValueError('路径至少需要三个点')
        draw.polygon([(u-left,v-top) for u,v in points],fill=color,outline=border,width=stroke)
        g['points']=points
    else:
        drawshape=draw.ellipse if kind=='ellipse' else draw.rectangle
        drawshape((0,0,r-x-1,b-y-1),fill=color,outline=border,width=stroke)
    if layer.get('gradient'):
        if border or len(layer['gradient'])!=2:raise ValueError('渐变填充需要两个端点色，描边请独立分层')
        colors=[rgb(c) for c in layer['gradient']]
        g['gradient']=colors
        a=im.getchannel('A')
        lo,first,hi,last=a.getbbox()
        ramp=np.uint8(np.rint(np.linspace(colors[0],colors[1],last-first)))
        im=Image.new('RGBA',im.size)
        im.paste(Image.fromarray(ramp[:,None,:]).resize((hi-lo,last-first)),(lo,first))
        im.putalpha(a)
    return im,left,top,g

def reconstruct(source,plan,out):
    photo=ImageOps.exif_transpose(Image.open(source)).convert('RGBA')
    ow,oh=photo.size
    if plan.get('canvas') and list(photo.size)!=plan['canvas']:raise ValueError('标注画布尺寸与原图不一致')
    edge=plan.get('edge',0)
    if edge in (2048,4096):
        scale=min(edge/max(ow,oh),(8400000/(ow*oh))**.5)
        photo=photo.resize((max(1,round(ow*scale)),max(1,round(oh*scale))),Image.Resampling.LANCZOS)
    w,h=photo.size
    src=np.array(photo.convert('RGB'))
    alpha=np.asarray(photo.getchannel('A'))
    paper=np.median(src[::12,::12],axis=(0,1))
    bg=plan['background']
    pattern=bg.get('mode','paper' if plan['profile']=='wedding' and paper.mean()>195 else 'repair')
    out.mkdir(parents=True,exist_ok=True)
    (out/'layers').mkdir(exist_ok=True)
    warnings=[]
    manifest=dict(width=w,height=h,preview='preview.png',layers=[],warnings=warnings,quality=plan['quality'],profile=plan['profile'])
    tools.save_layer(out,manifest,'reference_hidden',photo,False,.45)
    occupied=np.zeros((h,w),np.uint8)
    above=np.zeros_like(occupied)
    def pixel(coords,origin=False):
        return [round(v*((h/oh if i%2 else w/ow) if origin else (h/1000 if i%2 else w/1000))) for i,v in enumerate(coords)]
    def save(l,img,px,py,group,**more):
        bound=img.getbbox()
        if not bound:raise ValueError('空层，请检查标注 '+l['name'])
        u,v,j,k=bound
        x,y=px+u,py+v
        patch=img.crop(bound)
        if x<0 or y<0 or x>=w or y>=h:raise ValueError('区域越界 '+l['name'])
        patch=patch.crop((0,0,min(w-x,patch.width),min(h-y,patch.height)))
        visible=l.get('visible',True)
        tools.save_layer(out,manifest,l['name'],patch,visible,l.get('opacity',1))
        spec=manifest['layers'][-1]
        spec.update(x=x,y=y,bounds=[x,y,x+patch.width,y+patch.height],group=l.get('group') or group,**more)
        if visible:
            roi=np.s_[y:y+patch.height,x:x+patch.width]
            a=np.asarray(patch.getchannel('A'))
            above[roi]=np.maximum(above[roi],a)
            occupied[roi]|=np.uint8(a>2)
    for l in plan['layers']:
        box=pixel(l['box'])
        x,y,r,b=box
        role=role_of(l)
        if l.get('curves'):
            l=dict(l,curves=[[v*(h/oh if i%2 else w/ow) for i,v in enumerate(k)] for k in l['curves']])
        kind=l['kind']
        name=l['name']
        if kind!='line' and (x>=r or y>=b):raise ValueError('无效区域 '+name)
        fill=rgb(l['color']) if l.get('color') else None
        border=rgb(l['outline']) if l.get('outline') else None
        stroke=max(1,min(50,round(l.get('stroke',0)*w/1000)))
        points=[pixel(pt) for pt in l.get('polygon',[])]
        if any(not (0<=u<=w and 0<=v<=h) for u,v in points):raise ValueError('请校正轮廓 '+name)
        roi=np.s_[y:b,x:r]
        if kind=='text':
            text=l['text']
            opts=dict(l)
            if l.get('size'):opts['size']=l['size']*h/oh
            color=fill or ((25,25,25) if paper.mean()>125 else (255,255,255))
            fresh=l.get('typeset') or not l.get('visible',True) or '\n' in text
            a=np.ones((b-y,r-x),'f') if fresh else ink(src[roi],color,l.get('method','auto'))
            if not fresh:a[above[roi]>24]=0
            if l.get('visible',True) and not l.get('overArtwork'):occupied[roi]=1
            ys,xs=np.where(a>.30)
            if len(xs)<3:
                warnings.append('无法可靠分离原字形，按字体重排 '+name)
                fresh=True
                a[:]=1
                ys,xs=np.where(a>.3)
            tight=[int(x+xs.min()),int(y+ys.min()),int(x+xs.max()+1),int(y+ys.max()+1)]
            glyph=rgba(color,a)
            tile=glyph.getchannel('A').crop((tight[0]-x,tight[1]-y,tight[2]-x,tight[3]-y))
            if layer_text:=next((line for line in text.splitlines() if line.strip()),''):
                spec=metadata(layer_text,opts,tight,tile,color,warnings)
            else:raise ValueError('空白文字 '+name)
            if border:spec.update(outline=border,stroke=stroke)
            if l.get('region'):spec['region']=pixel(l['region'],True)
            if l.get('paragraph') or '\n' in text:
                spec.update(paragraph=True,region=box,fontSize=opts.get('size',min(32,(b-y)/max(1,len(text.splitlines())))))
                fresh=True
            if fresh or border:
                spec.setdefault('region',box)
                glyph,spec=edit(manifest,dict(text=spec,name=name),text,warnings)
                x,y=spec['box'][:2]
            save(l,glyph,x,y,'标题' if role=='title' else '可编辑文字',text=spec,role=role)
        elif kind=='bitmap':
            literal=role in ('photo','protected')
            if (r-x)*(b-y)>(.57 if literal else .84)*w*h:raise ValueError('区域过大，请复核主体轮廓 '+name)
            if role=='subject' and len(set(map(tuple,points)))<6:raise ValueError('请精确标注主体轮廓 '+name)
            if literal and l.get('visible',True) and not points:
                points=[[x,y],[r,y],[r,b],[x,b]]
            if points and len(points)<3:raise ValueError('请检查轮廓 '+name)
            img=separate(src[roi],role,l,fill or (12,9,9),paper,above[roi])
            if l.get('marks'):
                for mark in l['marks']:
                    u,v,j,k=pixel(mark,True)
                    tile=src[v:k,u:j]
                    neutral=np.clip((20.-tile[:,:,0]+tile[:,:,2])/17,0,1)
                    a=np.uint8(neutral*np.clip((neutral-.06)*1.7,0,1)*255)
                    img.alpha_composite(Image.fromarray(np.dstack((tile,a))),(u-x,v-y))
            mask=img.getchannel('A')
            if points:
                region=Image.new('L',img.size)
                ImageDraw.Draw(region).polygon([(px-x,py-y) for px,py in points],fill=255)
                if role=='subject' and region.histogram()[0]<region.width*region.height*.045:raise ValueError('请勿切片 '+name)
                mask=ImageChops.multiply(region,mask)
            if role=='subject':
                from PIL import ImageFilter
                mask=mask.filter(ImageFilter.GaussianBlur(.65))
            img.putalpha(ImageChops.multiply(mask,Image.fromarray(alpha[roi])))
            main=role in ('photo','subject') and (r-x)*(b-y)>.015*w*h
            smart=main and plan['quality']=='designer' and l.get('smart',True)
            save(l,img,x,y,'照片与主体' if main else '独立装饰',role=role,main=l.get('main',main),smartObject=smart,
                 editableMask=plan['quality']=='designer' and role in ('lineart','engraving','illustration','foil') and not smart)
        else:
            img,px,py,g=shape(l,box,fill,border,stroke,points)
            save(l,img,px,py,'矢量图形',geometry=g,role='shape')
            # Shadows are separate soft layers; they never bake into a replacement photograph.
            if l.get('shadow'):
                from PIL import ImageFilter
                shadow=l['shadow']
                offset=pixel(shadow['offset'],True)
                radius=min(100,max(.5,shadow['radius']*w/ow))
                mask=Image.new('L',(w,h))
                mask.paste(img.getchannel('A'),(px+offset[0],py+offset[1]))
                shade=Image.new('RGBA',(w,h),rgb(shadow.get('color'),'#000000'))
                shade.putalpha(mask.filter(ImageFilter.GaussianBlur(radius)))
                save(dict(l,name=name+' · 投影',opacity=shadow.get('opacity',.25)),shade,0,0,'矢量图形',role='shadow')
    if any(v.get('role')=='masked' for v in manifest['layers']):
        warnings.append('遮挡的姓名或标识按原稿保留，不推测被挡文字')
    if len(manifest['layers'])<2:raise ValueError('没有可输出的图层')
    if not any(l.get('visible') for l in manifest['layers']):raise ValueError('没有可见的图层')
    clean=substrate(src,occupied,pattern,rgb(bg['top']),rgb(bg['bottom']),warnings)
    tools.save_layer(out,manifest,'重建背景',Image.fromarray(clean).convert('RGBA'))
    manifest['layers'][-1].update(group='纸张底色' if pattern=='paper' else '背景',role='background')
    tools.compose(out,manifest).convert('RGB').save(out/'preview.png')
    (out/'layer_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    (out/'图层说明.txt').write_text('文字保留原图笔画预览，换字时使用近似字体。逐行文字独立编辑，长标题优先使用留白。照片与装饰按原稿分离，遮挡部分与背景为推算。隐藏参考层用于对照。\n')

