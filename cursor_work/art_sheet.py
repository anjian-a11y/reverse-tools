"""community_art 同人图指认表：缩略网格 + id 标注。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "community_art", "imgs")
meta = json.load(open(os.path.join(HERE, "community_art", "meta.json")))
meta = [m for m in meta if os.path.exists(os.path.join(OUT, m["file"]))
        and os.path.getsize(os.path.join(OUT, m["file"])) > 1000]

COLS, TH, PAD, LABEL = 5, 360, 10, 26
CW = TH * 3 // 4  # 3:4 竖图为主
rows = (len(meta) + COLS - 1) // COLS
sheet = Image.new("RGB", (COLS * (CW + PAD) + PAD, rows * (TH + LABEL + PAD) + PAD), (24, 24, 28))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
except OSError:
    font = ImageFont.load_default()

for i, m in enumerate(meta):
    r, c = divmod(i, COLS)
    x, y = PAD + c * (CW + PAD), PAD + r * (TH + LABEL + PAD)
    try:
        im = Image.open(os.path.join(OUT, m["file"])).convert("RGB")
    except Exception:
        continue
    im.thumbnail((CW, TH), Image.LANCZOS)
    ox = x + (CW - im.width) // 2
    sheet.paste(im, (ox, y))
    tag = f"#{i + 1} id{m['id']} {m['w']}x{m['h']}"
    d.text((x + 2, y + TH + 4), tag, fill=(230, 230, 235), font=font)

dst = os.path.join(HERE, "community_art", "art_sheet.png")
sheet.save(dst)
print(f"{len(meta)} 张 → {dst} {sheet.size}")
