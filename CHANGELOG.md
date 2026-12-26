# comfyui楼兰艺术字 v1.4.0

## 杂志封面从 12 套增加到 100 套

本次新增 **88 套版式**。原来的 12 套保留了名称和排版。100 套都配有预览图和可编辑文案。

[下载 100 张封面高清总览](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.4.0/loulan-100-covers.jpg)（一张 JPG，2663 × 3833，约 5 MB） · [查看分类和编号](docs/portraits.md)

<details>
<summary><strong>展开看 9 张封面样片</strong>　每个分类随机抽 1 张</summary>

[![九宫格封面预览，包含全身、半身和特写](docs/covers/gallery-nine.jpg)](docs/covers/gallery-nine.jpg)

| 左 | 中 | 右 |
| --- | --- | --- |
| 066 鹰与朱砂 | 062 亚麻与珠光 | 056 鼓声过桥 |
| 080 十二回合 | 003 赤色宣言 | 042 失重练习 |
| 088 像素来客 | 028 日落球场 | 095 泥与火 |

在图库里输入三位编号，可以找到对应的版式。

</details>

### 新增功能

- **按题材选**　时尚杂志、电影海报、艺术特刊、经典原版、东方美学、运动先锋、未来设计、音乐现场、人文纪实，共 9 类。
- **按景别选**　全身 33 张、半身 40 张、特写 27 张。支持按名称和编号搜索，也可以从筛选结果中随机挑选。
- **换版式时保留自己的文字**　勾选「同时套用示例文案和字体」后，才会替换对应文案和本机已有的字体。支持一步撤销。

### 使用方法

把自己的图片接到「楼兰艺术字 · 杂志封面」，打开 **封面工作室 → 浏览 100 套封面**。点缩略图预览，点「选用版式」，调整文字和位置，最后点「应用到节点」并运行。

安装包内含 8 个节点、100 套封面版式和 12 个示例工作流。排版不需要下载生成样片用的模型或 LoRA。插件附带思源宋体，样片里的其他字体需要自行安装。

### 升级提示

更新后重启 ComfyUI，按 Ctrl+F5 刷新页面。原版式可以按名称继续使用。「随机版式」改为从 100 套中抽取，同一旧种子可能选到不同结果。

[下载插件](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.4.0/loulan-artistic-words-1.4.0.zip) · [单独下载 12 个工作流](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.4.0/loulan-workflows-1.4.0.zip) · [使用手册](GUIDE.md)

## comfyui楼兰艺术字 v1.3.0

排版台和封面工作室新增 **PNG 图片贴纸、撤销与重做、文字自由变形、立体字、材质填充和光影特效**。

![极光频率 · 幻彩立体字和透明 PNG 频谱](docs/workflows/11.png)

1. 点「＋ 贴纸」选 PNG，也可以直接粘贴或拖到画布上。SVG 和 Emoji 的用法不变。
2. 在排版台点「变形与字效」，或在封面工作室点「字效」选一层文字。拖动四角调整透视，叠加弧形、倾斜和波浪。
3. 选择鎏金、拉丝银、幻彩、大理石、棉纸，或导入自己的 PNG 材质。厚度、侧面颜色、倒角、高光、发光和投影都能单独调节。
4. 按 Ctrl+Z 撤销，Ctrl+Y 或 Ctrl+Shift+Z 重做。每次编辑保留最近 50 步。

新增 [11 · 极光频率](examples/11%20%20极光频率%20-%20立体字与自由变形.json) 和 [12 · 金箔特刊](examples/12%20%20金箔特刊%20-%20封面图层字效.json)。原有 10 个工作流可继续使用。升级后重启 ComfyUI，按 Ctrl+F5 刷新页面。[查看操作说明](GUIDE.md#变形与字效)

![金箔特刊 · 选择刊名图层调整字效](docs/cover-effects.png)

[下载插件（含示例）](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.3.0/loulan-artistic-words-1.3.0.zip) · [单独下载 12 个工作流](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.3.0/loulan-workflows-1.3.0.zip)

# comfyui楼兰艺术字 v1.2.0

排版台和封面工作室现在支持 **SVG 和 Emoji 贴纸**。打开 [10 · 星河来信](examples/10%20%20星河来信%20-%20SVG%20与%20Emoji%20贴纸.json)，可以分别拖动图中的 SVG 星轨、分隔线和 🪐 表情。

![星河来信 · SVG 星轨、分隔线和行星 Emoji](docs/workflows/10.png)

## 怎么用

1. 打开「排版台」或「封面工作室」，点 **＋ 贴纸**。可以选择 Emoji、粘贴表情或 SVG 源码，也可以把 `.svg` 文件直接拖到画布上。
2. 拖动贴纸调整位置，拖右下角缩放。右侧可以设置旋转角度、不透明度和图层顺序。SVG 可以保留原色或改为单色。
3. 点「应用到节点」再运行。工作流会保存贴纸的透明 PNG 和位置，换电脑打开也能用。要修改矢量路径，请保留原始 SVG。

![排版台中的贴纸图层和调整选项](docs/sticker-editor.png)

## 如何升级

在 [ComfyUI Manager](https://registry.comfy.org/nodes/loulan-artistic-words) 中搜索 `loulan-artistic-words`，选择 1.2.0，或下载下方插件安装包。手动升级前请备份自定义字体、SVG 和配置。升级后重启 ComfyUI，按 Ctrl+F5 刷新页面。

原有 01–09 工作流可继续使用。新增的 10「星河来信」需要 1.2.0 或更新版本。全部 10 个示例已在 ComfyUI 中运行通过。

[下载插件（含示例）](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.2.0/loulan-artistic-words-1.2.0.zip) · [单独下载 10 个工作流](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.2.0/loulan-workflows-1.2.0.zip) · [贴纸使用说明](GUIDE.md#pngsvg-和-emoji-贴纸)
