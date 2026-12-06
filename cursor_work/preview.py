"""候选素材渲染成真实光标大小预览：24/32/48px + 3x 放大，深浅双背景。"""
import os
from PIL import Image, ImageDraw, ImageFont

DLC = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/DLC-PicturePackage/Others"
A = "all_dump"
D = "death_variants"

# 候选：(标签, 路径)
CANDS = [
    ("A1 官方光标Cursor",  f"{D}/Cursor_Spr.png"),
    ("A2 镰刀Scythe",     f"{D}/Scythe_Spr.png"),
    ("A3 持镰全身1043",   f"{A}/spr_0925_1043.png"),
    ("A4 全身1042",       f"{A}/spr_0699_1042.png"),
    ("A5 Q版Death",       f"{A}/spr_1045_Death.png"),
    ("A6 Q版Carry",       f"{A}/spr_0425_Death_Carry_1.png"),
    ("H1 手型HoldT1",     f"{DLC}/Hold Tlipoca1.png"),
    ("H2 手型HoldT2",     f"{DLC}/Hold Tlipoca2.png"),
    ("G1 文本Ghost1",     f"{DLC}/Ghost1.png"),
    ("G2 文本Ghost2",     f"{DLC}/Ghost2.png"),
]

SIZES = [24, 32, 48]
ROW_H = 64           # 每行高（上下各留边）
COLS = ["24px", "32px", "48px", "48px 3x"]
CELL_W = [40, 48, 64, 160]
LABEL_W = 150
PAD = 8
ZOOM = 3

font = None
for p in ["/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
          "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"]:
    if os.path.exists(p):
        font = ImageFont.truetype(p, 14)
        break
if font is None:
    font = ImageFont.load_default()


def trim(img):
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox) if bbox else img


def fit_h(img, h):
    w = max(1, round(img.width * h / img.height))
    return img.resize((w, h), Image.LANCZOS)


rows = []
for label, path in CANDS:
    img = trim(Image.open(path).convert("RGBA"))
    cells = []
    for i, size in enumerate(SIZES):
        small = fit_h(img, size)
        cell = Image.new("RGBA", (CELL_W[i], ROW_H), (0, 0, 0, 0))
        cell.paste(small, ((CELL_W[i] - small.width) // 2, (ROW_H - small.height) // 2), small)
        cells.append(cell)
        if size == 48:
            big = small.resize((small.width * ZOOM, small.height * ZOOM), Image.NEAREST)
            cell = Image.new("RGBA", (CELL_W[3], ROW_H), (0, 0, 0, 0))
            cell.paste(big, (PAD, (ROW_H - big.height) // 2), big)
            cells.append(cell)
    rows.append((label, cells))

W = LABEL_W + sum(CELL_W) + PAD
H = len(rows) * ROW_H
SPLIT = H // 2

sheet = Image.new("RGBA", (W, H))
d = ImageDraw.Draw(sheet)
d.rectangle([0, 0, W, SPLIT], fill=(232, 232, 232, 255))     # 浅
d.rectangle([0, SPLIT, W, H], fill=(42, 42, 46, 255))        # 深
d.line([0, SPLIT, W, SPLIT], fill=(255, 80, 80, 255), width=2)

for r, (label, cells) in enumerate(rows):
    y = r * ROW_H
    txt_color = (30, 30, 30, 255) if r * ROW_H < SPLIT else (230, 230, 230, 255)
    d.text((PAD, y + ROW_H // 2 - 8), label, font=font, fill=txt_color)
    x = LABEL_W
    for i, cell in enumerate(cells):
        sheet.paste(cell, (x, y), cell)
        x += CELL_W[i]

sheet.convert("RGB").save("cursor_preview.png")
print("saved cursor_preview.png", sheet.size)
