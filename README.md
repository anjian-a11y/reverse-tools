# reverse-tools

两套游戏逆向工具链的代码快照。**素材与产物（EXE、IL2CPP dump、贴图、截图）不入库**，只保留可复用的脚本与交接文档。

## yog_tool —— 犹格索托斯的庭院 · Linux 自动炼金

逆向 Windows 版自动炼金 EXE 的决策逻辑，再用 Linux 纯内存方案复刻。详见 [`yog_tool/HANDOFF.md`](yog_tool/HANDOFF.md)。

| 文件 | 作用 |
|---|---|
| `planner_linux.py` | 主循环 / 规划器（复刻出的决策逻辑） |
| `mem.py` | 纯内存扫描与读写（圈定元数据区段再查，避免全量遍历） |
| `scan.py` | 内存结构扫描 |
| `yogcli.py` | 命令行入口 |

运行需要游戏本体的可执行文件与进程在当前机器上运行，仓库内不含 EXE、`samples/`、`reversed/` 反编译产物。

## cursor_work —— 立绘 / 素材提取与主题构建

从游戏资源包中抽取图层与贴图，配合 ComfyUI 做对比与主题生成。

| 文件 | 作用 |
|---|---|
| `scan.py` / `scan2.py` / `dump*.py` | Unity 资源索引与批量导出 |
| `pick_sheet.py` / `make_sheets.py` / `sheet.py` | 图集切分与总览拼图 |
| `preview.py` / `preview_theme.py` / `build_theme.py` | 主题构建与预览 |
| `comfy_compare.py` / `comfy_swim.py` / `comfy_swim5.py` | ComfyUI 调用与参数对比 |
| `make_win.py` / `copy_out.py` / `fetch_art.py` / `civitai_probe.sh` | 打包、导出、抓取与平台探针 |
| `rm_strata.py` / `mask_test.py` / `art_sheet.py` / `analyze.py` | 杂项：权重清理、遮罩测试、素材统计 |

`DATA` / `DLC` 等常量指向 Steam 安装目录（已改为 `~/.steam/...` 写法），按本机路径调整即可。仓库内不含 `assets/`、`all_dump/`、`alt*/` 与任何 png。

## 未收录

`lilith/` 只有第三方 IL2CPP dumper 与 210M 导出产物（`dump.cs`、`script.json`），无自研代码，故整体未收录。
