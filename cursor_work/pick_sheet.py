"""综合选材图：A区=DLC贴纸(33张) B区=各立绘组代表帧。"""
import glob
import os
from PIL import Image, ImageDraw

import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OTHERS = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/DLC-PicturePackage/Others"
OUT = os.path.expanduser("~/lrn/cursor_work/pick_sheet.png")

groups = ["2102", "2103", "2104", "2105", "2106", "2107",
          "2113", "2114", "2119", "2123", "2128", "2138", "2146", "2148"]

env = UnityPy.load(os.path.join(DATA, "resources.assets"))
reps = {}
for obj in env.objects:
    if obj.type.name != "Sprite":
        continue
    d = obj.read()
    g = d.m_Name.split("_")[0]
    if g in groups and g not in reps:
        reps[g] = d.image

# --- A 区：DLC 贴纸 ---
stickers = sorted(glob.glob(f"{OTHERS}/*"))
CW, TH = 170, 150
cols = 12
rows_a = (len(stickers) + cols - 1) // cols
# --- B 区：代表帧 ---
BW = 200
rows_b = (len(reps) + 6) // 7

W = cols * CW
H = 40 + rows_a * (TH + 26) + 40 + rows_b * (300 + 26)
sheet = Image.new("RGB", (W, H), (24, 24, 28))
dr = ImageDraw.Draw(sheet)

dr.text((10, 8), "== A: DLC stickers (Others) ==", fill=(120, 255, 120))
for i, p in enumerate(stickers):
    im = Image.open(p).convert("RGBA")
    im.thumbnail((CW - 16, TH))
    x = (i % cols) * CW + (CW - im.width) // 2
    y = 36 + (i // cols) * (TH + 26)
    sheet.paste(im, (x, y), im)
    dr.text(((i % cols) * CW + 24, y + TH + 4),
            os.path.basename(p).replace(".png", "")[:16], fill=(255, 220, 60))

yb = 36 + rows_a * (TH + 26) + 30
dr.text((10, yb - 24), "== B: portrait groups (2106=Tlipoca confirmed) ==", fill=(120, 255, 120))
for i, g in enumerate(groups):
    if g not in reps:
        continue
    im = reps[g].convert("RGBA")
    im.thumbnail((BW, 290))
    x = (i % 7) * (BW + 20) + 10
    y = yb + (i // 7) * (300 + 26)
    sheet.paste(im, (x, y), im)
    dr.text((x + BW // 2 - 24, y + 292), "组" + g, fill=(255, 120, 120))

sheet.save(OUT)
print(OUT, sheet.size, "stickers:", len(stickers), "reps:", len(reps))
