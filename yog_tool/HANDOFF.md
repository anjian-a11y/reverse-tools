# 交接文档：犹格索托斯的庭院 · Linux 自动炼金工具

> 写于 2026-11-18，交接给 workbuddy。
> 项目根目录：`~/lrn/yog_tool/`
> 当前任务：**逆向 Windows 版自动炼金 EXE，还原其决策逻辑，再用 Linux 纯内存方案复刻。**

---

## 0. 30 秒看懂现状

| 模块 | 状态 |
|---|---|
| 游戏内存读取（`mem.py`） | ✅ 完成并验证 |
| 背包扫描（`scan.py`） | ✅ 完成，冷启 ~1s，热扫描 ~0.5ms |
| EXE 解包 / 反编译链路 | ✅ 链路打通（pyinstaller → PYZ → pyc → pycdc） |
| 反编译出业务逻辑 | ⚠️ 部分（`domain.py` 基本完整；`planner.py` 等被 PEP 709 打断） |
| 配置/配方数据 | ✅ 已拿到全部 JSON（这是最重要的战果） |
| 决策算法复刻 | ❌ 未开始（下一步重点） |
| 执行动作（点击/内存触发） | ❌ 用户尚未拍板 |
| 主循环 + 日志 | ❌ 未开始 |

**最高优先级下一步**：还原 `planner.Planner.choose()`、`wave_route`、`pipeline`、`precipitates` 的选料/分波逻辑（见第 6 节三条路线）。

---

## 1. 用户需求与硬约束

- 目标游戏：《犹格索托斯的庭院》（Steam AppId **2194530**，Unity IL2CPP 打包，Linux 下通过 Proton/wine 运行）。
- 参考实现：GitHub `heimumumu/YOG-SOTHOTH-S-AutoAlchemy-releases`（只有文档 + EXE，无源码）。用户当前明确要求：**先逆向这个 EXE 看它的逻辑**。
- 用户拍板的技术路线：**纯内存**（不截图、不做 OCR）。库存识别走 `/proc/<pid>/mem` 只读内存；EXE 自己也支持 `inventory_reader='memory'`，说明这条路是官方验证过的。
- 用户抱怨过的点：扫描必须快（已从秒级优化到 0.5ms）。**不要退回每次全堆快照或逐点 Python 循环。**
- 硬约束：
  - **只在 Linux 做**，任何 Windows 方案（含"跑 Windows 版/虚拟机"）都不要提。
  - 改文件前先确认；长任务非阻塞发起 + 周期汇报（30s 级别）；完成后日志落 `~/Desktop/logs/<项目>-<时间戳>.log`。
  - 中文沟通。代码问题默认只给代码，不写 docstring/解释。
  - `~/lrn` **不是 git 仓库**，"改完 commit"在本项目不适用。
- 网络：默认代理 **0dcloud `http://127.0.0.1:17891`**（HTTP/SOCKS 都行）；GitHub token 在 `~/.config/gh_pull_token`（600，classic 只读，账号 anjian-a11y）。

---

## 2. 交付物清单（都在 `~/lrn/yog_tool/`）

| 路径 | 说明 |
|---|---|
| `mem.py` (247 行) | 进程内存读取库：`Proc` / `Game` / `find_pid_by_module` / `read_list_int` |
| `scan.py` (203 行) | 背包扫描器：冷启建索引 + JSON 缓存 + 批量单次 pread |
| `reversed/partial_pycdc/` | 36 个 alchemy 模块的 pycdc 半成品反编译（部分有效，勿删） |
| `exe/HeimuAutoAlchemy-v0.4.0.exe` | 112.5 MB 原版 EXE（v0.4.0） |
| `exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/` | pyinstxtractor 解包结果（279 MB） |
| `exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/config/` | **★ 业务配置数据（recipes.json 等，最重要）** |
| `exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw/` | 手工解出的 1206 个 pyc（含 `alchemy/*.pyc` 36 个业务模块） |
| `exe/unpyz.py` | 自写 PYZ 解包脚本（用法见第 4 节） |
| `exe/pycdc/` | 自编译 Decompyle++（`pycdc` / `pycdas` 可执行） |
| `exe/pyinstxtractor/` | 官方 pyinstxtractor.py |
| `~/.cache/yog_scan.json` | 扫描缓存（66 KB：pid/base/各类地址 + 620 条物品目录） |
| `~/lrn/il2cpp/dumper/dump.cs` | Il2CppDumper 产出的 12 MB 类结构 dump（字段名混淆，如 `nl`/`qo`/`wxn`） |
| `~/lrn/YOG-SOTHOTH-S-AutoAlchemy-releases/` | 参考项目文档（README.md / 使用说明书.md / CHANGELOG.md） |

> `/tmp/dec/` 是本次反编译的临时目录，可能被清；有效内容已复制到 `reversed/partial_pycdc/`。

---

## 3. 内存读取层（mem.py）——已可用，别再重写

### 3.1 用法

```bash
cd ~/lrn/yog_tool
python3 scan.py          # 按炼金价值排序打印背包
python3 scan.py --json   # JSON（适合给决策模块消费）
python3 scan.py --cold   # 忽略缓存，强制全量重建
```

前置条件：**游戏必须在运行**。`Game()` 找不到 `GameAssembly.dll` 会抛 `RuntimeError("游戏未运行")`。
定位方式：遍历 `/proc/*/maps` 找包含 `GameAssembly.dll` 的进程（Proton 下是 wine 进程，不是 steam 进程）。

### 3.2 性能设计（关键，勿改回去）

- `Proc.snapshot()`：16 线程并行 `pread` 全部可读区段（约 1.3 GB，~0.6 s），只做一次。
- `Game.__init__()`：以 ASCII 锚点 `b"probabilityCorrectionSlotList\0"` 找到 metadata 区段，再在整堆里用 numpy 建「值落在 metadata 区间内的 8 字节位置」索引 → 之后 `refs_of()` 是 O(命中数)。
- `klass()` / `klass_many()`：只在 metadata 区（几 MB）搜类名字符串，再用指针索引反查 `Il2CppClass*`。
- `scan_exact()` / `scan_values_multi()`：纯 numpy 向量化，**禁止** `np.isin`、禁止 Python 逐点循环（这是之前慢的根源）。
- 冷启（无缓存）总量 ~1 s；有缓存时初始化 ~42 ms（只 `Proc(pid)`），背包扫描 **0.5 ms**（一次批量 `pread` 后纯 `struct.unpack_from`）。

### 3.3 IL2CPP 内存布局（实测有效的偏移表）

| 结构 | 偏移 |
|---|---|
| `Il2CppObject` | `klass@0x00`, `monitor@0x08`, 字段从 `0x10` 起 |
| `Il2CppClass` | `name@0x10`（char*），`namespaze@0x18` |
| `System.String` | `length@0x10`（int32），UTF-16LE 字符从 `0x14` 起 |
| `List<T>` | `_items@0x10`（数组指针），`_size@0x18`（int32；**注意 capacity 常大于 size**） |
| `Il2CppArray` | `max_length@0x18`（int32），数据从 `0x20` 起 |
| `Dictionary<K,V>` | 不用直读，统一走配套的 `List` 更省事 |

> 坑：读 `List` 一定要按 `_size` 截断，否则会读到脏尾巴（历史上把 `[904,200,0,0]` 当成售价表）。

### 3.4 游戏侧关键类（dump.cs 反推 + 实测）

名字全被混淆，搜 `dump.cs` 用这些 short name：

| 混淆名 | 真实含义 | 关键字段 |
|---|---|---|
| `nl` | 物品主表容器 `Example.nl` | `List<long> keys@0x10`, `List<Item> rows@0x18`；manager 是 static `hl` |
| `nr` | 多语言表 `Example.nr` | keys + `List<Language>`；manager 是 static `hm` |
| `qo` | 运行时背包单例 `BagSystem.qo` | `Dictionary@0x10`, `List<qk> 主背包@0x18`, `Dictionary@0x20`, `List@0x28` |
| `Item` | 物品静态数据 | `+0x10 id`, `+0x14 名称语言key(=id*10+1)`, `+0x18 描述key`, `+0x1C category`, `+0x20 maxStack`, `+0x28 rarity(1..7)`, `+0x30 List<int>[货币904, 售价]`, `+0x38 炼金价值`, `+0x58 图标路径` |
| `qk` | 背包格（物品堆） | `Item*@+0x10`, `count@+0x18`, `GameTime@+0x1C`, `int@+0x28`, `bool@+0x2C` |
| `Language` | 语言行 | `+0x10 id`, `+0x18/0x20/0x28/0x30/0x38 五种语言字符串` |
| `BagSaveParam` | 存档参数 `SaveLoadSystem` | `0x10 bagItemIdList`, `0x18 itemCountList`, `0x20 alchemyValueList`, `0x28 dayList(40005)`, `0x30 roundStateList`, `0x38 timeDayOrNightList` |
| `vm` | `AlchemySystem.vm` | 含 `RecipeAlchemy(List<zb>, bool)`；`AlchemyItemResultData {int alchemyDataId@0, int alchemyItemCount@4, int alchemyValue@8}` |

其它 manager 同构（`private static X + Dictionary<long,int>`）：`hl`(nl Item)、`hm`(nr Language)、`hk`(np ItemGroup)、`gc`(li Alchemy)、`ga`(lk AlchemyItem)、`gb`(ll AlchemyLevel)。

### 3.5 scan.py 已实现的取数路径

1. `cold_discover()`：`klass('nl')/klass('nr')/klass('qo')` 各取 namespace 非空的那个类 → 在它的实例里按 `len(keys)>=N 且 keys/rows 等长` 挑选真正的容器（排版是为防同名假命中）。
2. 缓存 `{pid, base, item_klass, lang_klass, qo_klass, item_table, lang_table, qo, catalog}` 落 JSON；`cache_valid()` 校验 pid + GameAssembly base + 三个对象的 klass 指针，任一变化即重建。
3. `build_catalog()`：`id → {name, value, rarity, price, stack}`；`name` 走 `ustr()`（UTF-16）；`price` 取 `List<int>` 且要求 `[0]==904` 才把 `[1]` 当售价。
4. `inventory()`：读 `qo+0x18` 的 `List<qk>`，取所有行指针的 `[lo, hi]` 区间**一次批量 pread**（≤8 MB），每行 `off = q - lo + 0x10` 取出 `(Item*, count)`。

### 3.6 已验证数据（上次游戏运行时的实证）

- 物品目录 **620 条**；语言表 **4549 条**；主背包 **256 格**，其中有效物品 **175 条**。
- 样例：`30010 刺豚 value=10 rarity=1 price=3000`；`30110 稀有度3价值10 value=10 rarity=3 price=5700`。
  → 同价值 10，售价 3000 vs 5700，正好对应文档里「同价值原料优先选售价较低」的规则。
- 基础材料经验：`price ≈ 400 × 炼金价值`。
- 排序输出示例（价值降序）：灵魂碎片 99 / 螺旋登阶 50 / 灵魂沉淀物 49 …（数字是数量）。
- 品质映射（推断，待与游戏 UI 核对）：rarity 1 白 / 2 绿 / 3 蓝 / 4 紫 / 5 金 / 6-7 更高（“神性”类 cat=7 的显示为 6）。

> 写交接时游戏未运行（`Game()` 抛「游戏未运行」），缓存里 pid=31968 已失效；重开游戏后 `load()` 会自动检测并冷启重建（目录要重扫，约几秒）。

---

## 4. EXE 逆向链路——已打通，可复现

```bash
cd ~/lrn/yog_tool/exe
# 1) 解包（已做过，产物在 .exe_extracted/）
python3 pyinstxtractor/pyinstxtractor.py HeimuAutoAlchemy-v0.4.0.exe

# 2) 手工解 PYZ（pyinstxtractor 在 Py3.14 下 unmarshal 不了 3.11 代码对象，会跳过 PYZ）
python3 unpyz.py HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ.pyz \
                HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw

# 3) 反编译单个模块
P=~/lrn/yog_tool/exe/pycdc/pycdc
$P HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw/alchemy/planner.pyc
```

要点：
- EXE 是 **PyInstaller + Python 3.11**（pyc magic `a70d0d0a`），内含 1206 个 pyc；业务代码在顶层 **`alchemy/` 包**（36 个模块）。
- `unpyz.py` 不解代码对象，只 `marshal.loads` PYZ 的 TOC（纯数据，跨版本安全），每个条目 `zlib.decompress` 后补 16 字节 pyc 头写出。
- EXE 的 SHA256 已与官方 Release 核对一致：`eda7b20cd6aa140fc00b35ee856904cdaccfd451a89e934f0421940444a08a64`（`exe/SHA256-v0.4.0.txt` 当时下成空文件，核对是手动的）。

**反编译现状**：`pycdc`（Decompyle++ master, 2026-04）能识别 3.11，但 **PEP 709 把列表推导式内联进了外层代码对象**，pycdc 处理不了，会出现 `(lambda .0: ...)` / `if <= 2, len(...)` 这类错乱，部分模块直接段错误。所以：
- 简单模块可用（`domain.py` 基本可读）。
- 复杂函数不可靠（`planner.choose`、`wave_route`、`precipitates.recovery_plan` 全部被打断）。
- **不要浪费时间反复调 pycdc**；走第 6 节的替代路线。

---

## 5. 已挖出的业务情报（这是最值钱的部分）

### 5.1 `config/recipes.json`（完整配方表，10172 B）

| 组 | 配方（inputs → target, priority） |
|---|---|
| 种子 | 3+10→13、4+9→13、5+8→13、6+7→13（priority 10） |
| 升阶主链 | 13+13→26 (50)、26+13→39 (60)、39+2→41 (70)、41+2→43 (80)、43+3→46 (90) |
| 收尾 | 46+4→50 (100)、46+1+1+1+1→50 (99) |
| 逐级 | 41+1→42 … 49+1→50（priority 141–149，`evidence: experimental`） |
| 循环 | `cycle-*` 20 条：中间材料(≥13)+小白料(1–10) → 更高目标（17/19/23/29/31/37/41/43/47/50…），priority 1 |
| 沉淀物回收 | 13+13→26 (3)、13+9→22 (2)、26+26→52、43+43→86、52+52→104、104+104→208、208+208→416（priority 1）、2+2→4 (7)、3+2→5 (6)、3+3→6 (5)、4+2→6 (4)、6+6→12 (4) |
| 预备 | 1+1→2 (8) |

> `priority` 越大越优先？**注意**：`batching` 里挑选时用的是 `min(key=lambda plan: (plan.recipe.priority, plan.available_rounds))` —— 即 **数字小优先**。这一点必须用第 6 节路线 B 实测确认，别凭直觉写。

### 5.2 `config/wave13.json`（分波模式）

```json
{"seed_pairs": [[3,10],[4,9],[5,8],[6,7]],
 "stage_values": [13,26,39,41],
 "upper_step": 1,
 "minimum_target": 13}
```

`wave_route.py` 顶部解包：`SEED, DOUBLE, MERGE, UPPER = stage_values` → 13/26/39/41；`STEP = upper_step` = 1。
模块 docstring：`"Finite, checkpointed inventory waves. No assumed outputs and no game inputs."`（有限、带检查点的分波；不假设产出、不凭空造库存）。

### 5.3 `config/pipeline13.json`（流水线模式）

```json
{"nodes": [13,26,39,41,43,46,50],
 "stages": [[13,13],[26,13],[39,2],[41,2],[43,3],[46,4]],
 "small_formulas": [[1,1],[1,2],[2,3]],
 "batch_products": 50,
 "max_all_batch": 50,
 "game_all_batch_limit": 50,
 "small_buffer": 6}
```

语义（推断，与 recipes.json 完全对得上）：`stages` 就是主链每步；`small_formulas` 是小料合成（1+1→2、1+2→3、2+3→5）；单批最多 50 次；小料缓冲 6 个。

### 5.4 `config/precipitate_recovery.json`

```json
{"reserve_fraction": 0.9}
```

`precipitates.reserve_threshold()` 已还原：

```python
ratio = Fraction(str(fraction))                    # 9/10
return (settings.precipitate_target * ratio.numerator + ratio.denominator - 1) // ratio.denominator
```

默认 `precipitate_target = 1145141` → 储备阈值 = **1030627**（留给沉淀物的目标）。

### 5.5 `domain.py`（基本完整反编译，可直接参考）

`Settings` 默认值：

| 字段 | 默认 |
|---|---|
| `max_input_slots` | 5（允许 4–5） |
| `synthesis_mode` | `fast`（可选 fast/gradual/adaptive/pipeline13/wave13） |
| `run_minutes` | 60 |
| `finish_wave_after_timeout` | True |
| `algorithm_strategy` | `dynamic`（或 preset） |
| `max_alchemy_value` | 50（2–50） |
| `progression_mode` | `inventory`（或 chain） |
| `protect_gold` / `protect_purple` | True / True |
| `batch_mode` | `auto10`（或 single） |
| `operation_speed` | `fast` |
| `inventory_reader` | `memory`（或 ocr） |
| `max_rounds` | None |
| `target_products` | 3（1–10000） |
| `max_recovery_streak` | None |
| `precipitate_target` | **1145141** |
| `reserves` | **{2: 2, 3: 1}**（价值 2 留 2 个、价值 3 留 1 个 —— 推断） |
| `protected_ids` | [] |
| `min_confidence` | 0.93（OCR 用） |
| `oracle_confirmed` | False |

派生属性：
- `product_value` = `dynamic` 模式或 pipeline13/wave13 时取 `max_alchemy_value`，否则 50。
- `unlimited_limit`：字符串 `'无上限'` → None。
- `valid_reserves`：预留值必须 1–50、数量非负。

数据模型：
- `Material{kind: normal/precipitate/unknown, value, quantity, rarity: white/green/blue/purple/gold/unknown, protected, protection_reason, confidence, icon, game_id, sell_price}`
- `Inventory{items, source: live/manual/history, complete, captured_at, warnings, reader: memory/ocr, scope, freshness}`，校验 items 的 game_id 不重复。
- `Recipe{id, kind, inputs, target, priority, evidence: verified/experimental}`
- `Selection{count}`（输入槽位选几个）
- `Plan{recipe, selections, rounds, reason, blockers, precipitate_wave, precipitate_fast, wave_batch_count(1–10000), continuation_anchor, preferred_material_id, all_materials, pipeline_limit, route_phase, route_wave}`
- `SafetyError(RuntimeError)`：`'''输入或识别没有充分证据，暂停而非猜测。'''`

### 5.6 `planner.py` 可信片段

`load_recipes()` 校验规则（已还原）：
- 每个配方 inputs 数为 2–5；`sum(inputs) == target`，否则 `无效配方：{id}`。
- `kind == 'normal'` 时 `target <= 50`，否则 `普通配方超过已验证范围`。
- `id` 以 `cycle-` 开头：必须 2 个输入、`inputs[0] >= 13`、`1 <= inputs[1] <= 10`，否则 `库存循环配方必须为中间材料加一份白色小材料`。
- `kind == 'precipitate'` 且 `target > 52` 时，inputs 必须属于 `{[43,43],[52,52],[104,104],[208,208]}`，否则 `沉淀物配方超过已验证范围`。

`advancement_values(settings)`：
- `synthesis_mode == 'adaptive'` → `(13, 17, 19, 23, 26, 29, 31, 37, 39, 41, 43, 46, 47)`
- 其它模式未还原。

> 还有 `usable(m, settings)` 等函数没解出来。

### 5.7 `batching.py` 可信片段（`choose_execution_plan` 控制流）

```python
def choose_execution_plan(planner, inventory, settings, recovery_streak, remaining_products,
                          operation_budget, precipitate_wave, continuation_ids,
                          chain_skipped_ids, raw_inventory=None):
    if settings.synthesis_mode == 'pipeline13':
        plan = pipeline.choose_pipeline(planner, inventory, settings, recovery_streak,
                                        precipitate_wave, remaining_products)
        return pipeline_batching.batch(plan, inventory, settings, remaining_products,
                                       operation_budget, raw_inventory)

    current = batching.with_batch(
        planner.choose(inventory, settings, recovery_streak, precipitate_wave,
                       continuation_ids, chain_skipped_ids),
        inventory, settings, remaining_products, operation_budget)

    if current.precipitate_fast and current.recipe:
        return pipeline_batching.batch(current, inventory, settings, remaining_products,
                                       operation_budget, raw_inventory, organizing=True)
    if not current.recipe or current.rounds == 10:
        return current
    if settings.synthesis_mode == 'adaptive':
        return current
    if settings.algorithm_strategy == 'dynamic':
        return current
    if current.recipe.kind == 'precipitate':
        return current
    if current.recipe.target != 13:
        return current

    # 目标 13 的普通配方：枚举所有候选，挑能凑满 10 连的，按 (priority, available_rounds) 取最小
    alternatives = []
    for recipe in planner.recipes:
        if recipe.kind != current.recipe.kind:
            continue
        if recipe.kind == 'normal' and recipe.target != 13:
            continue
        candidate = with_batch(planner.ctor([recipe]).choose(inventory, settings, recovery_streak),
                               inventory, settings, remaining_products, operation_budget)
        if candidate.rounds == 10:
            alternatives.append(candidate)
    if not alternatives:
        return current
    return min(alternatives, key=lambda p: (p.recipe.priority, p.available_rounds))
```

其它已知：
- `with_batch(plan, inventory, settings, remaining_products, operation_budget)`：把单步 plan 扩成最多 10 连（`batch_mode=auto10`）。
- `verify_batch_delta(before, after, plan, protected_ids, product_value, settings)`：批前/批后库存差分校验，`product_value` 默认 50。
- 模块 docstring：`'Bounded ten-run decisions, separate from recipe ranking and input execution.'`

### 5.8 `retained_slots.py` 可信片段（执行/校验时有用）

UI 输入槽（已还原的偏移，读的是 Unity UI 对象，不是背包）：

| 字段 | 偏移 |
|---|---|
| 槽位对象 `bcgy` | 112（绑定物品指针） |
| `zrp` | 156（占用标志，必须 `\x00`/`\x01`） |
| `bcgo` | 32（数量 Text 控件指针） |
| `Text.m_Text` | 224（托管字符串，必须是 `'1'`） |
| 物品对象 `ycb/ycc/yce` | 16 / 24 / 40 |
| 物品配置 `xld/xlj/xll/xlm/xlq` | 16 / 40 / 56 / 64 / 88 |

校验语义：槽位数量文本必须是 `1`（一份），否则 `SafetyError('槽内占用数量不是已验证的一份，已暂停')`；前后两次读取必须一致，否则 `SafetyError('两次槽内物品读取不一致')`。这是 EXE 防误操作的思路，复刻时值得照抄。

### 5.9 `precipitates.py` 可信片段

- `recovery_plan(inventory, settings, evidence, wave=None)` docstring：`Prefer repeated batches over a knapsack that builds one exact reserve.`（优先重复批次，而不是背包式凑一个精确储备）。
- `consolidation_plan(...)`：合并/整理计划（未还原）。

### 5.10 其它模块一句话定位

| 模块 | docstring / 作用 |
|---|---|
| `wave_route` | 有限检查点的库存分波（13/26/39/41 + 每级 +1） |
| `pipeline` / `pipeline_batching` | pipeline13 模式的主链推进与批处理 |
| `elevation` | `'Explicit Windows UAC restart; never elevates during an ordinary launch.'`（Windows 专用，Linux 不需要） |
| `protection` | `is_protected`（判断材料是否受保护；反编译失败，逻辑待还原） |
| `retained_slots` | `'Verified input identities and exact multiset slot reuse; no predicted counts.'` |
| `economics` | 经济性/售价相关（未还原） |
| `task_clock` | 运行时间/轮次时钟（未还原） |
| `memory_*` | 内存读取/场景模型（`memory_inventory.decode_item`/`sale_price` 已部分可读） |
| `vision` / `fast_vision` / `scanner` | OCR 路线（我们不用） |
| `tray` / `windows` / `desktop_runtime` / `app` | Windows 托盘 + 本地 web 服务外壳（Linux 不需要） |

### 5.11 README/使用说明书里的算法（中文原文摘要）

- 3+10、4+9、5+8、6+7 集中炼 **13**；
- 批量炼 **26**；
- 26+13 → **39**；
- 39+2 → **41**；
- 41 之后逐级 **+1**（42、43、…、50）；
- 缺料用**沉淀物**补，储备目标默认 **1145141**；
- 同价值原料优先选**售价较低**的；
- **金/紫默认保护**；
- 每批最多 **50 次**，勾选“全部”时游戏上限也是 50。

---

## 6. 下一步：三条路线（建议按 A → B → C 递进）

### 路线 A（低成本，先做）：拿到精确 3.11 反汇编

```bash
https_proxy=http://127.0.0.1:17891 http_proxy=http://127.0.0.1:17891 \
  pip install --user xdis          # 纯 Python，能读 3.11 pyc
pydisasm --asm <pyc> > out.asm     # 或 xdis 的 disasm API
```

用 xdis 对以下模块出反汇编，人工还原：

`alchemy/planner.pyc`（**最优先**：`Planner.choose`、配方排序、`usable`）、
`wave_route.pyc`、`pipeline.pyc`、`pipeline_batching.pyc`、`precipitates.pyc`、
`protection.pyc`、`economics.pyc`、`batching.pyc`（`with_batch` / `verify_batch_delta`）。

产物放 `~/lrn/yog_tool/reversed/disasm/<模块>.asm`。
关注点：数值常量（13/17/19/23/26/29/31/37/39/41/43/46/47/50/52/104/208/416/1145141/1030627/10/50）、`COMPARE_OP` 的方向、排序 key。

### 路线 B（质量最高，能实证）：装 Python 3.11 直接跑 EXE 的模块

EXE 模块是纯 Python（决策层不依赖 win32），可以原样 import 后**实测行为**：

```bash
# 1) 装 python3.11（uv 最快，走代理）
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.11
uv venv --python 3.11 /tmp/py311
/tmp/py311/bin/pip install pydantic pyyaml

# 2) 让模块能找到配置：ROOT = planner.py 的 parent.parent = PYZ_raw
ln -s ~/lrn/yog_tool/exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/config \
      ~/lrn/yog_tool/exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw/config

# 3) 直接 import（.pyc 无源码也能 sourceless import）
PYTHONPATH=~/lrn/yog_tool/exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw \
/tmp/py311/bin/python -c "import planner; print(planner.advancement_values.__doc__)"
```

然后构造 `domain.Inventory(items=[Material(...)])` / `Settings(...)`，调用 `planner.Planner(planner.load_recipes(...)).choose(...)`，用真实库存（`scan.py --json`）做输入，观察它每步选哪个配方、选几个槽位、rounds 多少。
**这是最符合用户“实证优先”的做法，也是唯一能确认 `priority` 排序方向、保护逻辑、沉淀物补料时机的办法。**

注意：
- 模块顶层 `from __future__ import annotations` + pydantic v2，务必装 pydantic 2.x。
- `planner.py` 里 `ROOT = Path(__file__).resolve().parent.parent`，所以 config 必须在 `PYZ_raw/config/`。
- `batching` 会在 `synthesis_mode='pipeline13'` 时 import `pipeline` / `pipeline_batching`，这些也在同一个 `alchemy/` 包里；import 路径是 `alchemy.planner` 还是 `planner` 取决于打包时是否带包前缀 —— `PYZ_raw/alchemy/` 有 `__init__.pyc` 吗？先 `ls` 确认；反编译代码里是 `from domain import ...`（无包前缀），所以应把 **`PYZ_raw/alchemy` 本身**加进 `sys.path`。
- 跑之前先把 `__pycache__` 里的旧 `.pyc` 清掉，避免 Python 认成源码缺失。

### 路线 C（兜底）：直接按数据表实现，再用真实库存对拍

`recipes.json` + 三份 config + README 的信息量已经够写出 80% 的决策器：
- 有 `13` → 优先 `upgrade-26`（13+13）；奇数个 13 留 1 个走 `seed-*` 或 `cycle-13-*`；
- 有 `26` → `upgrade-39`（26+13），缺 13 先造 13；
- `39` → `upgrade-41`（39+2）；`41` → `upgrade-43`（41+2）；`43` → `upgrade-46`（43+3）；
- `46` → `finish-4`（46+4→50）；`46` + 4 个 1 → `finish-ones`；
- `41..49` 可逐级 +1（priority 141–149，experimental）；
- 沉淀物路线按 `recover-*` 收敛到 13/26/52/104/208 这些节点；
- 选料：同价值取 `price` 最小；金/紫跳过（除非 `protect_gold/protect_purple=False`）；`reserves={2:2,3:1}` 不动。
- 之后用路线 B 的模块做差分测试（同一库存 → 我们的 plan vs EXE 的 plan 是否一致）。

---

## 7. 待完成任务清单（按顺序）

1. `reversed/disasm/` 出 `planner.choose` 等核心函数的精确反汇编（路线 A）。
2. Python 3.11 环境 + `PYZ_raw/alchemy` 直接 import，跑通 `load_recipes`（路线 B）。
3. 用真实库存（`scan.py --json`）调 `Planner.choose`，记录决策样例 ≥ 20 组，形成 golden 用例。
4. 写 `~/lrn/yog_tool/planner_linux.py`：纯函数，输入 `Inventory + Settings`，输出 `Plan`（与 EXE 的 `domain.Plan` 对齐）。
5. 黄金用例对拍（我们的 planner vs EXE 模块），直到一致。
6. **执行机制待用户拍板**：候选 ①xdotool/窗口点击 ②只打印指导（半自动）③写内存触发 `RecipeAlchemy`。**不要擅自选**。
7. 主循环：轮询 `scan.py` 取库存 → 出 plan → 执行/输出 → 边界条件（库存不足、受保护材料、50 次上限、run_minutes 到点、目标产物 3 个）。
8. 完成后日志落 `~/Desktop/logs/yog-autoalchemy-<时间戳>.log`。

---

## 8. 已知坑与教训（别重踩）

1. **不要每次全堆快照**：`Proc.snapshot()` 只在冷启做一次；热路径只 `Proc(pid)`。
2. **不要用 `np.isin` / Python 逐点循环扫堆**：改按高 32 位分组的向量比较。
3. **`List` 必须按 `_size@0x18` 截断**，capacity 会带脏数据。
4. **批量 blob 偏移要 `+0x10`**（对象头），漏了会读到 klass 指针（曾导致 94 ms→0.5 ms 的差异正好暴露此 bug）。
5. **中文必须 `ustr()`（UTF-16LE，长度@+0x10，字符@+0x14）**，`cstr` 只认 ASCII；两个函数都要有地址上界 `0x7FFFFFFFFFFF` 防 OverflowError。
6. **`klass()` 取 `ns` 非空的命中**：`namespace=None` 的同名假类会干扰（如 `SaveLoadSystem`/`Example`）。
7. **pyinstxtractor 在 Python 3.14 下会跳过 PYZ**（unmarshal 3.11 代码对象失败）→ 用 `exe/unpyz.py`。
8. **pycdc 对 3.11 不完整**（PEP 709 内联推导式 → 输出错乱/段错误）→ 别死磕，走 xdis 或实跑。
9. **游戏重启后缓存失效**：`cache_valid()` 校 pid + GameAssembly base + klass 指针；失效会自动冷启（~1s + 目录重扫几秒）。
10. **写交接时游戏没开**：`Game()` 抛「游戏未运行」是正常的，不是代码坏了。
11. `~/lrn` 不是 git 仓库，别去找 commit 历史。

---

## 9. 关键常量速查

| 常量 | 值 | 出处 |
|---|---|---|
| 分波节点 | 13 / 26 / 39 / 41（之后每级 +1） | `wave13.json` stage_values + README |
| 流水线节点 | 13 / 26 / 39 / 41 / 43 / 46 / 50 | `pipeline13.json` nodes |
| 主链步长 | 13+13→26、26+13→39、39+2→41、41+2→43、43+3→46 | `recipes.json` |
| 收尾 | 46+4→50（priority 100）、46+1×4→50（99） | `recipes.json` |
| 单批上限 | 50（`batch_products` / `max_all_batch` / `game_all_batch_limit`） | `pipeline13.json` |
| 小料公式 | 1+1→2、1+2→3、2+3→5 | `pipeline13.json` small_formulas |
| 小料缓冲 | 6 | `pipeline13.json` small_buffer |
| 沉淀物目标 | 1145141 | `Settings.precipitate_target` |
| 沉淀物储备阈值 | 1030627（= ceil(1145141×0.9)） | `precipitates.reserve_threshold` |
| 连炼批大小 | 10（`auto10`） | `batching` / `Settings.batch_mode` |
| 自适应推进值 | 13,17,19,23,26,29,31,37,39,41,43,46,47 | `planner.advancement_values` |
| 默认保护 | 金、紫 | `Settings.protect_gold/protect_purple` |
| 预留 | 价值 2 留 2、价值 3 留 1 | `Settings.reserves` |

---

## 10. 环境与命令备忘

```bash
# 游戏进程（Proton/wine）
grep -l GameAssembly.dll /proc/*/maps 2>/dev/null

# 背包扫描
cd ~/lrn/yog_tool && python3 scan.py --json

# 反编译单模块
P=~/lrn/yog_tool/exe/pycdc/pycdc
$P ~/lrn/yog_tool/exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw/alchemy/planner.pyc

# PYZ 解包（如需重来）
cd ~/lrn/yog_tool/exe && python3 unpyz.py \
  HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ.pyz HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw

# 代理
export http_proxy=http://127.0.0.1:17891 https_proxy=http://127.0.0.1:17891
```

---

## 11. 给 workbuddy 的第一个小时

1. `cd ~/lrn/yog_tool && python3 scan.py`（游戏没开就先让用户开，别改代码去适配）。
2. `ls exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/PYZ_raw/alchemy/`，确认 `__init__.pyc` 是否存在，决定 import 路径。
3. 走路线 A：pip 装 xdis，先出 `planner.pyc` 反汇编，找 `choose` 函数体。
4. 同时走路线 B：uv 装 3.11，`load_recipes()` 跑通即写个最小脚本，用**手工构造的 3 组库存**（如 6 个 13、2 个 26、1 个 39）观察 `choose()` 输出。
5. 把观察结果写成 `reversed/FINDINGS.md`（决策样例表：库存 → recipe/rounds/槽位数）。
6. 有歧义再问用户（尤其是**执行动作**和**保护策略**），不要自己拍板。

---

## 12. 用户原话（保留上下文）

- “纯内存”（技术路线）
- “扫的这么慢？” / “怎么还是这么慢？”（性能要求）
- “能逆向之前那个exe来看看他的逻辑吗”（当前任务）
