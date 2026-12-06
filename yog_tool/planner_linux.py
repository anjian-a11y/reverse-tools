"""EXE v0.4.0 决策层移植（纯 Python，无 pydantic / 无 Windows 依赖）。

对应关系：
  domain.py     -> Material / Inventory / Settings / Recipe / Selection / Plan
  protection.py -> is_protected
  planner.py    -> usable / advancement_values
  adaptive.py   -> reserve / SHORTAGE_THRESHOLD / ordinary_plan
  dynamic.py    -> prime / combinations / low_values / build_value / choose_dynamic
  pipeline.py   -> rules / route_nodes / future_inputs / make_plan / choose_pipeline
  pipeline_batching.py -> safe_batch / pipeline_batch
  batching.py   -> with_batch / choose_execution_plan
  precipitates.py -> reserve_threshold / recovery_plan
  automation.py -> next_plan（顶层门控）
  wave_route.py -> choose_wave（wave13 十一阶段状态机）

六条决策路线全部移植：dynamic / pipeline13 / wave13 / chain / preset / adaptive。
唯一未移植的是 automation._worker 的执行层（点击放入、领取产物、OCR 核对、失败重试），
它属于"怎么动手"而不是"怎么决策"，见 FINDINGS §20。命令行入口见 yogcli.py。
"""

from __future__ import annotations
import os

import json
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from itertools import islice, product
from math import ceil, isqrt
from pathlib import Path

def _config_dir() -> Path:
    here = Path(__file__).resolve().parent
    for cand in (os.environ.get('YOG_CONFIG'), here / 'config',
                 here / 'exe/HeimuAutoAlchemy-v0.4.0.exe_extracted/config'):
        if cand and Path(cand).is_dir():
            return Path(cand)
    return here / 'config'


CONFIG_DIR = _config_dir()
SHORTAGE_THRESHOLD = 6


# ---------------------------------------------------------------- domain

@dataclass
class Material:
    id: str
    kind: str = 'normal'          # normal / precipitate / unknown
    value: int = 0
    quantity: int = 0
    rarity: str = 'unknown'       # white / green / blue / purple / gold / unknown
    protected: bool = False
    protection_reason: str = ''
    confidence: float = 1.0
    sell_price: int | None = None
    name: str = ''


@dataclass
class Inventory:
    items: list[Material] = field(default_factory=list)
    source: str = 'live'          # live / manual / history
    complete: bool = True
    reader: str = 'memory'        # memory / ocr
    warnings: list[str] = field(default_factory=list)


@dataclass
class Settings:
    max_input_slots: int = 5
    synthesis_mode: str = 'fast'          # fast / gradual / adaptive / pipeline13 / wave13
    run_minutes: float = 60.0
    finish_wave_after_timeout: bool = False
    algorithm_strategy: str = 'dynamic'   # dynamic / preset
    max_alchemy_value: int = 50
    progression_mode: str = 'inventory'   # inventory / chain
    protect_gold: bool = True
    protect_purple: bool = True
    batch_mode: str = 'auto10'            # auto10 / single
    operation_speed: str = 'fast'         # fast / standard
    inventory_reader: str = 'memory'
    max_rounds: int | None = None
    target_products: int = 3
    max_recovery_streak: int | None = None
    precipitate_target: int = 1145141
    reserves: dict[int, int] = field(default_factory=lambda: {2: 2, 3: 1})
    protected_ids: list[str] = field(default_factory=list)
    min_confidence: float = 0.93

    @property
    def recovery_limit(self) -> float:
        return self.max_recovery_streak if self.max_recovery_streak is not None else float('inf')

    @property
    def product_value(self) -> int:
        if (self.algorithm_strategy == 'dynamic' or self.synthesis_mode == 'pipeline13'
                or self.synthesis_mode == 'wave13'):
            return self.max_alchemy_value
        return 50


@dataclass
class Recipe:
    id: str
    kind: str = 'normal'
    inputs: list[int] = field(default_factory=list)
    target: int = 0
    priority: int = 1
    evidence: str = 'experimental'


@dataclass
class Selection:
    material_id: str
    name: str
    value: int
    count: int


@dataclass
class Plan:
    recipe: Recipe | None = None
    selections: list[Selection] = field(default_factory=list)
    rounds: int = 1
    available_rounds: int = 0
    reason: str = ''
    blockers: list[str] = field(default_factory=list)
    precipitate_wave: dict[int, int] = field(default_factory=dict)
    precipitate_fast: bool = False
    wave_batch_count: int = 0
    continuation_anchor: str | None = None
    preferred_material_id: str | None = None
    all_materials: bool = False
    pipeline_limit: int | None = None
    route_phase: str | None = None
    route_wave: int | None = None


def clone(value):
    import copy
    return copy.deepcopy(value)


# ---------------------------------------------------------------- protection / usable

def is_protected(m: Material, s: Settings, product_value: int | None = None) -> bool:
    if m.kind == 'unknown' or m.rarity == 'unknown':
        return True
    if m.id in s.protected_ids:
        return True
    if m.protected and not (m.protection_reason == 'rarity' and m.rarity in ('gold', 'purple')):
        return True
    if m.rarity == 'gold' and s.protect_gold:
        return True
    if m.rarity == 'purple' and s.protect_purple:
        return True
    if m.value == 50:
        return True
    cap = product_value or s.product_value
    return m.kind == 'normal' and m.value >= cap


def advancement_values(s: Settings) -> tuple[int, ...]:
    if s.synthesis_mode == 'adaptive':
        return (13, 17, 19, 23, 26, 29, 31, 37, 39, 41, 43, 46, 47)
    if s.synthesis_mode == 'gradual':
        return (26, 39, *range(41, 50))
    return (26, 39, 41, 43, 46)


def usable(m: Material, s: Settings) -> bool:
    if is_protected(m, s) or m.confidence < s.min_confidence:
        return False
    if m.kind == 'precipitate':
        return m.value < s.precipitate_target
    if s.algorithm_strategy == 'dynamic' or s.synthesis_mode == 'pipeline13':
        return (m.kind == 'normal' and m.value < s.product_value
                and ((m.value <= 10 and m.rarity == 'white')
                     or m.rarity in ('green', 'blue', 'purple', 'gold')))
    return (m.kind == 'normal'
            and ((m.value <= 10 and m.rarity == 'white')
                 or (m.value == 13 and m.rarity in ('green', 'blue', 'purple', 'gold'))
                 or (m.value in advancement_values(s) and m.rarity in ('green', 'blue', 'purple', 'gold'))))


# ---------------------------------------------------------------- adaptive

def reserve(value: int, s: Settings) -> int:
    return s.reserves.get(value, {2: 2, 4: 6}.get(value, 0))


def ordinary_plan(recipe: Recipe, pool: list[Material], s: Settings) -> Plan | None:
    if len(recipe.inputs) > s.max_input_slots:
        return None
    selections: list[Selection] = []
    limits = []
    for value, count in Counter(recipe.inputs).items():
        group = sorted((m for m in pool if m.kind == 'normal' and m.value == value),
                       key=lambda m: (m.sell_price if m.sell_price is not None else 100000000,
                                      {'white': 0, 'green': 1, 'blue': 2}.get(m.rarity, 3),
                                      m.id))
        available = sum(m.quantity for m in group) - reserve(value, s)
        if available < count:
            return None
        limits.append(available // count)
        left = count
        for m in group:
            take = min(left, m.quantity)
            if take:
                selections.append(Selection(material_id=m.id, name=m.name, value=value, count=take))
                left -= take
            if not left:
                break
    return Plan(recipe=recipe, selections=selections, available_rounds=min(limits), reason='')


def choose_adaptive(planner, inventory: Inventory, s: Settings, recovery_streak=0,
                    wave=((), None)) -> Plan:
    """adaptive.choose_adaptive：库存循环（synthesis_mode='adaptive'）。"""
    consolidation_plan = recovery_plan
    if inventory.reader != 'memory' or inventory.source != 'live':
        return Plan(reason='库存循环需要只读内存实机库存，以核对新增中间材料的身份。')

    pool = [m for m in inventory.items if m.quantity and usable(m, s)]
    routes = [r for r in planner.recipes if r.id.startswith('cycle-') and r.kind == 'normal']
    candidates = [p for p in (ordinary_plan(r, pool, s) for r in routes) if p]

    low = Counter()
    for m in pool:
        if m.kind == 'normal' and m.value <= 10:
            low[m.value] += m.quantity

    def spare(plan: Plan) -> int:
        return min((low[v] - reserve(v, s)) // count
                   for v, count in Counter(plan.recipe.inputs).items() if v <= 10)

    def rank(plan: Plan) -> tuple:
        return (spare(plan) >= SHORTAGE_THRESHOLD,
                plan.recipe.inputs[0] == 13,
                plan.recipe.target != 50,
                -plan.recipe.target,
                spare(plan),
                plan.recipe.evidence == 'verified')

    best = max(candidates, key=rank) if candidates else None

    seeds = []
    for recipe in planner.recipes:
        if recipe.kind != 'normal' or recipe.target != 13:
            continue
        spent = Counter(recipe.inputs)
        if not any(r.inputs[0] == 13
                   and low[r.inputs[1]] - spent[r.inputs[1]] > reserve(r.inputs[1], s)
                   for r in routes):
            continue
        plan = ordinary_plan(recipe, pool, s)
        if plan:
            seeds.append(plan)

    def seed_plan() -> Plan:
        plan = max(seeds, key=lambda p: (spare(p), p.recipe.priority))
        plan.reason = '库存循环：没有可继续的中间材料，先补普通13；保留后续路线需要的小材料。'
        return plan

    if not best and seeds:
        healthy = [p for p in seeds
                   if spare(p) >= SHORTAGE_THRESHOLD
                   and any(r.inputs[0] == 13
                           and low[r.inputs[1]] - Counter(p.recipe.inputs)[r.inputs[1]]
                           - reserve(r.inputs[1], s) >= SHORTAGE_THRESHOLD
                           for r in routes)]
        if healthy:
            seeds = healthy
            return seed_plan()

    if best:
        best.reason = ('库存循环：优先利用已有中间材料，材料紧张时换路，余量足够时优先经过相邻质数节点。'
                       '保留紫色、金色、50和用户保护项；预留材料不投入。')
        if spare(best) < SHORTAGE_THRESHOLD:
            best.reason += ' 小材料接近预留，先使用预留以外的材料继续；没有可执行路线时才补料。'
        if best.recipe.evidence == 'experimental':
            best.reason += ' 这是尚未实机验证的跳步组合，单次执行后按实际库存重新决策。'
        return best

    recovery = None
    if planner.dynamic_precipitates and recovery_streak < s.recovery_limit:
        recovery = consolidation_plan(inventory, s, planner.recipes, wave)
    if recovery is not None and recovery.recipe:
        recovery.reason = '库存循环：可继续的路线缺料，先合并沉淀物补料。' + recovery.reason
        return recovery
    if seeds:
        return seed_plan()
    reason = ('库存循环暂时没有符合保护与预留条件的路线；请补充缺少的小材料或调整预留。'
              if recovery_streak < s.recovery_limit
              else '库存循环缺料，且连续补料已达到上限；暂停检查材料结构。')
    return Plan(reason=reason, blockers=[reason])


def choose_preset(planner, inventory: Inventory, s: Settings, recovery_streak=0,
                  wave=((), None)) -> Plan:
    """planner.choose 的 preset 主体（algorithm_strategy != 'dynamic' 且非 pipeline13/adaptive）。"""
    pool = [m for m in inventory.items if usable(m, s) and m.quantity]
    gradual = s.synthesis_mode == 'gradual'
    if gradual and (inventory.reader != 'memory' or inventory.source != 'live'):
        return Plan(reason='逐步合成需要只读内存库存，以核对新增中间材料的身份。')

    candidates = []
    waiting_high = any(m.kind == 'normal' and m.value in advancement_values(s) for m in pool)

    for recipe in planner.recipes:
        if len(recipe.inputs) > s.max_input_slots:
            continue
        if recipe.id.startswith('cycle-'):
            continue
        if recipe.kind == 'precipitate':
            continue                          # 源码如此：沉淀物配方走 recovery_plan
        stepwise = recipe.id.startswith('stepwise-')
        if stepwise and not gradual:
            continue
        if gradual and recipe.kind == 'normal' and recipe.inputs[0] >= 41 and not stepwise:
            continue
        if recipe.kind == 'precipitate' and recovery_streak >= s.recovery_limit:
            continue

        needs = Counter(recipe.inputs)
        selections: list[Selection] = []
        limits: list[int] = []
        scarcity = 0
        for value, count in needs.items():
            group = sorted((m for m in pool if m.kind == recipe.kind and m.value == value),
                           key=lambda m: (m.sell_price if m.sell_price is not None else 100000000,
                                          {'white': 0, 'green': 1, 'blue': 2,
                                           'purple': 3}.get(m.rarity, 4),
                                          m.id))
            keep = s.reserves.get(value, 0) if recipe.kind == 'normal' and value <= 10 else 0
            if recipe.priority >= 50:
                keep = 0
            available = sum(m.quantity for m in group) - keep
            if available < count:
                break
            limits.append(available // count)
            scarcity += available / count
            remaining = count
            for m in group:
                take = min(remaining, m.quantity)
                if take:
                    selections.append(Selection(material_id=m.id, name=m.name,
                                                value=value, count=take))
                    remaining -= take
                if not remaining:
                    break
        else:
            candidates.append((
                (20 if recipe.kind == 'precipitate'
                 else 21 if (waiting_high and recipe.id == 'prepare-2') else recipe.priority),
                scarcity, recipe, selections, min(limits)))

    recovery = None
    if planner.dynamic_precipitates and recovery_streak < s.recovery_limit:
        recovery = recovery_plan(inventory, s, planner.recipes, wave)
        if recovery.recipe:
            candidates.append((20 if waiting_high else 7, 0, recovery.recipe,
                               recovery.selections, recovery.available_rounds))

    if not candidates:
        reason = '没有符合保护规则的已验证配方；请补充材料或调整预留。'
        if recovery_streak >= s.recovery_limit:
            reason = '连续补料已达到上限，暂停检查材料结构。'
        return Plan(reason=reason, blockers=[reason])

    deepest = next((v for v in sorted(set(advancement_values(s)) - {26}, reverse=True)
                    if any(m.kind == 'normal' and m.value == v for m in pool)), None)
    if deepest and not any(c[2].kind == 'normal' and c[2].inputs[0] == deepest
                           and c[2].target > deepest for c in candidates):
        tuned = []
        for row in candidates:
            recipe = row[2]
            if recipe.kind == 'precipitate':
                priority = 200
            elif deepest in ((39,) if gradual else (39, 41)) and recipe.id == 'prepare-2':
                priority = 201
            else:
                priority = row[0]
            tuned.append((priority, *row[1:]))
        candidates = tuned

    _, _, recipe, selections, limit = max(candidates, key=lambda row: (row[0], row[1]))

    if recipe.priority >= 50:
        reason = '优先完成已有中间材料，推进至50成品。'
    elif recipe.kind == 'normal':
        reason = '选择余量更充足的起步组合，并保留升级所需小材料。'
    else:
        reason = '主线缺料，优先批量合并沉淀物补料；接近目标即可保留，不凑精确值。'
    if recipe.id == 'prepare-2':
        reason = '用两份普通白色1补充白色2，实际产物以新库存为准。'
    if recipe.id.startswith('stepwise-'):
        reason = ('逐步合成：使用普通白色1推进一级，领取后按实际库存重新决策。'
                  '实验配方，稀有产出收益尚未实测。')
    if recipe.kind == 'precipitate' and recipe.evidence == 'experimental':
        reason += ' 此组合尚未实机验证，若游戏拒绝或结果不符则暂停。'
    reason += ' 保留紫色和金色产物，同值原料优先使用低售价材料。'
    if not inventory.complete:
        reason += ' 当前库存不完整，仅提供建议，不能启动自动操作。'

    if recipe.kind == 'precipitate':
        recovery.reason = reason + ' ' + recovery.reason
        return recovery
    return Plan(recipe=recipe, selections=selections, available_rounds=limit, reason=reason)


# ---------------------------------------------------------------- dynamic

def prime(value: int) -> bool:
    return value >= 2 and all(value % d for d in range(2, isqrt(value) + 1))


@lru_cache(maxsize=128)
def _combinations(stock: tuple, cap: int, max_slots: int = 5) -> tuple:
    # 每个 (总和, 槽位数) 桶保留 8 条；只留"总和是质数或正好等于 cap"
    states = {(0, 0): [()]}
    for value, quantity in stock:
        updated = {key: list(rows) for key, rows in states.items()}
        for (total, slots), rows in states.items():
            for count in range(1, min(quantity, max_slots - slots, (cap - total) // value) + 1):
                key = (total + value * count, slots + count)
                updated.setdefault(key, []).extend(row + (value,) * count for row in rows)
        for key, rows in updated.items():
            updated[key] = sorted(set(rows), key=lambda row: (-max(row, default=0), row))[:8]
        states = updated
    return tuple(row
                 for (total, slots), rows in states.items()
                 if slots >= 2 and (prime(total) or total == cap)
                 for row in rows)


def combinations(stock, cap, max_slots=5):
    return _combinations(tuple(stock), cap, max_slots)


def low_values(available: dict[int, int]) -> list[int]:
    return sorted(v for v, q in available.items() if v <= 10 and q)


def build_value(target, pool, s: Settings, evidence, depth=0) -> Plan | None:
    if target <= 10 or target >= s.product_value or depth >= 6:
        return None
    counts = Counter()
    for m in pool:
        if m.kind == 'normal':
            counts[m.value] += m.quantity
    counts = {v: max(0, q - reserve(v, s)) for v, q in counts.items()}

    direct = []
    for a in range(1, target // 2 + 1):
        b = target - a
        if counts.get(a, 0) < (2 if a == b else 1):
            continue
        if not counts.get(b, 0):
            continue
        known = any(r.kind == 'normal' and sorted(r.inputs) == sorted([a, b]) and r.evidence == 'verified'
                    for r in evidence)
        recipe = Recipe(id=f'dynamic-supply-{a}-{b}', kind='normal', inputs=[a, b],
                        target=target, priority=1,
                        evidence='verified' if known else 'experimental')
        plan = ordinary_plan(recipe, pool, s)
        if plan:
            direct.append(plan)
    if direct:
        return max(direct, key=lambda p: (p.available_rounds, -max(p.recipe.inputs)))

    for value in sorted((v for v, q in counts.items() if q and v < target), reverse=True):
        remaining = [clone(m) for m in pool]
        holder = next(m for m in remaining if m.kind == 'normal' and m.value == value and m.quantity)
        holder.quantity -= 1
        plan = build_value(target - value, remaining, s, evidence, depth + 1)
        if plan:
            return plan
    return None


def prefer_identity(plan: Plan, material: Material) -> None:
    """把 plan 里"同价值的一张牌"换成上一轮真实产物，保证接续的是同一个物品。"""
    plan.preferred_material_id = material.id
    if any(sel.material_id == material.id for sel in plan.selections):
        return
    replaced = next(sel for sel in plan.selections if sel.value == material.value)
    replaced.count -= 1
    plan.selections = [sel for sel in plan.selections if sel.count]
    plan.selections.append(Selection(material_id=material.id, name=material.name,
                                     value=material.value, count=1))


def choose_dynamic(planner, inventory: Inventory, s: Settings, recovery_streak=0, wave=((), None),
                   continuation_ids=(), chain_skipped_ids=()):
    consolidation_plan = recovery_plan  # 本文件内的同名函数

    if inventory.reader != 'memory' or inventory.source != 'live':
        return Plan(reason='智能动态算法需要只读内存实机库存，按真实物品身份计算。')
    cap = s.product_value
    pool = [m for m in inventory.items
            if m.quantity and usable(m, s)
            and not (s.progression_mode == 'chain' and m.kind == 'normal' and m.id in chain_skipped_ids)]

    counts = Counter()
    for m in pool:
        if m.kind == 'normal':
            counts[m.value] += m.quantity

    available = {v: max(0, q - reserve(v, s)) for v, q in counts.items()}
    stock = tuple(sorted((v, min(5, q)) for v, q in available.items() if q))

    gradual = s.synthesis_mode == 'gradual' and cap > 41
    evidence = {tuple(sorted(r.inputs)) for r in planner.recipes
                if r.kind == 'normal' and r.evidence == 'verified'}

    formulas = list(combinations(stock, cap, s.max_input_slots))
    if gradual:
        formulas = [row for row in formulas if max(row) < 41 and sum(row) <= 41]
        if available.get(1, 0):
            formulas.extend((1, v) for v, q in available.items() if q and 41 <= v < cap)

    candidates = []
    prices = {m.id: (m.sell_price if m.sell_price is not None else 100000000) for m in pool}
    for row in formulas:
        needs = Counter(row)
        total = sum(row)
        base = max(row)
        if total > cap:
            continue
        recipe = Recipe(id='dynamic-' + '-'.join(map(str, row)), kind='normal',
                        inputs=list(row), target=total, priority=1,
                        evidence='verified' if tuple(sorted(row)) in evidence else 'experimental')
        plan = ordinary_plan(recipe, pool, s)
        if plan is None:
            continue

        low = [v for v in needs if v <= 10]
        spare = min((available.get(v, 0) // needs[v] for v in low), default=999999)

        reach = {(0, 0)}
        for v in low_values(available):
            q = min(4, available[v] - needs[v])
            reach |= {(slots + n, x + v * n)
                      for x, slots in tuple(reach)
                      for n in range(1, q + 1)
                      if slots + n <= s.max_input_slots - 1
                      and x + v * n <= cap - total}
        onward = total == cap or any(
            x and total + x <= cap and (prime(total + x) or total + x == cap)
            for _, x in reach)

        advancing = base > 10
        fast = s.synthesis_mode == 'fast'
        cost = sum(prices[sel.material_id] * sel.count for sel in plan.selections)
        rank = (advancing,
                len(row) == 2,
                fast and total == cap,
                onward,
                spare >= 6,
                base if advancing else 0,
                total if (fast and advancing) else -total,
                -len(row),
                spare,
                -cost)
        plan.reason = (f'智能动态算法：按当前可用库存计算，普通材料最高炼到{cap}；'
                       '优先已有中间材料，按余量选择质数节点或目标值，保护项与预留不投入。')
        if gradual and base >= 41:
            plan.reason = f'智能动态算法：41起每次＋1，最高炼到{cap}；按领取后的真实库存继续。'
        if recipe.evidence == 'experimental':
            plan.reason += ' 动态组合按实际库存与批量条件执行，不预填预计产物。'
        candidates.append((rank, plan))

    if s.progression_mode == 'chain':
        preferred = [m for m in pool
                     if m.kind == 'normal' and m.id in continuation_ids
                     and available.get(m.value, 0) > 0]
        if not preferred:
            preferred = [m for m in pool
                         if m.kind == 'normal' and available.get(m.value, 0) > 0]
        focus = max(preferred, key=lambda m: m.value, default=None)
        if focus:
            continuing = [(rank, plan) for rank, plan in candidates
                          if focus.value in plan.recipe.inputs and plan.recipe.target > focus.value]
            pairs = [item for item in continuing if len(item[1].recipe.inputs) == 2]
            if pairs:
                plan = max(pairs, key=lambda item: item[0])[1]
                prefer_identity(plan, focus)
                plan.reason += '连续向上合成：优先接续上一轮可用产物，优先两份材料组合。'
                return plan

            held = [clone(m) for m in pool]
            next(m for m in held if m.id == focus.id).quantity -= 1
            if gradual and focus.value >= 41:
                targets = [focus.value + 1]
            else:
                upper = min(cap, 41) + 1 if gradual else cap + 1
                targets = [v for v in range(focus.value + 1, upper) if prime(v) or v == cap]
            if s.synthesis_mode == 'fast':
                targets.sort(reverse=True)
            for target in targets:
                need = target - focus.value
                supply = build_value(need, held, s, planner.recipes, 4)
                if supply:
                    supply.preferred_material_id = focus.id
                    supply.reason = (f'连续向上合成：保留价值{focus.value}材料，'
                                     f'先合成缺少的价值{need}配料，再向{target}推进。') + supply.reason
                    return supply
            if continuing:
                plan = max(continuing, key=lambda item: item[0])[1]
                prefer_identity(plan, focus)
                return plan
            if targets:
                if planner.dynamic_precipitates and recovery_streak < s.recovery_limit:
                    supply = consolidation_plan(inventory, s, planner.recipes, wave)
                    if supply.recipe:
                        supply.preferred_material_id = focus.id
                        supply.reason = ('连续向上合成：缺少配料或合成配料所需的小材料，'
                                         '先用沉淀物补料。') + supply.reason
                        return supply
                return Plan(reason='连续向上合成缺料，且当前沉淀物不足或已达连续补料上限。',
                            blockers=['缺少可用配料'])

    if candidates:
        return max(candidates, key=lambda item: item[0])[1]

    if planner.dynamic_precipitates and recovery_streak < s.recovery_limit:
        plan = consolidation_plan(inventory, s, planner.recipes, wave)
        if plan.recipe:
            plan.reason = '智能动态算法：没有可执行的普通组合，先合并沉淀物补料。' + plan.reason
            return plan

    return Plan(reason='智能动态算法未找到符合上限、保护与预留规则的可用组合；请补料或调整预留。',
                blockers=['当前无可执行组合'])


# ---------------------------------------------------------------- pipeline13

@lru_cache(maxsize=1)
def rules() -> dict:
    data = json.loads((CONFIG_DIR / 'pipeline13.json').read_text(encoding='utf8'))
    assert data['nodes'] == sorted(set(data['nodes'])) and data['nodes'][-1] == 50
    assert all(len(row) == 2 and sum(row) in data['nodes'] for row in data['stages'])
    assert 1 <= data['batch_products'] <= data['game_all_batch_limit']
    assert 1 <= data['max_all_batch'] <= data['game_all_batch_limit']
    assert 1 <= data['game_all_batch_limit'] <= 10000
    return data


def route_nodes(cap: int) -> list[int]:
    return [v for v in rules()['nodes'] if v < cap] + [cap]


def future_inputs(target: int, cap: int):
    """每个未来成品还需要多少配料。13 的一批需要三个 13。"""
    nodes = route_nodes(cap)
    if target not in nodes or target == cap:
        return Counter(), 1
    future = Counter()
    for a, b in zip(nodes, nodes[1:]):
        if a < target:
            continue
        difference = b - a
        if difference <= 10:
            future[difference] += 1
        elif a == 26 and difference == 13:
            future[13] += 1
    if target == 13:
        future.pop(13, None)
    return future, 3 if target == 13 else 1


def make_plan(inputs, pool, s: Settings, evidence, limit, reason) -> Plan | None:
    known = any(r.kind == 'normal' and sorted(r.inputs) == sorted(inputs) and r.evidence == 'verified'
                for r in evidence)
    recipe = Recipe(id='pipeline13-' + '-'.join(map(str, inputs)), kind='normal',
                    inputs=list(inputs), target=sum(inputs), priority=1,
                    evidence='verified' if known else 'experimental')
    plan = ordinary_plan(recipe, pool, s)
    if plan:
        plan.pipeline_limit = max(1, limit)
        plan.reason = '智能公式：' + reason + ' 领取后以实际库存重新计算；受保护产物留存并换料。'
    return plan


def choose_pipeline(planner, inventory: Inventory, s: Settings, recovery_streak=0,
                    wave=((), None), remaining=None) -> Plan:
    if inventory.reader != 'memory' or inventory.source != 'live':
        return Plan(reason='智能公式需要只读内存实机库存，按真实物品身份安排供料。')
    cap = s.product_value
    pool = [m for m in inventory.items if m.quantity and usable(m, s)]
    stock = Counter()
    for m in pool:
        if m.kind == 'normal':
            stock[m.value] += m.quantity
    available = {v: max(0, q - reserve(v, s)) for v, q in stock.items()}
    goal = max(1, min(rules()['batch_products'],
                      remaining if remaining is not None else s.target_products))

    def recovery(need: int) -> Plan:
        for inputs in rules()['small_formulas']:
            if sum(inputs) != need or need >= cap:
                continue
            plan = make_plan(inputs, pool, s, planner.recipes, rules()['small_buffer'],
                             f'缺少白色{need}，先按需准备，再回到主线。')
            if plan:
                return plan
        if planner.dynamic_precipitates and recovery_streak < s.recovery_limit:
            p = recovery_plan(inventory, s, planner.recipes, wave)
            if p.recipe:
                p.reason = f'智能公式：主线缺少价值{need}配料，合并沉淀物补料。' + p.reason
                return p
        return Plan(reason=f'智能公式缺少价值{need}的可用配料，且当前无法继续补料；保护与预留保持不变。',
                    blockers=['主线缺料'])

    def seed(target: int, limit: int) -> Plan:
        low = tuple(sorted((v, min(s.max_input_slots, q))
                           for v, q in available.items() if v <= 10 and q))
        candidates = []
        for row in combinations(low, target, s.max_input_slots):
            if sum(row) != target:
                continue
            p = make_plan(row, pool, s, planner.recipes, limit,
                          f'按库存余量准备价值{target}，轮换配料，避免耗尽某一类小材料。')
            if p:
                candidates.append(p)
        if candidates:
            return max(candidates, key=lambda p: (
                -len(p.recipe.inputs), p.available_rounds,
                -sum(next((m.sell_price or 0) for m in pool if m.id == sel.material_id) * sel.count
                     for sel in p.selections)))
        if target > 5:
            for inputs in rules()['small_formulas']:
                value = sum(inputs)
                if available.get(value, 0) >= rules()['small_buffer']:
                    continue
                p = make_plan(inputs, pool, s, planner.recipes,
                              rules()['small_buffer'] - available.get(value, 0),
                              f'当前小材料无法凑出{target}，先按需准备质数小材料{value}。')
                if p:
                    return p
        return recovery(target)

    nodes = route_nodes(cap)
    for base in reversed(nodes[:-1]):
        if base < 26 or not available.get(base):
            continue
        target = nodes[nodes.index(base) + 1]
        partner = target - base
        p = make_plan([base, partner], pool, s, planner.recipes, min(goal, available[base]),
                      f'接续{base}→{target}；优先一份配料，保留后续用料。')
        if p:
            return p
        if partner == 13:
            return seed(13, max(1, min(goal, available[base]) - available.get(13, 0)))
        if partner > 10:
            held = [clone(m) for m in pool]
            next(m for m in held if m.value == base).quantity -= 1
            p = build_value(partner, held, s, planner.recipes)
            if p:
                p.pipeline_limit = 1
                p.reason = '智能公式：保留已有中间材料，先合成缺少的配料。' + p.reason
                return p
        return recovery(partner)

    if cap <= 13:
        return seed(cap, goal)
    if 13 not in nodes:
        return seed(cap, goal)
    if nodes[1] != 26:
        if available.get(13):
            partner = cap - 13
            p = make_plan([13, partner], pool, s, planner.recipes, min(goal, available[13]),
                          f'按最高价值{cap}收尾。')
            if p:
                return p
            if partner > 10:
                held = [clone(m) for m in pool]
                next(m for m in held if m.value == 13).quantity -= 1
                p = build_value(partner, held, s, planner.recipes)
                if p:
                    p.pipeline_limit = 1
                    return p
            return recovery(partner)
        return seed(13, goal)

    have = available.get(13, 0)
    desired = goal * (2 if cap == 26 else 3)
    if have < desired:
        p = seed(13, desired - have)
        if not p.recipe or have < (2 if cap == 26 else 3):
            return p
    limit = min(goal, have // (2 if cap == 26 else 3))
    return (make_plan(rules()['stages'][0], pool, s, planner.recipes, limit,
                      '分配13合成26，同时保留26＋13需要的份数。') or recovery(13))


# ---------------------------------------------------------------- batch

def safe_batch(plan: Plan, selections, n, inventory: Inventory, s: Settings,
               remaining, budget, organizing=False) -> bool:
    if organizing and plan.recipe.kind != 'precipitate':
        return False
    limit = plan.pipeline_limit or (rules()['game_all_batch_limit'] if organizing
                                    else rules()['max_all_batch'])
    if n < 1 or n > budget or n > limit:
        return False
    if plan.recipe.kind == 'normal' and plan.recipe.target == s.product_value and n > max(0, remaining):
        return False
    items = {m.id: m for m in inventory.items}
    if any(sel.material_id not in items or not usable(items[sel.material_id], s)
           or items[sel.material_id].quantity < sel.count * n for sel in selections):
        return False
    counts = Counter()
    for m in inventory.items:
        if m.kind == plan.recipe.kind and usable(m, s):
            counts[m.value] += m.quantity
    needs = Counter(plan.recipe.inputs)
    if plan.recipe.kind == 'precipitate':
        wave = Counter(plan.precipitate_wave)
        assigned = min(n, min((wave[v] // q for v, q in needs.items()), default=0))
        return assigned > 0 and all(counts[v] - n * q >= wave[v] - assigned * q
                                    for v, q in needs.items())
    future, scale = future_inputs(plan.recipe.target, s.product_value)
    return all(counts[v] - reserve(v, s) >= needs[v] * n + future[v] * ceil(n * scale)
               for v in needs.keys() | future.keys())


def pipeline_batch(plan: Plan, inventory: Inventory, s: Settings, remaining, budget,
                   raw_inventory: Inventory | None = None, organizing=False) -> Plan:
    if (not plan.recipe or s.batch_mode == 'single' or inventory.reader != 'memory'
            or not inventory.complete or inventory.source != 'live'):
        return plan
    if organizing and plan.recipe.kind != 'precipitate':
        return plan
    raw = {m.id: m for m in (raw_inventory or inventory).items}
    needs = Counter(plan.recipe.inputs)
    groups = []
    for v, q in needs.items():
        group = sorted((m for m in inventory.items
                        if m.kind == plan.recipe.kind and m.value == v and usable(m, s)
                        and m.quantity >= q),
                       key=lambda m: (m.sell_price if m.sell_price is not None else 100000000, m.id))[:8]
        if not group:
            return plan
        groups.append(group)

    candidates = []
    for combination in islice(product(*groups), 128):
        selections = [Selection(material_id=m.id, name=m.name, value=m.value,
                                count=needs[m.value]) for m in combination]
        if any(m.id not in raw for m in combination):
            continue
        n = min(rules()['game_all_batch_limit'],
                min(raw[m.id].quantity // needs[m.value] for m in combination))
        ceiling = budget if organizing else rules()['max_all_batch']
        if 2 <= n <= ceiling and safe_batch(plan, selections, n, inventory, s, remaining, budget, organizing):
            candidates.append((n, True, selections, combination))
        if safe_batch(plan, selections, 10, inventory, s, remaining, budget, organizing):
            candidates.append((10, False, selections, combination))
    if not candidates:
        return plan

    n, all_materials, selections, _ = max(
        candidates, key=lambda row: (row[0], row[1],
                                     -sum((m.sell_price or 0) * needs[m.value] for m in row[3])))
    result = clone(plan)
    result.rounds = n
    result.all_materials = all_materials
    result.selections = selections
    if plan.recipe.kind == 'precipitate':
        result.wave_batch_count = min(n, min(plan.precipitate_wave[v] // q for v, q in needs.items()))
    result.reason += (f' 原料、后续配料和安全上限允许，使用'
                      f'{"全部炼成" if all_materials else "十次炼金"}，本批{n}次。')
    return result


def with_batch(plan: Plan, inventory: Inventory, s: Settings, remaining, budget) -> Plan:
    plan = clone(plan)
    if (s.algorithm_strategy != 'dynamic' and s.synthesis_mode == 'adaptive'
            and plan.recipe and plan.recipe.kind == 'normal'
            and plan.recipe.evidence == 'experimental'):
        return plan
    if plan.recipe and plan.recipe.id.startswith('stepwise-'):
        return plan
    if (not plan.recipe or s.batch_mode != 'auto10' or inventory.reader != 'memory'
            or not inventory.complete or inventory.source != 'live' or budget < 10):
        return plan

    needs = Counter(plan.recipe.inputs)
    if plan.recipe.kind != 'precipitate' and plan.available_rounds < 10:
        return plan

    batch_selections = []
    if plan.recipe.kind == 'precipitate':
        wave = Counter(plan.precipitate_wave)
        assigned = min(10, min((wave.get(v, 0) // q for v, q in needs.items()), default=0))
        totals = Counter()
        for m in inventory.items:
            if m.kind == 'precipitate' and usable(m, s):
                totals[m.value] += m.quantity
        if assigned and any(totals[v] - 10 * q < wave[v] - assigned * q for v, q in needs.items()):
            return plan
        plan.wave_batch_count = assigned

    for value, count in needs.items():
        group = [m for m in inventory.items
                 if m.value == value and m.kind == plan.recipe.kind and usable(m, s)]
        eligible = [m for m in group if m.quantity >= count * 10]
        preferred = next((m for m in group if m.id == plan.preferred_material_id), None)
        if preferred is not None:
            eligible = [m for m in eligible if m.id == preferred.id]
        if not eligible:
            return plan
        chosen = min(eligible, key=lambda m: (m.sell_price if m.sell_price is not None
                                              else 100000000, m.id))
        selected = sum(m.quantity for m in group)
        reserve_n = s.reserves.get(value, 0) if plan.recipe.kind == 'normal' else 0
        if ((s.algorithm_strategy == 'dynamic' or s.synthesis_mode == 'adaptive')
                and plan.recipe.kind == 'normal'):
            reserve_n = reserve(value, s) + (SHORTAGE_THRESHOLD if value <= 10 else 0)
        if plan.recipe.kind == 'normal':
            reserve_n = max(reserve_n, {2: 2, 3: 1, 4: 1}.get(value, 0))
            if plan.recipe.target == 13 and value == 4:
                reserve_n = max(reserve_n, remaining)
        if selected - count * 10 < reserve_n:
            return plan
        batch_selections.append(Selection(material_id=chosen.id, name=chosen.name,
                                          value=value, count=count))

    if plan.recipe.kind == 'normal':
        if (s.algorithm_strategy != 'dynamic' and s.synthesis_mode == 'adaptive'
                and remaining < 10):
            return plan
        if plan.recipe.target == s.product_value and remaining < 10:
            return plan
        if (s.algorithm_strategy != 'dynamic' and plan.recipe.target in (26, 39, 41, 43, 46)
                and remaining < 8):
            return plan
        if s.algorithm_strategy != 'dynamic' and plan.recipe.target == 13:
            feed = sum(m.quantity * (1 if m.value == 13 else 2 if m.value == 26 else 3)
                       for m in inventory.items
                       if m.kind == 'normal' and m.rarity in ('green', 'blue')
                       and m.value in (13, *advancement_values(s)) and usable(m, s))
            if remaining * 3 - feed < 10:
                return plan
    if plan.recipe.id == 'prepare-2':
        return plan

    plan.rounds = 10
    plan.available_rounds = max(10, plan.available_rounds)
    plan.selections = batch_selections
    plan.reason += ' 原料及预留支持十次，领取后按实际库存重新决策。'
    return plan


def choose_execution_plan(planner, inventory, s: Settings, recovery_streak, remaining,
                          budget, precipitate_wave=((), None), continuation_ids=(),
                          chain_skipped_ids=(), raw_inventory=None) -> Plan:
    if s.synthesis_mode == 'pipeline13':
        plan = choose_pipeline(planner, inventory, s, recovery_streak, precipitate_wave, remaining)
        return pipeline_batch(plan, inventory, s, remaining, budget, raw_inventory)

    current = with_batch(planner.choose(inventory, s, recovery_streak, precipitate_wave,
                                        continuation_ids, chain_skipped_ids),
                         inventory, s, remaining, budget)
    if current.precipitate_fast and current.recipe:
        return pipeline_batch(current, inventory, s, remaining, budget, raw_inventory, organizing=True)
    if not current.recipe or current.rounds == 10:
        return current
    if s.synthesis_mode == 'adaptive' or s.algorithm_strategy == 'dynamic':
        return current
    if current.recipe.kind == 'precipitate' or current.recipe.target != 13:
        return current

    alternatives = []
    for recipe in planner.recipes:
        if recipe.kind != current.recipe.kind:
            continue
        if recipe.kind == 'normal' and recipe.target != 13:
            continue
        candidate = with_batch(type(planner)([recipe]).choose(inventory, s, recovery_streak),
                               inventory, s, remaining, budget)
        if candidate.rounds == 10:
            alternatives.append(candidate)
    if not alternatives:
        return current
    return max(alternatives, key=lambda p: p.available_rounds)


# ---------------------------------------------------------------- precipitates

def reserve_threshold(s: Settings) -> int:
    fraction = json.loads((CONFIG_DIR / 'precipitate_recovery.json').read_text(encoding='utf8'))['reserve_fraction']
    ratio = Fraction(str(fraction))
    return (s.precipitate_target * ratio.numerator + ratio.denominator - 1) // ratio.denominator


def recovery_plan(inventory: Inventory, s: Settings, evidence, wave=((), None)) -> Plan:
    threshold = reserve_threshold(s)
    pool = sorted((m for m in inventory.items
                   if m.kind == 'precipitate' and 0 < m.value < threshold
                   and m.quantity > 0 and usable(m, s)),
                  key=lambda m: (-m.quantity, m.value, m.id))
    groups: dict[int, list[Material]] = {}
    for m in pool:
        groups.setdefault(m.value, []).append(m)

    candidates = []
    values = sorted(groups)
    for i, a in enumerate(values):
        for b in values[i:]:
            if a + b > min(s.precipitate_target, 2147483647):
                continue
            if a + b == 50:
                continue
            needs = Counter((a, b))
            selections, limits = [], []
            for value, q in needs.items():
                left = q
                limits.append(sum(m.quantity for m in groups[value]) // q)
                for m in groups[value]:
                    take = min(left, m.quantity)
                    if take:
                        selections.append(Selection(material_id=m.id, name=m.name,
                                                    value=value, count=take))
                    left -= take
                    if not left:
                        break
            available = min(limits)
            if not available:
                continue
            batch = min(rules()['game_all_batch_limit'],
                        min(groups[v][0].quantity // q for v, q in needs.items()))
            known = next((r for r in evidence
                          if r.kind == 'precipitate' and sorted(r.inputs) == [a, b]), None)
            recipe = known or Recipe(id=f'precipitate-{a}-{b}', kind='precipitate',
                                     inputs=[a, b], target=a + b, priority=7,
                                     evidence='experimental')
            plan = Plan(recipe=recipe, selections=selections, available_rounds=available,
                        precipitate_wave={v: q * max(1, batch) for v, q in needs.items()},
                        precipitate_fast=True,
                        reason=f'沉淀物快速补料：优先批量合并 {a}＋{b}；{threshold}～'
                               f'{s.precipitate_target} 留作储备，不凑精确值。'
                               '每批领取后按实际库存重新决策。')
            candidates.append((batch, a == b, a + b >= threshold, -(a + b), plan))

    if candidates:
        return max(candidates, key=lambda row: row[:4])[4]
    return Plan(reason='没有可批量补料的沉淀物组合；近目标储备和保护项保留。')


# ---------------------------------------------------------------- wave13（智能公式）

@lru_cache(maxsize=1)
def wave_config() -> dict:
    data = json.loads((CONFIG_DIR / 'wave13.json').read_text(encoding='utf8'))
    assert data['upper_step'] == 1
    assert all(sum(pair) == data['stage_values'][0] for pair in data['seed_pairs'])
    return data


WAVE_CONFIG = wave_config()
SEED, DOUBLE, MERGE, UPPER = WAVE_CONFIG['stage_values']
STEP = WAVE_CONFIG['upper_step']
SEEDS = tuple(tuple(pair) for pair in WAVE_CONFIG['seed_pairs'])
MINIMUM_TARGET = WAVE_CONFIG['minimum_target']


class SafetyError(RuntimeError):
    pass


def fresh_state(wave=1, completed=0) -> dict:
    return dict(wave=wave, completed=completed, phase='seed', quotas=None,
                high={}, ones_needed=0, ordinary_casts=0, gap=0)


def wave_pool(inventory: Inventory, s: Settings) -> list[Material]:
    """可投入的本波材料：普通、未保护，并扣掉 reserves 预留（从最贵的开始扣）。"""
    items = [clone(m) for m in inventory.items
             if m.quantity > 0 and m.kind == 'normal' and not is_protected(m, s)]
    for value, quantity in s.reserves.items():
        for m in sorted((x for x in items if x.value == value),
                        key=lambda m: (m.sell_price or 0, m.id), reverse=True):
            held = min(quantity, m.quantity)
            m.quantity -= held
            quantity -= held
    return [m for m in items if m.quantity]


def snapshot(items, values, white=False) -> dict[str, int]:
    return {m.id: m.quantity for m in items
            if m.value in values and (not white or m.rarity == 'white')}


def wave_count(items, value, white=False) -> int:
    return sum(m.quantity for m in items
               if m.value == value and (not white or m.rarity == 'white'))


def quota_left(items, quotas) -> int:
    return sum(min(m.quantity, quotas.get(m.id, 0)) for m in items)


def wave_label(state: dict) -> str:
    phase = state.get('phase', 'seed')
    if phase.startswith('up:') and state.get('prime_fallback'):
        return '缺1转质数推进：' + phase.split(':')[1]
    return {'seed': '本波集中炼13', 'make26': '集中炼26', 'supply13': '集中补13',
            'make39': '集中炼39', 'supply2': '集中补配料', 'make41': '集中炼41',
            'ones': '集中准备白色1', 'complete': '本波核对完成',
            'bootstrap': '准备下一波材料', 'boundary': '本波完成'}.get(
                phase, phase.replace('up:', '逐级＋1：'))


def batch_plan(inputs, inventory: Inventory, s: Settings, budget, state, quotas=None,
               limited_values=(), limit=None) -> Plan | None:
    items = wave_pool(inventory, s)
    raw = {m.id: m for m in inventory.items}
    groups = []
    for value in inputs:
        group = [m for m in items
                 if m.value == value and (value > 10 or m.rarity == 'white')]
        group = sorted(
            group,
            key=lambda m: (-(min(m.quantity, (quotas or {}).get(m.id, m.quantity))
                             if value in limited_values else m.quantity),
                           m.sell_price or 0, m.id))[:12]
        if not group:
            return None
        groups.append(group)

    choices = []
    for selected in product(*groups):
        needs = Counter(m.id for m in selected)
        chosen = {m.id: m for m in selected}
        available = min(chosen[key].quantity // q for key, q in needs.items())
        allowed = min(available, budget, limit if limit is not None else budget)
        for key, q in needs.items():
            if chosen[key].value in limited_values:
                allowed = min(allowed, (quotas or {}).get(key, 0) // q)
        if allowed < 1:
            continue
        actual = min(rules()['game_all_batch_limit'],
                     min(raw[key].quantity // q for key, q in needs.items()))
        all_materials = s.batch_mode != 'single' and 2 <= actual <= allowed
        n = actual if all_materials else (
            10 if s.batch_mode != 'single' and allowed >= 10 else 1)
        selections = [Selection(material_id=key, name=chosen[key].name,
                                value=chosen[key].value, count=q)
                      for key, q in needs.items()]
        recipe = Recipe(id='wave13-' + str(state['phase']) + '-'
                        + '-'.join(map(str, inputs)),
                        kind='normal', inputs=list(inputs), target=sum(inputs),
                        priority=1, evidence='experimental')
        tag = ('全部炼成' if all_materials else ('十次炼金' if n == 10 else '单次'))
        plan = Plan(recipe=recipe, selections=selections, rounds=n,
                    all_materials=all_materials, available_rounds=available,
                    pipeline_limit=allowed, route_phase=state['phase'],
                    route_wave=state['wave'],
                    reason=f'智能公式：第{state["wave"]}波 · {wave_label(state)}；'
                           f'本批{n}次，{tag}。按实际库存与阶段额度执行。')
        choices.append((n, all_materials,
                        -sum((chosen[k].sell_price or 0) * q for k, q in needs.items()), plan))
    if choices:
        return max(choices, key=lambda row: row[:3])[3]
    return None


def upper_targets(base: int, cap: int, fallback: bool) -> list[int]:
    if not fallback:
        return [base + STEP]
    return [v for v in range(base + 1, cap)
            if all(v % d for d in range(2, int(v ** 0.5) + 1))] + [cap]


def advance_wave(state, before, after, plan) -> None:
    if plan.route_phase and state and (state['phase'] != plan.route_phase
                                       or state['wave'] != plan.route_wave):
        raise SafetyError('智能公式波次检查点不匹配，保留结果核对')
    if plan.recipe.kind != 'normal':
        return
    state['ordinary_casts'] += plan.rounds
    phase = state['phase']
    ledger = state['high'] if phase.startswith('up:') else (state['quotas'] or {})
    if phase == 'seed':
        limited = range(3, 11)
    elif phase == 'make26':
        limited = [SEED]
    elif phase == 'make39':
        limited = [DOUBLE]
    elif phase == 'make41':
        limited = [MERGE]
    elif phase.startswith('up:'):
        limited = [int(phase.split(':')[1])]
    else:
        limited = []
    for sel in plan.selections:
        if sel.value in limited:
            if ledger.get(sel.material_id, 0) < sel.count * plan.rounds:
                raise SafetyError('本波投入超出阶段额度')
            ledger[sel.material_id] = ledger.get(sel.material_id, 0) - sel.count * plan.rounds
    if not phase.startswith('up:'):
        return
    old = {m.id: m.quantity for m in before.items}
    for m in after.items:
        if m.kind == 'normal' and m.value == plan.recipe.target:
            gain = max(0, m.quantity - old.get(m.id, 0))
            if gain:
                state['high'][m.id] = state['high'].get(m.id, 0) + gain


def validate_wave_batch(plan: Plan, inventory: Inventory, s: Settings, state: dict, budget) -> None:
    if plan.route_phase != state.get('phase') or plan.route_wave != state.get('wave'):
        raise SafetyError('智能公式执行阶段已变化')
    if not (1 <= plan.rounds <= budget):
        raise SafetyError('智能公式批次超过操作余额')
    if plan.recipe.kind != 'normal':
        return
    if plan.recipe.target > s.product_value:
        raise SafetyError('智能公式超过最高炼金价值')
    raw = {m.id: m for m in inventory.items}
    available = {m.id: m for m in wave_pool(inventory, s)}
    if not plan.selections or len({sel.material_id for sel in plan.selections}) != len(plan.selections):
        raise SafetyError('智能公式物品身份重复或缺失')
    if sorted(v for sel in plan.selections for v in [sel.value] * sel.count) != sorted(plan.recipe.inputs):
        raise SafetyError('智能公式投入与算式不符')
    for sel in plan.selections:
        if (sel.material_id not in available
                or available[sel.material_id].value != sel.value
                or sel.count < 1
                or available[sel.material_id].quantity < sel.count * plan.rounds):
            raise SafetyError('智能公式库存、保护或预留不满足')
    actual = min(rules()['game_all_batch_limit'],
                 min(raw[sel.material_id].quantity // sel.count for sel in plan.selections))
    if plan.all_materials and actual != plan.rounds:
        raise SafetyError('智能公式全部炼成实际次数变化')
    if not plan.all_materials and plan.rounds not in (1, 10):
        raise SafetyError('智能公式批量模式不符')
    advance_wave(clone(state), inventory, inventory, plan)
    if state['phase'] == 'supply13' and plan.rounds > state.get('gap', 0):
        raise SafetyError('补13批次超过缺口')
    if state['phase'].startswith('up:'):
        base = int(state['phase'].split(':')[1])
        if (sorted(plan.recipe.inputs) != sorted([base, plan.recipe.target - base])
                and plan.recipe.target not in upper_targets(
                    base, s.product_value, state.get('prime_fallback', False))):
            raise SafetyError('高价值推进算式不符合当前逐级或质数路线')
    if state['phase'] == 'seed' or (state['phase'] == 'supply13'
                                    and plan.recipe.target == SEED):
        if tuple(sorted(plan.recipe.inputs)) not in SEEDS:
            raise SafetyError('炼13仅允许四种双材料配方')


def choose_wave(inventory: Inventory, s: Settings, budget, recovery_streak,
                precipitate_wave, state=None, stop_at_boundary=False,
                raw_inventory=None):
    """wave_route.choose_wave：返回 (Plan, 新 checkpoint state)。"""
    state = clone(state or fresh_state())
    if inventory.reader != 'memory' or inventory.source != 'live' or not inventory.complete:
        return Plan(reason='智能公式需要本次完整只读内存库存', blockers=['库存未就绪']), state
    if s.product_value < MINIMUM_TARGET:
        return Plan(reason='智能公式的最高炼金价值须为13～50', blockers=['目标不兼容']), state
    if budget < 1:
        return Plan(reason='已达到任务操作上限', blockers=['操作上限']), state

    items = wave_pool(inventory, s)
    cap = s.product_value

    def supply(reason):
        if recovery_streak >= s.recovery_limit:
            return Plan(reason=reason + '；连续补料达到上限，已暂停',
                        blockers=['补料上限']), state
        p = pipeline_batch(recovery_plan(inventory, s, [], precipitate_wave),
                           inventory, s, 0, budget,
                           raw_inventory if raw_inventory else inventory, organizing=True)
        if not p.recipe:
            return Plan(reason=reason + '；没有符合储备目标与保护的沉淀物组合',
                        blockers=['补料不足']), state
        p.route_phase = state['phase']
        p.route_wave = state['wave']
        p.reason = reason + '；' + p.reason
        return p, state

    def seeds(limit=None, quotas=None):
        plans = [batch_plan(row, inventory, s, budget, state, quotas=quotas,
                            limited_values=range(3, 11) if quotas is not None else (),
                            limit=limit)
                 for row in SEEDS]
        return max((p for p in plans if p),
                   key=lambda p: (p.rounds, p.all_materials,
                                  -sum(next(m.sell_price or 0 for m in items
                                            if m.id == sel.material_id) * sel.count
                                       for sel in p.selections)),
                   default=None)

    for _ in range(40):
        phase = state['phase']
        state['gap'] = 0

        if phase == 'seed':
            if state['quotas'] is None:
                state['quotas'] = snapshot(items, range(3, 11), white=True)
            p = seeds(quotas=state['quotas'])
            if p:
                return p, state
            state.update(phase='complete' if cap == SEED else 'make26', quotas=None)
            continue

        if phase == 'make26':
            end = min(DOUBLE, cap)
            partner = end - SEED
            if state['quotas'] is None:
                state['quotas'] = snapshot(items, [SEED])
            left = quota_left(items, state['quotas']) // (2 if partner == SEED else 1)
            if not left:
                state.update(phase='complete' if cap <= DOUBLE else 'supply13', quotas=None)
                continue
            if partner != SEED and wave_count(items, partner, white=partner <= 10) < left:
                state['gap'] = left - wave_count(items, partner, white=partner <= 10)
                if partner > 10:
                    p = next((batch_plan([a, partner - a], inventory, s, budget, state,
                                         limit=state['gap'])
                              for a in range(1, partner // 2 + 1)), None)
                    if p:
                        return p, state
                    return supply(f'集中准备价值{partner}配料，尚缺{state["gap"]}份')
            p = batch_plan([SEED, partner], inventory, s, budget, state,
                           quotas=state['quotas'], limited_values=[SEED])
            if p:
                return p, state
            return supply('缺少可用配料')

        if phase == 'supply13':
            if state['quotas'] is None:
                state['quotas'] = snapshot(items, [DOUBLE])
            needed = quota_left(items, state['quotas'])
            partner = min(MERGE, cap) - DOUBLE
            if not needed:
                state.update(phase='complete' if cap <= MERGE else 'supply2', quotas=None)
                continue
            gap = max(0, needed - wave_count(items, partner, white=partner <= 10))
            state['gap'] = gap
            if not gap:
                state['phase'] = 'make39'
                continue
            if partner == SEED:
                p = seeds(limit=gap)
            elif partner <= 10:
                p = None
            else:
                p = next((batch_plan([a, partner - a], inventory, s, budget, state, limit=gap)
                          for a in range(1, partner // 2 + 1)), None)
            if p:
                return p, state
            return supply(f'集中补价值{partner}材料，尚缺{gap}份')

        if phase == 'make39':
            partner = min(MERGE, cap) - DOUBLE
            p = batch_plan([DOUBLE, partner], inventory, s, budget, state,
                           quotas=state['quotas'], limited_values=[DOUBLE])
            if p:
                return p, state
            if quota_left(items, state['quotas']):
                state['phase'] = 'supply13'
                continue
            state.update(phase='complete' if cap <= MERGE else 'supply2', quotas=None)
            continue

        if phase == 'supply2':
            if state['quotas'] is None:
                state['quotas'] = snapshot(items, [MERGE])
            needed = quota_left(items, state['quotas'])
            partner = min(UPPER, cap) - MERGE
            state['gap'] = max(0, needed - wave_count(items, partner, white=True))
            if state['gap']:
                return supply(f'39阶段需要白色{partner}，尚缺{state["gap"]}份')
            state['phase'] = 'make41'
            continue

        if phase == 'make41':
            p = batch_plan([MERGE, min(UPPER, cap) - MERGE], inventory, s, budget, state,
                           quotas=state['quotas'], limited_values=[MERGE])
            if p:
                return p, state
            if quota_left(items, state['quotas']):
                state['phase'] = 'supply2'
                continue
            state.update(phase='complete' if cap <= UPPER else 'ones', quotas=None)
            continue

        if phase == 'ones':
            if state['quotas'] is None:
                state['high'] = snapshot(items, range(UPPER, cap))
            state['ones_needed'] = sum((cap - m.value) * state['high'].get(m.id, 0)
                                       for m in items)
            state['quotas'] = {}
            state['gap'] = max(0, state['ones_needed'] - wave_count(items, 1, white=True))
            if state['gap'] and not state.get('prime_fallback'):
                p, _ = supply(f'41后优先集中补白色1，尚缺{state["gap"]}份')
                if p.recipe or p.blockers != ['补料不足']:
                    return p, state
                state['prime_fallback'] = True
            state['phase'] = 'up:41'
            continue

        if phase.startswith('up:'):
            base = int(phase.split(':')[1])
            if base >= cap:
                state['phase'] = 'complete'
                continue
            left = sum(min(m.quantity, state['high'].get(m.id, 0))
                       for m in items if m.value == base)
            if not left:
                state['phase'] = f'up:{base + 1}'
                continue
            needed = sum((cap - m.value) * min(m.quantity, state['high'].get(m.id, 0))
                         for m in items if UPPER <= m.value < cap)
            ones = wave_count(items, 1, white=True)
            if ones < needed and not state.get('prime_fallback'):
                state['gap'] = needed - ones
                p, _ = supply(f'逐级推进缺白色1，优先补料，尚缺{state["gap"]}份')
                if p.recipe or p.blockers != ['补料不足']:
                    return p, state
                state['prime_fallback'] = True
            state['gap'] = 0
            targets = upper_targets(base, cap, state.get('prime_fallback', False))
            p = next((batch_plan([base, t - base], inventory, s, budget, state,
                                 quotas=state['high'], limited_values=[base])
                      for t in targets), None)
            if p:
                return p, state
            return supply(f'价值{base}缺少推进配料，先补小材料后继续'
                          + ('质数路线' if state.get('prime_fallback') else '逐级＋1'))

        if phase == 'complete':
            if state['ordinary_casts']:
                state['completed'] += 1
                state['phase'] = 'boundary'
                continue
            state.update(phase='bootstrap', quotas=None)
            continue

        if phase == 'boundary':
            if stop_at_boundary:
                return Plan(reason=f'第{state["completed"]}波已完整结束，倒计时到期停止',
                            route_phase='done'), state
            state = fresh_state(state['wave'] + 1, state['completed'])
            continue

        if phase == 'bootstrap':
            state.update(phase='seed', quotas=None)
            return supply('当前没有本波可处理材料，先补充下一波原料')

        raise SafetyError('未知智能公式阶段，暂停核对')

    raise SafetyError('智能公式阶段转换过多，暂停核对')


# ---------------------------------------------------------------- planner / driver

class Planner:
    def __init__(self, recipes=None):
        self.recipes = recipes if recipes is not None else load_recipes()
        self.dynamic_precipitates = recipes is None or any(r.kind == 'precipitate' for r in self.recipes)

    def choose(self, inventory, s: Settings, recovery_streak=0, wave=((), None),
               continuation_ids=(), chain_skipped_ids=()):
        if s.synthesis_mode == 'pipeline13':
            return choose_pipeline(self, inventory, s, recovery_streak, wave)
        if s.algorithm_strategy == 'dynamic':
            return choose_dynamic(self, inventory, s, recovery_streak, wave,
                                  continuation_ids, chain_skipped_ids)
        if s.synthesis_mode == 'adaptive':
            return choose_adaptive(self, inventory, s, recovery_streak, wave)
        return choose_preset(self, inventory, s, recovery_streak, wave)


def load_recipes(path: Path | None = None) -> list[Recipe]:
    data = json.loads((path or CONFIG_DIR / 'recipes.json').read_text(encoding='utf8'))
    return [Recipe(id=r['id'], kind=r['kind'], inputs=r['inputs'], target=r['target'],
                   priority=r.get('priority', 1), evidence=r.get('evidence', 'experimental'))
            for r in data]


def wave_enabled(s: Settings, task_mode='run') -> bool:
    return s.synthesis_mode == 'wave13' and task_mode != 'organize'


def next_plan(planner: Planner, inventory: Inventory, s: Settings, *, products=0,
              budget=10, recovery_streak=0, precipitate_reserved=None,
              precipitate_wave=((), None), task_mode='run', slot_capacity=5,
              wave_state=None, elapsed_seconds=0.0, commit=True,
              continuation_ids=(), chain_skipped_ids=()):
    """automation.Controller.next_plan 的等价物：顶层"是否炼 / 炼什么"。

    wave13 时返回 (Plan, checkpoint)；其余模式返回 Plan（checkpoint 为 None）。
    """
    s = clone(s)
    s.max_input_slots = slot_capacity
    available = clone(inventory)
    reserved = precipitate_reserved or {}
    for m in available.items:
        m.quantity = max(0, m.quantity - reserved.get(m.id, 0))

    if task_mode == 'organize':
        return pipeline_batch(recovery_plan(available, s, planner.recipes, precipitate_wave),
                              available, s, 0, budget, inventory, organizing=True)

    if wave_enabled(s, task_mode):
        timeout = elapsed_seconds >= s.run_minutes * 60
        plan, checkpoint = choose_wave(available, s, budget, recovery_streak,
                                       precipitate_wave, wave_state,
                                       stop_at_boundary=timeout and s.finish_wave_after_timeout,
                                       raw_inventory=inventory)
        return plan, (checkpoint if commit else wave_state)

    return choose_execution_plan(planner, available, s, recovery_streak,
                                 s.target_products - products, budget,
                                 precipitate_wave, continuation_ids, chain_skipped_ids,
                                 raw_inventory=inventory)
