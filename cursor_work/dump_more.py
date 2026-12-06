"""导出 Death 系列 + 未审小众组，拼审核图（每行一组）。"""
import os
from PIL import Image, ImageDraw

import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OUT = os.path.expanduser("~/lrn/cursor_work/more")
SHEET = os.path.expanduser("~/lrn/cursor_work/more_sheet.png")
os.makedirs(OUT, exist_ok=True)

GROUPS = ["2101", "2109", "2111", "2112", "2116", "2126", "2142", "2149",
          "2151", "2152", "2153", "2166", "2168", "2170", "2173", "2176",
          "2177", "2179", "2317", "2318", "2328", "2330", "2331", "2332",
          "2333", "2334", "2335", "2336", "2338", "2339", "2340", "2341",
          "2342", "2380"]

env = UnityPy.load(os.path.join(DATA, "resources.assets"))
rows = {}  # label -> [(name, image)]
for obj in env.objects:
    if obj.type.name != "Sprite":
        continue
    d = obj.read()
    name = d.m_Name
    if name.startswith("Death_") and "CG" not in name:
        rows.setdefault("Death系列(Q版)", []).append((name, d.image))
    else:
        g = name.split("_")[0]
        if g in GROUPS:
            rows.setdefault("组" + g, []).append((name, d.image))

CW, TH = 150, 200
maxlen = max(len(v) for v in rows.values())
sheet = Image.new("RGB", (maxlen * CW + 100, len(rows) * (TH + 30) + 8), (24, 24, 28))
dr = ImageDraw.Draw(sheet)
for r, (label, items) in enumerate(sorted(rows.items(), key=lambda kv: kv[0])):
    y = 4 + r * (TH + 30)
    dr.text((6, y + TH // 2 - 8), label, fill=(255, 120, 120))
    col = 0
    for name, img in sorted(items, key=lambda t: t[0]):
        img.convert("RGBA").save(f"{OUT}/{name}.png")
        im = img.convert("RGBA")
        im.thumbnail((CW - 14, TH - 14))
        x = 92 + col * CW
        sheet.paste(im, (x + (CW - im.width) // 2, y + 3), im)
        tag = name.replace(label[1:] if label.startswith("组") else "Death_", "").replace("Death_", "").lstrip("_")
        dr.text((x + 30, y + TH - 14), name.replace("Death_", "D").replace(".png", "")[:14], fill=(255, 220, 60))
        col += 1
sheet.save(SHEET)
print(SHEET, sheet.size)
for k, v in sorted(rows.items()):
    print(k, len(v))
