# comfyui楼兰艺术字 v1.3.0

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
