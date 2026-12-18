#!/usr/bin/env node
const fs = require("fs");
const path = require("path");
const { PNG } = require("pngjs");
const { writePsdBuffer } = require("ag-psd");

const { randomUUID } = require("crypto");
const linkedFiles = [];
require('ag-psd').initializeCanvas(
  () => { throw Error('Canvas not required for raw pixels'); }, undefined,
  (width,height) => ({width,height,data:new Uint8ClampedArray(4*width*height)}));
function usage() {
  console.error("Usage: node write_layered_psd.js <layer_manifest.json> <output.psd>");
  process.exit(2);
}

if (process.argv.length < 4) usage();

const manifestPath = path.resolve(process.argv[2]);
const outputPath = path.resolve(process.argv[3]);
const root = path.dirname(manifestPath);
const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));

fs.mkdirSync(path.dirname(outputPath),{recursive:true});
function readPng(relPath) {
  const png = PNG.sync.read(fs.readFileSync(path.join(root, relPath)));
  return {
    width: png.width,
    height: png.height,
    data: new Uint8ClampedArray(png.data.buffer, png.data.byteOffset, png.data.byteLength),
  };
}

function findBounds(imageData) {
  const { width, height, data } = imageData;
  let left = width;
  let top = height;
  let right = -1;
  let bottom = -1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (data[(y * width + x) * 4 + 3] > 0) {
        if (x < left) left = x;
        if (x > right) right = x;
        if (y < top) top = y;
        if (y > bottom) bottom = y;
      }
    }
  }
  if (right < left || bottom < top) return null;
  return { left, top, right: right + 1, bottom: bottom + 1 };
}

function cropImageData(imageData, bounds) {
  const width = bounds.right - bounds.left;
  const height = bounds.bottom - bounds.top;
  const out = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    const start = ((bounds.top + y) * imageData.width + bounds.left) * 4;
    out.set(imageData.data.subarray(start, start + width * 4), y * width * 4);
  }
  return { width, height, data: out };
}

function color(rgb) {
  const value = rgb || [20, 42, 25];
  return { r: value[0], g: value[1], b: value[2] };
}

function makeTextData(spec, bounds) {
  if (!spec) return undefined;
  return {
    text: spec.text,
    transform: [spec.scale ?? 1, spec.slope ?? 0, 0, 1, spec.x ?? bounds.left, spec.y ?? bounds.top],
    antiAlias: "smooth",
    orientation: "horizontal",
    top: bounds.top,
    left: bounds.left,
    bottom: bounds.bottom,
    right: bounds.right,
    shapeType: spec.boxBounds ? "box" : "point",
    ...(spec.boxBounds ? {boxBounds:spec.boxBounds} : {}),
    style: {
      font: { name: spec.font || "Helvetica" },
      fontSize: spec.fontSize || 24,
      ...(spec.leading ? {autoLeading:false,leading:spec.leading} : {}),
      tracking: spec.tracking || 0,
      horizontalScale: spec.horizontalScale ?? 1,
      fillColor: color(spec.color),
      fillFlag: true,
    },
    paragraphStyle: { justification: spec.alignment || "center" },
    styleRuns: [
      {
        length: spec.text.length,
        style: {
          font: { name: spec.font || "Helvetica" },
          fontSize: spec.fontSize || 24,
      ...(spec.leading ? {autoLeading:false,leading:spec.leading} : {}),
          tracking: spec.tracking || 0,
      horizontalScale: spec.horizontalScale ?? 1,
          fillColor: color(spec.color),
          fillFlag: true,
        },
      },
    ],
    paragraphStyleRuns: [{ length: spec.text.length, style: { justification: spec.alignment || "center" } }],
  };
}

function addGeometry(layer, shape) {
  const {kind, box: [x,y,r,b], fill, outline, stroke} = shape;
  const sharp = (x,y) => ({linked: false, points:[x,y,x,y,x,y]});
  let knots = [sharp(x,y),sharp(r,y),sharp(r,b),sharp(x,b)];
  if (kind === "path" && shape.curves) {
    knots=shape.curves.map(points=>({linked:false,points}));
  } else if (kind === "path") {
    if (!shape.points || shape.points.length<3) throw Error('Invalid vector path');
    knots=shape.points.map(p=>sharp(...p));
  }
  if (kind === "ellipse") {
    const a=(r-x)/2, d=(b-y)/2, cx=x+a, cy=y+d, k=0.5522847498;
    const knot = (...points) => ({linked:true, points});
    knots = [knot(cx-k*a,y,cx,y,cx+k*a,y),knot(r,cy-k*d,r,cy,r,cy+k*d),
             knot(cx+k*a,b,cx,b,cx-k*a,b),knot(x,cy+k*d,x,cy,x,cy-k*d)];
  }
  if (kind === "line") {
    const len = Math.hypot(r-x,b-y) || 1;
    const dx = (y-b)*stroke/(2*len), dy = (r-x)*stroke/(2*len);
    knots = [sharp(x+dx,y+dy),sharp(r+dx,b+dy),sharp(r-dx,b-dy),sharp(x-dx,y-dy)];
  }
  layer.vectorMask = { paths: [{open:false,operation:"combine",fillRule:"non-zero",knots}] };
  layer.vectorFill = {type:"color",color:color(fill || outline || [222,222,222])};
  if(shape.gradient){
    if(shape.gradient.length!==2) throw Error('Expected 2 gradient stops');
    layer.vectorFill={type:'solid',name:'纵向渐变',style:'linear',angle:-90,align:true,scale:1,
      colorStops:shape.gradient.map((c,i)=>({location:i,midpoint:.5,color:color(c)})),
      opacityStops:[0,1].map(location=>({location,midpoint:.5,opacity:1}))};
  }
  if (outline && kind !== "line") {
    layer.vectorStroke = {strokeEnabled:true, fillEnabled:!!fill, lineWidth:{value:stroke,units:"Pixels"},
      lineAlignment:"inside",opacity:1,content:{type:"color",color:color(outline)}};
  }
}

function buildLayer(layerSpec) {
  const full = readPng(layerSpec.file);
  if(layerSpec.opacity!=null&&!(layerSpec.opacity>=0&&layerSpec.opacity<=1))throw Error('Invalid opacity '+layerSpec.name);

  // Only explicitly reviewed opaque, smooth backing rectangles. Coordinates in canvas pixels.
  for(const box of layerSpec.cleanTextBoxes||[]){
    const {data:d,width:w,height:h}=full
    const [x,y,r,b]=box.map((v,i)=>v-(i%2?(layerSpec.y||0):(layerSpec.x||0)))
    if(layerSpec.text||layerSpec.geometry||box.length!==4||!box.every(Number.isInteger)||x<0||y<0||r>w||b>h||r<=x||b-y<5)throw Error('Invalid cleanTextBoxes '+layerSpec.name)
    const idx=(i,j)=>4*(j*w+i)
    for(let j=y;j<b;j++)for(let i=x;i<r;i++)if(d[idx(i,j)+3]!==255)throw Error('Transparent backing '+layerSpec.name)
    for(let i=x;i<r;i++)for(let c=0;c<3;c++){
      const sample=j=>{let a=[];for(let k=Math.max(x,i-8);k<Math.min(r,i+9);k++)a.push(d[idx(k,j)+c]);return a.sort((a,b)=>a-b)[a.length>>1]}
      const u=sample(y),v=sample(b-1)
      for(let j=y+1;j<b-1;j++)d[idx(i,j)+c]=Math.round(u+(v-u)*(j-y)/(b-y-1))
    }
  }
  const bounds = findBounds(full);
  if (!bounds) {
    return {
      name: layerSpec.name,
      hidden: layerSpec.visible === false,
      opacity: layerSpec.opacity == null ? 1 : Number(layerSpec.opacity),
    };
  }
  const dx=layerSpec.x??0,dy=layerSpec.y??0;
  if(!Number.isInteger(dx)||!Number.isInteger(dy))throw Error('Invalid pixel offset');
  bounds.left+=dx;bounds.right+=dx;bounds.top+=dy;bounds.bottom+=dy;
  const layer = {
    name: layerSpec.name,
    left: bounds.left,
    top: bounds.top,
    imageData: cropImageData(full, {left:bounds.left-dx,right:bounds.right-dx,top:bounds.top-dy,bottom:bounds.bottom-dy}),
    hidden: layerSpec.visible === false,
    opacity: layerSpec.opacity == null ? 1 : Number(layerSpec.opacity),
  };
  let spec0=layerSpec.text;
  if(spec0 && !spec0.alignment && (layerSpec.role==='cell'||layerSpec.role==='body'||/规格表|参数表|表格/.test(layerSpec.g||layerSpec.group||''))){
    spec0={...spec0,alignment:'left',x:spec0.anchorX??bounds.left}
  }
  const text = makeTextData(spec0, bounds);
  if (text) {
    layer.text = text;
    const spec = layerSpec.text;
    if (spec.stroke && spec.outline) {
      layer.effects = { stroke: [{
        enabled: true, size: { value: spec.stroke, units: "Pixels" }, position: "outside",
        fillType: "color", blendMode: "normal", opacity: 1, color: color(spec.outline)
      }] };
    }
  }
  if (text && layerSpec.text.outerStroke) {
    const rim=layerSpec.text.outerStroke;
    layer.effects ??= {stroke:[]};
    layer.effects.stroke.push({enabled:true,size:{value:rim.stroke,units:"Pixels"},position:"outside",
      fillType:"color",blendMode:"normal",opacity:1,color:color(rim.outline)});
  }
  if (layerSpec.geometry) addGeometry(layer, layerSpec.geometry);
  if(layerSpec.smartObject){
    if(text || layerSpec.geometry) throw Error('Smart object must be an image');
    const {left:x,top:y,bottom:b,right:r}=bounds;
    const {width,height,data}=layer.imageData;
    const id=randomUUID();
    const png=PNG.sync.write({width,height,data:Buffer.from(data)});
    linkedFiles.push({id,name:'image-'+(linkedFiles.length+1)+'.png',type:'png ',creator:'8BIM',data:png});
    layer.placedLayer={id,placed:randomUUID(),type:'raster',width,height,transform:[x,y,r,y,r,b,x,b]};
  }
  if(layerSpec.editableMask){
    if(text || layerSpec.geometry || layerSpec.smartObject) throw Error('Mask expects a raster layer');
    const {width,height,data}=layer.imageData, mask=new Uint8ClampedArray(data.length);
    for(let i=0;i<data.length;i+=4){
      mask[i]=mask[i+1]=mask[i+2]=data[i+3];
      mask[i+3]=data[i+3]=255;
    }
    layer.mask={...bounds,defaultColor:0,imageData:{width,height,data:mask}};
  }
  return layer;
}

// Preserve stacking order, including non-contiguous sections with identical labels.
const children=[],notes=[],fonts=new Set(),critical=[],source=manifest.layers.map(buildLayer);
const stack=[];
const folders=s=>[s.group||s.g||''].flat().filter(Boolean).map(String);
for(let i=source.length-1;i>=0;i--){
  const l=source[i],s=manifest.layers[i],keys=folders(s);
  let j=0;
  while(j<stack.length && j<keys.length && stack[j].name===keys[j])j++;
  stack.length=j;
  for(;j<keys.length;j++){
    const group={name:keys[j],opened:false,children:[]};
    (stack.at(-1)?.children||children).push(group);
    stack.push(group);
  }
  (stack.at(-1)?.children||children).push(l);
  if(!l.imageData){notes.push('空层 '+l.name);continue}
  if(l.left<0||l.top<0||l.left+l.imageData.width>manifest.width||l.top+l.imageData.height>manifest.height)notes.push('越界 '+l.name)
  if(s.name==='reference_hidden'&&!l.hidden)throw Error('Reference must be hidden')
  if(s.text){
    const t=l.text,scale=t.transform[0]*t.style.horizontalScale
    if(!t.text.trim()||!(scale>0)||!Number.isFinite(scale)||!(t.style.fontSize>0))throw Error('Invalid type '+l.name)
    fonts.add(t.style.font.name)
    if(scale<.75||scale>1.35)notes.push('字宽 '+Math.round(scale*100)+'% '+t.text)
    if(t.style.fontSize<12)notes.push('小字 '+t.text)
    if(/[0-9]|[≤≥℃×%]|www\.|@/.test(t.text))critical.push(t.text)
  }
}
const width=manifest.width,height=manifest.height;

function compose(layers, skip=()=>false){
 const data=Buffer.alloc(width*height*4);
 for(let k=layers.length-1;k>=0;k--){
  const l=layers[k];
  if(l.hidden || skip(l,k) || !l.imageData)continue;
  const p=l.imageData,mask=l.mask?.imageData;
  const opacity=Math.round(255*(l.opacity??1))/255;
  for(let y=0;y<p.height;y++)for(let x=0;x<p.width;x++){
   const X=l.left+x,Y=l.top+y;
   if(X<0||Y<0||X>=width||Y>=height)continue;
   const i=4*(y*p.width+x),j=4*(Y*width+X);
   const a=p.data[i+3]*opacity/255*(mask ? mask.data[i]/255 : 1);
   if(!a)continue;
   const q=data[j+3]/255*(1-a);
   for(let c=0;c<3;c++)data[j+c]=Math.round((p.data[i+c]*a+data[j+c]*q)/(a+q));
   data[j+3]=Math.round(255*(a+q));
  }
 }
 return {width,height,data};
}
if(source.some(l=>l.text)){
 const {data}=compose(source,l=>l.text);
 fs.writeFileSync(outputPath+'.no-text.png',PNG.sync.write({width,height,data}));
 for(const l of source){
  if(!l.text||l.hidden||!l.imageData)continue
  const p=l.imageData;let n=0,sum=0,m=0,base=0,ink=0,paper=0,edge=0
  for(let y=0;y<p.height;y++)for(let x=0;x<p.width;x++){
   const X=l.left+x,Y=l.top+y
   if(X<1||Y<1||X>=width-1||Y>=height-1)continue
   const i=4*(Y*width+X)+1,a=p.data[4*(y*p.width+x)+3]
   const v=Math.abs(data[i]-(data[i-4]+data[i+4]+data[i-width*4]+data[i+width*4])/4)
   if(a>80){sum+=v;ink+=data[i];if(Y>3&&Y<height-4)edge+=data[i]-(data[i-width*12]+data[i+width*12])/2;n++}else if(a<5){base+=v;paper+=data[i];m++}
  }
  if(n>30&&m>30&&(sum/n>base/m*1.4+.55||Math.abs(edge/n)>.65||Math.abs(ink/n-paper/m)>1.7&&Math.abs(edge/n)>.3))notes.push('疑似底板残字，隐藏文字复核 '+l.name)
 }
}
// Never use a possibly stale composite supplied by the caller.
const composite=compose(source);
const psd={width,height,imageData:composite,children};
if(linkedFiles.length)psd.linkedFiles=linkedFiles;
const main=manifest.layers.map((s,i)=>s.main?i:-1).filter(i=>i>=0);
if(main.length)fs.writeFileSync(outputPath+'.no-main.png',PNG.sync.write(compose(source,(_,i)=>main.includes(i))));
if(manifest.ppi){
  const p=manifest.ppi
  if(!Number.isFinite(p)||p<=0||p>10000)throw Error('Invalid resolution')
  psd.imageResources={resolutionInfo:{horizontalResolution:p,verticalResolution:p,horizontalResolutionUnit:'PPI',verticalResolutionUnit:'PPI',widthUnit:'Centimeters',heightUnit:'Centimeters'}}
}
const {readPsd}=require('ag-psd'),opts={useImageData:true,skipThumbnail:true}
const bytes=writePsdBuffer(psd,{useImageData:true,generateThumbnail:false}),checked=readPsd(bytes,opts)
const flat=r=>r.children.flatMap(l=>l.children?flat(l):[l])
const ls=flat(checked).reverse(),ts=ls.filter(l=>l.text);
function hierarchy(tree,parent=[]){
  return tree.children.flatMap(l=>l.children?hierarchy(l,[...parent,l.name]):[parent]);
}
const paths=hierarchy(checked).reverse();
const equal=(a,b)=>a&&b&&a.width===b.width&&a.height===b.height&&Buffer.from(a.data).equals(Buffer.from(b.data));
if(checked.width!==width||checked.height!==height||ls.length!==source.length)throw Error('PSD structure mismatch')
ls.forEach((l,i)=>{
 const a=source[i]
 if(JSON.stringify(paths[i])!==JSON.stringify(folders(manifest.layers[i])))throw Error('Layer group mismatch '+a.name);
 if(a.imageData && (!equal(a.imageData,l.imageData)||a.left!==l.left||a.top!==l.top))throw Error('Pixel mismatch '+a.name);
 if(a.mask&&!equal(a.mask.imageData,l.mask?.imageData))throw Error('Mask mismatch '+a.name);
 if(a.vectorFill?.type==='solid' && l.vectorFill?.type!=='solid')throw Error('Gradient missing '+a.name);
 if(a.placedLayer){
   const stored=checked.linkedFiles?.find(f=>f.id===l.placedLayer?.id);
   const original=linkedFiles.find(f=>f.id===a.placedLayer.id);
   if(!stored?.data || !original.data.equals(Buffer.from(stored.data)))throw Error('Embedded asset mismatch '+a.name);
 }
 if(a.name!==l.name||!!a.hidden!==!!l.hidden||!!a.vectorMask!==!!l.vectorMask||a.text?.text.replace(/\r\n?/g,'\n')!==l.text?.text.replace(/\r\n?/g,'\n'))throw Error('Layer mismatch '+a.name)
 if(manifest.layers[i].text&&!l.text)throw Error('Missing text '+a.name)
})
if(!ls.some(l=>l.name==='reference_hidden'&&l.hidden))throw Error('Missing hidden reference_hidden')
const recomposed=compose(ls);
if(!equal(recomposed,composite))throw Error('Decoded layers do not reproduce the proof');
if(!equal(checked.imageData,composite) && composite.data.every((v,i)=>i%4!==3||v===255))throw Error('PSD composite mismatch');
if(ts.length){
 const sample=ts.reduce((a,b)=>a.text.style.fontSize>b.text.style.fontSize?a:b)
 sample.text.text='改字测试'
 if(!flat(readPsd(writePsdBuffer(checked),{skipLayerImageData:true,skipCompositeImageData:true,skipThumbnail:true})).some(l=>l.text?.text==='改字测试'))throw Error('Text writeback failed')
}
const report=[...(ts.length?['请打开 .no-text.png 复核文字底板，纹理和渐变可能误报或漏报。']:[]),width+' × '+height+' px · RGB · '+(manifest.ppi?manifest.ppi+' PPI':'未指定印刷尺寸'),ls.length+' 个图层，文字 '+ts.length+'，矢量 '+ls.filter(l=>l.vectorMask).length+'，位图 '+ls.filter(l=>!l.vectorMask&&!l.text).length,
'已逐层回读像素、位置、分组和蒙版，并重新合成校验。嵌入对象 '+linkedFiles.length+'，独立蒙版 '+ls.filter(l=>l.mask).length,'字体 '+[...fonts].join('、'),'已核对图层名称、顺序、文字内容、显隐和矢量结构。'+(ts.length?'已做副本改字回读。':'无可编辑文字。'),
'未验证 Photoshop 实机换字、字体授权、印刷色彩和出血。','需复核 '+notes.length+' 项',...notes,'请逐项校对以下数值和联系方式',...critical].join('\n')
fs.mkdirSync(path.dirname(outputPath),{recursive:true})
fs.writeFileSync(outputPath+'.check.txt',report+'\n')
fs.writeFileSync(outputPath,bytes)
if(manifest.preview==='preview.png' && !manifest.layers.some(l=>path.resolve(root,l.file)===path.join(root,'preview.png')))fs.writeFileSync(path.join(root,'preview.png'),PNG.sync.write(composite))
console.log(outputPath)
