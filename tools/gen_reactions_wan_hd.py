#!/usr/bin/env python3
"""Pipeline HD Qwen-Image-Edit 2511 + Wan 2.2 FLF 14B (gpu-a & gpu-b)
pour générer les animations HD de JOIE et DECEPTION des 4 personnages
(Fanny, Marius, Kader, Lucien) en respectant 100 % de leur ADN canonique.

Étapes :
  1. `base`  : prépare les 4 poses debout de face homogènes (Fanny canonique World Tour,
               Marius/Kader/Lucien via Qwen-Edit dans le même cadrage 768x1024 fond magenta).
  2. `peaks` : génère depuis chaque pose debout les poses finales `joie` et `deception`
               (cadrage & identité verrouillés au pixel près).
  3. `video` : génère les 8 vidéos Wan 2.2 FLF 14B (480x768, 17 frames, 4+4 Lightning)
               en parallèle sur gpu-a et gpu-b.
"""
import argparse
import concurrent.futures
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HD_BRUT = os.path.join(REPO_HD, "assets/hd_brut")
WORK_DIR = os.path.join(REPO_HD, "build/wan_reactions_hd")
FANNY_CANON = "/home/adm1/Projets/story/exemple asset fanny (sans fond - smart)/Haut_Vichy_Jupe_Classique/xy_00001_pose-Debout_classique_pose-unique_seed0.png"

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed face, deformed hands, extra arms, extra fingers, "
    "text, watermark, subtitle, cluttered background, camera zoom, camera pan, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的"
)

STYLE = (
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading "
    "(NOT pixel art). Plain flat solid magenta #FF00FF background, no shadow, no ground, no text, no watermark. "
)

ADN = {
    "fanny": (
        "the exact same young rockabilly woman: jet-black hair in a high updo bun with short bangs and a red bandana "
        "tied in a bow on top, piercing blue eyes, winged eyeliner, bright red lipstick, red-and-white gingham "
        "short-sleeved shirt tied in a knot at the waist, classic red flared knee-length skirt, sheer dark tights, "
        "and black ankle boots"
    ),
    "marius": (
        "the exact same older Provencal man: grey-brown flat cap (casquette), white hair at temples, thick white "
        "moustache, warm brown eyes, NO glasses, blue-and-white vertically striped short-sleeved button shirt tucked "
        "into beige pleated trousers with a brown leather belt, and brown leather shoes"
    ),
    "kader": (
        "the exact same tall athletic young man: very short cropped black buzz hair (bare head, NO hat, NO cap, NO glasses), "
        "warm light-tan skin, dark expressive eyes, light facial stubble, dark forest-green zip tracksuit jacket with "
        "white shoulder and sleeve stripes over a white t-shirt, black athletic track pants, and white sneakers"
    ),
    "lucien": (
        "the exact same jolly chubby older man: round belly, straw sun hat with dark-red ribbon band, grey hair, "
        "round black glasses, bright yellow short-sleeved polo shirt tucked into brown pleated trousers with a "
        "dark brown belt, and brown leather shoes"
    ),
}

SOURCES_BASE = {
    "marius": os.path.join(HD_BRUT, "marius_joie.png"),
    "kader":  os.path.join(HD_BRUT, "portrait_kader.png"),
    "lucien": os.path.join(HD_BRUT, "lucien_joie.png"),
}


def prompt_base(perso):
    return (
        f"Redraw {ADN[perso]} from Picture 1 standing upright facing the viewer, full body visible from head to shoes "
        "(centered vertically with comfortable headroom above the head so raised arms can fit later). "
        "Arms relaxed naturally at his sides, friendly confident neutral expression looking straight at the viewer. "
        + STYLE
    )


def prompt_peak(perso, emotion):
    keep = (
        f"Keep the EXACT same character ({ADN[perso]}), exact same framing, head height, scale, and body position as Picture 1. "
        + STYLE
    )
    if emotion == "joie":
        if perso == "fanny":
            return keep + (
                "She celebrates joyfully with BOTH arms raised high in the air in a triumphant victory cheer, "
                "fists pumped up, big radiant open smile showing teeth, sparkling blue eyes, full of energy!"
            )
        if perso == "marius":
            return keep + (
                "He celebrates joyfully with BOTH arms raised high in the air pumping his fists in triumph, "
                "big wide hearty laugh under his white moustache, eyes crinkling happily!"
            )
        if perso == "kader":
            return keep + (
                "He celebrates like a champion: pumping BOTH fists enthusiastically upward at chest/head height, "
                "big proud confident triumphant grin, energetic athletic victory pose!"
            )
        return keep + (
            "He celebrates with huge joy: BOTH arms raised high in the air, fists pumped up, bursting into a giant "
            "jolly laugh with eyes crinkled happily behind his round black glasses!"
        )
    # emotion == "deception"
    if perso == "fanny":
        return keep + (
            "She reacts with cute dramatic disappointment: shoulders slumped slightly, both hands raised to her cheeks "
            "or forehead in dismay, eyebrows furrowed sadly, disappointed pout on her red lips, looking down slightly."
        )
    if perso == "marius":
        return keep + (
            "He reacts with classic Provencal disappointment: shoulders slumped, one hand on his forehead / gripping the "
            "brim of his flat cap in disbelief, the other hand on his hip, eyebrows knit sadly, drooping white moustache."
        )
    if perso == "kader":
        return keep + (
            "He reacts with intense athletic frustration and disappointment: both hands on top of his head in disbelief, "
            "elbows out, eyebrows furrowed, mouth open in a frustrated grimace, shoulders slumped."
        )
    return keep + (
        "He reacts with comical big-hearted disappointment: shoulders slumped, both hands holding the sides of his "
        "straw hat in dismay, sad downturned mouth, worried eyes behind his round black glasses."
    )


def prompt_wan(perso, emotion):
    if emotion == "joie":
        return (
            f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Front-facing portrait of {ADN[perso]}. "
            "Starting from a relaxed standing pose, the character bursts into an energetic joyful celebration, "
            "raising both arms and pumping fists in triumph with a huge radiant smile. Clean dark ink outlines, "
            "static camera, plain flat solid magenta background."
        )
    return (
        f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Front-facing portrait of {ADN[perso]}. "
        "Starting from a standing pose, the character reacts with clear disappointment, slumping their shoulders "
        "and raising hands to their head or face in dismay with a sad disappointed expression. Clean dark ink outlines, "
        "static camera, plain flat solid magenta background."
    )


def preparer_fanny_base():
    out_dir = os.path.join(WORK_DIR, "fanny")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "base.png")
    im = Image.open(FANNY_CANON).convert("RGBA")
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    # Placer dans 768x1024 avec marge généreuse en haut (pour les bras levés en joie!)
    tw, th = 768, 1024
    k = min((tw - 140) / im.width, (th - 220) / im.height)
    nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im = im.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (tw, th), (255, 0, 255))
    bg.paste(im, ((tw - nw) // 2, th - nh - 24), im)
    bg.save(dst)
    return dst


def preparer_entree_768x1024(src_path, dst_path):
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    tw, th = 768, 1024
    k = min(tw / im.width, th / im.height)
    nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im_r = im.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (tw, th), im.getpixel((4, 4)))
    bg.paste(im_r, ((tw - nw) // 2, (th - nh) // 2))
    bg.save(dst_path)
    return dst_path


def televerser(chemin, noeud):
    nom = f"npreac-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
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


def graphe_flf_portrait(img_debut, img_fin, prefixe, perso, emotion, w=480, h=768, images=17, graine=13):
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
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/{perso}_{emotion}", format="auto", codec="auto")
    return g


def exec_queue(nd, jobs):
    for fn in jobs:
        fn(nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["base", "peaks", "video"])
    ap.add_argument("--persos", default="fanny,marius,kader,lucien")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--graine", type=int, default=13)
    args = ap.parse_args()

    persos = [p.strip() for p in args.persos.split(",") if p.strip()]
    graines = [int(x) for x in args.graines.split(",")]
    par_noeud = {"gpu-a": [], "gpu-b": []}

    if args.etape == "base":
        preparer_fanny_base()
        print("Fanny canonique base.png préparé (768x1024)", flush=True)
        others = [p for p in persos if p != "fanny"]
        for i, p in enumerate(others):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            def make_b(perso=p):
                def run(noeud):
                    inp = preparer_entree_768x1024(SOURCES_BASE[perso], os.path.join(WORK_DIR, perso, "src_768x1024.png"))
                    rem = televerser(inp, noeud)
                    pref = f"neopetanque_hd/{perso}-reac-base-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, prompt_base(perso), graines, pref, f"base_{perso}"), noeud, f"HD Reac base {perso}")
                    print(f"[{noeud}] base {perso} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, perso, "base"))
                return run
            par_noeud[nd].append(make_b(p))

    elif args.etape == "peaks":
        # gpu-a: fanny + marius (joie & deception), gpu-b: kader + lucien (joie & deception)
        for i, p in enumerate(persos):
            nd = "gpu-a" if i < 2 else "gpu-b"
            for emo in ("joie", "deception"):
                def make_pk(perso=p, emotion=emo):
                    def run(noeud):
                        base_img = os.path.join(WORK_DIR, perso, "base.png")
                        rem = televerser(base_img, noeud)
                        pref = f"neopetanque_hd/{perso}-reac-{emotion}-{time.strftime('%H%M%S')}"
                        pid = envoyer(graphe_edit(rem, prompt_peak(perso, emotion), graines, pref, f"{perso}_{emotion}"),
                                      noeud, f"HD Reac {perso} {emotion}")
                        print(f"[{noeud}] peak {perso} {emotion} -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, perso, f"peak_{emotion}"))
                    return run
                par_noeud[nd].append(make_pk(p, emo))

    else:
        # video : 8 Wan 2.2 FLF 14B en parallèle (gpu-a = joie, gpu-b = deception)
        for p in persos:
            for emo, nd in (("joie", "gpu-a"), ("deception", "gpu-b")):
                def make_v(perso=p, emotion=emo):
                    def run(noeud):
                        b_path = os.path.join(WORK_DIR, perso, "base.png")
                        e_path = os.path.join(WORK_DIR, perso, f"peak_{emotion}.png")
                        b_rem = televerser(b_path, noeud)
                        e_rem = televerser(e_path, noeud)
                        pref = f"neopetanque_hd/{perso}-flf-{emotion}-{time.strftime('%H%M%S')}"
                        pid = envoyer(graphe_flf_portrait(b_rem, e_rem, pref, perso, emotion, w=576, h=768, images=17, graine=args.graine),
                                      noeud, f"HD Wan Reac {perso} {emotion}")
                        print(f"[{noeud}] Wan FLF {perso} {emotion} (576x768, 17 imgs) -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, perso, f"flf_{emotion}"))
                    return run
                par_noeud[nd].append(make_v(p, emo))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
