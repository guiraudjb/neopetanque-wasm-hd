#!/usr/bin/env python3
"""Pipeline complet OpenPose 3D -> Qwen-Image-Edit 2511 -> Wan 2.2 Fun Control 14B (gpu-a & gpu-b).

1. `ref`      : génère la référence vue au même angle que le squelette 3D frame 0
                en préservant 100 % de l'ADN canonique du personnage (Fanny World Tour).
2. `controle` : lance Wan 2.2 Fun Control 14B en parallèle sur gpu-a (pointe) et gpu-b (tir)
                à partir de la référence choisie et des 33 images OpenPose 3D.

Usage :
  python3 tools/gen_gestes_openpose_wan.py ref --perso fanny --squelette build/openpose3d/fanny/attente.png --graines 1,2,3
  python3 tools/gen_gestes_openpose_wan.py controle --perso fanny --ref <ref_choisie.png> --squelettes build/openpose3d/fanny --taille 640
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
WORK_DIR = os.path.join(REPO_HD, "build/wan_gestes_hd")
FANNY_CANON_DEBOUT = "/home/adm1/Projets/story/exemple asset fanny (sans fond - smart)/Haut_Vichy_Jupe_Classique/xy_00001_pose-Debout_classique_pose-unique_seed0.png"

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed limbs, extra arms, extra hands, extra balls, "
    "wrong outfit, pants, jeans, sneakers, text, watermark, skeleton lines, stick figure, "
    "camera pan, camera zoom, cluttered background, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，畸形的，三条腿，杂乱的背景"
)

FANNY_ADN_CORPS = (
    "the exact same young rockabilly woman from Picture 1: jet-black hair styled in a high updo bun "
    "with a red bandana tied in a bow at the top, red-and-white gingham short-sleeved collared shirt, "
    "classic red flared knee-length skirt, sheer dark brown-black tights, and black ankle boots. "
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading (NOT pixel art)."
)

PROMPT_REF_FANNY = (
    "Picture 1 shows the character to preserve faithfully. Picture 2 is an OpenPose skeleton drawn with colored "
    "lines on black: it is NOT a person, only the exact body pose, framing, and camera angle to copy. "
    "Redraw " + FANNY_ADN_CORPS + " "
    "Show her from behind in a three-quarter back view facing toward the LEFT of the image, matching the exact "
    "positions of head, shoulders, arms, hips, legs and feet of the skeleton in Picture 2: standing upright and "
    "relaxed, both feet close together. BOTH arms hang straight DOWN naturally along her sides exactly like Picture 2 "
    "(do NOT bend her right elbow up!). In her hanging RIGHT hand (on the right side of the image, down at thigh height), "
    "her fingers hold one TINY palm-sized silver metal petanque ball (7 cm diameter, the size of a small orange or billiard "
    "ball, fits easily inside one hand — NEVER a large bowling ball or disco ball!). Her left hand hangs empty. "
    "We see the back of her black rockabilly bun and red bandana bow (head facing away toward the left), the back of her "
    "red-and-white gingham shirt, her red flared skirt, sheer dark tights and black ankle boots. Full body visible from "
    "head to boots, plain flat solid magenta #FF00FF background, no shadow, no ground, no text, NEVER draw the skeleton lines."
)

PROMPTS_WAN_FANNY = {
    "pointe": (
        "Crisp HD 2D comic cel-shaded animation with clean dark ink outlines (NOT pixel art). "
        "Seen from behind in a three-quarter back view facing the left of the image, " + FANNY_ADN_CORPS + " "
        "She bends her knees into a graceful crouch with feet planted together, rests her left hand on her left knee, "
        "swings her straight right arm back like a pendulum, then swings it forward smoothly underhand in front of her body "
        "toward the left of the image. When her right arm swings forward it passes IN FRONT OF her chest and is hidden by "
        "her back — NEVER behind her back or behind her neck — only her open right hand emerges beyond her left shoulder "
        "pointing forward toward the left. Empty hands (no ball, no object), feet never move, "
        "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
    ),
    "tir": (
        "Crisp HD 2D comic cel-shaded animation with clean dark ink outlines (NOT pixel art). "
        "Seen from behind in a three-quarter back view facing the left of the image, " + FANNY_ADN_CORPS + " "
        "Standing upright with feet planted together, she swings her straight right arm far back like a pendulum, "
        "then swings it forward underhand with power in front of her body toward the upper left of the image. "
        "When her right arm swings forward it passes IN FRONT OF her torso and is hidden by her back — NEVER behind her "
        "back or neck — only her open right hand emerges beyond her left shoulder pointing toward the upper left while "
        "her left arm balances behind. Empty hands (no ball, no object), feet never move, "
        "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
    ),
}


def preparer_canon_magenta(src_path, dst_path):
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    im = Image.open(src_path).convert("RGBA")
    # Centrer la silhouette plein pied dans un carré 1024x1024 fond magenta pur
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    k = min(900 / im.width, 940 / im.height)
    nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im = im.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (1024, 1024), (255, 0, 255))
    bg.paste(im, ((1024 - nw) // 2, (1024 - nh) // 2), im)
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


def graphe_ref_guide(img_perso, img_squelette, graines, prefixe):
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
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=PROMPT_REF_FANNY, vae=vae, image1=ent, image2=g_ent)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent, vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/ref_fanny_{gr}")
    return g


def graphe_fun_control(img_ref, dir_squelettes, geste, prefixe, taille=640, nb_images=33, graine=7, lightning=False):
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
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=PROMPTS_WAN_FANNY[geste])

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["ref", "controle"])
    ap.add_argument("--perso", default="fanny")
    ap.add_argument("--squelette", default="", help="ref: image OpenPose frame 0 (attente.png)")
    ap.add_argument("--squelettes", default="", help="controle: dossier contenant pointe/ et tir/")
    ap.add_argument("--ref", default="", help="controle: référence retenue")
    ap.add_argument("--graines", default="1,2,3")
    ap.add_argument("--graine", type=int, default=7)
    ap.add_argument("--gestes", default="pointe,tir", help="controle: pointe,tir ou pointe seul")
    ap.add_argument("--taille", type=int, default=640)
    ap.add_argument("--lightning", action="store_true")
    ap.add_argument("--noeud", default="gpu-a")
    args = ap.parse_args()

    out_perso = os.path.join(WORK_DIR, args.perso)
    if args.etape == "ref":
        canon_mag = preparer_canon_magenta(FANNY_CANON_DEBOUT, os.path.join(out_perso, "fanny_canon_magenta.png"))
        img_p = televerser(canon_mag, args.noeud)
        img_s = televerser(args.squelette, args.noeud)
        graines = [int(x) for x in args.graines.split(",")]
        prefixe = f"neopetanque_hd/{args.perso}-ref3d-{time.strftime('%H%M%S')}"
        pid = envoyer(graphe_ref_guide(img_p, img_s, graines, prefixe), args.noeud, f"HD OpenPose3D ref {args.perso}")
        print(f"[{args.noeud}] ref 3D {args.perso} -> {pid}", flush=True)
        attendre(pid, args.noeud, os.path.join(out_perso, "ref"))
    else:
        gestes = [g.strip() for g in args.gestes.split(",") if g.strip()]
        if len(gestes) == 1:
            # 1 geste demandé : 2 graines en parallèle sur gpu-a et gpu-b pour garder le meilleur !
            taches = [(gestes[0], "gpu-a", args.graine, f"fc_{gestes[0]}_v2_a"),
                      (gestes[0], "gpu-b", args.graine + 6, f"fc_{gestes[0]}_v2_b")]
        else:
            taches = [(gestes[0], "gpu-a", args.graine, f"fc_{gestes[0]}"),
                      (gestes[1], "gpu-b", args.graine, f"fc_{gestes[1]}")]

        def run_one(geste, nd, gr, out_sub):
            img_r = televerser(args.ref, nd)
            sq_dir_local = os.path.join(args.squelettes, geste)
            sq_remote, n_imgs = televerser_dossier_squelettes(sq_dir_local, nd)
            prefixe = f"neopetanque_hd/{args.perso}-fc3d-{geste}-{gr}-{time.strftime('%H%M%S')}"
            pid = envoyer(
                graphe_fun_control(img_r, sq_remote, geste, prefixe, taille=args.taille, nb_images=n_imgs,
                                   graine=gr, lightning=args.lightning),
                nd, f"HD Wan FunControl {args.perso} {geste} s{gr}",
            )
            print(f"[{nd}] Wan Fun Control {args.perso} {geste} s{gr} ({n_imgs} imgs, {args.taille}px) -> {pid}", flush=True)
            attendre(pid, nd, os.path.join(out_perso, out_sub))

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futs = [ex.submit(run_one, g, nd, gr, sub) for g, nd, gr, sub in taches]
            for fut in futs:
                fut.result()


if __name__ == "__main__":
    main()
