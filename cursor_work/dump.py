"""导出 2106 组（特莉波卡）全部差分帧。"""
import os
import UnityPy

DATA = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/Yog-Sothoth's Yard_Data"
OUT = os.path.expanduser("~/lrn/cursor_work/g2106")
os.makedirs(OUT, exist_ok=True)

env = UnityPy.load(os.path.join(DATA, "resources.assets"))
n = 0
for obj in env.objects:
    if obj.type.name != "Sprite":
        continue
    d = obj.read()
    name = d.m_Name
    if name.split("_")[0] == "2106":
        d.image.save(f"{OUT}/{name}.png")
        n += 1
        print(name, d.image.size)
print("total", n)
