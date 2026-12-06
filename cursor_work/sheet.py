"""2106 组差分总览图，两行网格，底标帧号。"""
import os
from PIL import Image, ImageDraw

SRC = os.path.expanduser("~/lrn/cursor_work/g2106")
OUT = os.path.expanduser("~/lrn/cursor_work/sheet2106.png")

files = sorted(os.listdir(SRC), key=lambda x: (x == "2106.png", int(x[:-4].split("_")[-1]) if "_" in x else 0))
TH = 300
COLS = 10
cell_w = 260
rows = (len(files) + COLS - 1) // COLS
sheet = Image.new("RGB", (COLS * cell_w, rows * (TH + 30)), (24, 24, 28))
dr = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    im = Image.open(f"{SRC}/{f}").convert("RGBA")
    im.thumbnail((cell_w - 20, TH))
    x = (i % COLS) * cell_w + (cell_w - im.width) // 2
    y = (i // COLS) * (TH + 30) + 5
    sheet.paste(im, (x, y), im)
    label = f.replace("2106", "").replace(".png", "").lstrip("_") or "base"
    dr.text(((i % COLS) * cell_w + cell_w // 2 - 12, y + TH + 5), "#" + label, fill=(255, 220, 60))
sheet.save(OUT)
print(OUT, sheet.size)
