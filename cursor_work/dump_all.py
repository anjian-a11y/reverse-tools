"""全量导出：所有 Sprite + 所有 Texture2D，孤儿贴图单独标记。"""
import os
import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OUT = os.path.expanduser("~/lrn/cursor_work/all_dump")
os.makedirs(OUT, exist_ok=True)

env = UnityPy.load(os.path.join(DATA, "resources.assets"))

# 1. 收集精灵引用的贴图 path_id
spr_tex_pids = set()
sprites = []
for o in env.objects:
    if o.type.name == "Sprite":
        d = o.read()
        r = d.m_Rect
        sprites.append((o.path_id, int(r.width), int(r.height), d.m_Name, d))
        try:
            spr_tex_pids.add(d.m_RD.texture.path_id)
        except Exception:
            pass

# 2. 导出全部精灵
n = 0
for pid, w, h, name, d in sprites:
    safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in name)
    fn = f"{OUT}/spr_{n:04d}_{safe}.png"
    try:
        d.image.save(fn)
        n += 1
    except Exception as e:
        print("SPR-FAIL", name, e)
print("sprites exported:", n)

# 3. 导出全部贴图（标记孤儿/被引用）
orphans, referenced = [], 0
for o in env.objects:
    if o.type.name == "Texture2D":
        d = o.read()
        safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in d.m_Name)
        tag = "orphan" if o.path_id not in spr_tex_pids else "tex"
        fn = f"{OUT}/{tag}_{safe}_{o.path_id}.png"
        try:
            d.image.save(fn)
        except Exception as e:
            print("TEX-FAIL", d.m_Name, e)
            continue
        if tag == "orphan":
            orphans.append((d.m_Width, d.m_Height, d.m_Name))
        else:
            referenced += 1
print("tex referenced:", referenced, " orphans:", len(orphans))
print("--- 孤儿贴图清单(>=80px) ---")
for w, h, name in sorted(orphans, key=lambda t: -t[0] * t[1]):
    if w >= 80 or h >= 80:
        print(f"{w}x{h} {name}")
