"""safebooru tlipoca 同人图批量下载：排除游戏本体 CG（file://）与 Steam 截图源。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "community_art", "imgs")
os.makedirs(OUT, exist_ok=True)

posts = json.load(open(os.path.join(HERE, "community_art", "safe.json")))
meta = []
jobs = []
for p in posts:
    src = p.get("source", "") or ""
    if src.startswith("file://") or "steamstatic.com" in src or "store.steampowered" in src:
        continue
    ext = p["file_url"].rsplit(".", 1)[-1]
    name = f"{p['id']}_{p.get('image') or ('img.' + ext)}"
    dst = os.path.join(OUT, name)
    if not os.path.exists(dst):
        jobs.append((p["file_url"], dst))
    meta.append({"file": name, "id": p["id"], "source": src,
                 "w": p.get("width"), "h": p.get("height")})

json.dump(meta, open(os.path.join(HERE, "community_art", "meta.json"), "w"),
          ensure_ascii=False, indent=1)
print(f"{len(meta)} 张收录, {len(jobs)} 待下载")

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
for i, (url, dst) in enumerate(jobs, 1):
    r = subprocess.run(["curl", "-sL", "--max-time", "60", "-A", UA, url, "-o", dst],
                       capture_output=True)
    ok = os.path.exists(dst) and os.path.getsize(dst) > 1000
    if i % 10 == 0 or not ok:
        print(f"[{i}/{len(jobs)}] {'OK' if ok else 'FAIL'} {os.path.basename(dst)}", flush=True)
print("done:", len([f for f in os.listdir(OUT) if os.path.getsize(os.path.join(OUT, f)) > 1000]), "张")
