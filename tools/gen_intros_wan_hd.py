#!/usr/bin/env python3
"""Pipeline HD Qwen-Image-Edit 2511 + Wan 2.2 FLF 14B (ComfyUI gpu-a & gpu-b)
pour générer les animations d'intro HD (clin d'œil de Fanny + expressions de Marius, Kader, Lucien)
directement à partir des portraits HD canoniques dans assets/hd_brut/portrait_<perso>.png.

Usage :
  python3 tools/gen_intros_wan_hd.py ref    # génère les images clés de fin (2 graines par perso)
  python3 tools/gen_intros_wan_hd.py video --fins fanny=...,marius=...,kader=...,lucien=...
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
WORK_DIR = os.path.join(REPO_HD, "build/wan_intros_hd")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, lowres, blurry, deformed face, extra eyes, melting face, flickering, "
    "text, watermark, subtitle, cluttered background, camera zoom, camera pan, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，画得不好的脸部，畸形的，毁容的，静止不动的画面"
)

STYLE_LOCK = (
    "Keep the EXACT same character, exact same face proportions, hair, headwear, clothes, colors, "
    "framing, head position, and exact same crisp HD 2D comic cel-shaded illustration style with clean "
    "dark ink outlines and smooth shading (NOT pixel art). Plain flat solid magenta #FF00FF background, "
    "no text, no watermark. "
)

PROMPTS_FIN = {
    "fanny": (
        STYLE_LOCK
        + "She gives a charming, playful wink at the viewer: ONLY her left eye (on the right side of the image) "
        "is gracefully closed in a cute curved eyelash wink line, while her right piercing blue eye (on the left "
        "side of the image) stays wide open looking directly at the viewer. Her bright red lips curve into a "
        "slightly warmer, confident smile. Keep her black rockabilly bun, short bangs, red bandana bow, and "
        "red-and-white gingham shirt completely identical."
    ),
    "marius": (
        STYLE_LOCK
        + "He raises one thick grey eyebrow high with a sly, knowing, mischievous grin, as if to say 'you will see', "
        "his white moustache lifted by a wide confident smile, warm crinkles around his brown eyes. "
        "Keep his flat cap, blue striped shirt, and exact framing completely identical."
    ),
    "kader": (
        STYLE_LOCK
        + "He narrows his dark eyes slightly with an intense, determined, confident smirk on his lips, "
        "eyebrows slightly knit and one corner of his mouth raised like a champion sure to win. "
        "Keep his short black hair, light stubble, green tracksuit with white stripes, and exact framing completely identical."
    ),
    "lucien": (
        STYLE_LOCK
        + "He bursts into a huge, hearty, joyful laugh: BOTH of his eyes are squeezed happily shut into joyful "
        "curved laughing arcs behind his round black glasses, cheeks pushed high and rosy, mouth wide open laughing. "
        "Keep his straw hat with red ribbon, round black glasses, yellow polo shirt, and exact framing completely identical."
    ),
}

PROMPTS_WAN = {
    "fanny": (
        "Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of a young woman with black rockabilly hair, "
        "red bandana bow, blue eyes, red lipstick and red gingham shirt looking at the viewer. "
        "She smiles warmly and smoothly closes ONLY her right eye (left side of the image) in a charming playful wink, "
        "while her other blue eye stays wide open. Head stays still, clean ink lines, static camera, plain flat magenta background."
    ),
    "marius": (
        "Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of an older Provencal man with grey flat cap, "
        "white moustache and blue striped shirt looking at the viewer. "
        "His facial expression smoothly shifts into a sly, mischievous confident grin as he raises one eyebrow. "
        "Head stays almost still, clean ink lines, static camera, plain flat magenta background."
    ),
    "kader": (
        "Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of an athletic young man with short black hair, "
        "light stubble and green tracksuit looking at the viewer. "
        "His eyes smoothly narrow with intense focus as a confident champion smirk forms on his lips. "
        "Head stays almost still, clean ink lines, static camera, plain flat magenta background."
    ),
    "lucien": (
        "Smooth crisp HD 2D comic cel-shaded animation, close-up portrait of a jolly chubby man with straw hat, "
        "round black glasses and yellow shirt looking at the viewer. "
        "He smoothly bursts into a big hearty laugh, squeezing both eyes happily shut behind his round glasses with cheeks raised. "
        "Head stays almost still, clean ink lines, static camera, plain flat magenta background."
    ),
}

NOEUD_PAR_PERSO = {
    "fanny": "gpu-a",
    "marius": "gpu-a",
    "kader": "gpu-b",
    "lucien": "gpu-b",
}


def preparer_entree_magenta(perso):
    """Assure une entrée 1024x1024 RGB sur fond magenta #FF00FF pur (important pour Fanny RGBA)."""
    src = os.path.join(HD_BRUT, f"portrait_{perso}.png")
    out_dir = os.path.join(WORK_DIR, perso)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "start_magenta.png")
    im = Image.open(src)
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, (255, 0, 255))
        bg.paste(im, (0, 0), im)
        bg.save(dst)
    else:
        im.convert("RGB").save(dst)
    return dst


def televerser(chemin, noeud):
    nom = f"neopetanque-hd-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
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
        ).encode()
        + img_bytes
        + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    req = urllib.request.Request(
        f"{NOEUDS[noeud]}/upload/image",
        data=body,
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


def graphe_ref(image, graines, prefixe, perso):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=image)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")
    ent = n("ech", "FluxKontextImageScale", image=src)
    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, image1=ent)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=PROMPTS_FIN[perso], vae=vae, image1=ent)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent, vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/fin_{perso}_{gr}")
    return g


def graphe_flf(img_debut, img_fin, prefixe, perso, taille=768, images=17, graine=13):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=img_debut)
    src = n("fmt", "ImageScale", image=src, upscale_method="lanczos", width=taille, height=taille, crop="center")
    dern = n("imgf", "LoadImage", image=img_fin)
    dern = n("fmtf", "ImageScale", image=dern, upscale_method="lanczos", width=taille, height=taille, crop="center")

    hi = n("hi", "UNETLoader", unet_name="wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    lo = n("lo", "UNETLoader", unet_name="wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    hi = n("hil", "LoraLoaderModelOnly", model=hi, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_HIGH_fp16.safetensors", strength_model=1.0)
    lo = n("lol", "LoraLoaderModelOnly", model=lo, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_LOW_fp16.safetensors", strength_model=1.0)
    hi = n("his", "ModelSamplingSD3", model=hi, shift=8.0)
    lo = n("los", "ModelSamplingSD3", model=lo, shift=8.0)
    tclip = n("tclip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    wvae = n("wvae", "VAELoader", vae_name="wan_2.1_vae.safetensors")
    wneg = n("wneg", "CLIPTextEncode", clip=tclip, text=NEGATIF_WAN)
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=PROMPTS_WAN[perso])

    g["flf"] = {
        "class_type": "WanFirstLastFrameToVideo",
        "inputs": {
            "positive": wpos,
            "negative": wneg,
            "vae": wvae,
            "start_image": src,
            "end_image": dern,
            "width": taille,
            "height": taille,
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
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/flf_{perso}")
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/flf_{perso}", format="auto", codec="auto")
    return g


def executer_sur_noeud(noeud, taches):
    for fn in taches:
        fn(noeud)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["ref", "video"])
    ap.add_argument("--persos", default="fanny,marius,kader,lucien")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--fins", default="", help="perso=chemin,perso2=chemin2")
    ap.add_argument("--taille", type=int, default=768)
    ap.add_argument("--images", type=int, default=17)
    ap.add_argument("--graine", type=int, default=13)
    args = ap.parse_args()

    persos = [p.strip() for p in args.persos.split(",") if p.strip()]
    graines = [int(x) for x in args.graines.split(",")]
    fins_map = {}
    if args.fins:
        for kv in args.fins.split(","):
            k, v = kv.split("=", 1)
            fins_map[k.strip()] = v.strip()

    par_noeud = {"gpu-a": [], "gpu-b": []}
    for p in persos:
        noeud = NOEUD_PAR_PERSO[p]
        if args.etape == "ref":
            def job_ref(nd, perso=p):
                start_path = preparer_entree_magenta(perso)
                img_remote = televerser(start_path, nd)
                prefixe = f"neopetanque_hd/{perso}-ref-{time.strftime('%H%M%S')}"
                pid = envoyer(graphe_ref(img_remote, graines, prefixe, perso), nd, f"HD Intro ref {perso}")
                print(f"[{nd}] ref {perso} -> {pid}", flush=True)
                attendre(pid, nd, os.path.join(WORK_DIR, perso, "ref"))
            par_noeud[noeud].append(job_ref)
        else:
            def job_vid(nd, perso=p):
                start_path = preparer_entree_magenta(perso)
                fin_path = fins_map[perso]
                s_rem = televerser(start_path, nd)
                f_rem = televerser(fin_path, nd)
                prefixe = f"neopetanque_hd/{perso}-flf-{time.strftime('%H%M%S')}"
                pid = envoyer(
                    graphe_flf(s_rem, f_rem, prefixe, perso, taille=args.taille, images=args.images, graine=args.graine),
                    nd, f"HD Intro Wan FLF {perso}",
                )
                print(f"[{nd}] Wan FLF {perso} -> {pid}", flush=True)
                attendre(pid, nd, os.path.join(WORK_DIR, perso, "flf"))
            par_noeud[noeud].append(job_vid)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(executer_sur_noeud, nd, jobs) for nd, jobs in par_noeud.items() if jobs]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
