"""Render a validated Codex layout using the design-to-psd layer helpers."""
import json
from functools import lru_cache
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageChops
import rebuild_poster_layers as skill
from fit_layout import refine
from round_subject import tidy_contour

FONTS = {"hand":"Noteworthy","script":"Snell Roundhand","italic":"Times New Roman:style=Italic","calligraphy":"Xingkai SC","kaiti": "Kaiti SC:style=Black", "sans": "PingFang SC",
         "bold": "PingFang SC:style=Semibold", "serif": "Songti SC:style=Bold"}

def rgb(value, fallback="#171717"):
    color = value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback
    return tuple(bytes.fromhex(color[1:]))

@lru_cache(maxsize=16)
def locate_font(style):
    row = subprocess.check_output(["fc-match", "-f",
                                   "%{postscriptname}\n%{file}\n%{index}", FONTS[style]], text=True)
    ps_name, font_path, index = row.splitlines()
    return ps_name, font_path, int(index)

def text_preview(text, box, appearance):
    x, y, r, b = box
    fill, outline, stroke, style = appearance
    name, font_path, index = locate_font(style)
    font = ImageFont.truetype(font_path, 100, index=index)
    l, t, rr, bb = font.getbbox(text, anchor="ls")
    sw = min(40, max(0, round(stroke * (bb - t) / max(1, b - y))))
    if rr <= l or bb <= t:
        raise ValueError("invalid glyph bounds")
    im = Image.new("RGBA", (rr-l+2*sw, bb-t+2*sw))
    ImageDraw.Draw(im).text((sw-l, sw-t), text, font=font, fill=fill, anchor="ls",
                            stroke_width=sw, stroke_fill=outline)
    scale_y = (b-y) / im.height
    scale_x = (r-x) / im.width
    metadata = {"text":text, "font":name, "fontSize":100*scale_y,
                "x":x+(sw-l)*scale_x, "y":y+(sw-t)*scale_y, "alignment":"left",
                "horizontalScale":scale_x/scale_y, "color":fill, "outline":outline, "stroke":stroke}
    return im.resize((r-x,b-y),Image.Resampling.LANCZOS), metadata

def build(source_file, plan_file, out):
    plan = json.loads(plan_file.read_text())
    if plan.get("quality") in ("standard","designer") or (plan.get("quality")=="quick" and plan.get("canvas")):
        from precision import reconstruct
        return reconstruct(source_file,plan,out)
    src = ImageOps.exif_transpose(Image.open(source_file)).convert("RGBA")
    edge=plan.get('edge',2400)
    if edge in (2048,4096):
        factor=min(edge/max(src.size),(8400000/(src.width*src.height))**.5)
        src=src.resize((max(1,round(src.width*factor)),max(1,round(src.height*factor))),Image.Resampling.LANCZOS)
    else:src.thumbnail((2400,2400),Image.Resampling.LANCZOS)
    w,h = src.size
    out.mkdir(parents=True,exist_ok=True)
    (out/"layers").mkdir(exist_ok=True)
    manifest = {"width":w,"height":h,"preview":"preview.png","layers":[]}
    skill.save_layer(out, manifest, "reference_hidden", src, visible=False, opacity=.45)
    for layer in plan["layers"]:
        kind, name = layer["kind"], str(layer["name"])[:72]
        box = tuple(round(max(0,min(1000,n))*(w if i%2==0 else h)/1000)
                    for i,n in enumerate(layer["box"][:4]))
        if len(box)!=4: continue
        x,y,r,b=box
        image=skill.rgba(w,h)
        fill=rgb(layer["color"]) if layer["color"] else None
        border=rgb(layer["outline"]) if layer["outline"] else None
        stroke=max(1,min(50,round(layer["stroke"]*w/1000)))
        if kind=="line":
            draw=ImageDraw.Draw(image)
            draw.line(box, fill=border or fill or (222,222,222), width=stroke)
            skill.save_layer(out,manifest,name,image)
            manifest["layers"][-1]["geometry"]={"kind":"line","box":box,"fill":fill,"outline":border,"stroke":stroke}
            continue
        if x>=r or y>=b: continue
        if kind=="text":
            text=layer["text"]
            if not text: continue
            patch,meta=text_preview(text,box,(fill or (255,255,255),border,stroke if border else 0,layer["font"]))
            image.paste(patch,(x,y))
            meta.update(box=box,style=layer["font"])
            skill.save_layer(out,manifest,name,image,text=meta)
        elif kind in ("rectangle","ellipse"):
            draw=ImageDraw.Draw(image)
            shape=draw.rectangle if kind=="rectangle" else draw.ellipse
            if fill is None and border is None: continue
            shape((x,y,r-1,b-1),fill=fill,outline=border,width=stroke)
            skill.save_layer(out,manifest,name,image)
            manifest["layers"][-1]["geometry"]={"kind":kind,"box":box,"fill":fill,"outline":border,"stroke":stroke}
        elif kind=="bitmap":
            polygon=[(round(max(x,min(r,px*w/1000))),round(max(y,min(b,py*h/1000))))
                     for px,py in layer["polygon"][:2048] if isinstance(px,int) and isinstance(py,int)]
            literal=layer.get('role') in ('photo','protected') or bool(re.search('二维码|条码|QR[ -]?code|barcode|效果图|实景图|平面图|插图|相片|建筑图|照片',name,re.I)) and plan.get('profile') in ('print','architecture','package','card','poster','wedding','sign','product')
            if literal and not polygon:polygon=[(x,y),(r,y),(r,b),(x,b)]
            if len(set(polygon)) < (4 if literal else 6) or (r-x)*(b-y)>w*h*(.52 if literal else .83): raise ValueError("请核实轮廓 "+name)
            polygon=tidy_contour(name,polygon,r-x,b-y)
            mask=Image.new("L",(r-x,b-y))
            ImageDraw.Draw(mask).polygon([(px-x,py-y) for px,py in polygon],fill=255)
            if not literal and mask.histogram()[0] < mask.width*mask.height*.045: raise ValueError("禁止矩形切片 "+name)
            patch=src.crop(box)
            patch.putalpha(ImageChops.multiply(patch.getchannel("A"), mask if literal else mask.filter(ImageFilter.GaussianBlur(.65))))
            image.paste(patch,(x,y))
            skill.save_layer(out,manifest,name,image)
    if len(manifest["layers"])<2: raise ValueError("no usable output layers")
    top=rgb(plan["background"]["top"])
    bottom=rgb(plan["background"]["bottom"])
    ramp=Image.new("RGB",(1,h))
    ramp.putdata([tuple(round(a+(b-a)*y/max(h-1,1)) for a,b in zip(top,bottom)) for y in range(h)])
    skill.save_layer(out,manifest,"重建背景",ramp.resize((w,h)).convert("RGBA"))
    refine(out,manifest)
    skill.compose(out,manifest).convert("RGB").save(out/"preview.png")
    (out/"layer_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    (out/"图层说明.txt").write_text("文字保留为可编辑图层。照片主体按轮廓提取，背景按原图重建。"
        "原图默认隐藏，字号、背景和照片边缘为近似还原。\n")

if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
