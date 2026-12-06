"""全量浏览表：孤儿贴图一册 + 精灵(>=96px)分册，输出到 sheets/。"""
import glob
import os
from PIL import Image, ImageDraw

OUT = os.path.expanduser("~/lrn/cursor_work/sheets")
os.makedirs(OUT, exist_ok=True)
CW, CH, TXT = 150, 150, 18
COLS = 7


def build(files, prefix):
    per = COLS * 8
    for si in range(0, len(files), per):
        chunk = files[si:si + per]
        rows = (len(chunk) + COLS - 1) // COLS
        sheet = Image.new("RGB", (COLS * CW, rows * (CH + TXT)), (24, 24, 28))
        dr = ImageDraw.Draw(sheet)
        for i, p in enumerate(chunk):
            im = Image.open(p).convert("RGBA")
            im.thumbnail((CW - 6, CH - 4))
            x, y = (i % COLS) * CW, (i // COLS) * (CH + TXT)
            sheet.paste(im, (x + 3, y + 2), im)
            dr.text((x + 4, y + CH), os.path.basename(p)[:22], fill=(255, 220, 60))
        n = si // per + 1
        sheet.save(f"{OUT}/{prefix}_{n:02d}.png")
    return (len(files) + per - 1) // per


orphans = sorted(glob.glob(os.path.expanduser("~/lrn/cursor_work/all_dump/orphan_*.png")))
sprites = []
for p in sorted(glob.glob(os.path.expanduser("~/lrn/cursor_work/all_dump/spr_*.png"))):
    im = Image.open(p)
    if max(im.size) >= 96:
        sprites.append(p)
n1 = build(orphans, "orphan")
n2 = build(sprites, "sprite")
print(f"orphan sheets: {n1} ({len(orphans)} imgs)  sprite sheets: {n2} ({len(sprites)} imgs)")
