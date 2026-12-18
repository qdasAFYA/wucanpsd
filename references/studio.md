# 本机可编辑 PSD 工作流

本机 Mac 版本使用系统 Vision、Codex CLI、Python 3 的 Pillow 和 NumPy、Homebrew 的 Node 和 fontconfig、技能目录中的 ag-psd 与 pngjs。高清招牌需要本机 PhotoCraft CLI。输出目录应为新目录。默认离线。显式使用 --analyze 时，将把分析图发送至已配置的 Codex 服务，可能消耗额度。脚本不提交生图、不发布网站。

## 按使用目标选择

本机重建使用 OpenCV，设计师验收还需要 psd-tools。自动分析需要主动选择 --analyze。--no-review 只关闭第二次分析。已有文字与坐标时，从技能目录执行以下离线命令。

    python3 -B scripts/studio/studio_cli.py input.jpg result --offline --plan layout.json --quality designer --ocr
    python3 -B scripts/studio/studio_cli.py result/general/project.zip revision --offline --edits changes.json
    python3 -B scripts/studio/test_local.py

- designer 为新项目默认。优先还原纸纹、原字形、智能对象、蒙版与图形。必须查看 preview.png、无字底板、隐藏主体和长标题试排。proof.json 记录独立读回的分组、图层、素材、合成误差及警告。无对应图层时不输出该项预览。试排图是本地模拟，重要改稿另存项目后核实 PSD。
- standard 保留原字形、底纹和语义分组，使用普通透明图层。quick 用于初步排版与旧流程。已有项目按保存的版本修订。--sign 为单独的高清招牌流程。
- 本地方案沿用 plan-schema.json 的归一化坐标。精修可附 canvas 及每层 pixels（原图像素范围），文字指定 postscript、size、alignment、可安全扩展的 region。目标文字与源图不同时明确 typeset 为 true，避免旧笔画预览。连续段落用 paragraph，表格单元格用 cell。普通文字逐行独立。
- 同类稿件参照 profiles.json。婚礼稿将姓名、流程、地点、时间分开，核实每处数字，保留模糊遮挡。照片标 photo，装饰置于照片上方。纸纹用 background.mode 为 paper，普通背景用 repair，明确渐变用 gradient。按需手标 lineart、engraving、illustration、foil、masked 或 protected。path 可给 polygon 或原图像素 curves。形状可用双色十六进制 gradient，独立投影用 shadow 的 offset、radius、color 和 opacity。复杂艺术字与光效需目检。
- 不在技能中保存具体订单素材。版面按需细分，超过建议层数保留并提示。发现断笔、残字、碰撞、遮挡、异常数字要校对并重导。自动检查通过不能代替样张核对。

## 选择模式

读取 `scripts/studio/profiles.json` 的各项上限和专项规则。默认 auto。sign 餐饮、poster 海报、product 电商、architecture 展板、card 管理制度、print 名片传单、package 包装、wedding 婚庆。profile 仅决定识别规则，红金改版需额外选择 --sign。分栏菜单优先保留原版，避免全部套用单标题版式。

在 Skill 目录运行以下命令，路径用实际路径替换。

```sh
python3 scripts/studio/studio_cli.py source.jpg output --analyze --profile auto --edge 4096
```

标准与设计师模式默认保持输入像素（最多 1600 万像素），快速模式普通方案最长边 2400。通用可选 2048 或 4096，受总像素限制。红金长边最高 4284。中文字体需要在目标机器安装，Photoshop 缺字体时会替换。检查 general 或 hd 下的 preview.png、design.psd、studio.json、layers.zip 和图层说明。studio.json 的 report 记录 OCR、二次复查、调整项和风险。图层 id 对应 edits 的键，text 仅允许文字层，visible 控制导出的可见性。分组模式下按图层面板顺序编号。

## 修订

可先用 --plan plan.json 跳过模型调用，结构见 scripts/studio/plan-schema.json。参考画布坐标为 0 到 1000，图层从上到下。检查报告中的模糊字，必要时向用户核实。只用本机生成的可信 project.zip 修订。示例 edits.json 为 `{"g1":{"text":"销量大王"},"g7":{"visible":false}}`，以本次 studio.json 实际键值为准。

```sh
python3 scripts/studio/studio_cli.py output/general/project.zip revised --edits edits.json
```

project.zip 含原图和重建数据，供私有工作区留存。不要作为公开示例。
