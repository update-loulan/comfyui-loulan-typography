# 内置字体与自选字体

默认使用 Adobe 发布的 [思源宋体 CN SemiBold](https://github.com/adobe-fonts/source-han-serif/blob/release/SubsetOTF/CN/SourceHanSerifCN-SemiBold.otf)。本目录的 `SourceHanSerifCN-SemiBold.otf` 是未经修改的简体中文地区子集。插件运行时直接读取字体文件，无需安装到系统，也不会联网下载。

字体采用 [SIL Open Font License 1.1](SourceHanSerif-LICENSE.txt)。分发插件时请保留该字体的原始版权声明和完整许可文件，勿单独售卖字体。其他个人字体不会自动获得相同授权。

### 切换字体

- 可以使用已安装在 Windows、macOS 或 Linux 常用字体目录中的字体。
- 也可以把自己的 `.ttf`、`.otf`、`.ttc`、`.otc` 文件放入本目录。重启 ComfyUI 并刷新页面后，在下拉列表里找「本地 ·」开头的条目。
- 自选字体支持的字符仍用原字体。缺少的字符会由内置思源宋体补齐，「排版信息 JSON」中的 `fallbacks` 会列出补字使用的字体。如果两者都缺字，请换用覆盖相应字符的字体。
- 工作流记录字体名称，换电脑后可能需要重选个人字体。发布前请排除自行添加的字体，保留本目录的说明、内置 OTF 和许可文件。
