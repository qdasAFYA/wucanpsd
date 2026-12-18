const fs=require('fs'),path=require('path'),{spawnSync}=require('child_process'),cli=process.env.PHOTOCRAFT_CLI||'/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli';
const {width:W,height:H,layers,edits={}}=JSON.parse(fs.readFileSync('poster.json','utf8'));
const final='design.psd',preview='preview.png';
const run=(ar,label)=>{let p=spawnSync(cli,ar,{encoding:'utf8',maxBuffer:128e6});fs.writeFileSync(label+'.log',p.stdout||'');if(p.stderr)console.log(p.stderr.slice(-420));if(p.status!==0)throw new Error(label+' '+p.status+' '+p.signal+' '+p.stdout.slice(-1000));console.log(label,'done');return p.stdout};
let args=[],groups={},group=null;
const cmd=(k,p)=>args.push('--cmd',k,'--params',JSON.stringify(p)),used=new Set(),reg=n=>{let base=n,i=1;while(used.has(n))n=base+' '+(++i);used.add(n);if(group)groups[group].push(n);return n},start=n=>{group=n;groups[n]=[]};
function img(n,file,x,y,extra={}){cmd('file.placeEmbedded',{path:path.resolve(file+'.png'),scale:100,fit:false,smartObject:false,center:[x,y]});cmd('layer.setProps',{name:reg(n),...extra})}
const shape=(n,rect,fill,stroke)=>cmd('shape.create',{kind:'rect',name:reg(n),rect,fill,stroke});
const grad=(a,stops)=>({gradient:{stops,angle:a,scale:100,style:'linear',align:true}});
const sh=(size,distance,opacity=83,spread=6)=>cmd('layer.layerStyle.dropShadow',{color:'#350007',distance,size,opacity,spread,angle:112,useGlobalLight:false});
const line=(size,color,add=false)=>cmd('layer.layerStyle.stroke',{size,position:'outside',color,opacity:100,add});
const type=(n,text,x,y,size,font='STKaitiSC-Black',color='#fff6e1',extra={})=>cmd('type.create',{name:reg(n),text,x,y,size,font,color,align:'center',antialias:'smooth',...extra});
const gold=(w)=>{cmd('layer.layerStyle.stroke',{size:w,position:'outside',from:'#ce7725',to:'#fff6b8',angle:90,style:'linear',opacity:100,add:true});};
function letters(n,t,x,y,size,v=100,tracking=0,main=false){
 type(n,t,x,y,size,'STKaitiSC-Black',main?'#fffefb':'#fff2c2',{verticalScale:v,tracking});
 if(main){
   line(Math.max(1,Math.round(size*.0084)),'#fffcf3');gold(Math.round(size*.022));line(Math.round(size*.0335),'#5e1505',true);
   cmd('layer.layerStyle.bevelEmboss',{style:'inner',technique:'smooth',depth:123,direction:'up',size:Math.max(1,Math.round(size*.014)),soften:2,angle:119,altitude:42,useGlobalLight:false,highlightColor:'#ffffff',highlightOpacity:100,shadowColor:'#d58b23',shadowOpacity:24});
   sh(Math.round(size*.05),Math.round(size*.046),94,14);
 }else{
   line(Math.max(1,Math.round(size*.013)),'#e1a34e');line(Math.max(1,Math.round(size*.035)),'#531402',true);
   sh(Math.round(size*.072),Math.round(size*.063),90,12);
 }
}
const texts=layers.filter(l=>l.text).sort((a,b)=>b.h-a.h);
const photos=layers.filter(l=>l.asset);
const circles=layers.filter(l=>l.geometry?.kind==='ellipse');
const contains=(c,t)=>t.cx>=c.x&&t.cx<=c.x+c.w&&t.cy>=c.y&&t.cy<=c.y+c.h;
const isBrand=t=>circles.some(c=>contains(c,t))||(/店名|商标|品牌|圆标|店标/.test(t.name)&&t.w<W*.33);
const main=texts.find(t=>!isBrand(t))||texts[0];
const isMenu=t=>t!==main&&!isBrand(t)&&t.cy>H*.64&&(/[、，,·]/.test(t.text)||/菜单|底部/.test(t.name));
const bound=(n,min,max)=>Math.max(min,Math.min(max,n));
const estimate=t=>Array.from(t).reduce((n,c)=>n+(/^[ -~]$/.test(c)?.53:1),0);
function label(t,role,emphasis=false){
 const columns=estimate(t.text),size=Math.max(10,Math.round(Math.min(t.w/columns*(emphasis?1.045:1.01),t.h*1.17)));
 const v=bound(Math.round(t.h/size*(emphasis?93:101)),78,127);
 const cx=bound(t.cx-(emphasis?size*.07:0),size*columns/2,W-size*columns/2);
 const baseline=bound(Math.round(t.cy+.31*size*v/100),Math.round(size*.84*v/100),H-Math.round(size*.18*v/100));
 letters(role+' · '+t.text.slice(0,28),t.text,Math.round(cx),baseline,size,v,0,emphasis);
}
cmd('layer.setProps',{name:'绛红底纹'});
img('reference_hidden','reference',W/2,H/2,{visible:false,opacity:.5});
if(photos.length){
 const hot=photos.find(p=>/面碗|汤|面条|碗面|热气|面食|米线|拉面/.test(p.name+' '+main?.text));
 start(hot?'01 面碗与蒸汽':'01 主体素材');
 for(const p of photos.slice().reverse()){
   img(p.name+' · 透明素材',p.asset,p.cx,p.cy);sh(Math.round(W*.013),Math.round(W*.008),89,12);
   if(p===hot&&p.y>H*.23)img('热气','steam',p.cx+W*.01,p.y+H*.015,{opacity:.77});
 }
}
const brand=texts.filter(t=>t!==main&&isBrand(t));
const deco=layers.filter(t=>t.geometry&&!((t.geometry.kind==='rectangle'&&t.w>W*.96&&t.h>H*.96)));
if(brand.length||deco.length){
 start('02 左上店标');
 for(const d of deco.slice().reverse()){
   const stroke=Math.max(2,d.geometry.stroke);
   const round=d.geometry.kind==='ellipse';
   cmd('shape.create',{name:reg(d.name),kind:round?'ellipse':'rect',rect:[d.x,d.y,Math.max(d.w,stroke),Math.max(d.h,stroke)],fill:null,
     stroke:{width:stroke,align:'inside',color:grad(90,[[0,'#ebb453'],[.42,'#fff9b1'],[1,'#ffe693']])}});
   line(Math.max(1,Math.round(stroke*.44)),'#671805');sh(18,12,85,12);
 }
 brand.forEach(t=>label(t,'店名'));
}
if(main){start('03 店招主标题');label(main,'主标题',true)}
const slogans=texts.filter(t=>t!==main&&!isBrand(t)&&!isMenu(t));
if(slogans.length){start('04 招牌宣传语');slogans.forEach(t=>label(t,'宣传语'))}
const menus=texts.filter(isMenu);
if(menus.length){
 start('05 底部菜单');
 for(const t of menus){
   const parts=t.text.split(/([、，,·])/);
   if(parts.length<3||parts.length>25||parts.some(p=>!p)){label(t,'菜单');continue}
   const units=parts.map((p,i)=>i%2?.82:estimate(p));
   const size=Math.max(8,Math.round(Math.min(t.h*.91,t.w/units.reduce((a,b)=>a+b,0))));
   let x=t.x;
   for(let i=0;i<parts.length;i++){
     const content=parts[i],sep=i%2;
     letters(sep?'分隔符 '+Math.ceil(i/2):'菜单 · '+content.slice(0,28),content,
       Math.round(x+units[i]*size/2+(sep?.13*size:0)),Math.round(t.cy+size*.32),sep?Math.round(size*.89):size,sep?103:108);
     x+=units[i]*size;
   }
 }
}
run(['run','base.png',...args,'--out','flat.psd'],'build');
const info=JSON.parse(run(['info','--compact','flat.psd'],'flat-info'));
const lookup=Object.fromEntries(info.layers.map(l=>[l.name,l.id]));
args=[];
for(const [name,names] of Object.entries(groups)){
 const ids=names.map(n=>lookup[n]);
 if(ids.includes(undefined)||!ids.length)throw new Error('missing layer');
 cmd('layer.select',{layer:ids[0],mode:'replace'});
 if(ids.length>1)cmd('layer.select',{layer:ids.at(-1),mode:'range'});
 cmd('layer.groupLayers',{name});
}
run(['run','flat.psd',...args,'--out',final],'group');
const grouped=JSON.parse(run(['info','--compact',final],'group-info')).layers.flatMap(l=>l.children||[l]);
const targets={};
let expected=[];
args=[];
for(const [i,l] of grouped.entries()){
 const k='h'+i, change=edits[k]||{};
 if(l.name==='reference_hidden')continue;
 if(change.text && l.kind==='Type')cmd('type.edit',{layer:l.id,text:change.text});
 if(l.kind==='Type')expected.push(change.text || l.text.text);
 if(typeof change.visible==='boolean')cmd('layer.setProps',{layer:l.id,visible:change.visible});
}
if(args.length){run(['run',final,...args,'--out','changed.psd'],'revise');fs.renameSync('changed.psd',final)}
fs.writeFileSync('expected.json',JSON.stringify(expected));
run(['convert',final,preview],'preview');
