# comfyui楼兰艺术字

**ComfyUI Loulan Typography**　·　[v1.3.0 更新说明](CHANGELOG.md)　·　[下载插件](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.3.0/loulan-artistic-words-1.3.0.zip)　·　[单独下载 12 个工作流](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.3.0/loulan-workflows-1.3.0.zip)　·　[使用手册](GUIDE.md)

在 ComfyUI 里排中英文艺术字、制作杂志封面、批量导出透明 PNG。8 个节点都能在 CPU 上离线运行，无需下载模型。

**v1.3.0 支持 PNG、SVG 和 Emoji 贴纸。** 排版台和封面工作室新增文字自由变形、立体字、材质填充、光影特效，以及撤销与重做。[查看新版示例](#变形与字效)

<p align="center">
  <a href="docs/covers/01.webp"><img src="docs/covers/01.webp" width="24%" alt="经典双栏"></a>
  <a href="docs/covers/02.webp"><img src="docs/covers/02.webp" width="24%" alt="黑金典藏"></a>
  <a href="docs/covers/03.webp"><img src="docs/covers/03.webp" width="24%" alt="赤色宣言"></a>
  <a href="docs/covers/04.webp"><img src="docs/covers/04.webp" width="24%" alt="蓝调特写"></a>
</p>

<p align="center">经典双栏　 · 　黑金典藏　 · 　赤色宣言　 · 　蓝调特写</p>

## 第一次使用

1. 将安装包解压到 `ComfyUI/custom_nodes/`，或在 ComfyUI Manager 中搜索 [`loulan-artistic-words`](https://registry.comfy.org/nodes/loulan-artistic-words)，核对发布者 `@update-loulan` 和版本后安装。示例 11 和 12 需要 **1.3.0 或更新版本**。请只安装一份。
2. 重启 ComfyUI，刷新浏览器。双击画布搜索「楼兰艺术字」，或把插件 [examples](examples) 目录中的 JSON 拖到画布上。
3. 试试 **01 风起楼兰**。点「运行」看成片，在主标题节点打开「排版台」，改文案，把文字拖到想要的位置，点「应用到节点」后再运行。

<details>
<summary>用 Git 安装或升级</summary>

在 `ComfyUI/custom_nodes` 目录下执行以下命令。

```sh
git clone https://github.com/update-loulan/comfyui-loulan-typography.git loulan-artistic-words
```

已用 Git 安装的用户可在插件目录执行 `git pull --ff-only`。升级前请备份自行添加的字体、SVG 模板和配置。文字预设与封面版式保存在浏览器里，可导出 JSON 留存。请只保留一份插件。

</details>

## 12 个示例工作流

点击下方的工作流名称查看 JSON，点击图片查看大图。安装包已经包含全部示例。

### 变形与字效

| [11 · 极光频率](examples/11%20%20极光频率%20-%20立体字与自由变形.json) | [12 · 金箔特刊](examples/12%20%20金箔特刊%20-%20封面图层字效.json) |
| --- | --- |
| <a href="docs/workflows/11.png"><img src="docs/workflows/11.png" alt="幻彩立体字与透明 PNG 频谱"></a> | <a href="docs/workflows/12.png"><img src="docs/workflows/12.png" width="280" alt="山景封面上的鎏金刊名"></a> |
| 在第一个节点点「打开排版台 → 变形与字效」，试试拖动四角，调整厚度或换一张透明 PNG 贴纸。 | 在「封面工作室 → 字效」选中刊名，调整材质和光源方向。每一层文字都可以单独设置。 |

两个编辑器内可以用 **Ctrl+Z** 撤销、**Ctrl+Y** 或 **Ctrl+Shift+Z** 重做。[查看字效与快捷键说明](GUIDE.md#变形与字效)

### SVG 与 Emoji 贴纸

打开 [10 · 星河来信](examples/10%20%20星河来信%20-%20SVG%20与%20Emoji%20贴纸.json)，在主标题节点点击「打开排版台」。星轨、分隔线和 🪐 都能单独拖动。点击「＋ 贴纸」选表情、导入 SVG 或给图标换色。排版台和封面工作室也支持粘贴和拖入 PNG、SVG。查看[贴纸操作说明](GUIDE.md#pngsvg-和-emoji-贴纸)。

![星河来信，星夜山景上用 SVG 星轨和行星 Emoji 排版](docs/workflows/10.png)

### 做一张人物封面

打开 **[09 · 人物封面](examples/09%20%20人物封面%20-%20白底扩版.json)**，直接运行可看空版。把白底人像拖进画布，将「加载图像」的图像输出接到「杂志封面」的「模特图」，替换白底占位连接。打开「封面工作室」就能试排。

| 默认运行 · 白底空版 | 换上人像 · 经典双栏 |
| --- | --- |
| ![09 默认空版](docs/workflows/09.webp) | ![09 接入白底人像并选用本地字体后的效果](docs/covers/01.webp) |

想让头发盖住刊名，可以选中刊头图层，勾选「置于主体后」。白底扩版会估算主体范围。遇到浅色头发或复杂背景，可接入自己的主体遮罩。

### 横版海报与艺术字

| [01 · 风起楼兰](examples/01%20%20风起楼兰%20-%20海报入门.json) | [05 · 样式设计](examples/05%20%20样式设计%20-%20SVG%20试样与收藏.json) | [06 · 星夜远山](examples/06%20%20星夜远山%20-%20取色与配色轮.json) |
| --- | --- | --- |
| ![日落山景上的中英文标题](docs/workflows/01.webp) | ![自定义渐变与描边](docs/workflows/05.webp) | ![按星夜山景自动配色的标题](docs/workflows/06.webp) |
| 分两层排主标题和英文副题，在晚霞上拖动文字。 | 修改渐变、描边和光影，试排后将样式保存为 SVG。 | 从底图提取主色，推导配色，让标题自动寻找留白。 |

### 竖版、样式对照与风景封面

| [02 · 远山如黛](examples/02%20%20远山如黛%20-%20竖排与前景遮挡.json) | [04 · 样式图鉴](examples/04%20%20样式图鉴%20-%20内置与%20SVG.json) | [07 · 杂志封面](examples/07%20%20杂志封面%20-%20自选模特与字体.json) |
| --- | --- | --- |
| ![水墨山景与竖排文字](docs/workflows/02.webp) | ![不同文字样式对照图](docs/workflows/04.webp) | ![星夜山景杂志封面](docs/workflows/07.webp) |
| 竖排文字落在山间，用前景遮罩挡住一部分笔画。 | 同一句文案，一次对比 16 种内置样式和 2 款 SVG 模板。 | 用山景试排黑金刊头。换上照片，调整画幅和裁切位置。 |

### 透明字层与手动配色

| [03 · 逐行出字](examples/03%20%20逐行出字%20-%20批量透明%20PNG.json) | [08 · 手动选色](examples/08%20%20手动选色%20-%20自制色卡与双颜色.json) |
| --- | --- |
| ![序章 01 金属标题](docs/workflows/03.webp) | ![手选基色与终色的色轮和六个色块](docs/workflows/08.webp) |
| 每行文案导出一张透明 PNG。深色底只用于预览。 | 导入色卡，在色轮上分别拖动两个端点，试出自己的渐变色。 |

## 封面工作室

![封面工作室，左侧选版式，中间拖动图层，右侧编辑字体与画幅](docs/covers/studio.webp)

左侧提供 **12 套版式**。可以手动点选，也可以随机抽取并固定种子复现。画布上可拖动、缩放、旋转文字，单独设置刊名、正文与强调字体。编辑后的版式能另存、导入、导出，也能从个人收藏中随机选择。

除了页首的四套，还有以下八套。

<p align="center">
  <a href="docs/covers/05.webp"><img src="docs/covers/05.webp" width="24%" alt="留白画报"></a>
  <a href="docs/covers/06.webp"><img src="docs/covers/06.webp" width="24%" alt="霓虹夜刊"></a>
  <a href="docs/covers/07.webp"><img src="docs/covers/07.webp" width="24%" alt="电影银幕"></a>
  <a href="docs/covers/08.webp"><img src="docs/covers/08.webp" width="24%" alt="玫瑰手札"></a>
</p>

<p align="center">留白画报　 · 　霓虹夜刊　 · 　电影银幕　 · 　玫瑰手札</p>

<p align="center">
  <a href="docs/covers/09.webp"><img src="docs/covers/09.webp" width="24%" alt="独立设计"></a>
  <a href="docs/covers/10.webp"><img src="docs/covers/10.webp" width="24%" alt="单色副刊"></a>
  <a href="docs/covers/11.webp"><img src="docs/covers/11.webp" width="24%" alt="紫罗兰"></a>
  <a href="docs/covers/12.webp"><img src="docs/covers/12.webp" width="24%" alt="现代主义"></a>
</p>

<p align="center">独立设计　 · 　单色副刊　 · 　紫罗兰　 · 　现代主义</p>

封面样片使用了自选字体。安装包附带 [思源宋体 CN SemiBold 与 SIL OFL 1.1 许可](fonts/README.md)，不包含样片中的模特原图和其他字体。可在节点中选择本机字体。

## 文字预设、色卡与色轮

| [排版台](docs/editor.png) | [预设工坊](docs/presets.png) |
| --- | --- |
| ![自由定位与多行排版](docs/editor.png) | ![编辑文字样式](docs/presets.png) |
| 点击底图放置文字中心，或自由拖到画面边缘。支持横竖排、旋转、出血和多行对齐。 | 从空白或内置预设开始，调整渐变、描边、立体、阴影和发光，再保存或分享。 |

| [自定义色卡](docs/card.png) | [配色轮](docs/wheel.png) |
| --- | --- |
| ![编辑和导入色卡](docs/card.png) | ![拖动色轮选色](docs/wheel.png) |
| 上传图片取色，或导入 CSV、TXT、JSON。支持 HEX、RGB、HSL、HSV 和 CMYK。 | 调整色相、饱和度与明度，选互补色、类似色或手动指定终色。 |

使用 Pantone、RAL 等色号时，请先导入自己的「色号 = HEX」对照表。插件不附带专有色库。参见[色库示例](docs/colors.csv)和[配色说明](GUIDE.md#自制色卡与交互色轮)。

## 使用与兼容性

- [详细使用手册](GUIDE.md) · [字体与许可](fonts/README.md) · [SVG 模板编写](SVG/README.md) · [工作流目录](examples)
- 使用 ComfyUI V3 节点接口。在 Windows、ComfyUI 0.50.0、前端 1.62.3 环境中，12 个示例均已在空输入目录下加载并运行通过。
