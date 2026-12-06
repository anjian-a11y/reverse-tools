"""Tlipoca 光标主题全套生成：素材处理 → xcursorgen 打包 → ~/.icons 装载。"""
import os
import shutil
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

DLC = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/DLC-PicturePackage/Others"
A = "all_dump"
D = "death_variants"
BUILD = "build"
SIZES = [24, 32, 48, 64, 96]
THEME = os.path.expanduser("~/.icons/Tlipoca")

font_path = "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"
if not os.path.exists(font_path):
    font_path = "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"


def load(path):
    img = Image.open(path).convert("RGBA")
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox) if bbox else img


def fit_h(img, h):
    w = max(1, round(img.width * h / img.height))
    return img.resize((w, h), Image.LANCZOS)


def fit_w(img, w):
    h = max(1, round(img.height * w / img.width))
    return img.resize((w, h), Image.LANCZOS)


def rot(img, deg):
    r = img.rotate(deg, expand=True, resample=Image.BICUBIC)
    bbox = r.getchannel("A").getbbox()
    return r.crop(bbox) if bbox else r


def canvas(img, size):
    """放进 size x size 方画布居中（单次重采样，避免双重缩放损失）。"""
    c = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    r = min(size / img.width, size / img.height)
    s = img.resize((max(1, round(img.width * r)), max(1, round(img.height * r))), Image.LANCZOS)
    c.paste(s, ((size - s.width) // 2, (size - s.height) // 2), s)
    return c


# ---------- 素材 ----------
S_1043 = load(f"{A}/spr_0925_1043.png")          # 持镰刀全身
S_1042 = load(f"{A}/spr_0699_1042.png")          # 全身（=1040）
S_2106_2 = load(f"{A}/spr_0695_2106_2.png")      # 立绘差分2
GBASE = load(f"{A}/spr_1341_2106.png")           # 立绘主帧
SCYTHE = load(f"{D}/Scythe_Spr.png")             # 镰刀
SHOWCAT = load(f"{DLC}/Show My Cat.png")
G3 = load(f"{A}/spr_1506_2106_3.png")
G5 = load(f"{A}/spr_0973_2106_5.png")
G6 = load(f"{A}/spr_1072_2106_6.png")
G7 = load(f"{A}/spr_0926_2106_7.png")
G8 = load(f"{A}/spr_1083_2106_8.png")
G9 = load(f"{A}/spr_1196_2106_9.png")
G10 = load(f"{A}/spr_1140_2106_10.png")
G11 = load(f"{A}/spr_1143_2106_11.png")
G12 = load(f"{A}/spr_1537_2106_12.png")
G13 = load(f"{A}/spr_0824_2106_13.png")
G14 = load(f"{A}/spr_0576_2106_14.png")
G15 = load(f"{A}/spr_0314_2106_15.png")
G16 = load(f"{A}/spr_1065_2106_16.png")
G4 = load(f"{A}/spr_1282_2106_4.png")
G17 = load(f"{A}/spr_1098_2106_17.png")
G18 = load(f"{A}/spr_0677_2106_18.png")
G19 = load(f"{A}/spr_0956_2106_19.png")


def banned(img):
    """头像 + 禁止圈斜杠。"""
    c = img.copy()
    d = ImageDraw.Draw(c)
    w, h = c.size
    d.ellipse([w*0.08, h*0.08, w*0.92, h*0.92], outline=(220, 40, 40, 255), width=max(3, w // 14))
    d.line([w*0.2, h*0.8, w*0.8, h*0.2], fill=(220, 40, 40, 255), width=max(3, w // 14))
    return c


def with_mark(img, text, color, anchor="rb", fsize=26):
    """右下/右上角画符号。"""
    c = img.copy()
    d = ImageDraw.Draw(c)
    f = ImageFont.truetype(font_path, fsize)
    x = c.width - 4 if "r" in anchor else 4
    y = c.height - 4 if "b" in anchor else 4
    ax = "r" if "r" in anchor else "l"
    ay = "b" if "b" in anchor else "t"
    d.text((x + 2, y + 2), text, font=f, fill=(0, 0, 0, 200), anchor=f"{ax}{ay}")
    d.text((x, y), text, font=f, fill=color, anchor=f"{ax}{ay}")
    return c


def outline(img, frac=1 / 14):
    """白色外描边（alpha 膨胀-本体=外环），深色场景镰刀可见。核按短边比例，最终 48px≈2px 白边。"""
    r = max(3, int(min(img.size) * frac) | 1)
    a = img.getchannel("A")
    ring = ImageChops.subtract(a.filter(ImageFilter.MaxFilter(r)), a)
    white = Image.new("RGBA", img.size, (255, 255, 255, 255))
    white.putalpha(ring)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(white)
    out.alpha_composite(img)
    return out


def with_tip(person, deg, corner="nw", frac=0.30):
    """人物 + 画布角落缩小镰刀尖（重叠式，贴角）。corner: nw/ne/sw/se/n/s/e/w
    尖尺寸按 高*frac 与 宽*frac 两者较小者约束，窄图不会比例失衡。"""
    c = person.copy()
    by_h = fit_h(SCYTHE, max(8, int(c.height * frac)))
    by_w = fit_w(SCYTHE, max(8, int(c.width * frac)))
    tip = rot(by_h if by_h.width <= by_w.width else by_w, deg)
    pos = {"nw": (0, 0), "ne": (c.width - tip.width, 0),
           "sw": (0, c.height - tip.height), "se": (c.width - tip.width, c.height - tip.height),
           "n": ((c.width - tip.width) // 2, 0), "s": ((c.width - tip.width) // 2, c.height - tip.height),
           "w": (0, (c.height - tip.height) // 2), "e": (c.width - tip.width, (c.height - tip.height) // 2)}[corner]
    c.alpha_composite(outline(tip), pos)
    return c


def with_cross(person):
    """人物缩小居中，四边短线只画在留白处（不穿身）。"""
    w, h = person.size
    small = fit_h(fit_w(person.copy(), int(w * 0.60)), int(h * 0.60))
    c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    c.paste(small, ((w - small.width) // 2, (h - small.height) // 2), small)
    d = ImageDraw.Draw(c)
    m, ln, wd = w // 2, int(w * 0.15), max(2, w // 16)
    d.line([(m, 0), (m, ln)], fill=(255, 255, 255, 230), width=wd)
    d.line([(m, h - ln), (m, h)], fill=(255, 255, 255, 230), width=wd)
    d.line([(0, h // 2), (ln, h // 2)], fill=(255, 255, 255, 230), width=wd)
    d.line([(w - ln, h // 2), (w, h // 2)], fill=(255, 255, 255, 230), width=wd)
    return c


# ---------- 角色：(角色名, [帧素材], 模式, hotspot) ----------
# mode: full=fit_h 整幅 | box=方形画布居中 | 变体在 variants 里
def T(person):
    """统一左上独立竖镰尖（全体角色设计语言，不压人物）。"""
    return with_tip(person, 0, "nw", 0.30)


ROLES = {
    "watch":       {"frames": [T(G7), T(G8)], "mode": "full", "hot": (0.5, 0.5), "delay": 300},
    "hand2":       {"frames": [T(G5), T(G6)], "mode": "full", "hot": "auto", "delay": 400},
    "grabbing":    {"frames": [T(SHOWCAT)], "mode": "full", "hot": "auto"},
    "hand":        {"frames": [T(G3)], "mode": "full", "hot": "auto"},
    "move":        {"frames": [T(G9)], "mode": "full", "hot": (0.5, 0.5)},
    "help":        {"frames": [T(with_mark(GBASE.copy(), "?", (255, 220, 60, 255), "rt", 400))],
                    "mode": "full", "hot": "auto"},
    "crosshair":   {"frames": [T(with_cross(G15))], "mode": "full", "hot": (0.5, 0.5)},
    "crossed_circle": {"frames": [T(banned(G16))], "mode": "full", "hot": (0.5, 0.5)},
    "plus":        {"frames": [T(with_mark(G14.copy(), "+", (80, 220, 120, 255), "rb", 400))],
                    "mode": "full", "hot": "auto"},
    # resize 8 向：立绘全身帧 + 角落小镰刀指方向；无 nw 尖的再叠 T() 左上小尖标鼠标尖
    "sb_v_double_arrow":  {"frames": [T(with_tip(with_tip(G10.copy(), 0, "n"), 180, "s"))],
                           "mode": "full", "hot": (0.5, 0.08)},
    "sb_h_double_arrow":  {"frames": [T(with_tip(with_tip(G11.copy(), -90, "w"), 90, "e"))],
                           "mode": "full", "hot": (0.08, 0.5)},
    "nwse-resize": {"frames": [with_tip(with_tip(G12.copy(), -45, "nw"), 135, "se")],
                    "mode": "full", "hot": (0.1, 0.1)},
    "nesw-resize": {"frames": [T(with_tip(with_tip(G13.copy(), 45, "ne"), -135, "sw"))],
                    "mode": "full", "hot": (0.9, 0.1)},
    "top_left_corner":     {"frames": [with_tip(G10.copy(), 0, "nw")], "mode": "full", "hot": (0.1, 0.1)},
    "top_right_corner":    {"frames": [with_tip(G11.copy(), 0, "ne")], "mode": "full", "hot": (0.9, 0.1)},
    "bottom_left_corner":  {"frames": [with_tip(G12.copy(), 0, "sw")], "mode": "full", "hot": (0.1, 0.9)},
    "bottom_right_corner": {"frames": [with_tip(G13.copy(), 0, "se")], "mode": "full", "hot": (0.9, 0.9)},
    "left_ptr_watch": {"frames": [T(g) for g in (G17, G18, G19)], "mode": "full", "hot": (0.5, 0.5), "delay": 450},
}

# 变体角色（预览给用户挑）：人物 + 左上小镰刀尖
VARIANTS = {
    "left_ptr": [with_tip(S_1042.copy(), 0, "nw", 0.30),               # A 无镰全身（用户目标服装，门面首选）
                 with_tip(S_1043.copy(), 0, "nw", 0.26)],               # B 持镰全身
    "xterm": [T(S_2106_2), T(G4)],                                       # A 立绘竖条 / B 立绘#4，热点=左上镰刀尖端
}
VARIANT_MODE = {"left_ptr": "full", "xterm": "full"}
VARIANT_HOT = {"left_ptr": "auto", "xterm": "auto"}


def render_frames(frames, mode, size):
    # xcursorgen 要求 PNG 实际尺寸=声明 size，全部帧统一进方画布
    return [canvas(f, size) for f in frames]


def tip_hot(im):
    """左上镰刀真实尖端 = alpha≥150 的最顶行最左点（视觉落点，含 vB 大镰/贴纸差异）。"""
    a = im.getchannel("A")
    w, h = im.size
    for y in range(h):
        for x in range(w):
            if a.getpixel((x, y)) >= 150:
                return x, y
    return 1, 1


def build_role(name, frames, mode, hot, size_list, delay=None, tag=""):
    d = os.path.join(BUILD, "png", name + tag)
    os.makedirs(d, exist_ok=True)
    lines = []
    for size in size_list:
        imgs = render_frames(frames, mode, size)
        for i, im in enumerate(imgs):
            fn = f"{d}/{size}_{i}.png"
            im.save(fn)
            if hot == "auto":
                hx, hy = tip_hot(im)
            else:
                hx = min(int(im.width * hot[0]), im.width - 1)
                hy = min(int(im.height * hot[1]), im.height - 1)
            delay_s = f" {delay}" if delay and len(imgs) > 1 else ""
            lines.append(f"{max(im.width, im.height)} {hx} {hy} png/{name}{tag}/{size}_{i}.png{delay_s}")
    cfg = f"{d}.conf"
    with open(cfg, "w") as f:
        f.write("\n".join(lines) + "\n")
    out = os.path.join(BUILD, "cur", name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["xcursorgen", "-p", BUILD, cfg, out], check=True)
    return out


ALIAS = {
    "default": "left_ptr",
    "pointer": "hand2", "pointing_hand": "hand2",
    "text": "xterm",
    "wait": "watch",
    "cross": "crosshair",
    "forbidden": "crossed_circle",
    "x-cursor": "left_ptr", "arrow": "left_ptr",
    "closedhand": "grabbing", "openhand": "hand",
    "dnd-move": "grabbing", "dnd-copy": "plus", "dnd-link": "hand2",
    "dnd-none": "left_ptr", "dnd-ask": "help",
    "grab": "hand",
    "move": "move",
    "top_side": "sb_v_double_arrow", "bottom_side": "sb_v_double_arrow",
    "left_side": "sb_h_double_arrow", "right_side": "sb_h_double_arrow",
    "n-resize": "sb_v_double_arrow", "s-resize": "sb_v_double_arrow",
    "e-resize": "sb_h_double_arrow", "w-resize": "sb_h_double_arrow",
    "fleur": "move", "all-scroll": "move",
    "col-resize": "sb_h_double_arrow", "row-resize": "sb_v_double_arrow",
    "size_hor": "sb_h_double_arrow", "size_ver": "sb_v_double_arrow",
    "size_fdiag": "nwse-resize", "size_bdiag": "nesw-resize",
    "size_all": "move",
    "question_arrow": "help",
    "h_double_arrow": "sb_h_double_arrow", "v_double_arrow": "sb_v_double_arrow",
    "sb_diagonal_double_arrow": "nwse-resize",
    "half-busy": "left_ptr_watch",
}


def main():
    if os.path.exists(BUILD):
        shutil.rmtree(BUILD)
    os.makedirs(BUILD)

    made = {}
    for name, spec in ROLES.items():
        made[name] = build_role(name, spec["frames"], spec["mode"], spec["hot"],
                                SIZES, spec.get("delay"))
        print("built", name)
    for name, frames in VARIANTS.items():
        for i, f in enumerate(frames):
            tag = "_vA" if i == 0 else "_vB"
            made[name + tag] = build_role(name + tag, [f], VARIANT_MODE[name],
                                          VARIANT_HOT[name], SIZES)
        print("built", name, "variants")

    # left_ptr / xterm 先用 A 变体
    shutil.copy(made["left_ptr_vA"], os.path.join(BUILD, "cur", "left_ptr"))
    shutil.copy(made["xterm_vA"], os.path.join(BUILD, "cur", "xterm"))

    # 安装
    cur_dir = os.path.join(THEME, "cursors")
    if os.path.exists(THEME):
        shutil.rmtree(THEME)
    os.makedirs(cur_dir)
    for f in os.listdir(os.path.join(BUILD, "cur")):
        shutil.copy(os.path.join(BUILD, "cur", f), cur_dir)
    for alias, target in ALIAS.items():
        link = os.path.join(cur_dir, alias)
        if os.path.exists(link):
            os.remove(link)
        os.symlink(target, link)
    with open(os.path.join(THEME, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=Tlipoca\nComment=Yog-Sothoth's Yard / Tlipoca\n")
    print("installed to", THEME, "- roles:", len(os.listdir(cur_dir)))


if __name__ == "__main__":
    main()
