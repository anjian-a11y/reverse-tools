"""导出 death 换装系 + Scythe + Cursor。"""
import os
import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OUT = os.path.expanduser("~/lrn/cursor_work/death_variants")
os.makedirs(OUT, exist_ok=True)

WANT = {"death", "deathB", "deathC", "deathD", "Scythe", "Cursor"}
env = UnityPy.load(os.path.join(DATA, "resources.assets"))
for obj in env.objects:
    if obj.type.name not in ("Sprite", "Texture2D"):
        continue
    d = obj.read()
    if d.m_Name in WANT:
        d.image.save(f"{OUT}/{d.m_Name}_{obj.type.name[:3]}.png")
        print(d.m_Name, obj.type.name, d.image.size)
