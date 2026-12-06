"""特莉波卡 LoRA 对比 v3：各家 LoRA 配原生底模（v2 全跑 animagine 跨血统全不像的修正版）。

底模映射（civitai 元数据实证）：
  eps   NoobAI-XL-v1.1          <- Maikazi(Illustrious系EPS) + IL(作者明说il0.1或noob) + 4in1(noob)
  vpred noobai-xl-vpred-v1.0    <- 4in1 的 noob 原生 vpred 线（vpred/eps 不确定，两家都试）
  anima anima-aesthetic-v1.1    <- V5/V2anima (baseModel=Anima)

每家用作者文档的触发词+特征 tag（对比的是"像不像"，各家穿各自练过的服装）：
  maikazi: teliboka + 白泳装系
  IL:      角色特征 tag（无触发词，作者：拟合不足酌情调）
  4in1:    Tebolika, Tebolika-Gothic + 哥特服
  anima:   tpolika + 三角记号/锯齿发箍/红花发饰（死神眼线留给下一步）
输出：~/lrn/cursor_work/lora_compare/<ts>/ 六图 + compare_grid.png (3x2)
"""
import io, json, os, time, urllib.request

COMFY = "http://127.0.0.1:8188"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lora_compare", time.strftime("%m%d_%H%M"))
os.makedirs(OUT, exist_ok=True)
SEED = 42

Q = "masterpiece, best quality, very aesthetic, absurdres, "
CORE = ("1girl, solo, red eyes, twin drills, drill hair, white hair, very long hair, "
        "hair between eyes, upper body, looking at viewer, simple background")

POS_BY = {
    "maikazi": Q + CORE + ", teliboka, mole under eye, low twintails, "
               "white swimsuit, frilled bikini, white hairband",
    "IL": Q + CORE + ", (single facial mark:1.1), hair ornament, hair flower, black flower, "
          "black-white-pink gothic dress, black bowtie",
    "4in1": Q + CORE + ", Tebolika, Tebolika-Gothic, facial mark, hair flower, "
            "black-white-pink gothic dress",
    "anima": Q + CORE + ", tpolika, a black upside-down triangle mark under the left eye, "
             "thin black serrated hairband, hair flower with red gemstone, "
             "black-white-pink gothic dress, black bowtie",
}
NEG = ("lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, "
       "cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, "
       "watermark, username, blurry, artist name")

BASES = {"eps": "NoobAI-XL-v1.1.safetensors",
         "vpred": "noobai-xl-vpred-v1.0.safetensors",
         "anima": "anima-aesthetic-v1.1.safetensors"}

VARIANTS = [
    # (name, base, lora_file, lora_w, pos_key)
    ("maikazi-eps0.8", "eps", "teliboka-noob-e05.safetensors", 0.8, "maikazi"),
    ("IL-eps0.8", "eps", "teliboka-il.safetensors", 0.8, "IL"),
    ("4in1-eps0.8", "eps", "yog-noobai-4in1.safetensors", 0.8, "4in1"),
    ("4in1-vpred0.8", "vpred", "yog-noobai-4in1.safetensors", 0.8, "4in1"),
    ("V5-anima0.8", "anima", "tlipokaV5-step1500.safetensors", 0.8, "anima"),
    ("V2anima-anima0.8", "anima", "tpolikaV2anima.safetensors", 0.8, "anima"),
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


def build_wf(ckpt, lora_file, lora_w, pos, mode):
    g = {}
    if mode == "anima":  # anima 主件=DiT 无内嵌 TE/VAE，三节点外挂（TE 键自动检测 QWEN3_06B）
        g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": ckpt, "weight_dtype": "default"}}
        g["9"] = {"class_type": "CLIPLoader",
                  "inputs": {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion"}}
        g["10"] = {"class_type": "VAELoader",
                   "inputs": {"vae_name": "qwen_image_vae_pruned_fp8.safetensors"}}
        model, clip, vae = ["1", 0], ["9", 0], ["10", 0]
    else:
        g["1"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}}
        model, clip, vae = ["1", 0], ["1", 1], ["1", 2]
    g["2"] = {"class_type": "LoraLoader",
              "inputs": {"lora_name": lora_file,
                         "strength_model": lora_w, "strength_clip": lora_w,
                         "model": model, "clip": clip}}
    model = ["2", 0]
    if mode == "vpred":  # noob v-pred 专线：v_prediction+zsnr 重标定 + RescaleCFG
        g["13"] = {"class_type": "ModelSamplingDiscrete",
                   "inputs": {"model": model, "sampling": "v_prediction", "zsnr": True}}
        g["14"] = {"class_type": "RescaleCFG", "inputs": {"model": ["13", 0], "multiplier": 0.7}}
        model = ["14", 0]
    g["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["2", 1]}}
    g["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["2", 1]}}
    g["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}}
    g["6"] = {"class_type": "KSampler",
              "inputs": {"model": model, "positive": ["3", 0], "negative": ["4", 0],
                         "latent_image": ["5", 0], "seed": SEED, "steps": 25,
                         "cfg": 4.0 if mode == "anima" else (4.5 if mode == "vpred" else 6.0),
                         "sampler_name": "euler" if mode == "anima" else "dpmpp_2m",
                         "scheduler": "simple" if mode == "anima" else "karras", "denoise": 1.0}}
    g["7"] = {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": vae}}
    g["8"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "cmp", "images": ["7", 0]}}
    return g


def main():
    assert wait_server(), "comfyui server 未起来"
    pids = {}
    for name, base, lf, lw, pk in VARIANTS:
        wf = build_wf(BASES[base], lf, lw, POS_BY[pk], mode=base)
        r = api("/prompt", {"prompt": wf})
        pids[r["prompt_id"]] = name
        print("queued", name, r["prompt_id"][:8])
    results = {}
    while len(results) < len(VARIANTS):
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
    # 拼对比网格 3x2
    from PIL import Image, ImageDraw, ImageFont
    TH, PAD, LBL = 512, 12, 34
    cols, rows = 3, 2
    W = cols * TH + (cols + 1) * PAD
    H = rows * (TH + LBL) + (rows + 1) * PAD
    grid = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(grid)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    for i, (name, *_) in enumerate(VARIANTS):
        im = Image.open(os.path.join(OUT, f"{name}.png")).convert("RGB")
        im.thumbnail((TH, TH))
        r, c = divmod(i, cols)
        x = PAD + c * (TH + PAD)
        y = PAD + r * (TH + LBL + PAD)
        d.text((x + TH // 2, y + LBL // 2), name, font=font, fill=(230, 230, 235), anchor="mm")
        grid.paste(im, (x + (TH - im.width) // 2, y + LBL))
    gp = os.path.join(OUT, "compare_grid.png")
    grid.save(gp)
    print("GRID:", gp)


if __name__ == "__main__":
    main()
