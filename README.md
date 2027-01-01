# Make Petit Planet Better

**MPPB** 是一个 Windows 桌面工具，在《星布谷地》建设模式中显示花卉名称和品质。把鼠标停在花格上，工具会从高亮框中识别花苞或开花后的植株，移开时提示自动消失。

![MPPB 花卉提示设置面板](docs/images/panel.png)

## 使用与共享

本项目的原创代码和文档采用 [PolyForm Noncommercial License 1.0.0](LICENSE)。**源码可见，限非商业使用。** 未经另行授权，不得销售软件、收费分发或将其用于商业服务。具体允许的用途与组织范围以[官方条款](https://polyformproject.org/licenses/noncommercial/1.0.0)为准。

允许在许可范围内修改和分发，无须公开修改后的源码。分发时请附上许可文本或官方链接，并保留以下声明。

Required Notice: Copyright (c) 2027 MPPB contributors

游戏素材、Wiki 资料和第三方依赖不适用本项目的代码许可。详见[第三方内容与许可说明](THIRD_PARTY_NOTICES.md)。

## 功能

- 区分花苞和成花。当前测试图库覆盖 93 个花苞和 93 个成花条目，不含花苗。匹配不足或候选过于接近时显示“未识别”。
- 提供游戏风格、现代简约、极简花名三种外观。可选择在花格上方、鼠标旁或右上角显示。
- 可调字号、不透明度、图标和稀有度。白、蓝、紫、金分别对应图鉴的稀有度 1、3、4、5。
- 设置保存在本机。程序默认暂停，切出绑定窗口后隐藏提示。没有自动点击、按键模拟、游戏内存读取或注入。

## 从源码运行

已在 Windows 11、64 位 Python 3.14、2560 × 1600 无边框窗口和 150% 系统缩放下测试。请安装带 Tcl/Tk 的 Python，在项目根目录打开 PowerShell。选择可写目录，避免将个人配置存到公共位置。

### 1. 安装依赖

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 建立本地图鉴

仓库不附带游戏素材。可使用[自备模板](docs/development.md#自备模板)，或在确认可使用相关素材后，从星布谷地 BWIKI 的[植物](https://wiki.biligame.com/xbgd/植物)和[种植材料筛选](https://wiki.biligame.com/xbgd/种植材料筛选)建立本地缓存。感谢 Wiki 编辑者整理数据。

```powershell
$root = 'assets/private/wiki'
New-Item -ItemType Directory -Force $root | Out-Null
Invoke-WebRequest -UseBasicParsing 'https://wiki.biligame.com/xbgd/%E6%A4%8D%E7%89%A9' -OutFile "$root/page.html"
Invoke-WebRequest -UseBasicParsing 'https://wiki.biligame.com/xbgd/%E7%A7%8D%E6%A4%8D%E6%9D%90%E6%96%99%E7%AD%9B%E9%80%89' -OutFile "$root/mat.html"
.\.venv\Scripts\python.exe -m src.wiki_import $root
.\.venv\Scripts\python.exe -m src.live --self-test
```

首次从 Wiki 建库需要联网。下载中断时可重跑导入命令，已缓存的图标会复用。页面结构变化可能影响导入。识别时无需联网。

### 3. 绑定游戏

1. 在游戏中进入建设模式的植物分类，选择花卉。
2. 双击 `start.cmd`，在“花卉提示”页选择外观和位置。
3. 点击“绑定前台游戏并启动”，在 **5 秒内切回游戏**。倒计时结束时绑定当前前台窗口，程序不会自动核对游戏名称。
4. 将鼠标移进完整的白色高亮框。需要停止时点击“暂停并解除绑定”，也可以在“模块管理”停用花卉提示。游戏重启后请重新绑定。

## 使用限制

- 本项目是非官方工具，与游戏开发商、发行商和 Wiki 运营方无隶属关系。请在使用前确认游戏规则及素材使用条件。游戏名称、图标与第三方资料的权利归各自权利人所有。
- 相似花色、遮挡、窗口尺寸或游戏界面变化都可能导致拒识或误识。图库条目数量不能代表识别准确率。
- 实时画面在内存中处理。日志保存在本机，异常信息可能包含本地路径，反馈问题前请检查并脱敏。请勿将本地图鉴、个人截图、日志或带有素材的构建目录直接上传。

[开发与打包](docs/development.md) · [识别原理与项目结构](docs/architecture.md)
