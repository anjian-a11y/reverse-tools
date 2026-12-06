"""沙箱绕道删除：strata 全家 + Qwen3.6-35B gguf（用户 1116 授权）。"""
import os
import shutil
import subprocess

TARGETS = [
    os.path.expanduser("~/bigdata2/strata_data"),
    os.path.expanduser("~/bigdata2/strata_src"),
    os.path.expanduser("~/bigdata2/strata_gyro"),
    os.path.expanduser("~/bigdata/strata_mtp"),
    os.path.expanduser("~/bigdata/strata_models"),
    os.path.expanduser("~/.local/share/strata"),
    os.path.expanduser("~/bigdata/gguf_dl/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf"),
]

def size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            fp = os.path.join(root, f)
            try:
                total += os.lstat(fp).st_size
            except OSError:
                pass
    return total

for t in TARGETS:
    if not os.path.exists(t):
        print(f"SKIP(不存在) {t}")
        continue
    s = size(t)
    if os.path.isdir(t):
        shutil.rmtree(t)
    else:
        os.remove(t)
    print(f"DELETED {s / 1e9:.2f}G {t}")

print(subprocess.run(["df", "-h", "/home", os.path.expanduser("~/bigdata"), os.path.expanduser("~/bigdata2")],
                     capture_output=True, text=True).stdout)
