"""特莉波卡 anima 家泳装分支批生成（v2.0 官方泳装 trainedWords）。

tpolika(swimsuit), official alternate hairstyle, two side up（官方换发型）
+ 保留发饰/脸部记号维持角色辨识度 + 黑白泳装（v1.0 泳装样式描述）
两 LoRA（V5-step1500 官方 v2.0 / tpolikaV2anima 同血统存档）× 4 seed = 8 图，4x2 网格。
"""
import json, os, time, urllib.request

COMFY = "http://127.0.0.1:8188"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lora_compare", time.strftime("%m%d_%H%M"))
os.makedirs(OUT, exist_ok=True)

Q = "masterpiece, best quality, very aesthetic, absurdres, "
POS = (Q + "1girl, solo, red eyes, white hair, very long hair, two side up, "
       "hair between eyes, upper body, looking at viewer, simple background, "
       "tpolika, tpolika(swimsuit), official alternate hairstyle, facial mark, "
       "thin black serrated hairband, hair flower with red gemstone, "
       "black and white swimsuit")
NEG = ("lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, "
       "cropped, worst quality, low quality, jpeg artifacts, signature, watermark, blurry")

LORAS = ["tlipokaV5-step1500.safetensors", "tpolikaV2anima.safetensors"]
SEEDS = [42, 137, 271, 999]


def api(path, data=None):
    req = urllib.request.Request(COMFY + path, json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def wait_server(timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            api("/system_stats")
            return True
        except Exception:
            time.sleep(3)
    return False


def build_wf(lora_file, seed):
    g = {}
    g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": "anima-aesthetic-v1.1.safetensors",
                                                     "weight_dtype": "default"}}
    g["9"] = {"class_type": "CLIPLoader",
              "inputs": {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion"}}
    g["10"] = {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae_pruned_fp8.safetensors"}}
    g["2"] = {"class_type": "LoraLoader",
              "inputs": {"lora_name": lora_file, "strength_model": 0.8, "strength_clip": 0.8,
                         "model": ["1", 0], "clip": ["9", 0]}}
    g["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": POS, "clip": ["2", 1]}}
    g["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["2", 1]}}
    g["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}}
    g["6"] = {"class_type": "KSampler",
              "inputs": {"model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0],
                         "latent_image": ["5", 0], "seed": seed, "steps": 25, "cfg": 4.0,
                         "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    g["7"] = {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["10", 0]}}
    g["8"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "swim", "images": ["7", 0]}}
    return g


def main():
    assert wait_server(), "comfyui server 未起来"
    jobs = [(lf.split("-")[0].replace("tlipoka", "V5").replace("tpolika", "V2"), lf, s)
            for lf in LORAS for s in SEEDS]
    pids = {}
    for name, lf, seed in jobs:
        r = api("/prompt", {"prompt": build_wf(lf, seed)})
        pids[r["prompt_id"]] = f"{name}-s{seed}"
        print("queued", name, seed)
    results = {}
    while len(results) < len(jobs):
        time.sleep(5)
        hist = json.loads(urllib.request.urlopen(COMFY + "/history", timeout=60).read())
        for pid, name in pids.items():
            if pid in results or pid not in hist:
                continue
            for node in hist[pid].get("outputs", {}).values():
                for im in node.get("images", []):
                    blob = urllib.request.urlopen(
                        f"{COMFY}/view?filename={im['filename']}&subfolder={im['subfolder']}&type=output",
                        timeout=60).read()
                    path = os.path.join(OUT, f"{name}.png")
                    open(path, "wb").write(blob)
                    results[pid] = name
                    print("saved", path)
    from PIL import Image, ImageDraw, ImageFont
    TH, PAD, LBL = 448, 10, 30
    cols, rows = 4, 2
    W = cols * TH + (cols + 1) * PAD
    H = rows * (TH + LBL) + (rows + 1) * PAD
    grid = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(grid)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    for i, (name, *_) in enumerate(jobs):
        im = Image.open(os.path.join(OUT, f"{name}.png")).convert("RGB")
        im.thumbnail((TH, TH))
        r, c = divmod(i, cols)
        x = PAD + c * (TH + PAD)
        y = PAD + r * (TH + LBL + PAD)
        d.text((x + TH // 2, y + LBL // 2), name, font=font, fill=(230, 230, 235), anchor="mm")
        grid.paste(im, (x + (TH - im.width) // 2, y + LBL))
    gp = os.path.join(OUT, "swim_grid.png")
    grid.save(gp)
    print("GRID:", gp)


if __name__ == "__main__":
    main()
