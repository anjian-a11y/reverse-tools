"""从 build/png 的 48px 帧生成 Windows .cur/.ani 光标包 + install.inf。"""
import os
import struct
from PIL import Image

SRC = "build/png"
OUT = "win_out/Tlipoca-Win"
SZ = 48

# 热点比例（与 build_theme.py ROLES/VARIANTS 一致）
HOT = {
    "left_ptr_vA": (0.06, 0.04), "left_ptr_vB": (0.06, 0.04),
    "xterm_vA": (0.06, 0.04), "xterm_vB": (0.06, 0.04),
    "hand2": (0.06, 0.05), "hand": (0.06, 0.05), "grabbing": (0.06, 0.05),
    "help": (0.06, 0.05), "plus": (0.06, 0.05),
    "move": (0.5, 0.5), "watch": (0.5, 0.5), "left_ptr_watch": (0.5, 0.5),
    "crosshair": (0.5, 0.5), "crossed_circle": (0.5, 0.5),
    "sb_v_double_arrow": (0.5, 0.08), "sb_h_double_arrow": (0.08, 0.5),
    "nwse-resize": (0.1, 0.1), "nesw-resize": (0.9, 0.1),
}

# (win名, role目录, 帧数, 每帧ms)  帧数=1 → .cur，>1 → .ani
WINMAP = [
    ("Arrow", "left_ptr_vA", 1, 0),
    ("Help", "help", 1, 0),
    ("AppStarting", "left_ptr_watch", 3, 450),
    ("Wait", "watch", 2, 300),
    ("NWPen", "grabbing", 1, 0),
    ("No", "crossed_circle", 1, 0),
    ("SizeNS", "sb_v_double_arrow", 1, 0),
    ("SizeWE", "sb_h_double_arrow", 1, 0),
    ("SizeNWSE", "nwse-resize", 1, 0),
    ("SizeNESW", "nesw-resize", 1, 0),
    ("SizeAll", "move", 1, 0),
    ("UpArrow", "plus", 1, 0),
    ("Hand", "hand", 1, 0),
    ("Person", "grabbing", 1, 0),
    ("Pin", "crosshair", 1, 0),
    ("Crosshair", "crosshair", 1, 0),
    ("Handwriting", "hand", 1, 0),
    ("Link Select", "hand2", 2, 400),
    ("Text Select", "xterm_vA", 1, 0),
    ("IBeam", "xterm_vA", 1, 0),
]


# 左上镰刀家族走自动尖端检测（与 build_theme.py tip_hot 同逻辑），其余居中语义保留比例
AUTO = {"left_ptr_vA", "left_ptr_vB", "xterm_vA", "xterm_vB",
        "hand2", "hand", "grabbing", "help", "plus"}


def tip_hot(im):
    a = im.getchannel("A")
    w, h = im.size
    for y in range(h):
        for x in range(w):
            if a.getpixel((x, y)) >= 150:
                return x, y
    return 1, 1


def make_cur(png_path):
    im = Image.open(png_path).convert("RGBA")
    w, h = im.size
    assert (w, h) == (SZ, SZ), f"{png_path} 非 {SZ}px"
    role = os.path.basename(os.path.dirname(png_path))
    if role in AUTO:
        xhot, yhot = tip_hot(im)
    else:
        fx, fy = HOT[role]
        xhot, yhot = min(int(w * fx), w - 1), min(int(h * fy), h - 1)
    px = im.load()
    xor = bytearray()
    for y in range(h - 1, -1, -1):          # bottom-up BGRA
        for x in range(w):
            r, g, b, a = px[x, y]
            xor += bytes((b, g, r, a))
    mrow = (w + 7) // 8
    mpad = (mrow + 3) // 4 * 4
    andmask = bytes(mpad) * h               # 32bpp 全 0
    data = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(andmask), 0, 0, 1, 32)
    data += bytes(xor) + andmask
    entry = struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, xhot, yhot, len(data), 22)
    return struct.pack("<HHH", 0, 2, 1) + entry + data


def chunk(tag, payload):
    return tag + struct.pack("<I", len(payload)) + payload + (b"\0" if len(payload) & 1 else b"")


def make_ani(frame_pngs, delay_ms):
    curs = [make_cur(p) for p in frame_pngs]
    n = len(curs)
    anih = struct.pack("<9I", 36, n, n, SZ, SZ, max(1, round(delay_ms * 60 / 1000)), 32, 1, 1)
    rate = b"".join(struct.pack("<I", delay_ms) for _ in range(n))
    fram = b"".join(chunk(b"icon", c) for c in curs)
    body = chunk(b"anih", anih) + chunk(b"rate", rate) + chunk(b"LIST", b"fram" + fram)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"ACON" + body


INF = """[Version]
signature="$CHICAGO$"

[DefaultInstall]
CopyFiles = Scheme.Cur
AddReg    = Scheme.Reg

[DestinationDirs]
Scheme.Cur = 10,"%CUR_DIR%"

[Scheme.Cur]
{files}

[Scheme.Reg]
HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",,"{scheme}"

[Strings]
CUR_DIR     = "Cursors\\Tlipoca"
SCHEME_NAME = "Tlipoca 死神特莉波卡"
"""

SCHEME_ORDER = ["Arrow", "Help", "AppStarting", "Wait", "NWPen", "No",
                "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll",
                "UpArrow", "Hand", "Person", "Pin"]


def main():
    os.makedirs(OUT, exist_ok=True)
    files = []
    name2file = {}
    for win, role, n, ms in WINMAP:
        fn = win.lower().replace(" ", "") + (".ani" if n > 1 else ".cur")
        pngs = [f"{SRC}/{role}/48_{i}.png" for i in range(n)]
        blob = make_ani(pngs, ms) if n > 1 else make_cur(pngs[0])
        with open(os.path.join(OUT, fn), "wb") as f:
            f.write(blob)
        files.append(fn)
        name2file[win] = fn
        print(f"{fn:18s} <- {role} x{n}  {os.path.getsize(os.path.join(OUT, fn))}B")
    scheme = ",".join(f"%10%\\%CUR_DIR%\\{name2file[w]}" for w in SCHEME_ORDER)
    with open(os.path.join(OUT, "install.inf"), "w", encoding="utf-16") as f:
        f.write(INF.format(files="\r\n".join(files), scheme=scheme))
    print(f"OK -> {OUT} ({len(files)} cursors + install.inf)")


if __name__ == "__main__":
    main()
