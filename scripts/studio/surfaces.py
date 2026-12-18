"""Source-relative ink coverage, edge decontamination and single-sheet substrate repair."""
import cv2 as cv
import numpy as np
from PIL import Image

def dil(a,n):
    return cv.dilate(np.uint8(a),cv.getStructuringElement(cv.MORPH_ELLIPSE,(n*2+1,n*2+1)))>0

def lum(rgb):
    p=rgb.astype('f')
    return .299*p[:,:,0]+.587*p[:,:,1]+.114*p[:,:,2]

def rgba(color,alpha):
    out=np.zeros((*alpha.shape,4),np.uint8)
    out[:,:,:3]=np.clip(np.rint(color),0,255)
    out[:,:,3]=np.rint(255*np.clip(alpha,0,1))
    out[out[:,:,3]==0]=0
    return Image.fromarray(out)

def matte(src,alpha,paper):
    a=np.clip(alpha,0,1)[:,:,None]
    return rgba((src.astype('f')-np.float32(paper)*(1-a))/np.maximum(.004,a),alpha)

def ink(src,color,method='auto'):
    p=src.astype('f')
    l=lum(p)
    r,g,b=cv.split(p)
    if method in ('red','green','blue'):
        channel=('red','green','blue').index(method)
        signal=p[:,:,channel]
        clean=np.percentile(signal,80)
        gap=max(35,clean-color[channel])
        return np.clip((clean-signal)/gap,0,1)*dil(signal<color[channel]+.57*gap,1)*np.clip((clean-8-signal)/14,0,1)
    ink_l=float(np.dot(color,[.299,.587,.114]))
    lo,hi=np.percentile(l,[8,90])
    sign=1 if abs(ink_l-hi)>=abs(ink_l-lo) else -1
    bg=hi if sign==1 else lo
    shade=sign*(bg-l)
    contrast=max(24,abs(bg-ink_l))
    core=shade>contrast*.47
    red=color[0]-color[1]>40
    if red:
        core&=((r-g>22)&(shade>contrast*.33))|((shade>contrast*.64)&(r-g>11))
        if method=='chroma':core&=(r-g>25)
    elif sign==1 and max(color)-min(color)<30:
        core&=(r-g<28)|(l<88)
    floor=min(7,contrast*.09)
    aa=np.clip(shade/contrast,0,1)*np.clip((shade-floor)/min(19,.15*contrast),0,1)
    if method=='chroma':
        aa*=((r-g>20)|(l<135))*dil(core,1)
    else:
        aa*=dil(core,2)*np.where(dil(core,1),1,np.clip((shade-19)/24,0,1))
    return aa

def separate(src, role, layer, color, paper, above):
    """Pixels above this layer are never used as recovered image detail."""
    p=src.astype('f')
    mask=above>12
    if role=='protected':return Image.fromarray(src).convert('RGBA')
    if role in ('subject','photo','illustration','masked'):
        fixed=src
        if mask.any():
            if mask.mean()>.35:raise ValueError('遮挡过多，请补充干净素材 '+layer['name'])
            repair=dil(mask,2)
            fixed=cv.inpaint(src,255*np.uint8(repair),4,cv.INPAINT_TELEA)
        if role=='illustration':
            delta=fixed.astype('f')-np.float32(paper)
            strength=np.maximum(np.abs(delta).max(2)/230,np.ptp(delta,axis=2)/145)
            a=np.clip((strength-.075)/.155,0,1)
            if layer.get('saturated'):
                a=np.clip((np.ptp(fixed.astype('f'),axis=2)-31)/32,0,1)
            return matte(fixed,a,paper)
        if role=='masked':
            shade=lum(fixed)
            a=np.clip((float(np.median(paper))-shade)/62,0,1)
            a=np.maximum(a,.8*cv.GaussianBlur(dil(shade<163,5).astype('f'),(0,0),3))
            return matte(fixed,a,paper)
        return Image.fromarray(fixed).convert('RGBA')
    if role=='engraving':
        shade=np.clip((np.mean(paper)-lum(src))/203,0,.56)
        shade*=np.clip((shade-.065)/.10,0,1)
        shade*=dil(shade>.16,1)
        flags=dil(mask|((p[:,:,0]-p[:,:,1]>19)&(lum(p)<196)),1)
        a=cv.inpaint(np.uint8(255*shade),255*np.uint8(flags),2,cv.INPAINT_NS).astype('f')/255
        return rgba(color,a)
    if role=='foil':
        shade=(p[:,:,0]-p[:,:,2]-25)/80
        a=np.clip((shade-.042)*1.08,0,.7)*dil(shade>.20,1)
        return rgba(color,a*.68)
    a=ink(src,color,layer.get('method','auto'))
    if layer.get('method')=='chroma':
        a*=np.clip((p[:,:,0]-p[:,:,1]-10)/25,0,1)
    return rgba(color,a)

def substrate(rgb,covered,pattern,top,bottom,warnings):
    h,w=covered.shape
    ramp=np.broadcast_to(np.linspace(top,bottom,h)[:,None,:],rgb.shape)
    if pattern=='gradient':return np.uint8(ramp+.5)
    mask=dil(covered,4)
    if not mask.any():return rgb.copy()
    if pattern=='paper':
        # Sample only uncontaminated patches, with tapered edge weights and a fixed seed.
        bg=rgb[~mask][::7]
        if len(bg):
            med=np.median(bg,axis=0)
            exclude=mask|(np.max(np.abs(rgb.astype('f')-med),axis=2)>45)
            integral=cv.integral(np.uint8(exclude))
            for size in (72,48,32,16):
                if min(w,h)<size:continue
                areas=integral[size:,size:]+integral[:-size,:-size]-integral[size:,:-size]-integral[:-size,size:]
                yy,xx=np.where(areas==0)
                if len(yy)<12:continue
                rng=np.random.default_rng(972)
                step=int(size*.8)
                surface=np.zeros((h+size,w+size,3),'f')
                weight=np.zeros((h+size,w+size,1),'f')
                edge=np.minimum(np.arange(size)+.5,size-.5-np.arange(size))
                t=np.minimum(1,edge/(size-step))
                f=(t[:,None]*t[None,:])[:,:,None]
                for y in range(0,h,step):
                    for x in range(0,w,step):
                        i=rng.integers(len(xx))
                        tile=rgb[yy[i]:yy[i]+size,xx[i]:xx[i]+size]
                        if rng.uniform()<.5:tile=tile[::-1,::-1]
                        surface[y:y+size,x:x+size]+=tile*f
                        weight[y:y+size,x:x+size]+=f
                clean=surface[:h,:w]/np.maximum(weight[:h,:w],.00001)
                blend=cv.GaussianBlur(mask.astype('f'),(0,0),1.25)
                blend[covered>0]=1
                return np.uint8(np.rint(rgb*(1-blend[:,:,None])+clean*blend[:,:,None]))
        warnings.append('干净纸纹样本不足，改用邻域修复')
    if mask.mean()>.84:
        warnings.append('可采样底色不足，请复核重建渐变')
        return np.uint8(ramp+.5)
    # Repair large missing regions at reduced resolution, preserve original texture elsewhere.
    s=min(1,800/max(w,h))
    dim=(max(1,round(w*s)),max(1,round(h*s)))
    result=cv.inpaint(cv.resize(rgb,dim,interpolation=cv.INTER_AREA),
        cv.resize(np.uint8(mask)*255,dim,interpolation=cv.INTER_AREA),4,cv.INPAINT_NS)
    full=cv.resize(result,(w,h),interpolation=cv.INTER_CUBIC)
    return np.where(mask[:,:,None],full,rgb)

