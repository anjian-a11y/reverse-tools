"""特莉波卡五家 LoRA 泳装横评：每家一张（seed 42），1x5 网格。

有官方泳装词：maikazi（white swimsuit/frilled bikini）、anima 两件（tpolika(swimsuit)）
无官方泳装词：IL、4in1 —— 通用泳装 tag 引导，标签注明（测各家泛化）
"""
import json, os, time, urllib.request

COMFY = "http://127.0.0.1:8188"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lora_compare", time.strftime("%m%d_%H%M"))
os.makedirs(OUT, exist_ok=True)

Q = "masterpiece, best quality, very aesthetic, absurdres, "
CORE = ("1girl, solo, red eyes, white hair, very long hair, hair between eyes, "
        "upper body, looking at viewer, simple background")

POS_BY = {
    "maikazi-eps": Q + CORE + ", teliboka, mole under eye, low twintails, "
                    "white swimsuit, frilled bikini, white hairband",
    "IL-eps": Q + CORE + ", (single facial mark:1.1), hair ornament, hair flower, black flower, "
              "white swimsuit, frilled bikini",  # 无官方泳装词，通用引导
    "4in1-eps": Q + CORE + ", Tebolika, Tebolika-Gothic, facial mark, hair flower, "
                "black and white swimsuit",  # 无官方泳装词，通用引导
    "V5-anima": Q + CORE + ", tpolika, tpolika(swimsuit), official alternate hairstyle, "
                "two side up, facial mark, thin black serrated hairband, hair flower with red gemstone, "
                "black and white swimsuit",
    "V2anima-anima": Q + CORE + ", tpolika, tpolika(swimsuit), official alternate hairstyle, "
                     "two side up, facial mark, thin black serrated hairband, hair flower with red gemstone, "
                     "black and white swimsuit",
}
NEG = ("lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, "
       "cropped, worst quality, low quality, jpeg artifacts, signature, watermark, blurry")

VARIANTS = [
    # (name, line, lora_file)
    ("maikazi-eps", "eps", "teliboka-noob-e05.safetensors"),
    ("IL-eps", "eps", "teliboka-il.safetensors"),
    ("4in1-eps", "eps", "yog-noobai-4in1.safetensors"),
    ("V5-anima", "anima", "tlipokaV5-step1500.safetensors"),
    ("V2anima-anima", "anima", "tpolikaV2anima.safetensors"),
]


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


def build_wf(name, line, lora_file):
    anima = line == "anima"
    g = {}
    if anima:
        g["1"] = {"class_type": "UNETLoader",
                  "inputs": {"unet_name": "anima-aesthetic-v1.1.safetensors", "weight_dtype": "default"}}
        g["20"] = {"class_type": "CLIPLoader",
                   "inputs": {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion"}}
        g["21"] = {"class_type": "VAELoader",
                   "inputs": {"vae_name": "qwen_image_vae_pruned_fp8.safetensors"}}
        model, clip, vae = ["1", 0], ["20", 0], ["21", 0]
        steps, cfg, sampler, sched = 25, 4.0, "euler", "simple"
    else:
        g["1"] = {"class_type": "CheckpointLoaderSimple",
                  "inputs": {"ckpt_name": "NoobAI-XL-v1.1.safetensors"}}
        model, clip, vae = ["1", 0], ["1", 1], ["1", 2]
        steps, cfg, sampler, sched = 25, 6.0, "dpmpp_2m", "karras"
    g["2"] = {"class_type": "LoraLoader",
              "inputs": {"lora_name": lora_file, "strength_model": 0.8, "strength_clip": 0.8,
                         "model": model, "clip": clip}}
    g["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": POS_BY[name], "clip": ["2", 1]}}
    g["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["2", 1]}}
    g["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}}
    g["6"] = {"class_type": "KSampler",
              "inputs": {"model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0],
                         "latent_image": ["5", 0], "seed": 42, "steps": steps, "cfg": cfg,
                         "sampler_name": sampler, "scheduler": sched, "denoise": 1.0}}
    g["7"] = {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": vae}}
    g["8"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "swim5", "images": ["7", 0]}}
    return g


def main():
    assert wait_server(), "comfyui server 未起来"
    pids = {}
    for name, line, lf in VARIANTS:
        r = api("/prompt", {"prompt": build_wf(name, line, lf)})
        pids[r["prompt_id"]] = name
        print("queued", name, flush=True)
    got = {}
    while len(got) < len(VARIANTS):
        time.sleep(5)
        hist = json.loads(urllib.request.urlopen(COMFY + "/history", timeout=60).read())
        for pid, name in pids.items():
            if name in got or pid not in hist:
                continue
            for node in hist[pid].get("outputs", {}).values():
                for im in node.get("images", []):
                    path = os.path.join(OUT, f"{name}.png")
                    open(path, "wb").write(urllib.request.urlopen(
                        f"{COMFY}/view?filename={im['filename']}&subfolder={im['subfolder']}&type=output",
                        timeout=60).read())
                    got[name] = path
                    print("saved", path, flush=True)
    from PIL import Image, ImageDraw, ImageFont
    TH, PAD, LBL = 384, 10, 30
    n = len(VARIANTS)
    W = n * TH + (n + 1) * PAD
    H = TH + LBL + 2 * PAD
    grid = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(grid)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    for i, (name, *_) in enumerate(VARIANTS):
        im = Image.open(got[name]).convert("RGB")
        im.thumbnail((TH, TH))
        x = PAD + i * (TH + PAD)
        d.text((x + TH // 2, PAD + LBL // 2), name, font=font, fill=(230, 230, 235), anchor="mm")
        grid.paste(im, (x + (TH - im.width) // 2, PAD + LBL))
    gp = os.path.join(OUT, "swim5_grid.png")
    grid.save(gp)
    print("GRID:", gp, flush=True)


if __name__ == "__main__":
    main()
