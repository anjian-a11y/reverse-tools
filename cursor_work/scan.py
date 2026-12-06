"""扫描 Yog-Sothoth's Yard 资源包，列 Texture2D/Sprite 名字+尺寸，找特莉波卡立绘。"""
import sys, os
import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
TARGETS = ["resources.assets", "sharedassets0.assets"]
SA = os.path.join(DATA, "StreamingAssets")

pat = sys.argv[1].lower() if len(sys.argv) > 1 else ""   # 名字过滤子串

files = [os.path.join(DATA, f) for f in TARGETS]
for root, _, fs in os.walk(SA):
    for f in fs:
        files.append(os.path.join(root, f))

for path in files:
    try:
        env = UnityPy.load(path)
    except Exception as e:
        print(f"# skip {os.path.basename(path)}: {e}")
        continue
    n_tex = n_spr = 0
    for obj in env.objects:
        try:
            if obj.type.name == "Texture2D":
                d = obj.read()
                if pat and pat not in d.m_Name.lower():
                    continue
                w, h = d.m_Width, d.m_Height
                if w * h >= 200 * 200:   # 只看有点分辨率的
                    print(f"TEX  {w}x{h}  {d.m_Name}  [{os.path.basename(path)}]")
                n_tex += 1
            elif obj.type.name == "Sprite":
                d = obj.read()
                if pat and pat not in d.m_Name.lower():
                    continue
                r = d.m_Rect
                if r.width * r.height >= 200 * 200:
                    print(f"SPR  {int(r.width)}x{int(r.height)}  {d.m_Name}  [{os.path.basename(path)}]")
                n_spr += 1
        except Exception:
            pass
    if n_tex or n_spr:
        print(f"# {os.path.basename(path)}: {n_tex} tex {n_spr} spr", flush=True)
