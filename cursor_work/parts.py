"""把 sishen 部件图集按连通块裁成编号网格。"""
import collections
from PIL import Image, ImageDraw

f = "orphan_sishen_672.png"
im = Image.open(f).convert("RGBA")
w, h = im.size
a = im.getchannel("A").point(lambda v: 1 if v > 40 else 0)
d = a.load()
seen = [[False] * w for _ in range(h)]
blocks = []
for y0 in range(h):
    for x0 in range(w):
        if d[x0, y0] and not seen[y0][x0]:
            q = collections.deque([(x0, y0)])
            seen[y0][x0] = True
            xs, ys, cnt = [], [], 0
            while q:
                x, y = q.popleft()
                cnt += 1
                xs.append(x)
                ys.append(y)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and d[nx, ny] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            if cnt > 800:
                blocks.append((min(xs), min(ys), max(xs), max(ys)))

blocks.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
print(len(blocks), "parts")

CW, CH, TXT, COLS = 200, 200, 20, 6
rows = (len(blocks) + COLS - 1) // COLS
sheet = Image.new("RGB", (COLS * CW, rows * (CH + TXT)), (24, 24, 28))
dr = ImageDraw.Draw(sheet)
for i, (x1, y1, x2, y2) in enumerate(blocks):
    part = im.crop((x1, y1, x2 + 1, y2 + 1))
    part.thumbnail((CW - 8, CH - 4))
    part.save(f"part_{i:02d}_{x2-x1+1}x{y2-y1+1}.png")
    x, y = (i % COLS) * CW, (i // COLS) * (CH + TXT)
    sheet.paste(part, (x + 4, y + 2), part)
    dr.text((x + 8, y + CH), f"P{i} {x2-x1+1}x{y2-y1+1}", fill=(255, 220, 60))
sheet.save("../sishen_parts.png")
print("sishen_parts.png", sheet.size)
