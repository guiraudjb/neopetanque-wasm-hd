#!/usr/bin/env python3
"""Pipeline World Tour HD (ComfyUI gpu-a & gpu-b) pour les 2 nouvelles championnes internationales
(Amina - Dakar / Afrique & Mei - Bangkok / Asie) et leurs 2 nouveaux décors + sols :
  1. `foundations` :
     - 2 décors panoramiques 16:9 peints HD (decor_afrique, decor_asie) dans le même style que village/parc/plage
     - 2 textures de sol HD 1024x1024 (sol_laterite, sol_temple)
     - 2 poses debout de face HD 768x1024 fond magenta #FF00FF (amina/base, mei/base) avec 200px de headroom
  2. `keyframes` :
     - Portraits gros plan (portrait_amina, portrait_mei) dérivés de base.png (100% même ADN)
     - Fins d'intro animée (intro_amina_fin, intro_mei_fin)
     - Peaks joie & déception (amina/peak_{joie,deception}, mei/peak_{joie,deception})
     - Références 3/4 dos mains vides alignées sur OpenPose 3D (amina/ref_dos, mei/ref_dos)
  3. `videos` :
     - 2 intros Wan 2.2 FLF 14B (17 frames -> 7 frames)
     - 4 réactions Wan 2.2 FLF 14B (576x768, 17 frames -> 6 frames)
     - 4 gestes OpenPose 3D Wan 2.2 Fun Control 14B (640x640, 33 frames, 20 steps cfg=3.5 -> 9 pointe + 9 tir)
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
WORK_DIR = os.path.join(REPO_HD, "build/world_tour_hd")
FANNY_BASE = os.path.join(REPO_HD, "build/wan_reactions_hd/fanny/base.png")
FANNY_PORTRAIT = os.path.join(HD_BRUT, "portrait_fanny.png")
SKEL_DIR = os.path.join(REPO_HD, "build/openpose3d/fanny_v2")
DECOR_REF = os.path.join(REPO_HD, "../forkAGYNeoPetanque/assets/brut/decor_village.png")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed face, deformed hands, extra arms, extra fingers, extra legs, "
    "ball, bowling ball, object in hand, skeleton lines, stick figure, twisted feet, "
    "text, watermark, subtitle, cluttered background, camera zoom, camera pan, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，畸形的"
)

STYLE_PERSO = (
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading "
    "(NOT pixel art, NOT 3D render), matching the exact art style of Picture 1. "
    "Plain flat solid magenta #FF00FF background, no shadow, no ground, no text, no watermark. "
)

ADN = {
    "amina": (
        "Amina, a charismatic young West African female petanque champion with luminous rich dark-brown ebony skin, "
        "long black box braids tied high in a stylish topknot bun wrapped with a vibrant golden-yellow and emerald-green "
        "African wax-print headband, warm dark expressive eyes, bright confident smile, wearing a fitted emerald-green "
        "short-sleeved athletic polo shirt with golden-yellow collar and wax-print sleeve trim, cream-beige tailored "
        "trousers with a brown belt, and clean white athletic sneakers"
    ),
    "mei": (
        "Mei, a young East/Southeast Asian female petanque champion with unmistakable authentic Asian facial features "
        "(distinctive almond-shaped dark brown eyes with delicate epicanthic fold, refined Asian cheekbones, delicate nose, "
        "warm light-olive skin, serene confident smile), sleek glossy jet-black hair tied back in a high ponytail with a "
        "small crimson-red hair tie, wearing a COMPLETELY CLEAN plain smooth crisp white short-sleeved athletic polo shirt "
        "with a neat solid crimson-red collar and thin crimson sleeve cuffs (strictly NO tie, NO ribbon, NO bow, NO logo, "
        "NO badge, NO necklace), a dark navy-blue pleated athletic skirt, and clean white-and-red athletic sneakers"
    ),
}

DETAIL_DOS = {
    "amina": "the back of her black box-braids high bun wrapped in a gold-and-emerald wax headband, emerald-green polo shirt with gold trim, cream-beige trousers and white sneakers",
    "mei": "the back of her sleek glossy jet-black high ponytail with a small crimson hair tie, plain smooth white athletic polo shirt with neat solid crimson collar and thin red cuffs (no prints, no ribbons), dark navy pleated athletic skirt, and white-and-red sneakers",
}

DECOR_PROMPTS = {
    "decor_afrique": (
        "Redraw Picture 1 in the EXACT same lush hand-painted 2D arcade game illustration style, horizon height, "
        "and sunlit warm composition, transforming the scenery into a vibrant sunny West African public square in Dakar "
        "(Place des Baobabs): majestic sculptural baobab trees casting dappled shade, warm ochre and terracotta colonial "
        "buildings with bright turquoise wooden shutters, colorful African wax-fabric market awnings, terracotta flower "
        "pots, and a wide sunlit reddish-ochre sandy courtyard stretching seamlessly across the bottom foreground edge. "
        "Clear bright blue sky with soft sunlit white clouds, ZERO people, ZERO text, ZERO watermark."
    ),
    "decor_asie": (
        "Redraw Picture 1 in the EXACT same lush hand-painted 2D arcade game illustration style, horizon height, "
        "and sunlit warm composition, transforming the scenery into a radiant sunny Southeast Asian temple esplanade in "
        "Bangkok (Temple des Lotus): an ornate traditional Thai pavilion and temple with gleaming golden spires and "
        "crimson-red tiled roofs in the center background, lush tropical palms and frangipani trees, a tranquil lotus "
        "pond border, warm hanging red-and-gold lanterns, and a wide sunlit pale stone-and-gravel courtyard stretching "
        "seamlessly across the bottom foreground edge. Clear bright blue sky with soft white clouds, ZERO people, ZERO text."
    ),
}

SOL_PROMPTS = {
    "sol_laterite": (
        (178, 102, 68),
        "Overhead top-down flat seamless texture of a sunlit West African petanque court made of compacted warm "
        "reddish-ochre laterite earth (terre rouge laterite). Natural fine dusty terracotta-ochre clay with subtle "
        "warm sienna and pale sand specks and tiny scattered pebbles. Clean hand-painted 2D HD game illustration style "
        "(NOT pixel art). Perfectly uniform even top-down lighting, completely isotropic with NO grid, NO stripes, NO footprints.",
    ),
    "sol_temple": (
        (188, 182, 168),
        "Overhead top-down flat seamless texture of a sunlit Asian temple courtyard petanque court made of fine "
        "crushed pale granite and light sandstone gravel. Harmonious bright pearl-ivory, warm light grey and subtle "
        "pale ochre fine mineral grit and tiny rounded pebbles. Clean hand-painted 2D HD game illustration style "
        "(NOT pixel art). Perfectly uniform even top-down lighting, completely isotropic with NO grid, NO stripes, NO footprints.",
    ),
}


def televerser(chemin, noeud):
    nom = f"npwt-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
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


def graphe_edit(image1_remote, prompt_txt, graines, prefixe, nom_sortie, image2_remote=None):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src1 = n("img1", "LoadImage", image=image1_remote)
    ent1 = n("ech1", "FluxKontextImageScale", image=src1)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")

    enc_extra = {"image1": ent1}
    if image2_remote:
        src2 = n("img2", "LoadImage", image=image2_remote)
        ent2 = n("ech2", "FluxKontextImageScale", image=src2)
        enc_extra["image2"] = ent2

    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, **enc_extra)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_txt, vae=vae, **enc_extra)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=(enc_extra["image2"] if image2_remote else ent1), vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/{nom_sortie}_{gr}")
    return g


def graphe_flf(img_debut, img_fin, prompt_txt, prefixe, nom, w, h, images=17, graine=13):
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
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=prompt_txt)

    g["flf"] = {
        "class_type": "WanFirstLastFrameToVideo",
        "inputs": {
            "positive": wpos, "negative": wneg, "vae": wvae,
            "start_image": src, "end_image": dern,
            "width": w, "height": h, "length": images, "batch_size": 1,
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
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/{nom}")
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/{nom}", format="auto", codec="auto")
    return g


def graphe_fun_control(ref_remote, ctrl_remotes, prompt_txt, prefixe, nom, taille=640, graine=13):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    ref = n("ref", "LoadImage", image=ref_remote)
    ref = n("ref_s", "ImageScale", image=ref, upscale_method="lanczos", width=taille, height=taille, crop="center")

    ctrl_batch = None
    for idx, cr in enumerate(ctrl_remotes):
        im = n(f"c{idx}", "LoadImage", image=cr)
        if ctrl_batch is None:
            ctrl_batch = im
        else:
            ctrl_batch = n(f"cb{idx}", "ImageBatch", image1=ctrl_batch, image2=im)
    ctrl_batch = n("ctrl_s", "ImageScale", image=ctrl_batch, upscale_method="lanczos", width=taille, height=taille, crop="center")

    hi = n("hi", "UNETLoader", unet_name="wan2.2_fun_control_high_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    lo = n("lo", "UNETLoader", unet_name="wan2.2_fun_control_low_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    hi = n("his", "ModelSamplingSD3", model=hi, shift=8.0)
    lo = n("los", "ModelSamplingSD3", model=lo, shift=8.0)
    tclip = n("tclip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    wvae = n("wvae", "VAELoader", vae_name="wan_2.1_vae.safetensors")
    wneg = n("wneg", "CLIPTextEncode", clip=tclip, text=NEGATIF_WAN)
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=prompt_txt)

    g["fc"] = {
        "class_type": "Wan22FunControlToVideo",
        "inputs": {
            "positive": wpos, "negative": wneg, "vae": wvae,
            "width": taille, "height": taille, "length": len(ctrl_remotes), "batch_size": 1,
            "ref_image": ref, "control_video": ctrl_batch,
        },
    }
    a = n(
        "ks1", "KSamplerAdvanced",
        model=hi, positive=["fc", 0], negative=["fc", 1], latent_image=["fc", 2],
        add_noise="enable", noise_seed=graine, steps=20, cfg=3.5, sampler_name="euler", scheduler="simple",
        start_at_step=0, end_at_step=10, return_with_leftover_noise="enable",
    )
    b = n(
        "ks2", "KSamplerAdvanced",
        model=lo, positive=["fc", 0], negative=["fc", 1], latent_image=a,
        add_noise="disable", noise_seed=graine, steps=20, cfg=3.5, sampler_name="euler", scheduler="simple",
        start_at_step=10, end_at_step=10000, return_with_leftover_noise="disable",
    )
    vid = n("dec", "VAEDecode", samples=b, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/{nom}")
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/{nom}", format="auto", codec="auto")
    return g


def exec_queue(nd, jobs):
    for fn in jobs:
        fn(nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["foundations", "keyframes", "videos_flf", "videos_gestes"])
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--graine", type=int, default=13)
    args = ap.parse_args()
    graines = [int(x) for x in args.graines.split(",")]
    os.makedirs(WORK_DIR, exist_ok=True)
    par_noeud = {"gpu-a": [], "gpu-b": []}

    if args.etape == "foundations":
        # gpu-a: decor_afrique, sol_laterite, amina base ; gpu-b: decor_asie, sol_temple, mei base
        for nd, dec_nom, sol_nom, pnom in (
            ("gpu-a", "decor_afrique", "sol_laterite", "amina"),
            ("gpu-b", "decor_asie",    "sol_temple",   "mei"),
        ):
            def make_dec(dn=dec_nom):
                def run(noeud):
                    rem = televerser(DECOR_REF, noeud)
                    pref = f"neopetanque_hd/wt-{dn}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, DECOR_PROMPTS[dn], graines, pref, dn), noeud, f"WT {dn}")
                    print(f"[{noeud}] {dn} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, dn))
                return run

            def make_sol(sn=sol_nom):
                def run(noeud):
                    col, pr = SOL_PROMPTS[sn]
                    sp = os.path.join(WORK_DIR, f"seed_{sn}.png")
                    Image.new("RGB", (1024, 1024), col).save(sp)
                    rem = televerser(sp, noeud)
                    pref = f"neopetanque_hd/wt-{sn}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, pr, graines, pref, sn), noeud, f"WT {sn}")
                    print(f"[{noeud}] {sn} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, sn))
                return run

            def make_perso(pn=pnom):
                def run(noeud):
                    rem = televerser(FANNY_BASE, noeud)
                    pr = (
                        f"Replace the woman in Picture 1 with {ADN[pn]}. "
                        "Keep the EXACT same full-body standing upright front-facing pose, exact same height, scale, "
                        "bottom foot position, generous headroom above the head, and exact same crisp HD 2D comic "
                        "cel-shaded art style with clean dark ink outlines. Arms relaxed naturally at her sides, "
                        "friendly confident expression looking straight at the viewer. " + STYLE_PERSO
                    )
                    pref = f"neopetanque_hd/wt-base-{pn}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, pr, graines, pref, f"base_{pn}"), noeud, f"WT base {pn}")
                    print(f"[{noeud}] base {pn} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "base"))
                return run

            par_noeud[nd].extend([make_dec(), make_sol(), make_perso()])

    elif args.etape == "keyframes":
        # gpu-a: amina (portrait, intro_fin, peak_joie, peak_deception, ref_dos)
        # gpu-b: mei   (portrait, intro_fin, peak_joie, peak_deception, ref_dos)
        skel0 = os.path.join(SKEL_DIR, "attente.png")
        for nd, pnom in (("gpu-a", "amina"), ("gpu-b", "mei")):
            def make_kf(pn=pnom):
                def run(noeud):
                    base_p = os.path.join(WORK_DIR, pn, "base.png")
                    b_rem = televerser(base_p, noeud)
                    fp_rem = televerser(FANNY_PORTRAIT, noeud)
                    sk_rem = televerser(skel0, noeud)

                    # 1) Portrait gros plan (cadrage identique à portrait_fanny.png)
                    pr_port = (
                        f"Close-up head-and-shoulders portrait of {ADN[pn]} from Picture 1, matching the exact "
                        "close-up framing, head size, shoulders position and centered composition of Picture 2. "
                        "Looking directly at the viewer with a charismatic confident champion expression. " + STYLE_PERSO
                    )
                    pid = envoyer(graphe_edit(b_rem, pr_port, [1, 2], f"neopetanque_hd/wt-port-{pn}", f"portrait_{pn}", image2_remote=fp_rem),
                                  noeud, f"WT portrait {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "portrait"))

                    # 2) Peak joie
                    pr_joie = (
                        f"Keep the EXACT same character ({ADN[pn]}), exact same framing, head height, scale and foot "
                        "position as Picture 1. She celebrates joyfully with BOTH arms raised high in the air pumping "
                        "her fists in a triumphant victory cheer, big radiant open smile, sparkling eyes! " + STYLE_PERSO
                    )
                    pid = envoyer(graphe_edit(b_rem, pr_joie, [1, 2], f"neopetanque_hd/wt-joie-{pn}", f"{pn}_joie"),
                                  noeud, f"WT joie {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "peak_joie"))

                    # 3) Peak deception
                    pr_dec = (
                        f"Keep the EXACT same character ({ADN[pn]}), exact same framing, head height, scale and foot "
                        "position as Picture 1. She reacts with dramatic disappointment: shoulders slumped slightly, "
                        "both hands raised to her cheeks or head in dismay, eyebrows furrowed sadly, disappointed frown. " + STYLE_PERSO
                    )
                    pid = envoyer(graphe_edit(b_rem, pr_dec, [1, 2], f"neopetanque_hd/wt-dec-{pn}", f"{pn}_deception"),
                                  noeud, f"WT deception {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "peak_deception"))

                    # 4) Référence 3/4 dos mains vides alignée sur OpenPose 3D (228° gauche)
                    pr_dos = (
                        "Picture 1 shows the character to preserve faithfully. Picture 2 is an OpenPose skeleton drawn "
                        "with colored lines on black: it is NOT a person, only the exact body pose, framing, and camera angle to copy. "
                        f"Redraw {ADN[pn]} from behind in a three-quarter back view facing toward the LEFT of the image, "
                        "matching the exact positions of head, shoulders, arms, hips, legs and feet of Picture 2: standing "
                        "upright and relaxed, both feet close together and BOTH shoes pointing naturally toward the LEFT "
                        "(same direction as head and body). BOTH arms hang straight DOWN along her sides, BOTH hands completely EMPTY "
                        f"(NO ball, NO object). We clearly see {DETAIL_DOS[pn]}. Full body visible head to shoes, "
                        "plain flat solid magenta #FF00FF background, NEVER draw the skeleton lines. " + STYLE_PERSO
                    )
                    pid = envoyer(graphe_edit(b_rem, pr_dos, [1, 2], f"neopetanque_hd/wt-dos-{pn}", f"dos_{pn}", image2_remote=sk_rem),
                                  noeud, f"WT dos {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "ref_dos"))
                return run
            par_noeud[nd].append(make_kf())

    elif args.etape == "videos_flf":
        # Intro fin (Qwen-Edit depuis portrait.png homologué) + Wan FLF intro + Wan FLF joie + Wan FLF deception
        # gpu-a = amina, gpu-b = mei
        for nd, pnom in (("gpu-a", "amina"), ("gpu-b", "mei")):
            def make_flf(pn=pnom):
                def run(noeud):
                    port_p = os.path.join(WORK_DIR, pn, "portrait.png")
                    p_rem = televerser(port_p, noeud)
                    if pn == "amina":
                        pr_fin = (
                            f"Keep the EXACT same character ({ADN[pn]}), exact same framing, head position and scale as Picture 1. "
                            "She flashes a radiant, charismatic proud champion smile showing bright teeth, one eyebrow "
                            "playfully raised with sparkling confident eyes! " + STYLE_PERSO
                        )
                        pr_wan_intro = (
                            f"Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of {ADN[pn]}. "
                            "Her expression shifts into a dazzling proud champion smile with a playful confident eyebrow raise. "
                            "Head stays almost still, clean dark ink lines, static camera, plain flat solid magenta background."
                        )
                    else:
                        pr_fin = (
                            f"Keep the EXACT same character ({ADN[pn]}), exact same framing, head position and scale as Picture 1. "
                            "She narrows her dark eyes with intense serene championship focus and curves her lips into a "
                            "cool, knowing, confident master smirk! " + STYLE_PERSO
                        )
                        pr_wan_intro = (
                            f"Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of {ADN[pn]}. "
                            "Her eyes smoothly narrow with calm championship focus as a serene confident smirk forms on her lips. "
                            "Head stays almost still, clean dark ink lines, static camera, plain flat solid magenta background."
                        )
                    # 1) Intro end keyframe
                    pid = envoyer(graphe_edit(p_rem, pr_fin, [1], f"neopetanque_hd/wt-ifin-{pn}", f"intro_fin_{pn}"),
                                  noeud, f"WT intro fin {pn}")
                    fin_files = attendre(pid, noeud, os.path.join(WORK_DIR, pn, "intro_fin"))
                    fin_rem = televerser(fin_files[0], noeud)

                    # 2) Intro FLF (512x512, 17 frames)
                    pid = envoyer(graphe_flf(p_rem, fin_rem, pr_wan_intro, f"neopetanque_hd/wt-intro-{pn}", f"intro_{pn}", 512, 512, 17, args.graine),
                                  noeud, f"WT Wan intro {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "flf_intro"))

                    # 3) Joie FLF (576x768, 17 frames)
                    b_rem = televerser(os.path.join(WORK_DIR, pn, "base.png"), noeud)
                    pj_rem = televerser(os.path.join(WORK_DIR, pn, "peak_joie.png"), noeud)
                    pr_j = (
                        f"Smooth crisp HD 2D comic cel-shaded animation. Front-facing portrait of {ADN[pn]}. "
                        "Starting from a relaxed standing pose, she bursts into an energetic joyful celebration, "
                        "raising both arms and pumping fists in triumph with a huge radiant smile. Static camera, plain magenta background."
                    )
                    pid = envoyer(graphe_flf(b_rem, pj_rem, pr_j, f"neopetanque_hd/wt-reacj-{pn}", f"{pn}_joie", 576, 768, 17, args.graine),
                                  noeud, f"WT Wan joie {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "flf_joie"))

                    # 4) Deception FLF (576x768, 17 frames)
                    pd_rem = televerser(os.path.join(WORK_DIR, pn, "peak_deception.png"), noeud)
                    pr_d = (
                        f"Smooth crisp HD 2D comic cel-shaded animation. Front-facing portrait of {ADN[pn]}. "
                        "Starting from a standing pose, she reacts with clear disappointment, slumping her shoulders "
                        "and raising her hands to her face in dismay with a sad expression. Static camera, plain magenta background."
                    )
                    pid = envoyer(graphe_flf(b_rem, pd_rem, pr_d, f"neopetanque_hd/wt-reacd-{pn}", f"{pn}_deception", 576, 768, 17, args.graine),
                                  noeud, f"WT Wan deception {pn}")
                    attendre(pid, noeud, os.path.join(WORK_DIR, pn, "flf_deception"))
                return run
            par_noeud[nd].append(make_flf())

    else:
        # videos_gestes : 4 Wan 2.2 Fun Control 14B (gpu-a: amina pointe & tir, gpu-b: mei pointe & tir)
        for nd, pnom in (("gpu-a", "amina"), ("gpu-b", "mei")):
            for geste in ("pointe", "tir"):
                def make_g(pn=pnom, gs=geste):
                    def run(noeud):
                        ref_p = os.path.join(WORK_DIR, pn, "ref_dos.png")
                        ref_rem = televerser(ref_p, noeud)
                        ctrl_dir = os.path.join(SKEL_DIR, gs)
                        ctrl_files = sorted(os.path.join(ctrl_dir, fn) for fn in os.listdir(ctrl_dir) if fn.endswith(".png"))
                        ctrl_rems = [televerser(cf, noeud) for cf in ctrl_files]
                        if gs == "pointe":
                            pr = (
                                f"Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines (NOT pixel art). "
                                f"Seen from behind in a three-quarter back view facing the LEFT of the image, {ADN[pn]}. "
                                "She bends her knees into a petanque crouch with both feet planted together pointing toward the left, "
                                "rests her left hand on her left knee, swings her straight right arm back like a pendulum, "
                                "then swings it forward smoothly underhand in front of her body toward the left of the image. "
                                "When her right arm swings forward it passes IN FRONT OF her chest and is hidden by her back — "
                                "NEVER behind her back or behind her neck — only her open right hand emerges beyond her left shoulder "
                                "pointing forward toward the left. Empty hands (no ball, no object), feet never move and stay pointed left, "
                                "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
                            )
                        else:
                            pr = (
                                f"Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines (NOT pixel art). "
                                f"Seen from behind in a three-quarter back view facing the LEFT of the image, {ADN[pn]}. "
                                "Standing upright with both feet planted together pointing toward the left, she swings her straight right arm "
                                "far back like a pendulum, then swings it forward underhand with power in front of her body toward the upper left. "
                                "When her right arm swings forward it passes IN FRONT OF her torso and is hidden by her back — "
                                "NEVER behind her back or behind her neck — only her open right hand emerges beyond her left shoulder. "
                                "Empty hands (no ball, no object), feet never move and stay pointed left, "
                                "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
                            )
                        pref = f"neopetanque_hd/wt-fc-{pn}-{gs}-{time.strftime('%H%M%S')}"
                        pid = envoyer(graphe_fun_control(ref_rem, ctrl_rems, pr, pref, f"{pn}_{gs}", 640, args.graine),
                                      noeud, f"WT FC {pn} {gs}")
                        print(f"[{noeud}] FunControl {pn} {gs} ({len(ctrl_rems)} imgs) -> {pid}", flush=True)
                        attendre(pid, noeud, os.path.join(WORK_DIR, pn, f"fc_{gs}"))
                    return run
                par_noeud[nd].append(make_g())

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
