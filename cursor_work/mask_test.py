"""验证 death 系头像是否同剪影换色：alpha 蒙版对齐比较。"""
from PIL import Image


def alpha_mask(path, size=256):
    im = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
    return im.getchannel("A").point(lambda v: 1 if v > 64 else 0)


base = alpha_mask("death_variants/death_Tex.png")
for f in ["deathB", "deathC", "deathD"]:
    m = alpha_mask(f"death_variants/{f}_Tex.png")
    inter = sum(a & b for a, b in zip(base.getdata(), m.getdata()))
    union = sum(a | b for a, b in zip(base.getdata(), m.getdata()))
    print(f"death vs {f}: IoU = {inter/union:.3f}")
