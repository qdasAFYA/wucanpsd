# wucanpsd

把单张设计图重建为分层 Photoshop 文件。适合需要改字、换图、拆分装饰的海报、请柬、电商图与多栏印刷稿。

A Codex skill and local toolkit for rebuilding flat images as layered PSDs. Bring a reviewed layout plan for offline export, or explicitly enable Codex image analysis.

## 能编辑什么

- **文字**按标题、段落、表格或逐行拆分。保留原图字形预览，改字时按可用区域重新排版。
- **照片与装饰**可按标注生成嵌入式智能对象、独立蒙版和矢量形状。支持纸纹底板、渐变和独立阴影。
- **校对与改稿**可查看合成预览、隐藏文字或主体后的底图，按图层编号修订项目。设计师模式会用独立读取器复核 PSD 的尺寸、文字、位置与图层结构。

扁平图片中被遮挡的内容、原始字体和图层结构只能近似重建。字体缺失可能导致 Photoshop 替换字形，交付前请检查小字、日期、金额、边缘和底板。读回校验不能替代 Photoshop 实机或印刷打样。

## 安装

以 macOS 为例。需要 Git、Python 3.10+、Node.js 20+、npm 和 fontconfig。主流程在 Mac 上验证，其他系统的字体和可选工具可能不同。使用 Homebrew 可先执行 `brew install python node fontconfig`。

```sh
mkdir -p ~/.codex/skills
git clone https://github.com/qdasAFYA/wucanpsd.git ~/.codex/skills/wucanpsd
cd ~/.codex/skills/wucanpsd
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
npm ci --ignore-scripts
```

重新打开 Codex 会话，附图后可以使用这句指令。

> 用 $wucanpsd 把这张图做成分层 PSD。在本地编写并校对布局，标题可改，主图可替换，单独保留装饰。用技能目录的 .venv/bin/python 离线导出，附无字底板和预览。

## 跑通第一个 PSD

安装后在仓库目录运行。测试图由脚本在本机创建，不需要客户图片或模型额度。

```sh
source .venv/bin/activate
npm test
python3 -B examples/demo.py result-demo
```

打开 `result-demo/export/general/design.psd`，可以编辑标题和两个矢量形状。对照 `result-demo/card.png` 与 `result-demo/layout.json` 查看原图和标注。再次执行时换一个新目录。

## 使用自己的图片

### 已有标注，离线导出

命令行默认离线。为图片准备对应的 `layout.json`，或由智能助手按图编写并校对。支持 JPG、PNG、WebP，输入上限 1600 万像素。所有输出目录必须是新目录。

```sh
python3 -B scripts/studio/studio_cli.py input.jpg result --offline --plan layout.json
```

标注按图层从上到下排列。`box` 使用 0 到 1000 的归一化坐标，也可以像[示例](examples/demo.py)一样给出原图尺寸 `canvas` 和各层像素范围 `pixels`，顺序为左、上、右、下。详见[工作流](references/studio.md)和[基础图层清单](references/layer_manifest.md)。

### 可选的视觉分析

只有需要自动分析且有权向相应服务发送图片时才用下面的命令。它要求已登录的 Codex CLI，会发送分析图，复核时还会发送预览，可能消耗额度。`--no-review` 仅跳过复核。可用环境变量 `WUCANPSD_MODEL` 指定支持图像的模型。

```sh
python3 -B scripts/studio/studio_cli.py input.jpg result-auto --analyze --profile auto
```

脚本的离线模式仅限制脚本自身的分析调用。把图片附到在线助手的对话中也会向该助手提供图片。本地 OCR 依赖 macOS Vision 和 Swift。专项招牌流程另需 PhotoCraft CLI，可通过 `PHOTOCRAFT_CLI` 指定路径。仓库不包含字体、模型、外部软件或登录凭据。

### 结果与改稿

设计师模式在 `result/general/` 输出 `design.psd`、`preview.png`、`proof.json`、`studio.json`、素材包和 `project.zip`。根据 `studio.json` 的真实文字层编号编写 `edits.json`，例如 `{"g1":{"text":"新的标题"}}`。

```sh
python3 -B scripts/studio/studio_cli.py result/general/project.zip revision --offline --edits edits.json
```

仅打开自己信任的项目包和标注。项目包内含原图，PSD 也保留隐藏参考图层。分享前检查隐藏内容和个人信息，敏感稿件请保存在仓库外。

## 许可与来源

采用 [MIT 许可证](LICENSE)。基于 [weaiw/design-to-psd](https://github.com/weaiw/design-to-psd) 开发，保留原作者版权与许可声明。wucanpsd 扩展了场景标注、字体排版、分层重建、项目修订和离线验收流程。第三方依赖、字体和用户素材的权利归各自权利人所有。
