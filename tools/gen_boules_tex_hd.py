#!/usr/bin/env python3
"""Génère les 3 textures PBR cylindriques/équirectangulaires (1024x512, ratio 2:1)
pour les boules de pétanque et le cochonnet via Qwen-Image-Edit 2511 (gpu-a & gpu-b) :
  - tex_boule_acier.png : acier inox brossé argent-bleuté avec stries gravées nettes (Équipe 1)
  - tex_boule_rouge.png : acier anodisé rouge-grenat/cuivre avec stries gravées nettes (Équipe 2)
  - tex_cochonnet.png   : bois de buis doré-orangé verni avec veinures naturelles (But)
"""
import concurrent.futures
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK_DIR = os.path.join(REPO_HD, "build/blender_boules/textures")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"
QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"

PROMPTS = {
    "tex_boule_acier": (
        (178, 188, 202),
        "Flat 2D seamless UV unwrap surface texture (NO sphere, NO 3D ball, NO circle, strictly flat rectangular metal sheet) "
        "of a tournament brushed stainless-steel French petanque boule (Obut style). Clean cool silver-blue satin brushed metal "
        "with subtle fine metallic grain, tiny authentic play scuffs, and crisp dark engraved geometric petanque striation "
        "grooves (clean pairs of parallel horizontal and vertical machined grooves evenly spaced across the flat sheet). "
        "Even flat studio albedo lighting, ZERO shadows, ZERO gradients, ZERO text watermark.",
    ),
    "tex_boule_rouge": (
        (176, 54, 48),
        "Flat 2D seamless UV unwrap surface texture (NO sphere, NO 3D ball, NO circle, strictly flat rectangular metal sheet) "
        "of a tournament anodized crimson-red / metallic ruby-bronze French petanque boule. Rich satin brushed crimson-red "
        "metallic finish with subtle warm metallic sheen, tiny authentic play scuffs, and crisp dark-charcoal machined petanque "
        "striation grooves (clean pairs of parallel horizontal and vertical engraved grooves evenly spaced across the flat sheet). "
        "Even flat studio albedo lighting, ZERO shadows, ZERO gradients, ZERO text watermark.",
    ),
    "tex_cochonnet": (
        (224, 152, 46),
        "Flat 2D seamless UV unwrap surface texture (NO sphere, NO 3D ball, NO circle, strictly flat rectangular wood sheet) "
        "of warm golden-orange turned Provençal boxwood (buis) for a petanque jack (cochonnet). Rich warm amber-orange "
        "varnished wood grain with fine organic wood fibers, subtle darker honey-brown grain streaks and small warm wood knots. "
        "Even flat studio albedo lighting, ZERO shadows, ZERO gradients, ZERO text watermark.",
    ),
}


def televerser(chemin, noeud):
    nom = f"npbtex-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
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
        time.sleep(2)
    os.makedirs(dossier, exist_ok=True)
    faits = []
    for s in rec["outputs"].values():
        for f in (s.get("images") or []):
            if f.get("type") != "output":
                continue
            qs = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
            with urllib.request.urlopen(f"{base}/view?{qs}", timeout=180) as r:
                data = r.read()
            nom = os.path.join(dossier, f["filename"])
            with open(nom, "wb") as fh:
                fh.write(data)
            faits.append(nom)
    print(f"[{noeud}] terminé en {time.time() - t0:.0f}s -> {faits}", flush=True)
    return faits


def graphe_tex(image_remote, prompt_txt, graines, prefixe, nom):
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
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/{nom}_{gr}")
    return g


def main():
    os.makedirs(WORK_DIR, exist_ok=True)
    jobs = {"gpu-a": ["tex_boule_acier", "tex_cochonnet"], "gpu-b": ["tex_boule_rouge"]}

    def run_nd(nd, names):
        for nom in names:
            col, pr = PROMPTS[nom]
            seed_img = os.path.join(WORK_DIR, f"seed_{nom}.png")
            Image.new("RGB", (1024, 512), col).save(seed_img)
            rem = televerser(seed_img, nd)
            pref = f"neopetanque_hd/btex-{nom}-{time.strftime('%H%M%S')}"
            pid = envoyer(graphe_tex(rem, pr, [1, 2], pref, nom), nd, f"HD BouleTex {nom}")
            print(f"[{nd}] {nom} -> {pid}", flush=True)
            attendre(pid, nd, os.path.join(WORK_DIR, nom))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(run_nd, nd, names) for nd, names in jobs.items()]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
