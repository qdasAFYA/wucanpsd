const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { PNG } = require('pngjs');
const { initializeCanvas, readPsd } = require('ag-psd');

initializeCanvas(() => ({ getContext: () => ({
  createImageData: (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }),
}) }));

const [psdPath, outputDir] = process.argv.slice(2);
const psd = readPsd(fs.readFileSync(psdPath), { useImageData: true, skipThumbnail: true });
const plan=JSON.parse(fs.readFileSync("poster.json"));assert.deepEqual([psd.width, psd.height], [plan.width,plan.height]);
assert(psd.children.some(layer=>layer.children));
assert(psd.imageData.data.some((value, index) => index % 4 === 3 && value > 0));

const entries = [];
const safe = name => name.replace(/[\/\\:*?"<>|]/g, '-');

function exportLayer(layer, groups) {
  if (layer.children) {
    for (const child of [...layer.children].reverse()) exportLayer(child, [...groups, layer.name]);
    return;
  }
  const kind = layer.text ? 'text' : layer.vectorMask ? 'shape' : 'raster';
  const { imageData, left, top } = layer;
  assert(imageData && imageData.width > 0 && imageData.height > 0, layer.name);
  assert(imageData.width * imageData.height * 4 === imageData.data.length);
  assert(imageData.data.some((value, i) => i % 4 === 3 && value > 0), layer.name);
  assert(left < psd.width && top < psd.height && left+imageData.width>0 && top+imageData.height>0, layer.name);
  const index = String(entries.length + 1).padStart(3, '0');
  const pngPath = ['layers', ...groups.map(safe), `${index}_${safe(layer.name)}.png`].join('/');
  const absolute = path.join(outputDir, pngPath);
  fs.mkdirSync(path.dirname(absolute), { recursive: true });
  const data = Buffer.from(imageData.data);
  fs.writeFileSync(absolute, PNG.sync.write({ width: imageData.width, height: imageData.height, data }));
  entries.push({
    name: layer.name, group: groups, file: pngPath, kind, visible: !layer.hidden,
    opacity: layer.opacity ?? 1, left, top, width: imageData.width, height: imageData.height,
    ...(layer.text && { text: layer.text.text, fonts: [layer.text.style.font.name],fontSize:layer.text.style.fontSize,transform:layer.text.transform }),
  });
}

for (const layer of [...psd.children].reverse()) exportLayer(layer, []);
assert(entries.some(entry=>entry.name==='reference_hidden'&&!entry.visible));
const counts = Object.fromEntries(['text','shape','raster'].map(kind => [kind, entries.filter(entry => entry.kind === kind).length]));
const expected=JSON.parse(fs.readFileSync('expected.json')).sort();
const actual=entries.filter(e=>e.text).map(e=>e.text).sort();
assert.deepEqual(actual,expected);
const manifest = { width: psd.width, height: psd.height, groups: psd.children.filter(layer => layer.children).length, counts, layers: entries };
fs.writeFileSync(path.join(outputDir, 'layer_manifest.json'), JSON.stringify(manifest, null, 2));
console.log({width:psd.width,height:psd.height,groups:manifest.groups,count:entries.length,...counts});
