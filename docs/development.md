# 开发与打包

以下命令在项目根目录的 PowerShell 中执行。先按 [README](../README.md) 创建虚拟环境。

## 运行测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

公开仓库不包含游戏截图和第三方图标。没有测试素材时，依赖私有截图的用例会标记为 skipped。其余测试覆盖前景提取、候选排序、低分拒识、切换窗口、模块状态、设置和日志轮转。测试通过不代表全部游戏场景都已验证。

## 自备模板

在 `assets/private/wiki` 下放入有权使用的正方形单格图，例如 `bud.png` 和 `bloom.png`，并创建 UTF-8 编码的 `catalog.json`。名称和编号可按需要设置。下面是两个示例条目。

```json
{
  "085": {
    "name": "奶桃冰凌花苞",
    "stage": "bud",
    "guide_id": "085",
    "rarity": "3",
    "templates": ["bud.png"]
  },
  "bloom-085": {
    "name": "奶桃冰凌花株",
    "stage": "bloom",
    "guide_id": "085",
    "rarity": "3",
    "templates": ["bloom.png"]
  }
}
```

每个条目至少需要一个有效模板。文件名相对于图鉴目录，建议仅使用扁平目录和 PNG 格式。花色与稀有度是不同属性。要切换到 Wiki 导入模式，请先备份自建图鉴，导入成功会替换同名清单。

## 离线验证

```powershell
.\.venv\Scripts\python.exe -m src.hover assets/private/wiki/catalog.json assets/private/query.webp
```

将最后一个参数替换成自己的完整建设模式截图。输出的 box 是白色高亮框内部的像素范围。没有唯一目标时返回 no_unique_frame。matched 表示已匹配，ambiguous 表示候选过于接近，insufficient_match 表示得分不足或无法提取前景。相似度不是准确率。

单格测试工具 `src/flowers.py` 从每个类别的子目录加载图片，例如 `assets/private/catalog/花名/模板.png`。输入整张截图时，可追加 `--box 左 上 右 下`，右和下为不包含的边界。

```powershell
.\.venv\Scripts\python.exe src/flowers.py assets/private/catalog assets/private/cell.png
```

批量评测工具 `src/evaluate.py` 的标注顺序由 PLAN 定义。用独立截图分别制作模板和查询，避免同图自测。更换数据集时请指定新的目录。

```powershell
.\.venv\Scripts\python.exe -m src.evaluate --root assets/private/eval --annotate
.\.venv\Scripts\python.exe -m src.evaluate --root assets/private/eval
```

## 本地构建

首次引导的测试版使用独立输出目录，无需预先建立图鉴。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build_windows.py --clean
```

带 `--clean` 时输出到新的 `dist/MPPB-clean-*/MPPB` 目录，验证首次引导可以打开，不复制个人配置或图鉴。运行后会生成本机数据，分发前请重新干净构建并核查依赖许可。

自用构建可省略 `--clean`，需先关闭旧版程序，确认本地图鉴可用。构建脚本会调用 PyInstaller，复制图鉴清单和引用的图标，再运行 EXE 自检。默认输出为 `dist/MPPB/MPPB.exe`。如果目标文件被占用，请以终端最后显示的目录为准。移动时保留整个文件夹，包括 _internal 和 assets。

打包版与源码版分别保存配置和日志。停用模块会解除绑定，重新启用后需再次手动绑定。运行日志位于各自的 `assets/private/logs`，每份上限 512 KiB，最多保留三份历史文件。程序不在日志中记录截图或鼠标坐标。

## 提交前检查

执行 `git status --short` 和 `git diff --cached --stat`。不得提交私有图鉴、玩家截图、构建目录、虚拟环境、日志和访问凭据。界面修改请同时检查 150% 缩放、禁用状态和快捷切换花格时的表现。
