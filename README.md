# reverse-tools

两套游戏逆向工具链的代码快照。**素材与产物（EXE、IL2CPP dump、贴图、截图）不入库**，只保留可复用的脚本与交接文档。

## 使用范围与合规声明

- 用途限定：对本机已购游戏客户端做**互操作研究**（内存结构、资源格式解析、行为逻辑复刻），以及自有靶场内的测试。
- 不含游戏本体：仓库里没有任何游戏可执行文件、资源包、IL2CPP 导出数据或美术素材，使用时需自备合法授权的游戏副本。
- 不针对第三方：不接受、也不包含对他人系统/账号的入侵、绕过或数据抓取。
- 责任：使用者需自行确认所在司法辖区的法律（含反规避条款）与游戏/软件许可协议；由使用行为产生的后果由使用者承担。
- 上游工具：`tools/` 中的 IL2CPP dumper 等为第三方项目，遵循其各自许可证。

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
