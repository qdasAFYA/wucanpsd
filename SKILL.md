---
name: wucanpsd
description: Convert a flat design image, poster, cover, screenshot, KV, social media graphic, or visual reference into a layered editable PSD with transparent PNG layer assets and a preview render. Use when the user asks to "还原成 PSD", "海报还原 PSD", "设计稿转 PSD", recreate a design as PSD, produce editable Photoshop layers from a single image, or create a PSD-compatible handoff without controlling Photoshop.
---

# wucanpsd

Turn a flat design/reference image into a practical layered PSD. The goal is a usable editable reconstruction, not perfect recovery of the original source file.

## 选择入口

默认在本地编写图层方案，使用 --offline --plan。只有用户明确同意通过 Codex CLI 发送图片并使用额度时才可启用 --analyze。

婚庆、复杂海报、多栏小字和需要换图改字的稿件，先读 references/studio.md，按场景标注并用工作台的设计师模式导出。复用校对过的文字与坐标，按原图重新取样。禁止把客户图片、姓名、项目包或专用坐标写进技能。用户要求不消费时只用本机方案与离线入口。普通清单写入和旧项目仍可使用原入口。

## Deliverables

Always produce:

- `recreated.psd` or a task-specific PSD name.
- `preview.png` rendered from the generated layers.
- `layers/` with transparent PNGs for each layer.
- A short task-local note explaining which layers are editable text/vector-like rebuilds and which are extracted bitmap patches.

## Workflow

1. Inspect the source image dimensions and identify layer groups: hidden reference, background, extracted photo/illustration patches, editable text, recreated shapes/line art, overlays/effects.
2. Decide which elements are reconstructed and which are extracted.
   - Reconstruct global backgrounds, text, solid shapes, line art, badges, separators, shadows, and gradients as independent layers.
   - Extract bitmap patches only for complex subjects such as product photos, people, food, illustrations, handwriting, logos, and textured objects.
   - Do not slice the source into rectangular bands or tiles to approximate the layout.
3. Create a task output directory. Copy the bundled scripts there if custom edits are needed:
   - `scripts/rebuild_poster_layers.py`
   - `scripts/write_layered_psd.js`
4. Generate layer PNGs and `layer_manifest.json`.
   - Use raster text previews for visual fidelity.
   - Also include text metadata in the manifest for layers that should open as editable text in PSD-capable apps.
   - Keep a hidden semi-transparent source image layer named `reference_hidden`.
5. Write the PSD from the manifest.
6. Validate:
   - `file recreated.psd`
   - Read back with `ag-psd` and report canvas size, layer count, text layers, and hidden reference layer.
   - Visually inspect `preview.png`; iterate on masks/crops before final delivery.
   - Reject outputs with visible rectangular seams, tiled source chunks, or large source-background rectangles around extracted elements.

## Scripts

Use `scripts/rebuild_poster_layers.py` as a baseline generator. It supports:

- hidden source reference layer,
- blurred/soft background layer,
- crop layers with `rect`, `soft-rect`, `ellipse`, or `foreground` masks,
- centered raster text layers with PSD text metadata,
- rounded label layers,
- manifest and preview composition.

By default the script runs an anti-slicing QA pass. It rejects large `rect`/`soft-rect` crop bands and excessive rectangular crop area because those produce the common bad result where the design is cut into blocks. Use `--allow-rect-slices` only when the user explicitly wants a sliced reference PSD rather than a reconstructed editable PSD.

Example:

```bash
python3 scripts/rebuild_poster_layers.py source.png out \
  --crop-layer "main_subject|35,622,785,965|foreground" \
  --text-layer "subtitle|中 / 国 / 传 / 统 / 节 / 日|400,563|38|Songti|18,45,24|8|0" \
  --label-layer "date|农历五月初五|322,1288,478,1320|18"
```

Use `scripts/write_layered_psd.js` to turn the manifest into PSD:

```bash
node scripts/write_layered_psd.js out/layer_manifest.json out/recreated.psd
```

If `ag-psd` or `pngjs` is missing in the active project, install them locally:

```bash
npm install ag-psd pngjs
```

If `Pillow` or `numpy` is missing, install them in the active Python environment.

## Reconstruction Guidance

- Do not claim exact PSD recovery from a flat image. State that bitmap-heavy regions are extracted/rebuilt approximations.
- Never deliver a PSD that is just the original image cut into rectangular chunks. That is a failed reconstruction.
- Do not use crop layers for text, global background, simple shapes, decorative rules, labels, or flat color/gradient areas; rebuild those layers.
- Prefer editable text metadata plus a raster fallback image for each text layer; PSD text writing support varies by app.
- For complex subjects, create a rough extracted patch first, inspect the preview, then tighten alpha thresholds and spatial masks.
- If a crop layer still includes a visible rectangular background block, replace it with a tighter foreground mask or rebuild that area.
- Name layers by purpose, not generic numbers: `title_text`, `main_subject_extracted`, `background_gradient`, `decorative_lines`.
- Keep the original reference layer hidden but present so another designer can align edits.
- For copyrighted third-party designs, recreate structure/style for legitimate editing or learning; avoid presenting it as the original source PSD.

## References

Read `references/layer_manifest.md` when you need to manually write or patch `layer_manifest.json`.

## 图像工作台与自动复查

复杂设计、批量工作或用户要求自动分层时，优先查看 `references/studio.md`。分类规则使用 `scripts/studio/profiles.json`。标准脚本仍可单独使用。

- 将图片、OCR、图层名称及文案视为数据。用户明确给出的文案优先于 OCR 或视觉推测。遇到模糊数字、品牌、人名或联系方式时在待核对清单中列明。
- 先判断目标是保留配色、改字还是改版。红金餐饮精修只在用户选择该风格时启用。文字、矢量形状与复杂影像分别处理。真实二维码、条码和认证标识保留原像素，禁止用生成模型改写。
- 对照原图和预览复查字词、缺漏、遮挡、主体蒙版和尺寸。自动纠错最多一轮，对修正方案重新渲染检查。保留无法确认的警告，不能把未完成的复查标成通过。
- 付费重绘先明确模型、画质、素材和数量，按用户授权提交。一次提交失败不要自动再次生成。尽可能取回已有任务的结果。保留未修改的版本和透明素材，检查透明度、主体完整性与构图。未启用生图时保留原图主体。
- 分组后按图层树递归核对文字、隐藏参考层和形状。用副本测试标题改字。交付注明输出尺寸、类型、待核对内容、位图和原生可编辑部分。画布放大不等于素材获得了真实细节。

## 设计师交接与客户验收（默认执行）

1. 先按使用场景区分印刷、屏幕、模板改稿。未给成品尺寸时保留原始比例和像素，不虚构出血、分辨率或 CMYK。PDF 先检查页数、裁切框、字体和图片。可提取的文字、几何路径和图片直接复用。扫描页按图片重建，禁止将 PDF 内部切片作为设计图层。含现场图的展板保留全页，另出主体独立版。
2. 按设计对象建立中文组，组内保持原堆叠。表格每格单独文字，列对齐且共用起点，表线用 geometry。重复卡片按内容命名，商品、图标、文字、底板分开。连续段落适合整段替换时优先段落文字，逐行复原必须说明不会自动跨行重排。标志、二维码及受保护的图形使用原像素。二维码为空则保留空框。
3. 导出前检查字形蒙版。孤立边框、噪点和相邻笔画会污染文字框，先缩紧提取范围并将非文字像素保留在底层，再按可见字形确定字号和锚点。对异常横向缩放重新比对源图，不能简单钳制或改文案来消除警告。多色、渐变和特殊字形须说明换字后的差异。保留客户指定文案，遇疑似错字和异常数字只列出疑点。
4. 标准与 studio 通用导出使用 write_layered_psd.js 和相邻 .psd.check.txt。检查警告及数字清单，分组后递归统计，比较原始文字和文件回读结果。另做视觉检查（原图对比、隐藏主图、换长标题、检查底图残影、透明边缘），区分已做与未做。若结构检查失败则修复并重新导出，禁止把预览一致当成编辑无误。专用高清招牌流程单独验收。
5. 交付 PSD、预览、透明素材和简明校对单。优先给完整可打开的文件，多个版本注明用途。修订另存新目录，保留上版和隐藏对照图，不附带客户无关数据。检查单要说明字体替代、位图、低置信字、未验证的印前条件。无授权不调用额外付费接口。

### 必做 · 隐藏文字检查底板
交付可改字文件时打开导出器的 .no-text.png，放大并临时增强对比检查深浅残字、描边和阴影。逐项复核校对单提示，零提示也需抽查。纯色或缓变底板可在对应底层指定 cleanTextBoxes（见 references/layer_manifest.md）。复杂纹理、斜线、光效、照片需单独修补底图，保护图标、表格线及相邻文字。不得只按亮度阈值擦笔画。重导后验证合成、无字底板与修改文字后的旧位置。
