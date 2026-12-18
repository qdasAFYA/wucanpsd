# Layer Manifest

`layer_manifest.json` is the handoff between layer generation and PSD writing.

Minimal shape:

```json
{
  "width": 800,
  "height": 1422,
  "preview": "preview.png",
  "layers": [
    {
      "name": "reference_hidden",
      "file": "layers/00_reference_hidden.png",
      "visible": false,
      "opacity": 1
    },
    {
      "name": "subtitle_text",
      "file": "layers/01_subtitle_text.png",
      "visible": true,
      "opacity": 1,
      "text": {
        "text": "TRADITIONAL FESTIVAL",
        "font": "Times New Roman",
        "fontSize": 24,
        "x": 400,
        "y": 625,
        "color": [20, 42, 25],
        "tracking": 180
      }
    }
  ]
}
```

Layer order is top-to-bottom as it should appear in Photoshop. Preview composition should draw layers in reverse order. `write_layered_psd.js` also reverses this list at PSD serialization time because PSD writer order is opposite to the layer panel order shown by Photoshop/Photopea.

Fields:

- `width`, `height`: PSD canvas size in pixels.
- preview is optional. The writer always recomposes the visible layers and refreshes preview.png if requested.
- `layers[].name`: PSD layer name.
- `layers[].file`: transparent PNG path relative to the manifest directory.
- `layers[].visible`: false writes a hidden layer.
- `layers[].opacity`: 0 to 1.
- `layers[].text`: optional PSD text metadata. Keep the PNG raster fallback even when this exists.

Text metadata:

- `text`: content.
- `font`: Photoshop font display name. Common safe values: `Songti SC`, `Times New Roman`, `Helvetica`.
- `fontSize`: point/pixel-like size.
- `x`, `y`: text transform origin.
- `color`: RGB array.
- `tracking`: Photoshop-style tracking value; rough, not guaranteed exact.

## 可编辑交付
通用写入器接受整画布 PNG 和局部 PNG。局部 PNG 必须给 layer.x、layer.y 整数像素偏移，文字基线、锚点及 geometry.box 使用画布绝对坐标。连续的相同 group（兼容 g）组成一组。role 为 cell 或 body 且未指定 text.alignment 时自动左对齐，text.anchorX 可指定列起点。显式 alignment 优先。text.scale 与 horizontalScale 是两种缩放方式，避免同时使用。manifest.ppi 仅在来源可靠时指定。以绝对路径区分不同版本，预览应在修改素材后重新合成。

cleanTextBoxes 可选，写在实际承载残字的不透明位图层，如 "cleanTextBoxes":[[360,741,793,775]]。每框为画布像素左上含右下不含，首末行必须干净，包住旧字抗锯齿与阴影，不跨线或图标。仅用于平滑背景。按上下边采样插值，重新合成 PSD，不修改输入 PNG。指定后不要分发旧 preview.png 或旧底图素材。无字预览为位图缓存近似，图层效果仍需实机检查。

smartObject 嵌入可替换的图像。editableMask 将位图透明通道写为独立蒙版。两者不混用。main 标记隐藏主体检查对象。分组可用有序名称数组表达嵌套层级。geometry.kind 为 path 时接受闭合顶点 points 或三次曲线 curves，每个结点给入控制点、锚点、出控制点共六个画布坐标。gradient 接受两个 RGB 数组。文字 boxBounds 为相对段落框。预览来自图层缓存，未模拟应用软件替换字体的结果。
