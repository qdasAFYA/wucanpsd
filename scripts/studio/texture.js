const {PNG}=require('pngjs'),fs=require('fs'),{width,height}=JSON.parse(fs.readFileSync("poster.json","utf8"));
let seed=55431;function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296-.5}
let blend=(a,b,t)=>a+(b-a)*t,s=t=>t*t*(3-2*t),sat=v=>Math.max(0,Math.min(v,1)),clip=x=>Math.max(0,Math.min(255,Math.round(x)));
function noise(sx,sy){let stride=Math.ceil(width/sx)+2,arr=Float32Array.from({length:stride*(Math.ceil(height/sy)+2)},rand);return (x,y)=>{let u=x/sx,v=y/sy,m=u|0,n=v|0,k=n*stride+m,a=s(u-m);return blend(blend(arr[k],arr[k+1],a),blend(arr[k+stride],arr[k+stride+1],a),s(v-n))}}
const cloud=noise(138,108),grain=noise(5.7,5),low=noise(44,26),stripes=noise(172,6.4),glow=noise(450,340),small=noise(14,12);
const base=new PNG({width,height}),steam=new PNG({width:950,height:500});
for(let y=0;y<height;y++){
 let v=y/height;
 for(let x=0;x<width;x++){
 let u=x/width,i=(width*y+x)*4;
 let tex=cloud(x,y)*5.5+low(x,y)*5+small(x,y)*3.8+grain(x,y)*3.8+rand()*5+glow(x,y)*8.5+stripes(x,y)*2;
 let hot=Math.exp(-((u-.23)**2*3+(v-.25)**2*2.7)),hot2=Math.exp(-((u-.78)**2*17+(v-.2)**2*8.5));
 let vig=(2*u-1)**4*6+(2*v-1)**4*9+Math.max(0,(v-.60))*28,deep=Math.exp(-((u-.86)**2*13+(v-.89)**2*8));
 let a=base.data;a[i]=clip(151+hot*20+hot2*21+tex-vig-deep*32);a[i+1]=clip(12+hot*14+hot2*8+tex*.71-vig*.32-deep*6);a[i+2]=clip(15+hot*14+hot2*5+tex*.60-vig*.3-deep*5);a[i+3]=255;
 }}
for(let y=0;y<steam.height;y++)for(let x=0;x<steam.width;x++){
 let t=1-y/steam.height,b=(y*steam.width+x)*4,v=0;
 for(let k=0;k<4;k++){
 let c=154+k*192+86*Math.sin(t*6.8+k*2.2)+64*t*Math.cos(t*11+k)+64*cloud(x,y)+34*low(x,y),d=x-c;
 v+=Math.exp(-((d/(29+26*t))**2))*(0.65+0.45*Math.cos(6*t+k*3))+Math.exp(-((d/(85+23*t))**2))*.38;
 }
 let a=s(sat(t*4))*s(sat((1-t)*1.3))*s(sat(x/80))*s(sat((950-x)/80));
 steam.data.set([255,247,225,clip(83*a*v*(.91+.56*cloud(x,y)+.32*low(x,y)+.10*small(x,y)))],b)
}
for(let [f,p] of Object.entries({base,steam}))fs.writeFileSync(f+'.png',PNG.sync.write(p,{deflateLevel:4}));
