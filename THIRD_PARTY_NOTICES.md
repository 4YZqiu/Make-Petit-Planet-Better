# 第三方内容与许可说明

## MPPB 原创代码

Required Notice: Copyright (c) 2027 MPPB contributors

MPPB 的原创代码和配套文档采用 [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0)。分发本项目或其部分代码时，请向接收者提供许可证文本或官方链接，并一并提供上面的 Required Notice 声明。

## 游戏与社区资料

MPPB 为非官方独立项目，与《星布谷地》的开发商、发行商及 Wiki 运营方无隶属关系。游戏名称、图标及其他第三方内容归相应权利人所有，项目代码许可证不授予这些内容的使用或再分发权。

可选的本地图鉴导入器使用星布谷地 BWIKI 的[植物](https://wiki.biligame.com/xbgd/植物)及[种植材料筛选](https://wiki.biligame.com/xbgd/种植材料筛选)页面。感谢资料整理者。公开源码不包含从这些页面获取的图标、页面快照或图鉴缓存。使用相关内容前请自行确认适用条款。

## Windows x64 发行包

v0.2.2 的 `licenses` 目录附有 Python、Tcl、Tk、OpenSSL、NumPy、Pillow 和 PyInstaller 随附的许可文本。第三方组件分别适用其自身条款。此版本使用 Python 3.14.4、Tcl/Tk 8.6.15、OpenSSL 3.0.19、NumPy 2.4.6、Pillow 12.2.0 和 PyInstaller 6.22.3。Python 运行时使用 Windows 运行库。

- [Tcl 8.6.15 许可原文](https://github.com/tcltk/tcl/blob/core-8-6-15/license.terms)
- [OpenSSL 3.0.19 许可原文](https://github.com/openssl/openssl/blob/openssl-3.0.19/LICENSE.txt)

## 软件依赖与构建工具

- [Python](https://www.python.org/) 及其随附的 Tcl/Tk 用于运行程序和绘制控制面板。
- [NumPy](https://numpy.org/) 和 [Pillow](https://python-pillow.org/) 用于图像分析和渲染。
- [PyInstaller](https://pyinstaller.org/) 用于构建 Windows 桌面程序。

这些组件及其随附内容各自适用原有许可。此文件是来源说明，不替代第三方组件的许可证和版权声明。若需分发二进制版本，应核对实际打包内容及各组件的再分发要求，并取得所含素材的必要授权。请勿直接分发包含个人配置和图鉴缓存的本地构建目录。
