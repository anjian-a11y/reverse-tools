"""扫 sharedassets0.assets 的 Sprite/Texture2D 清单。"""
import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
env = UnityPy.load(f"{DATA}/sharedassets0.assets")
n = 0
for obj in env.objects:
    if obj.type.name not in ("Sprite", "Texture2D"):
        continue
    d = obj.read()
    size = getattr(getattr(d, "m_Rect", None), "width", None)
    w = int(d.m_Rect.width) if hasattr(d, "m_Rect") and d.m_Rect else 0
    h = int(d.m_Rect.height) if hasattr(d, "m_Rect") and d.m_Rect else 0
    if obj.type.name == "Texture2D":
        w, h = d.m_Width, d.m_Height
    print(obj.type.name[:3].upper(), f"{w}x{h}", d.m_Name)
    n += 1
print("total", n, file=__import__("sys").stderr)
