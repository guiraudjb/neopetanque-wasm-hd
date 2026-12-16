#!/usr/bin/env python3
"""Génère les 115 décors panoramiques 16:9 HD + abords sans couture pour le mode World Tour
de Neo Pétanque HD, sur gpu-a et gpu-b en parallèle (Qwen-Image-Edit 2511, 4 steps).

- Réutilise directement les 3 décors canon déjà existants :
    013_france    <- decor_village.png
    060_senegal   <- decor_afrique.png
    087_thailande <- decor_asie.png
- Génère les 112 autres pays depuis decor_village.png (même style peint arcade, même hauteur d'horizon).
- Post-traite automatiquement chaque décor en WebP :
    web/assets/wt/decors/{001..115}_{slug}.webp  (1600x450, ~55-75 Ko)
    web/assets/wt/abords/{001..115}_{slug}.webp  (jointure perspective sans couture, ~25-40 Ko)
- Reprise incrémentale automatique : les pays déjà produits sont sautés.

Usage :
    python3 tools/gen_wt115_decors_hd.py                # génère tout ce qui manque sur gpu-a + gpu-b
    python3 tools/gen_wt115_decors_hd.py --pack-only    # convertit en WebP les PNG déjà générés
    python3 tools/gen_wt115_decors_hd.py --limit 10     # test sur 10 pays manquants
"""
import argparse
import concurrent.futures
import json
import os
import queue
import shutil
import sys
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import pack_hd_assets as packer  # noqa: E402

DATA_JSON = os.path.join(REPO, "assets/world_tour_115.json")
RAW_DIR = os.path.join(REPO, "assets/hd_brut/wt_decors")
OUT_DECORS = os.path.join(REPO, "web/assets/wt/decors")
OUT_ABORDS = os.path.join(REPO, "web/assets/wt/abords")

DECOR_REF = os.path.join(REPO, "../forkAGYNeoPetanque/assets/brut/decor_village.png")
CANON_DECORS = {
    "france": DECOR_REF,
    "senegal": os.path.join(REPO, "assets/hd_brut/decor_afrique.png"),
    "thailande": os.path.join(REPO, "assets/hd_brut/decor_asie.png"),
}
SOL_IDS = ["sol_terre", "sol_gravier", "sol_sable", "sol_laterite", "sol_temple"]

ORDO = "http://192.168.1.206:7890"
NOEUDS = {
    "gpu-a": "http://192.168.1.209:8188",
    "gpu-b": "http://192.168.1.210:8188",
}
CLIENT = "neopetanque"
QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"


def televerser(chemin, noeud):
    nom = f"npwt115-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    with open(chemin, "rb") as f:
        img_bytes = f.read()
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="subfolder"\r\n\r\nneopetanque_hd\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode(),
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{nom}"\r\n'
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


def graphe_decor(ref_remote, prompt_txt, seed, nom_sortie):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src1 = n("img1", "LoadImage", image=ref_remote)
    ent1 = n("ech1", "FluxKontextImageScale", image=src1)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")

    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, image1=ent1)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_txt, vae=vae, image1=ent1)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent1, vae=vae)
    s = n(
        "ks", "KSampler",
        model=m, positive=pos, negative=neg, latent_image=lat,
        seed=seed, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
    )
    im = n("dec", "VAEDecode", samples=s, vae=vae)
    n("sav", "SaveImage", images=im, filename_prefix=f"neopetanque_wt115/{nom_sortie}")
    return g


def envoyer_et_telecharger(noeud, ref_remote, c):
    num = c["num"]
    slug = c["slug"]
    seed = 1000 + num * 37
    g = graphe_decor(ref_remote, c["decor_prompt"], seed, f"{num:03d}_{slug}")
    body = json.dumps({"prompt": g, "client_id": CLIENT}).encode("utf-8")
    req = urllib.request.Request(
        f"{ORDO}/c/{CLIENT}/{noeud}/prompt",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-labo-libelle": urllib.parse.quote(f"WT115 decor {num:03d} {slug}"),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        pid = json.loads(r.read().decode("utf-8"))["prompt_id"]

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
                raise RuntimeError(f"{noeud} {num:03d}_{slug}: {json.dumps(st.get('messages'), ensure_ascii=False)[:800]}")
            if st.get("completed"):
                break
        time.sleep(2.0)

    for s in rec["outputs"].values():
        for f in s.get("images") or []:
            if f.get("type") != "output":
                continue
            qs = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
            with urllib.request.urlopen(f"{base}/view?{qs}", timeout=120) as r:
                data = r.read()
            raw_path = os.path.join(RAW_DIR, f"{num:03d}_{slug}.png")
            with open(raw_path, "wb") as fh:
                fh.write(data)
            return raw_path, time.time() - t0
    raise RuntimeError(f"{noeud} {num:03d}_{slug}: aucune image dans outputs")


def fit_wt_decor_16_9(im):
    """Recadre proprement un décor 1568x672 (ou 1280x448) en panoramique 1600x450
    sans aucun bord miroir : on conserve toute la largeur utile et l'horizon en bas,
    en rognant principalement l'excédent de ciel en haut."""
    tw, th = 1600, 450
    im = im.convert("RGB")
    # Légère détente horizontale max 1.12x pour garder un maximum de hauteur architecturale sans distorsion
    target_h = round(im.height * (tw / im.width) / 1.10)
    if target_h <= th:
        return im.resize((tw, th), Image.LANCZOS).convert("RGBA")
    resized = im.resize((tw, target_h), Image.LANCZOS)
    excess = target_h - th
    # Rogner 52 % en haut (excédent de ciel) et 48 % en bas pour préserver les clochers/sommets et aligner l'horizon
    y0 = round(excess * 0.52)
    return resized.crop((0, y0, tw, y0 + th)).convert("RGBA")


def pack_one(c, force=False):
    num = c["num"]
    slug = c["slug"]
    raw_path = os.path.join(RAW_DIR, f"{num:03d}_{slug}.png")
    if not os.path.isfile(raw_path):
        canon = CANON_DECORS.get(slug)
        if canon and os.path.isfile(canon):
            shutil.copyfile(canon, raw_path)
        else:
            return False
    dec_out = os.path.join(OUT_DECORS, f"{num:03d}_{slug}.webp")
    ab_out = os.path.join(OUT_ABORDS, f"{num:03d}_{slug}.webp")
    if not force and os.path.isfile(dec_out) and os.path.isfile(ab_out):
        return True
    im = Image.open(raw_path)
    dec_rgba = fit_wt_decor_16_9(im)
    dec_rgba.convert("RGB").save(dec_out, "WEBP", quality=80, method=4)
    sol_id = SOL_IDS[c["sol"] % len(SOL_IDS)]
    ab_rgba = packer.render_abords_hd(dec_rgba, sol_id=sol_id)
    ab_rgba.save(ab_out, "WEBP", quality=78, method=4)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack-only", action="store_true", help="Packe en WebP les PNG déjà disponibles sans appeler les GPUs")
    ap.add_argument("--force-pack", action="store_true", help="Regénère les WebP même s'ils existent")
    ap.add_argument("--limit", type=int, default=0, help="Limite le nombre de pays à générer (0 = tous)")
    ap.add_argument("--nodes", nargs="+", default=["gpu-a", "gpu-b"], help="Nœuds GPU à utiliser")
    args = ap.parse_args()

    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(OUT_DECORS, exist_ok=True)
    os.makedirs(OUT_ABORDS, exist_ok=True)

    countries = json.load(open(DATA_JSON, encoding="utf-8"))["countries"]

    # Copier d'abord les 3 décors canon (France, Sénégal, Thaïlande)
    for c in countries:
        canon = CANON_DECORS.get(c["slug"])
        raw_path = os.path.join(RAW_DIR, f"{c['num']:03d}_{c['slug']}.png")
        if canon and os.path.isfile(canon) and not os.path.isfile(raw_path):
            shutil.copyfile(canon, raw_path)

    if args.pack_only:
        done = sum(1 for c in countries if pack_one(c, force=args.force_pack))
        print(f"Pack-only terminé : {done}/{len(countries)} décors+abords WebP prêts.")
        return

    todo = [c for c in countries if not os.path.isfile(os.path.join(RAW_DIR, f"{c['num']:03d}_{c['slug']}.png"))]
    if args.limit > 0:
        todo = todo[:args.limit]

    # Pack déjà les existants
    pre = sum(1 for c in countries if os.path.isfile(os.path.join(RAW_DIR, f"{c['num']:03d}_{c['slug']}.png")) and pack_one(c, force=args.force_pack))
    print(f"Déjà présents et packés : {pre}/{len(countries)} | Reste à générer sur {args.nodes} : {len(todo)}", flush=True)

    if not todo:
        print("Tous les 115 décors + abords sont déjà prêts !")
        return

    # Uploader decor_village.png une fois par nœud GPU actif
    refs = {}
    active_nodes = []
    for nd in args.nodes:
        try:
            refs[nd] = televerser(DECOR_REF, nd)
            active_nodes.append(nd)
            print(f"[{nd}] référence uploadée : {refs[nd]}", flush=True)
        except Exception as e:
            print(f"[{nd}] indisponible ({e})", flush=True)

    if not active_nodes:
        raise SystemExit("Aucun nœud GPU accessible !")

    q = queue.Queue()
    for c in todo:
        q.put(c)

    stats = {"ok": 0, "err": 0}

    def worker(nd):
        while True:
            try:
                c = q.get_nowait()
            except queue.Empty:
                return
            try:
                raw_path, dt = envoyer_et_telecharger(nd, refs[nd], c)
                pack_one(c, force=True)
                stats["ok"] += 1
                print(f"[{nd}] OK {c['num']:03d} {c['nom']} ({dt:.1f}s) [{stats['ok']}/{len(todo)}]", flush=True)
            except Exception as e:
                stats["err"] += 1
                print(f"[{nd}] ERR {c['num']:03d} {c['nom']}: {e}", flush=True)
            finally:
                q.task_done()

    t_start = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active_nodes)) as ex:
        futs = [ex.submit(worker, nd) for nd in active_nodes]
        for f in futs:
            f.result()

    total_ready = sum(1 for c in countries if os.path.isfile(os.path.join(OUT_DECORS, f"{c['num']:03d}_{c['slug']}.webp")))
    print(f"Terminé en {(time.time() - t_start)/60:.1f} min : {stats['ok']} générés, {stats['err']} erreurs, {total_ready}/{len(countries)} WebP prêts.", flush=True)


if __name__ == "__main__":
    main()
