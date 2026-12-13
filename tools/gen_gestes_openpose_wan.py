#!/usr/bin/env python3
"""Pipeline complet OpenPose 3D -> Qwen-Image-Edit 2511 -> Wan 2.2 Fun Control 14B (gpu-a & gpu-b)
pour les 4 personnages de Neo Pétanque (Fanny, Marius, Kader, Lucien), en respectant l'ADN exact de chacun.

1. `ref`      : génère la référence mains vides alignée sur le squelette OpenPose 3D frame 0 (228° dos 3/4 gauche).
2. `controle` : lance Wan 2.2 Fun Control 14B en parallèle sur gpu-a (pointe) et gpu-b (tir).

Usage :
  python3 tools/gen_gestes_openpose_wan.py ref --persos marius,kader,lucien --squelette build/openpose3d/fanny_v2/attente.png --graines 1,2
  python3 tools/gen_gestes_openpose_wan.py controle --persos marius,kader,lucien --refs marius=...,kader=...,lucien=... --squelettes build/openpose3d/fanny_v2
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
WORK_DIR = os.path.join(REPO_HD, "build/wan_gestes_hd")
FANNY_CANON_DEBOUT = "/home/adm1/Projets/story/exemple asset fanny (sans fond - smart)/Haut_Vichy_Jupe_Classique/xy_00001_pose-Debout_classique_pose-unique_seed0.png"

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed limbs, extra arms, extra hands, ball, bowling ball, object in hand, "
    "wrong outfit, text, watermark, skeleton lines, stick figure, twisted feet, "
    "camera pan, camera zoom, cluttered background, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，畸形的，三条腿，杂乱的背景"
)

STYLE_BD = "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading (NOT pixel art)."

SOURCES_PERSO = {
    "fanny":  FANNY_CANON_DEBOUT,
    "marius": os.path.join(HD_BRUT, "marius_joie.png"),
    "kader":  os.path.join(HD_BRUT, "portrait_kader.png"),
    "lucien": os.path.join(HD_BRUT, "lucien_joie.png"),
}

ADN_CORPS = {
    "fanny": (
        "the exact same young rockabilly woman from Picture 1: jet-black hair styled in a high updo bun "
        "with a red bandana tied in a bow at the top, red-and-white gingham short-sleeved collared shirt, "
        "classic red flared knee-length skirt, sheer dark brown-black tights, and black ankle boots. " + STYLE_BD
    ),
    "marius": (
        "the exact same older Provencal man from Picture 1: grey-brown flat cap (casquette), short white hair "
        "at the back and temples, NO glasses, blue-and-white vertically striped short-sleeved button shirt tucked "
        "into beige pleated trousers with a brown leather belt, and brown leather shoes. " + STYLE_BD
    ),
    "kader": (
        "the exact same tall athletic young man from Picture 1: very short cropped black buzz hair (bare head, "
        "NO hat, NO cap, NO glasses), warm light-tan skin, dark forest-green zip tracksuit jacket with white stripes "
        "along the shoulders and sleeves over a white t-shirt, black athletic track pants, and clean white sneakers. " + STYLE_BD
    ),
    "lucien": (
        "the exact same jolly chubby older man from Picture 1: round belly, straw sun hat with a dark-red ribbon "
        "band, short grey hair underneath, round black glasses, bright yellow short-sleeved polo shirt tucked into "
        "brown pleated trousers with a dark brown belt, and brown leather shoes. " + STYLE_BD
    ),
}

DETAIL_DOS = {
    "fanny":  "the back of her black rockabilly bun and red bandana bow, red-and-white gingham shirt, red flared skirt, sheer dark tights and black ankle boots",
    "marius": "the back of his grey-brown flat cap and white hair, blue-and-white striped short-sleeved shirt, beige pleated trousers with brown belt, and brown leather shoes",
    "kader":  "the back of his short black hair, forest-green tracksuit jacket with white sleeve stripes, black track pants, and white sneakers",
    "lucien": "the back of his straw hat with red ribbon and grey hair, chubby build, yellow short-sleeved polo shirt, brown pleated trousers, and brown leather shoes",
}

PRONOM = {
    "fanny":  ("She", "she", "her", "her"),
    "marius": ("He", "he", "his", "him"),
    "kader":  ("He", "he", "his", "him"),
    "lucien": ("He", "he", "his", "him"),
}


def prompt_ref(perso):
    Subj, subj, poss, _ = PRONOM[perso]
    return (
        "Picture 1 shows the character to preserve faithfully. Picture 2 is an OpenPose skeleton drawn with colored "
        "lines on black: it is NOT a person, only the exact body pose, framing, and camera angle to copy. "
        f"Redraw {ADN_CORPS[perso]} "
        "Show the character from behind in a three-quarter back view facing toward the LEFT of the image, matching the exact "
        "positions of head, shoulders, arms, hips, legs and feet of the skeleton in Picture 2: standing upright and "
        "relaxed, both feet close together and BOTH shoes pointing naturally toward the LEFT (same direction as the head and body). "
        f"BOTH arms hang straight DOWN naturally along {poss} sides exactly like Picture 2. "
        "BOTH hands are completely EMPTY (NO ball, NO object in hands). "
        f"We clearly see {DETAIL_DOS[perso]}. Full body visible from head to shoes, "
        "plain flat solid magenta #FF00FF background, no shadow, no ground, no text, NEVER draw the skeleton lines."
    )


def prompt_wan(perso, geste):
    Subj, subj, poss, _ = PRONOM[perso]
    if geste == "pointe":
        return (
            f"{STYLE_BD} Seen from behind in a three-quarter back view facing the LEFT of the image, {ADN_CORPS[perso]} "
            f"{Subj} bends {poss} knees into a petanque crouch with both feet planted together pointing toward the left, "
            f"rests {poss} left hand on {poss} left knee, swings {poss} straight right arm back like a pendulum, "
            f"then swings it forward smoothly underhand in front of {poss} body toward the left of the image. "
            f"When {poss} right arm swings forward it passes IN FRONT OF {poss} chest and is hidden by {poss} back — "
            f"NEVER behind {poss} back or behind {poss} neck — only {poss} open right hand emerges beyond {poss} left shoulder "
            "pointing forward toward the left. Empty hands (no ball, no object), feet never move and stay pointed left, "
            "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
        )
    return (
        f"{STYLE_BD} Seen from behind in a three-quarter back view facing the LEFT of the image, {ADN_CORPS[perso]} "
        f"Standing upright with both feet planted together pointing toward the left, {subj} swings {poss} straight right arm "
        f"far back like a pendulum, then swings it forward underhand with power in front of {poss} body toward the upper left. "
        f"When {poss} right arm swings forward it passes IN FRONT OF {poss} torso and is hidden by {poss} back — "
        f"NEVER behind {poss} back or neck — only {poss} open right hand emerges beyond {poss} left shoulder pointing toward "
        f"the upper left while {poss} left arm balances behind. Empty hands (no ball, no object), feet never move and stay pointed left, "
        "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
    )


def preparer_source_magenta(perso):
    src_path = SOURCES_PERSO[perso]
    dst_path = os.path.join(WORK_DIR, perso, f"{perso}_source_magenta.png")
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    im = Image.open(src_path)
    if im.mode == "RGBA":
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        k = min(900 / im.width, 940 / im.height)
        nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
        im = im.resize((nw, nh), Image.LANCZOS)
        bg = Image.new("RGB", (1024, 1024), (255, 0, 255))
        bg.paste(im, ((1024 - nw) // 2, (1024 - nh) // 2), im)
        bg.save(dst_path)
    else:
        im = im.convert("RGB")
        k = min(1024 / im.width, 1024 / im.height)
        nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
        im = im.resize((nw, nh), Image.LANCZOS)
        bg = Image.new("RGB", (1024, 1024), im.getpixel((4, 4)))
        bg.paste(im, ((1024 - nw) // 2, (1024 - nh) // 2))
        bg.save(dst_path)
    return dst_path


def televerser(chemin, noeud, subfolder="neopetanque_hd"):
    nom = f"np3d-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    with open(chemin, "rb") as f:
        img_bytes = f.read()
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\n{subfolder}\r\n".encode(),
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
    return f"{subfolder}/{nom}"


def televerser_dossier_squelettes(dossier, noeud):
    sous = f"neopetanque_hd/sq3d-{uuid.uuid4().hex[:8]}"
    files = sorted(f for f in os.listdir(dossier) if f.endswith(".png"))
    for fn in files:
        boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
        with open(os.path.join(dossier, fn), "rb") as f:
            img_bytes = f.read()
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\n{sous}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{fn}\"\r\n"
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
    return f"/home/adm1/aitools/ComfyUI/input/{sous}", len(files)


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
        time.sleep(4)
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


def graphe_ref_guide(perso, img_perso, img_squelette, graines, prefixe):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=img_perso)
    gi = n("guide", "LoadImage", image=img_squelette)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")
    ent = n("ech", "FluxKontextImageScale", image=src)
    g_ent = n("gech", "FluxKontextImageScale", image=gi)
    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, image1=ent, image2=g_ent)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_ref(perso), vae=vae, image1=ent, image2=g_ent)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent, vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/ref_{perso}_{gr}")
    return g


def graphe_fun_control(perso, img_ref, dir_squelettes, geste, prefixe, taille=640, nb_images=33, graine=21, lightning=False):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=img_ref)
    src = n("fmt", "ImageScale", image=src, upscale_method="lanczos", width=taille, height=taille, crop="center")
    sq = n("sq", "VHS_LoadImagesPath", directory=dir_squelettes)
    sq = n("sqfmt", "ImageScale", image=sq, upscale_method="bilinear", width=taille, height=taille, crop="center")

    hi = n("hi", "UNETLoader", unet_name="wan2.2_fun_control_high_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    lo = n("lo", "UNETLoader", unet_name="wan2.2_fun_control_low_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    if lightning:
        hi = n("hil", "LoraLoaderModelOnly", model=hi, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_HIGH_fp16.safetensors", strength_model=1.0)
        lo = n("lol", "LoraLoaderModelOnly", model=lo, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_LOW_fp16.safetensors", strength_model=1.0)
    hi = n("his", "ModelSamplingSD3", model=hi, shift=8.0)
    lo = n("los", "ModelSamplingSD3", model=lo, shift=8.0)
    tclip = n("tclip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    wvae = n("wvae", "VAELoader", vae_name="wan_2.1_vae.safetensors")
    wneg = n("wneg", "CLIPTextEncode", clip=tclip, text=NEGATIF_WAN)
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=prompt_wan(perso, geste))

    g["fc"] = {
        "class_type": "Wan22FunControlToVideo",
        "inputs": {
            "positive": wpos,
            "negative": wneg,
            "vae": wvae,
            "width": taille,
            "height": taille,
            "length": nb_images,
            "batch_size": 1,
            "ref_image": src,
            "control_video": sq,
        },
    }
    pas, cfg = (8, 1.0) if lightning else (20, 3.5)
    samp, sched = ("lcm", "beta") if lightning else ("euler", "simple")
    a_ = n(
        "ks1", "KSamplerAdvanced",
        model=hi, positive=["fc", 0], negative=["fc", 1], latent_image=["fc", 2],
        add_noise="enable", noise_seed=graine, steps=pas, cfg=cfg,
        sampler_name=samp, scheduler=sched, start_at_step=0, end_at_step=pas // 2,
        return_with_leftover_noise="enable",
    )
    b_ = n(
        "ks2", "KSamplerAdvanced",
        model=lo, positive=["fc", 0], negative=["fc", 1], latent_image=a_,
        add_noise="disable", noise_seed=graine, steps=pas, cfg=cfg,
        sampler_name=samp, scheduler=sched, start_at_step=pas // 2, end_at_step=10000,
        return_with_leftover_noise="disable",
    )
    vid = n("dec", "VAEDecode", samples=b_, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/{geste}")
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/{geste}", format="auto", codec="auto")
    return g


def exec_queue(nd, jobs):
    for fn in jobs:
        fn(nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["ref", "controle"])
    ap.add_argument("--persos", default="marius,kader,lucien")
    ap.add_argument("--squelette", default="", help="ref: image OpenPose frame 0 (attente.png)")
    ap.add_argument("--squelettes", default="", help="controle: dossier contenant pointe/ et tir/")
    ap.add_argument("--refs", default="", help="controle: perso=chemin,perso2=chemin2")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--graine", type=int, default=21)
    ap.add_argument("--taille", type=int, default=640)
    ap.add_argument("--lightning", action="store_true")
    args = ap.parse_args()

    persos = [p.strip() for p in args.persos.split(",") if p.strip()]
    graines = [int(x) for x in args.graines.split(",")]
    refs_map = {}
    if args.refs:
        for kv in args.refs.split(","):
            k, v = kv.split("=", 1)
            refs_map[k.strip()] = v.strip()

    par_noeud = {"gpu-a": [], "gpu-b": []}

    if args.etape == "ref":
        for i, p in enumerate(persos):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            def make_ref_job(perso=p):
                def run(noeud):
                    src_mag = preparer_source_magenta(perso)
                    img_p = televerser(src_mag, noeud)
                    img_s = televerser(args.squelette, noeud)
                    prefixe = f"neopetanque_hd/{perso}-ref3d-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_ref_guide(perso, img_p, img_s, graines, prefixe), noeud, f"HD OpenPose3D ref {perso}")
                    print(f"[{noeud}] ref 3D {perso} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, perso, "ref"))
                return run
            par_noeud[nd].append(make_ref_job(p))
    else:
        # gpu-a fait toutes les pointes, gpu-b fait tous les tirs en parallèle !
        for p in persos:
            for geste, nd in (("pointe", "gpu-a"), ("tir", "gpu-b")):
                def make_fc_job(perso=p, g=geste):
                    def run(noeud):
                        img_r = televerser(refs_map[perso], noeud)
                        sq_dir_local = os.path.join(args.squelettes, g)
                        sq_remote, n_imgs = televerser_dossier_squelettes(sq_dir_local, noeud)
                        prefixe = f"neopetanque_hd/{perso}-fc3d-{g}-{args.graine}-{time.strftime('%H%M%S')}"
                        pid = envoyer(
                            graphe_fun_control(perso, img_r, sq_remote, g, prefixe,
                                               taille=args.taille, nb_images=n_imgs,
                                               graine=args.graine, lightning=args.lightning),
                            noeud, f"HD Wan FunControl {perso} {g}",
                        )
                        print(f"[{noeud}] Wan Fun Control {perso} {g} ({n_imgs} imgs, {args.taille}px) -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, perso, f"fc_{g}"))
                    return run
                par_noeud[nd].append(make_fc_job(p, geste))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
