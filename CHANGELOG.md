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

[下载插件（含示例）](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.2.0/loulan-artistic-words-1.2.0.zip) · [单独下载 10 个工作流](https://github.com/update-loulan/comfyui-loulan-typography/releases/download/v1.2.0/loulan-workflows-1.2.0.zip) · [贴纸使用说明](GUIDE.md#svg-和-emoji-贴纸)
