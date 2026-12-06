"""背包扫描：首次冷启建索引，之后走缓存直读（毫秒级）。

用法:
    python3 scan.py            # 打印按炼金价值排序的材料清单
    python3 scan.py --json     # 输出 JSON
    python3 scan.py --cold     # 忽略缓存重建
"""
import json, os, struct, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mem import Game, find_pid_by_module, read_list_int

CACHE = os.path.expanduser("~/.cache/yog_scan.json")


def game_base(pid):
    for line in open(f"/proc/{pid}/maps"):
        if "GameAssembly.dll" in line:
            return int(line.split("-")[0], 16)
    return None


def rl_long(p, a):
    if not a:
        return []
    items = p.u64(a + 0x10); size = p.u32(a + 0x18)
    if not items or not size or size < 0 or size > 500000:
        return []
    ln = p.u32(items + 0x18) or 0
    d = p.read(items + 0x20, ln * 8)
    return list(struct.unpack("<%dq" % ln, d)) if d and len(d) == ln * 8 else []


def rl_obj(p, a):
    if not a:
        return []
    items = p.u64(a + 0x10); size = p.u32(a + 0x18)
    if not items or not size or size < 0 or size > 500000:
        return []
    ln = p.u32(items + 0x18) or 0
    d = p.read(items + 0x20, ln * 8)
    if not d:
        return []
    n = min(ln, len(d) // 8)
    return list(struct.unpack("<%dQ" % n, d[:n * 8]))


def read_list(p, a):
    """按 List<T>._size 截断（.NET 数组 capacity 常大于 size）"""
    if not a:
        return []
    items = p.u64(a + 0x10); size = p.u32(a + 0x18)
    if not items or not size or size < 0 or size > 500000:
        return []
    d = p.read(items + 0x20, size * 4)
    return list(struct.unpack("<%di" % size, d)) if d and len(d) == size * 4 else []


def cold_discover():
    """全量扫描定位若干固定对象（约 1s）"""
    g = Game()
    p = g.p
    nl_k = [a for a, ns in g.klass("nl") if ns][0]
    nr_k = [a for a, ns in g.klass("nr") if ns][0]
    qo_k = [a for a, ns in g.klass("qo") if ns][0]

    def pick(klass, minlen):
        for o in g.objects(klass):
            keys = rl_long(p, p.u64(o + 0x10) or 0)
            rows = rl_obj(p, p.u64(o + 0x18) or 0)
            if len(keys) >= minlen and len(rows) == len(keys):
                return o
        return None

    item_t = pick(nl_k, 100)
    lang_t = pick(nr_k, 1000)
    qo_o = None
    for o in g.objects(qo_k):
        if rl_obj(p, p.u64(o + 0x18) or 0):
            qo_o = o
            break
    if not (item_t and lang_t and qo_o):
        raise RuntimeError("主表定位失败：item=%s lang=%s qo=%s" % (item_t, lang_t, qo_o))
    return {
        "pid": g.pid, "base": game_base(g.pid),
        "item_klass": nl_k, "lang_klass": nr_k, "qo_klass": qo_k,
        "item_table": item_t, "lang_table": lang_t, "qo": qo_o,
    }


def cache_valid(c):
    pid = find_pid_by_module("GameAssembly.dll")
    if not pid or pid != c["pid"] or game_base(pid) != c["base"]:
        return None
    from mem import Proc
    p = Proc(pid)
    if p.u64(c["item_table"]) != c["item_klass"] or p.u64(c["lang_table"]) != c["lang_klass"] or p.u64(c["qo"]) != c["qo_klass"]:
        return None
    if not rl_obj(p, p.u64(c["qo"] + 0x18) or 0):
        return None
    return p


def load(force_cold=False):
    c = None
    if not force_cold and os.path.exists(CACHE):
        try:
            c = json.load(open(CACHE))
        except Exception:
            c = None
        if c:
            p = cache_valid(c)
            if p:
                return c, p, False
    c = cold_discover()
    p = cache_valid(c)
    if not p:
        from mem import Proc
        p = Proc(c["pid"])
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(c, open(CACHE, "w"))
    return c, p, True


def build_catalog(p, c):
    """id -> {name, value, rarity, price, stack}（结果随缓存落盘）"""
    if c.get("catalog"):
        return {int(k): v for k, v in c["catalog"].items()}
    keys = rl_long(p, p.u64(c["item_table"] + 0x10) or 0)
    rows = rl_obj(p, p.u64(c["item_table"] + 0x18) or 0)
    lkeys = rl_long(p, p.u64(c["lang_table"] + 0x10) or 0)
    lrows = rl_obj(p, p.u64(c["lang_table"] + 0x18) or 0)
    lang = dict(zip(lkeys, lrows))
    out = {}
    for i, iid in enumerate(keys):
        r = rows[i]
        lr = lang.get(p.u32(r + 0x14))
        name = p.ustr(p.u64(lr + 0x18) or 0) if lr else None
        sell = read_list(p, p.u64(r + 0x30) or 0)
        price = sell[1] if len(sell) >= 2 and sell[0] == 904 else None
        out[iid] = {
            "name": name, "value": p.u32(r + 0x38) or 0,
            "rarity": p.u32(r + 0x28) or 0, "price": price,
            "stack": p.u32(r + 0x20) or 0,
        }
    c["catalog"] = {str(k): v for k, v in out.items()}
    json.dump(c, open(CACHE, "w"))
    return out


def inventory(p, c, cat):
    rows = rl_obj(p, p.u64(c["qo"] + 0x18) or 0)
    if not rows:
        return []
    lo, hi = min(rows), max(rows)
    span = hi - lo + 0x40
    blob = p.read(lo, span) if span <= 8 << 20 else b""
    out = []
    for q in rows:
        off = q - lo + 0x10
        if blob and 0 <= off and off + 0x20 <= len(blob):
            it, cnt = struct.unpack_from("<QI", blob, off)
        else:
            b = p.read(q + 0x10, 0x20)
            if len(b) != 0x20:
                continue
            it, cnt = struct.unpack_from("<QI", b, 0)
        if not it or not cnt:
            continue
        iid = p.u32(it + 0x10)
        if not iid:
            continue
        m = cat.get(iid) or {}
        out.append({"id": iid, "count": cnt, "name": m.get("name"),
                    "value": m.get("value", 0), "rarity": m.get("rarity", 0),
                    "price": m.get("price")})
    return out


def main():
    t0 = time.time()
    c, p, cold = load("--cold" in sys.argv)
    t1 = time.time()
    cat = build_catalog(p, c)
    inv = inventory(p, c, cat)
    t2 = time.time()
    if "--json" in sys.argv:
        print(json.dumps({"cold": cold, "init_ms": round((t1 - t0) * 1000, 1),
                          "scan_ms": round((t2 - t1) * 1000, 1), "items": inv},
                         ensure_ascii=False, indent=1))
        return
    inv.sort(key=lambda x: (-x["value"], -(x["price"] or 0)))
    print("%-6s %-5s %-24s %8s %6s %5s" % ("价值", "数量", "名称", "售价", "rarity", "id"))
    for it in inv:
        print("%-6s %-5s %-24s %8s %6s %5s" % (it["value"], it["count"], (it["name"] or "?")[:24],
                                              it["price"] if it["price"] is not None else "-",
                                              it["rarity"], it["id"]))
    print("\n冷启=%s 初始化=%.1fms 扫描=%.1fms 物品=%d" % (
        cold, (t1 - t0) * 1000, (t2 - t1) * 1000, len(inv)))


if __name__ == "__main__":
    main()
