"""把 Tlipoca 产物复制到桌面素材集 + D 盘交流夹（沙箱外目标，脚本内操作）。"""
import os
import shutil
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
DLC = "~/.steam/steam/steamapps/common/Yog-Sothoth's Yard/DLC-PicturePackage/Others"
B = os.path.expanduser("~/Desktop/Tlipoca素材集")
CHAT = "/run/media/anjian/软件/windows&linux_chat/Tlipoca光标Windows版"

for sub in ("01_核心素材", "02_立绘差分2106", "03_死神变体", "04_整合指认图"):
    os.makedirs(os.path.join(B, sub), exist_ok=True)


def cp(src, dst):
    shutil.copy2(src, dst)


# 01 核心
for f in ["all_dump/spr_0699_1042.png", "all_dump/spr_0925_1043.png",
          "all_dump/spr_1341_2106.png", "all_dump/spr_0695_2106_2.png",
          f"{DLC}/Show My Cat.png", "death_variants/Scythe_Spr.png"]:
    cp(os.path.join(HERE, f), os.path.join(B, "01_核心素材", os.path.basename(f)))

# 02 立绘差分 3-19 + 目标服装全身立绘 1042/1043
for f in sorted(glob.glob(os.path.join(HERE, "all_dump/spr_*_2106_*.png"))):
    n = int(f.rsplit("_", 1)[1].split(".")[0])
    if 3 <= n <= 19:
        cp(f, os.path.join(B, "02_立绘差分2106", os.path.basename(f)))
for f in ["all_dump/spr_0699_1042.png", "all_dump/spr_0925_1043.png"]:
    cp(os.path.join(HERE, f), os.path.join(B, "02_立绘差分2106", os.path.basename(f)))

# 03 死神变体全套
for f in glob.glob(os.path.join(HERE, "death_variants/*.png")):
    cp(f, os.path.join(B, "03_死神变体", os.path.basename(f)))

# 04 整合指认图（根目录所有 png，去诊断小图）
for f in glob.glob(os.path.join(HERE, "*.png")):
    if not os.path.basename(f).startswith("diag_"):
        cp(f, os.path.join(B, "04_整合指认图", os.path.basename(f)))

# D 盘 Windows 包
os.makedirs(CHAT, exist_ok=True)
for f in glob.glob(os.path.join(HERE, "win_out/Tlipoca-Win/*")):
    cp(f, os.path.join(CHAT, os.path.basename(f)))

# D 盘素材集同构副本（桌面 Tlipoca素材集 整树）
BD = os.path.join(os.path.dirname(CHAT), "Tlipoca素材集")
shutil.copytree(B, BD, dirs_exist_ok=True)

for sub in ("01_核心素材", "02_立绘差分2106", "03_死神变体", "04_整合指认图"):
    n = len(os.listdir(os.path.join(B, sub)))
    print(f"Desktop/{sub}: {n} 张")
print(f"D盘交流夹: {len(os.listdir(CHAT))} 个文件")
print(f"D盘素材集: {sum(len(os.listdir(os.path.join(BD, d))) for d in os.listdir(BD) if os.path.isdir(os.path.join(BD, d)))} 张 + 索引.md")
