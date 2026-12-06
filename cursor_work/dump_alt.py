"""导出换装候选组全部帧并拼审核大图（每组一行，帧底标号）。"""
import os
from PIL import Image, ImageDraw

import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OUT = os.path.expanduser("~/lrn/cursor_work/alt")
SHEET = os.path.expanduser("~/lrn/cursor_work/alt_sheet.png")
os.makedirs(OUT, exist_ok=True)

GROUPS = ["2113", "2114", "2119", "2123", "2128", "2138", "2146", "2148"]

env = UnityPy.load(os.path.join(DATA, "resources.assets"))
frames = {g: [] for g in GROUPS}
for obj in env.objects:
    if obj.type.name != "Sprite":
        continue
    d = obj.read()
    g = d.m_Name.split("_")[0]
    if g in frames:
        frames[g].append(d)

CW, TH = 150, 210
maxlen = max(len(v) for v in frames.values())
sheet = Image.new("RGB", (maxlen * CW + 90, len(GROUPS) * (TH + 34) + 10), (24, 24, 28))
dr = ImageDraw.Draw(sheet)
for r, g in enumerate(GROUPS):
    y = 5 + r * (TH + 34)
    dr.text((6, y + TH // 2), "组" + g, fill=(255, 120, 120))
    seen = set()
    col = 0
    for d in sorted(frames[g], key=lambda d: d.m_Name):
        if d.m_Name in seen:
            continue
        seen.add(d.m_Name)
        d.image.save(f"{OUT}/{d.m_Name}.png")
        im = d.image.convert("RGBA")
        im.thumbnail((CW - 14, TH - 16))
        x = 80 + col * CW
        sheet.paste(im, (x + (CW - im.width) // 2, y + 4), im)
        tag = d.m_Name.replace(g, "").lstrip("_") or "base"
        dr.text((x + CW // 2 - 14, y + TH - 12), "#" + tag, fill=(255, 220, 60))
        col += 1
sheet.save(SHEET)
print(SHEET, sheet.size)
for g in GROUPS:
    print(g, len(set(d.m_Name for d in frames[g])), "帧")
