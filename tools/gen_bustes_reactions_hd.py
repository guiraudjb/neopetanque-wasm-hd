#!/usr/bin/env python3
"""Pipeline HD Qwen-Image-Edit 2511 + Wan 2.2 FLF 14B (gpu-a & gpu-b)
pour générer des GRANDS GROS PLANS BUSTE (176x192 virtuel, style intro/VS arcade)
pour les réactions JOIE et DECEPTION des 6 personnages (Fanny, Marius, Kader, Lucien, Amina, Mei).

Étapes :
  1. `bases`   : prépare les 6 bustes de départ 768x768 homogènes (tête + épaules complètes + marge
                 pour les mains/poings). Fanny/Amina/Mei recadrés depuis intro_*_1.png ;
                 Marius/Kader/Lucien élargis par Qwen-Image-Edit depuis intro_*_1.png.
  2. `peaks`   : génère les 12 poses finales (joie & deception) en gros plan buste (2 graines).
  3. `videos`  : génère les 12 animations Wan 2.2 FLF 14B (640x640, 17 frames, 4+4 Lightning)
                 en parallèle sur gpu-a (joie) et gpu-b (deception).
  4. `extraire`: extrait 6 images clés par animation -> assets/hd_brut/<p>_{joie,deception}_{1..6}.png.
"""
import argparse
import concurrent.futures
import glob
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HD_BRUT = os.path.join(REPO_HD, "assets/hd_brut")
WORK_DIR = os.path.join(REPO_HD, "build/wan_bustes_hd")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed face, deformed hands, extra arms, extra fingers, "
    "text, watermark, subtitle, cluttered background, camera zoom, camera pan, cropped hands, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的"
)

STYLE = (
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading "
    "(NOT pixel art, NOT 3D render), matching the exact art style of Picture 1. "
    "Plain flat solid magenta #FF00FF background, no shadow, no text, no watermark. "
)

PERSOS = ("fanny", "marius", "kader", "lucien", "amina", "mei")
A_ELARGIR = ("marius", "kader", "lucien")

ADN = {
    "fanny": (
        "the exact same young rockabilly woman: jet-black hair in a high updo bun with short bangs and a red bandana "
        "tied in a bow on top, piercing blue eyes, winged eyeliner, bright red lipstick, red-and-white gingham "
        "short-sleeved shirt tied in a knot at the waist"
    ),
    "marius": (
        "the exact same older Provencal man: grey-brown flat cap (casquette), white hair at temples, thick white "
        "moustache, warm brown eyes, NO glasses, blue-and-white vertically striped short-sleeved button shirt"
    ),
    "kader": (
        "the exact same athletic young man: very short cropped black buzz hair (bare head, NO hat, NO cap, NO glasses), "
        "warm light-tan skin, dark expressive eyes, light facial stubble, dark forest-green zip tracksuit jacket with "
        "white shoulder and sleeve stripes over a white t-shirt"
    ),
    "lucien": (
        "the exact same jolly chubby older man: straw sun hat with dark-red ribbon band, grey hair, "
        "round black glasses, bright yellow short-sleeved polo shirt"
    ),
    "amina": (
        "the exact same charismatic young West African woman: luminous rich dark-brown ebony skin, "
        "long black box braids tied high in a topknot bun wrapped with a golden-yellow and emerald-green "
        "African wax-print headband, warm dark expressive eyes, emerald-green short-sleeved polo shirt with "
        "golden-yellow collar and wax-print sleeve trim"
    ),
    "mei": (
        "the exact same young East/Southeast Asian woman: almond-shaped dark brown eyes, warm light-olive skin, "
        "sleek glossy jet-black hair tied back in a high ponytail with a small crimson-red hair tie, "
        "plain crisp white short-sleeved polo shirt with neat solid crimson-red collar and thin crimson sleeve cuffs "
        "(strictly NO tie, NO ribbon, NO bow, NO logo)"
    ),
}

# Indices de frames extraites des 17 de Wan (6 images bien espacées du repos jusqu'au pic)
CHOIX_6 = [0, 3, 6, 10, 13, 16]


def prompt_elargir(perso):
    return (
        f"Zoom out slightly from Picture 1 to create a classic arcade fighting-game waist-up bust portrait of {ADN[perso]}, "
        "facing the viewer. Keep the EXACT same face, head, hair/hat, expression, and ink line art from Picture 1, "
        "and naturally complete both full shoulders, chest, and upper arms down to the bottom edge of the frame, "
        "with generous empty magenta margin on the left, right, and above the head so both shoulders fit completely inside the frame. "
        "Arms relaxed down at sides. " + STYLE
    )


def prompt_peak(perso, emotion):
    keep = (
        f"Keep the EXACT same waist-up bust portrait of {ADN[perso]} from Picture 1: "
        "exact same face identity, scale, head position, torso cut off cleanly at the bottom edge, "
        "staying comfortably inside the left, right, and top frame edges (hands and elbows fully visible, NOT clipped). "
        + STYLE
    )
    if emotion == "joie":
        if perso == "fanny":
            return keep + (
                "She celebrates joyfully in close-up: BOTH bent arms raised with fists pumped enthusiastically at "
                "shoulder/cheek height on either side of her face, big radiant open-mouthed laugh showing teeth, "
                "sparkling blue eyes, triumphant arcade victory expression!"
            )
        if perso == "marius":
            return keep + (
                "He celebrates joyfully in close-up: BOTH bent arms raised with fists pumped at shoulder height "
                "in triumph, huge hearty open-mouthed laugh under his thick white moustache, eyes crinkled happily!"
            )
        if perso == "kader":
            return keep + (
                "He celebrates like a champion in close-up: BOTH fists pumped enthusiastically at chest/shoulder height, "
                "big proud confident triumphant grin showing teeth, intense joyful eyes!"
            )
        if perso == "lucien":
            return keep + (
                "He celebrates with huge joy in close-up: BOTH bent arms raised with fists pumped at shoulder height, "
                "bursting into a giant jolly laugh with eyes crinkled happily behind his round black glasses!"
            )
        if perso == "amina":
            return keep + (
                "She celebrates joyfully in close-up: BOTH bent arms raised with fists pumped enthusiastically at "
                "shoulder height on either side of her face, radiant triumphant open-mouthed smile, sparkling eyes!"
            )
        return keep + (
            "She celebrates joyfully in close-up: BOTH bent arms raised with fists pumped gracefully at "
            "shoulder height in victory, bright radiant happy smile, sparkling eyes full of pride!"
        )
    # emotion == "deception"
    if perso == "fanny":
        return keep + (
            "She reacts with expressive cute disappointment in close-up: shoulders slightly slumped, "
            "both hands raised to her cheeks/temples in dismay, sad furrowed eyebrows, disappointed pout on her red lips."
        )
    if perso == "marius":
        return keep + (
            "He reacts with classic Provencal disappointment in close-up: shoulders slumped, one hand gripping "
            "the brim of his flat cap / forehead in disbelief, sad knit eyebrows, drooping white moustache and frown."
        )
    if perso == "kader":
        return keep + (
            "He reacts with intense athletic frustration and disappointment in close-up: shoulders slumped, "
            "both hands clutching the sides/top of his head in disbelief, furrowed brows, frustrated grimace."
        )
    if perso == "lucien":
        return keep + (
            "He reacts with comical big-hearted disappointment in close-up: shoulders slumped, both hands holding "
            "the brim of his straw hat in dismay, sad downturned mouth, worried eyes behind his round black glasses."
        )
    if perso == "amina":
        return keep + (
            "She reacts with expressive disappointment in close-up: shoulders slightly slumped, one hand raised "
            "to her forehead/temple in dismay, sad furrowed brows, disappointed downturned lips."
        )
    return keep + (
        "She reacts with composed yet clear disappointment in close-up: shoulders slightly slumped, "
        "one hand raised near her chin/cheek in dismay, sad furrowed eyebrows, wistful disappointed frown."
    )


def prompt_wan(perso, emotion):
    if emotion == "joie":
        return (
            f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Waist-up bust close-up of {ADN[perso]}. "
            "Starting from a calm front-facing bust pose, the character bursts into an energetic joyful victory celebration, "
            "raising both fists to shoulder height with a huge radiant smile. Clean dark ink outlines, static camera, "
            "plain flat solid magenta background."
        )
    return (
        f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Waist-up bust close-up of {ADN[perso]}. "
        "Starting from a calm front-facing bust pose, the character reacts with clear disappointment, slumping slightly "
        "and raising hands toward their face or head in dismay with a sad expression. Clean dark ink outlines, "
        "static camera, plain flat solid magenta background."
    )


def chroma_bbox(im):
    rgb = np.array(im.convert("RGB"))
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    magenta = (g * 10 < np.minimum(r, b) * 7) & (r > 60) & (b > 50) & (np.abs(r - b) < 120)
    etiq, _ = ndimage.label(magenta)
    bords = set(np.unique(np.concatenate([etiq[0], etiq[-1], etiq[:, 0], etiq[:, -1]]))) - {0}
    fond = np.isin(etiq, list(bords)) if bords else np.zeros_like(magenta)
    fg = ~fond
    ys, xs = np.nonzero(fg)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def preparer_buste_direct(perso):
    """Recadre intro_<p>_1.png (Fanny/Amina/Mei) dans 768x768 avec marge haute/latérale et bas collé."""
    src = Image.open(os.path.join(HD_BRUT, f"intro_{perso}_1.png")).convert("RGB")
    x0, y0, x1, y1 = chroma_bbox(src)
    crop = src.crop((x0, y0, x1, y1))
    # Laisser ~12% de marge en haut et ~15% sur chaque côté pour les poings levés en joie,
    # tout en gardant le bas du buste collé au bord inférieur (y = 768).
    tw, th = 768, 768
    max_w = int(tw * 0.72)
    max_h = int(th * 0.88)
    k = min(max_w / max(1, crop.width), max_h / max(1, crop.height))
    nw, nh = max(1, round(crop.width * k)), max(1, round(crop.height * k))
    crop_r = crop.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (tw, th), (255, 0, 255))
    bg.paste(crop_r, ((tw - nw) // 2, th - nh))
    out_dir = os.path.join(WORK_DIR, perso)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "base.png")
    bg.save(dst)
    return dst


def preparer_entree_elargir(perso):
    """Place l'intro serrée (Marius/Kader/Lucien) réduite au centre haut-milieu de 768x768 magenta."""
    src = Image.open(os.path.join(HD_BRUT, f"intro_{perso}_1.png")).convert("RGB")
    tw, th = 768, 768
    # Réduire à ~54% pour laisser de la place aux épaules + torse en dessous et sur les côtés
    s = 420
    im_r = src.resize((s, s), Image.LANCZOS)
    bg = Image.new("RGB", (tw, th), (255, 0, 255))
    bg.paste(im_r, ((tw - s) // 2, 110))
    out_dir = os.path.join(WORK_DIR, perso)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "src_elargir.png")
    bg.save(dst)
    return dst


def televerser(chemin, noeud):
    nom = f"npbust-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    with open(chemin, "rb") as f:
        img_bytes = f.read()
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\nneopetanque_hd\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{nom}\"\r\n"
            f"Content-Type: image/png\r\n\r\n"
        ).encode() + img_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    req = urllib.request.Request(
        f"{NOEUDS[noeud]}/upload/image",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()
    return f"neopetanque_hd/{nom}"


def envoyer(prompt, noeud, libelle):
    body = json.dumps({"prompt": prompt, "client_id": CLIENT}).encode("utf-8")
    req = urllib.request.Request(
        f"{ORDO}/c/{CLIENT}/{noeud}/prompt",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-labo-libelle": urllib.parse.quote(libelle),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["prompt_id"]


def attendre(pid, noeud, dossier):
    base = f"{ORDO}/c/{CLIENT}/{noeud}"
    t0 = time.time()
    while True:
        try:
            with urllib.request.urlopen(f"{base}/history/{pid}", timeout=30) as r:
                rec = json.loads(r.read().decode("utf-8")).get(pid)
        except Exception:
            rec = None
        if rec:
            st = rec.get("status") or {}
            if st.get("status_str") == "error":
                raise RuntimeError(f"{noeud} échec : {json.dumps(st.get('messages'), ensure_ascii=False)[:1500]}")
            if st.get("completed"):
                break
        time.sleep(3)
    os.makedirs(dossier, exist_ok=True)
    faits = []
    for s in rec["outputs"].values():
        for f in (s.get("images") or []) + (s.get("videos") or []) + (s.get("gifs") or []):
            if f.get("type") != "output":
                continue
            qs = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
            with urllib.request.urlopen(f"{base}/view?{qs}", timeout=300) as r:
                data = r.read()
            nom = os.path.join(dossier, f["filename"])
            with open(nom, "wb") as fh:
                fh.write(data)
            faits.append(nom)
    print(f"[{noeud}] terminé en {time.time() - t0:.0f}s -> {len(faits)} fichier(s) dans {dossier}", flush=True)
    return faits


def graphe_edit(image_remote, prompt_txt, graines, prefixe, nom_sortie):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=image_remote)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")
    ent = n("ech", "FluxKontextImageScale", image=src)
    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, image1=ent)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_txt, vae=vae, image1=ent)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent, vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/{nom_sortie}_{gr}")
    return g


def graphe_flf_buste(img_debut, img_fin, prefixe, perso, emotion, w=640, h=640, images=17, graine=13):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=img_debut)
    src = n("fmt", "ImageScale", image=src, upscale_method="lanczos", width=w, height=h, crop="center")
    dern = n("imgf", "LoadImage", image=img_fin)
    dern = n("fmtf", "ImageScale", image=dern, upscale_method="lanczos", width=w, height=h, crop="center")

    hi = n("hi", "UNETLoader", unet_name="wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    lo = n("lo", "UNETLoader", unet_name="wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    hi = n("hil", "LoraLoaderModelOnly", model=hi, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_HIGH_fp16.safetensors", strength_model=1.0)
    lo = n("lol", "LoraLoaderModelOnly", model=lo, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_LOW_fp16.safetensors", strength_model=1.0)
    hi = n("his", "ModelSamplingSD3", model=hi, shift=8.0)
    lo = n("los", "ModelSamplingSD3", model=lo, shift=8.0)
    tclip = n("tclip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    wvae = n("wvae", "VAELoader", vae_name="wan_2.1_vae.safetensors")
    wneg = n("wneg", "CLIPTextEncode", clip=tclip, text=NEGATIF_WAN)
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=prompt_wan(perso, emotion))

    g["flf"] = {
        "class_type": "WanFirstLastFrameToVideo",
        "inputs": {
            "positive": wpos,
            "negative": wneg,
            "vae": wvae,
            "start_image": src,
            "end_image": dern,
            "width": w,
            "height": h,
            "length": images,
            "batch_size": 1,
        },
    }
    a = n(
        "ks1", "KSamplerAdvanced",
        model=hi, positive=["flf", 0], negative=["flf", 1], latent_image=["flf", 2],
        add_noise="enable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
        start_at_step=0, end_at_step=4, return_with_leftover_noise="enable",
    )
    b = n(
        "ks2", "KSamplerAdvanced",
        model=lo, positive=["flf", 0], negative=["flf", 1], latent_image=a,
        add_noise="disable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
        start_at_step=4, end_at_step=10000, return_with_leftover_noise="disable",
    )
    vid = n("dec", "VAEDecode", samples=b, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/{perso}_{emotion}")
    return g


def faire_planche(lignes, dst, taille=256):
    cols = max(len(r) for r in lignes)
    sheet = Image.new("RGB", (cols * taille, len(lignes) * (taille + 20)), (18, 18, 24))
    draw = ImageDraw.Draw(sheet)
    for r_i, row in enumerate(lignes):
        for c_i, (label, path) in enumerate(row):
            x = c_i * taille
            y = r_i * (taille + 20)
            draw.text((x + 6, y + 4), label, fill=(255, 230, 80))
            if path and os.path.exists(path):
                im = Image.open(path).convert("RGB").resize((taille, taille), Image.LANCZOS)
                sheet.paste(im, (x, y + 20))
    sheet.save(dst)
    print(f"Planche écrite : {dst}", flush=True)


def exec_queue(nd, jobs):
    for fn in jobs:
        fn(nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["bases", "peaks", "videos", "extraire"])
    ap.add_argument("--persos", default=",".join(PERSOS))
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--graine", type=int, default=13)
    args = ap.parse_args()

    persos = [p.strip() for p in args.persos.split(",") if p.strip()]
    graines = [int(x) for x in args.graines.split(",")]
    par_noeud = {"gpu-a": [], "gpu-b": []}
    os.makedirs(WORK_DIR, exist_ok=True)

    if args.etape == "bases":
        for p in persos:
            if p not in A_ELARGIR:
                preparer_buste_direct(p)
                print(f"[local] buste direct {p} -> base.png", flush=True)
        a_faire = [p for p in persos if p in A_ELARGIR]
        for i, p in enumerate(a_faire):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            def make_b(perso=p):
                def run(noeud):
                    inp = preparer_entree_elargir(perso)
                    rem = televerser(inp, noeud)
                    pref = f"neopetanque_hd/{perso}-buste-base-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, prompt_elargir(perso), graines, pref, f"buste_{perso}"),
                                  noeud, f"HD Buste base {perso}")
                    print(f"[{noeud}] buste base {perso} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, perso, "base_cand"))
                return run
            par_noeud[nd].append(make_b(p))

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for fut in [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]:
                fut.result()

        # Construire la planche de contrôle des 6 bustes
        lignes = []
        for p in persos:
            if p not in A_ELARGIR:
                lignes.append([(f"{p} base (direct)", os.path.join(WORK_DIR, p, "base.png"))])
            else:
                row = [(f"{p} src", os.path.join(WORK_DIR, p, "src_elargir.png"))]
                for g in graines:
                    matches = sorted(glob.glob(os.path.join(WORK_DIR, p, "base_cand", f"buste_{p}_{g}_*.png")))
                    row.append((f"{p} s{g}", matches[-1] if matches else None))
                lignes.append(row)
        faire_planche(lignes, os.path.join(WORK_DIR, "bases_bustes_sheet.png"))

    elif args.etape == "peaks":
        for i, p in enumerate(persos):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            for emo in ("joie", "deception"):
                def make_pk(perso=p, emotion=emo):
                    def run(noeud):
                        base_img = os.path.join(WORK_DIR, perso, "base.png")
                        rem = televerser(base_img, noeud)
                        pref = f"neopetanque_hd/{perso}-buste-{emotion}-{time.strftime('%H%M%S')}"
                        pid = envoyer(graphe_edit(rem, prompt_peak(perso, emotion), graines, pref, f"{perso}_{emotion}"),
                                      noeud, f"HD Buste {perso} {emotion}")
                        print(f"[{noeud}] peak buste {perso} {emotion} -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, perso, f"peak_{emotion}"))
                    return run
                par_noeud[nd].append(make_pk(p, emo))

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for fut in [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]:
                fut.result()

        for emo in ("joie", "deception"):
            lignes = []
            for p in persos:
                row = [(f"{p} base", os.path.join(WORK_DIR, p, "base.png"))]
                for g in graines:
                    matches = sorted(glob.glob(os.path.join(WORK_DIR, p, f"peak_{emo}", f"{p}_{emo}_{g}_*.png")))
                    row.append((f"{p} {emo} s{g}", matches[-1] if matches else None))
                lignes.append(row)
            faire_planche(lignes, os.path.join(WORK_DIR, f"peaks_bustes_{emo}_sheet.png"))

    elif args.etape == "videos":
        for p in persos:
            for emo, nd in (("joie", "gpu-a"), ("deception", "gpu-b")):
                def make_v(perso=p, emotion=emo):
                    def run(noeud):
                        b_path = os.path.join(WORK_DIR, perso, "base.png")
                        e_path = os.path.join(WORK_DIR, perso, f"peak_{emotion}.png")
                        b_rem = televerser(b_path, noeud)
                        e_rem = televerser(e_path, noeud)
                        pref = f"neopetanque_hd/{perso}-buste-flf-{emotion}-{time.strftime('%H%M%S')}"
                        pid = envoyer(graphe_flf_buste(b_rem, e_rem, pref, perso, emotion, w=640, h=640, images=17, graine=args.graine),
                                      noeud, f"HD Wan Buste {perso} {emotion}")
                        print(f"[{noeud}] Wan FLF buste {perso} {emotion} (640x640, 17 imgs) -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, perso, f"flf_{emotion}"))
                    return run
                par_noeud[nd].append(make_v(p, emo))

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for fut in [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]:
                fut.result()

        # Planche des 6 frames retenues par animation
        for emo in ("joie", "deception"):
            lignes = []
            for p in persos:
                frames = sorted(glob.glob(os.path.join(WORK_DIR, p, f"flf_{emo}", f"{p}_{emo}_*.png")))
                if len(frames) >= 17:
                    frames = frames[-17:]
                    row = [(f"{p} {emo} #{k+1}", frames[idx]) for k, idx in enumerate(CHOIX_6)]
                    lignes.append(row)
            if lignes:
                faire_planche(lignes, os.path.join(WORK_DIR, f"wan_bustes_{emo}_sheet.png"), taille=192)

    elif args.etape == "extraire":
        total = 0
        for p in persos:
            for emo in ("joie", "deception"):
                frames = sorted(glob.glob(os.path.join(WORK_DIR, p, f"flf_{emo}", f"{p}_{emo}_*.png")))
                if len(frames) < 17:
                    raise RuntimeError(f"Manque frames Wan pour {p} {emo} ({len(frames)} trouvées)")
                frames = frames[-17:]
                for k, idx in enumerate(CHOIX_6, start=1):
                    dst = os.path.join(HD_BRUT, f"{p}_{emo}_{k}.png")
                    Image.open(frames[idx]).convert("RGB").save(dst)
                    total += 1
                # Mettre aussi à jour l'image fixe <p>_<emo>.png avec la frame finale
                Image.open(frames[CHOIX_6[-1]]).convert("RGB").save(os.path.join(HD_BRUT, f"{p}_{emo}.png"))
        print(f"Extrait {total} images HD buste vers {HD_BRUT}", flush=True)


if __name__ == "__main__":
    main()
