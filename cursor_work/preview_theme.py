"""主题全家福：每角色 48px 帧（动画帧并列）3x 放大网格。"""
import os
from PIL import Image, ImageDraw, ImageFont

ZOOM = 3
CELL = 48 * ZOOM          # 144
LABEL_W = 170
font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 16)

# 展示顺序：变体行置顶加粗标注
ORDER = [
    ("left_ptr_vA", "箭头A=无镰全身1042(目标)"),
    ("left_ptr_vB", "箭头B=持镰全身1043"),
    ("xterm_vA", "文本A=立绘#2"),
    ("xterm_vB", "文本B=立绘#4"),
    ("watch", "busy忙碌=#7#8"),
    ("left_ptr_watch", "等待=#17-19轮播"),
    ("hand2", "链接手=#5#6"),
    ("grabbing", "抓取=ShowMyCat"),
    ("hand", "手掌=#3"),
    ("move", "移动=#9"),
    ("help", "求助=立绘主帧+?"),
    ("crosshair", "十字=#15+准星"),
    ("crossed_circle", "禁止=#16"),
    ("plus", "加号=#14"),
    ("sb_h_double_arrow", "横缩放=#11"),
    ("sb_v_double_arrow", "竖缩放=#10"),
    ("nwse-resize", "斜缩放↘=#12"),
    ("nesw-resize", "斜缩放↗=#13"),
    ("top_left_corner", "角缩放↖=#10"),
    ("top_right_corner", "角缩放↗=#11"),
    ("bottom_left_corner", "角缩放↙=#12"),
    ("bottom_right_corner", "角缩放↘=#13"),
]

rows = []
for role, label in ORDER:
    d = f"build/png/{role}"
    if not os.path.isdir(d):
        continue
    frames = sorted(f for f in os.listdir(d) if f.startswith("96_"))
    imgs = [Image.open(os.path.join(d, f)).resize((CELL, CELL), Image.LANCZOS) for f in frames[:4]]
    rows.append((label, imgs, len(frames)))

W = LABEL_W + 4 * (CELL + 8) + 8
ROW_H = CELL + 12
sheet = Image.new("RGB", (W, ROW_H * len(rows) + 8), (52, 52, 58))
dr = ImageDraw.Draw(sheet)
for r, (label, imgs, n) in enumerate(rows):
    y = 4 + r * ROW_H
    dr.text((8, y + CELL // 2 - 10), f"{label} ({n}帧)", font=font, fill=(235, 235, 235))
    for i, im in enumerate(imgs):
        sheet.paste(im, (LABEL_W + i * (CELL + 8), y + 6), im)

sheet.save("theme_preview.png")
print("saved", sheet.size)
