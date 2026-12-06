"""纯 PIL 分析：death 系头像配色 + Cursor 图集投影分块。"""
import collections
from PIL import Image


def palette(path, n=8):
    im = Image.open(path).convert("RGBA").resize((64, 64))
    px = [p[:3] for p in im.getdata() if p[3] > 128]
    q = collections.Counter((r // 32 * 32, g // 32 * 32, b // 32 * 32) for r, g, b in px)
    tot = len(px)
    return [(c, round(cnt / tot * 100)) for c, cnt in q.most_common(n)]


def spans(seq):
    out, s = [], None
    for i, v in enumerate(seq):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append((s, i - 1))
            s = None
    if s is not None:
        out.append((s, len(seq) - 1))
    return out


for f in ["deathD", "death", "deathB", "deathC"]:
    p = f"death_variants/{f}_Tex.png"
    im = Image.open(p).convert("RGBA")
    print(p.split("/")[-1], im.size, "bbox:", im.getbbox())
    print("  ", palette(p))
p = "more/Death_1_1.png"
im = Image.open(p).convert("RGBA")
print("Death_1_1", im.size, "bbox:", im.getbbox())
print("  ", palette(p))

im = Image.open("death_variants/Cursor_Spr.png").convert("RGBA")
a = im.getchannel("A").point(lambda v: 1 if v > 32 else 0)
w, h = im.size
d = a.load()
cols = [any(d[x, y] for y in range(h)) for x in range(w)]
rows = [any(d[x, y] for x in range(w)) for y in range(h)]
print("Cursor col-spans:", spans(cols))
print("Cursor row-spans:", spans(rows))
