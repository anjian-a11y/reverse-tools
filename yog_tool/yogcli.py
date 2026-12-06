#!/usr/bin/env python3
"""yogcli —— 黑木自动炼金 v0.4.0 决策层的 Linux 运行器（半自动）。

它替你把 EXE 里 `automation.Controller` 那层该算的东西全算完：

    ┌ 输入：一份库存（value -> 数量）
    └ 输出：这一轮「往炼金台放哪几个料、放几次、预计出什么」

然后由你（或后续接上的 OCR/点击层）去执行。EXE 里 `_worker` 做的四件事——
点击放入 / 领取产物 / OCR 核对 / 失败重试——不在本文件范围内，本文件只负责
「该不该炼、炼什么、怎么配比、批量几次」。

用法：
    python3 yogcli.py --inv inv.json                 # 交互式，每轮打一条指令
    python3 yogcli.py --inv inv.json --yes -n 20     # 非交互，连跑 20 轮
    python3 yogcli.py --inv inv.json --once          # 只算一步就退出
    python3 yogcli.py --inv inv.json --mode wave13 --cap 41

库存文件两种写法都认：
    {"13": 20, "26": 3, "1": 40}
    13 20
    26 3
或
    [{"value": 13, "quantity": 20, "rarity": "green", "sell_price": 130}]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import planner_linux as P
from planner_linux import Inventory, Material, Planner, Settings


# ---------------------------------------------------------------- 库存

def parse_inventory(path: Path) -> Inventory:
    raw = path.read_text(encoding='utf-8').strip()
    spec: dict[int, dict] = {}

    if raw.startswith('{') or raw.startswith('['):
        data = json.loads(raw)
        if isinstance(data, dict):
            for k, v in data.items():
                spec[int(k)] = {'quantity': int(v)}
        else:
            for row in data:
                spec[int(row['value'])] = {
                    'quantity': int(row['quantity']),
                    'rarity': row.get('rarity'),
                    'sell_price': row.get('sell_price'),
                    'name': row.get('name'),
                    'kind': row.get('kind', 'normal'),
                }
    else:
        for line in raw.splitlines():
            line = line.split('#')[0].strip()
            if not line:
                continue
            parts = line.replace(',', ' ').split()
            spec[int(parts[0])] = {'quantity': int(parts[1])}

    items = []
    for value, info in sorted(spec.items()):
        qty = info['quantity']
        if qty <= 0:
            continue
        items.append(Material(
            id=f'v{value}',
            kind=info.get('kind') or 'normal',
            value=value,
            quantity=qty,
            rarity=info.get('rarity') or ('white' if value <= 10 else 'green'),
            sell_price=info.get('sell_price'),
            name=info.get('name') or f'{value}#1',
        ))
    return Inventory(items=items, source='live', reader='memory', complete=True)


def dump_inventory(inv: Inventory) -> dict[str, int]:
    out: dict[str, int] = {}
    for m in inv.items:
        if m.quantity > 0:
            out[str(m.value)] = out.get(str(m.value), 0) + m.quantity
    return out


# ---------------------------------------------------------------- 渲染

def render(plan, state, settings: Settings, show_reason: bool = True) -> str:
    if not plan.recipe:
        head = '✗ 本轮不炼'
        if plan.reason:
            return f'{head}：{plan.reason}'
        return head

    counts: dict[int, int] = {}
    for sel in plan.selections:
        counts[sel.value] = counts.get(sel.value, 0) + sel.count
    slots = sum(counts.values())
    mix = ' + '.join(f'{v}×{c}' for v, c in sorted(counts.items(), reverse=True))

    lines = []
    tag = ''
    if plan.route_phase:
        tag = f'[第{plan.route_wave}波/{plan.route_phase}] '
    lines.append(f'✓ {tag}放 {mix}  （{slots} 个槽位）')
    tail = f'→ 产出 {plan.recipe.target}'
    if plan.rounds > 1:
        tail += f'，连点 {plan.rounds} 次（每次消耗同样配比）'
    else:
        tail += '，点 1 次'
    lines.append(f'   {tail}')
    meta = []
    if plan.all_materials:
        meta.append('料尽批（按余量炼满，非固定 10 次）')
    if plan.pipeline_limit is not None:
        meta.append(f'本轮额度 {plan.pipeline_limit}')
    if plan.precipitate_wave:
        meta.append('掺沉淀物 ' + ', '.join(f'{k}×{v}' for k, v in plan.precipitate_wave.items()))
    if meta:
        lines.append('   ' + ' | '.join(meta))
    if plan.reason and show_reason:
        lines.append(f'   理由：{plan.reason}')
    return '\n'.join(lines)


def apply_plan(plan, inv: Inventory, counter: int) -> None:
    """按计划扣料、加产物。返回产物 id 计数用不上，这里只维护库存。"""
    for sel in plan.selections:
        m = next(x for x in inv.items if x.id == sel.material_id)
        m.quantity -= sel.count * plan.rounds
    inv.items = [m for m in inv.items if m.quantity > 0]
    target = plan.recipe.target
    inv.items.append(Material(
        id=f'p{target}-{counter}', value=target, quantity=plan.rounds,
        rarity='white' if target <= 10 else 'green',
        sell_price=target * 10, name=f'{target}#new',
    ))


# ---------------------------------------------------------------- 主循环

def build_settings(args) -> Settings:
    s = Settings()
    s.synthesis_mode = args.mode
    s.algorithm_strategy = args.strategy
    s.max_alchemy_value = args.cap
    s.progression_mode = args.progression
    s.batch_mode = args.batch
    s.max_input_slots = args.slots
    s.target_products = args.targets
    s.run_minutes = args.minutes
    s.finish_wave_after_timeout = args.finish_wave
    s.max_recovery_streak = args.recovery_limit
    s.precipitate_target = args.precipitate_target
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='黑木自动炼金决策层 —— Linux 半自动运行器')
    ap.add_argument('--inv', required=True, type=Path, help='库存文件（JSON 或 每行"价值 数量"）')
    ap.add_argument('--mode', default='fast',
                    choices=['fast', 'gradual', 'adaptive', 'pipeline13', 'wave13'])
    ap.add_argument('--strategy', default='dynamic', choices=['dynamic', 'preset'])
    ap.add_argument('--cap', type=int, default=50, help='最高炼金价值（13～50）')
    ap.add_argument('--progression', default='inventory', choices=['inventory', 'chain'])
    ap.add_argument('--batch', default='auto10', choices=['auto10', 'single'])
    ap.add_argument('--slots', type=int, default=5)
    ap.add_argument('--targets', type=int, default=3, help='目标成品数（非 wave13 模式）')
    ap.add_argument('--minutes', type=float, default=60.0)
    ap.add_argument('--finish-wave', action='store_true', help='倒计时到点后收尾当前波')
    ap.add_argument('--recovery-limit', type=int, default=None, help='连续补料上限')
    ap.add_argument('--precipitate-target', type=int, default=1145141)
    ap.add_argument('--budget', type=int, default=10, help='每轮操作额度（默认 10）')
    ap.add_argument('-n', '--rounds', type=int, default=0, help='跑多少轮（0=不限，交互式）')
    ap.add_argument('--yes', action='store_true', help='不等待确认，直接结算')
    ap.add_argument('--once', action='store_true', help='只算一步')
    ap.add_argument('--state', type=Path, default=None, help='wave13 断点状态文件')
    args = ap.parse_args(argv)

    inv = parse_inventory(args.inv)
    settings = build_settings(args)
    planner = Planner()
    total = sum(m.quantity for m in inv.items)
    print(f'库存 {len(inv.items)} 种 / {total} 件  '
          f'模式={settings.synthesis_mode} 策略={settings.algorithm_strategy} '
          f'上限={settings.max_alchemy_value} 批量={settings.batch_mode}')

    wave_state = None
    if args.state and args.state.exists():
        wave_state = json.loads(args.state.read_text(encoding='utf-8')).get('wave_state')
        print(f'已恢复第 {wave_state.get("wave")} 波状态：{wave_state.get("phase")}')

    started = time.time()
    counter = 0
    rounds = 0
    last_reason = None
    products = 0          # 已达顶（== product_value）的成品件数，喂给 target_products 门限
    while True:
        if args.rounds and rounds >= args.rounds:
            break
        result = P.next_plan(
            planner, inv, settings, budget=args.budget, products=products,
            wave_state=wave_state, elapsed_seconds=time.time() - started,
            task_mode='run', slot_capacity=settings.max_input_slots)
        # wave13 返回 (Plan, checkpoint)，其余模式只返回 Plan
        plan, state = result if isinstance(result, tuple) else (result, wave_state)

        print()
        reason_dup = plan.reason and plan.reason == last_reason
        print(render(plan, state, settings, show_reason=not reason_dup))
        last_reason = plan.reason

        if not plan.recipe:
            if args.yes or args.once:
                break
            print('\n  可以 [数字 数量] 补料后重算（例：13 40），或回车再试一次，q 退出')
            line = input('> ').strip()
            if line.lower() in ('q', 'quit', 'exit'):
                break
            if line:
                parts = line.replace(',', ' ').split()
                if len(parts) >= 2 and parts[0].lstrip('+').isdigit():
                    value, qty = int(parts[0].lstrip('+')), int(parts[1])
                    hit = next((m for m in inv.items if m.value == value), None)
                    if hit:
                        hit.quantity += qty
                    else:
                        inv.items.append(Material(
                            id=f'v{value}', value=value, quantity=qty,
                            rarity='white' if value <= 10 else 'green',
                            sell_price=value * 10, name=f'{value}#1'))
                    print(f'  + {value} × {qty}')
            continue

        if args.once:
            break
        if not args.yes:
            line = input('  执行完按回车结算，q 退出 > ').strip()
            if line.lower() in ('q', 'quit', 'exit'):
                break

        wave_mode = P.wave_enabled(settings, 'run')
        if wave_mode:
            P.validate_wave_batch(plan, inv, settings, state, args.budget)
        before = P.clone(inv)
        counter += 1
        apply_plan(plan, inv, counter)
        if wave_mode:
            P.advance_wave(state, before, inv, plan)
            wave_state = state
        rounds += 1
        if plan.recipe.target == settings.product_value:
            products += plan.rounds

        left = sum(m.quantity for m in inv.items)
        print(f'   库存剩 {left} 件')

    print()
    print('=== 结束 ===')
    print('库存：', json.dumps(dump_inventory(inv), ensure_ascii=False, sort_keys=True))
    if wave_state is not None:
        print(f'波次：第 {wave_state.get("wave")} 波 / {wave_state.get("phase")} '
              f'/ 完成 {wave_state.get("completed")}')
        if args.state:
            args.state.write_text(json.dumps({'wave_state': wave_state}, ensure_ascii=False),
                                  encoding='utf-8')
            print(f'状态已写入 {args.state}')
    print(f'共执行 {rounds} 轮')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
