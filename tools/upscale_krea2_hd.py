#!/usr/bin/env python3
"""Upscale HD 2D Anime/Illustration des sprites Neo Pétanque via Krea 2 Turbo (img2img Rectified Flow).

Tourne sur un nœud GPU (gpu-a ou gpu-b) dans le venv de /home/adm1/aitools/krea-2.
Lancement recommandé depuis Pilote2 :
  python3 tools/lancer_krea_hd.py --only fanny_joie,portrait_fanny,boule,fanny_pointe_1
  python3 tools/lancer_krea_hd.py --parallel   # répartit 50/50 sur gpu-a et gpu-b

Principe :
  1. Charge l'image source la plus haute résolution disponible :
     - assets/brut/<id>.png (1024x1024 ou 1280x448) pour sprites, portraits, icônes, textures, décors ;
     - build/essai_anim/ (640x640 Wan) pour les poses animées de jeu (marius/kader/lucien/fanny) ;
     - assets/anim/<fichier> (176x192) pour les frames d'intro.
  2. Nettoie le fond magenta (#FF00FF) et adoucit légèrement l'escalier pixel-art sur le sujet
     avant l'encodage VAE Qwen afin que Krea2 repeigne des traits 2D HD nets (style decor_village).
  3. Encode dans le VAE Qwen, injecte le bruit Rectified Flow à t = strength, puis débruite
     jusqu'à t = 0 avec le MMDiT Krea 2 Turbo en conservant pose, silhouette et couleurs.
  4. Sauvegarde dans assets/hd_brut/<id>.png.
"""
import argparse
import glob
import json
import math
import os
import sys
import time
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

REPO_HD = "/home/adm1/Projets/Dépots_Publics/neopetanque-wasm-hd"
REPO_SRC = "/home/adm1/Projets/Dépots_Publics/forkAGYNeoPetanque"
REPO_PRIV = "/home/adm1/Projets/Dépots_Privés/neopetanque"
FANNY_CANON_DIR = "/home/adm1/Projets/story/exemple asset fanny (sans fond - smart)/Haut_Vichy_Jupe_Classique"
OUTILS_LABO = "/home/adm1/Projets/Dépots_Privés/RefonteRévisions/scripts/outils"

# Assets canoniques Fanny Pétanque World Tour déjà détourés en HD BD ligne claire
FANNY_CANON_MAP = {
    "portrait_fanny":  ("xy_00001_pose-Debout_classique_pose-unique_seed0.png", "portrait"),
    "fanny_joie":      ("xy_00111_pose-Saute_de_joie_pose-unique_seed0.png", "full"),
    "fanny_deception": ("xy_00219_pose-Facepalm_pose-unique_seed0.png", "full"),
}

# Mapping exact issu de outils/sprites/refaire_anim.sh -> frames brutes 640x640 Wan 2.2
WAN_ANIM_MAP = {
    ("marius", "pointe"): ("marius/pointe_flf7/pointe_000*_.png", [1, 5, 9, 13, 16, 19, 22, 25, 29]),
    ("marius", "tir"):    ("marius/tir_flf/tir_000*_.png",        [1, 5, 9, 13, 16, 19, 22, 26, 30]),
    ("kader",  "pointe"): ("kader/pointe_flf/pointe_000*_.png",   [1, 6, 10, 14, 18, 21, 24, 27, 31]),
    ("kader",  "tir"):    ("kader/tir_flf/tir_000*_.png",         [1, 6, 10, 14, 18, 21, 24, 27, 31]),
    ("lucien", "pointe"): ("lucien/pointe_flf/pointe_000*_.png",  [1, 6, 10, 14, 18, 21, 24, 27, 31]),
    ("lucien", "tir"):    ("lucien/tir_flf/tir_000*_.png",        [1, 6, 11, 15, 19, 23, 28, 30, 33]),
    ("fanny",  "pointe"): ("fanny/pointe_flfd21/pointe_000*_.png",[1, 5, 8, 11, 14, 17, 20, 24, 28]),
    ("fanny",  "tir"):    ("fanny/tir_flfd7/tir_000*_.png",       [1, 3, 5, 7, 9, 11, 13, 17, 22]),
}

# ADN canonique de Fanny issu de Fanny Pétanque World Tour (chat-studio/presets/dict_characters.py + Haut_Vichy_Jupe_Classique)
FANNY_ADN = (
    "gorgeous vintage French pin-up woman, jet black hair styled in a retro rockabilly high updo with short curled bangs "
    "and a red bandana tied in a bow at the top, piercing blue eyes, winged black eyeliner, arched eyebrows, rosy cheeks, "
    "bright red lipstick, red nail polish, curvaceous figure, wearing a short-sleeve red and white gingham button-up shirt "
    "knotted at the waist with rolled cuffs, high-waisted bright red flared knee-length skirt, sheer dark tights and black leather ankle boots"
)

CHAR_DESC = {
    "fanny":  FANNY_ADN,
    "marius": "an old Provencal petanque player with a white moustache, flat cap, blue striped short-sleeve shirt, beige trousers and brown shoes",
    "kader":  "a tall athletic petanque shooter with short black hair, light beard, green tracksuit jacket with white shoulder stripes, black trousers and white sneakers",
    "lucien": "a chubby jovial retired petanque player with a straw hat, round glasses, yellow short-sleeved shirt and brown trousers",
}

CHAR_SEED = {
    "fanny":  205,
    "marius": 201,
    "lucien": 203,
    "kader":  204,
}

HD_PROMPTS = {
    "sprite": (
        "Ultra-sharp high-definition 2D French BD ligne claire and vintage arcade character illustration, crystal-clear sharp focus, "
        "crisp fine black ink lineart, rich clean cel shading, expressive face and eyes, zero blur, zero pixelation: "
        "{sujet}. Single full figure centered on plain solid flat pure magenta #FF00FF background, no ground, no shadow, no text"
    ),
    "portrait": (
        "Ultra-sharp high-definition 2D French BD ligne claire character select portrait, crystal-clear sharp focus, "
        "crisp fine black ink lineart, clean vibrant cel shading, razor-sharp eyes and facial features, zero blur, zero pixelation: "
        "{sujet}. Head and shoulders facing viewer on plain solid flat pure magenta #FF00FF background, no text"
    ),
    "icone": (
        "High-definition 2D painted arcade game icon, crisp clean hand-painted illustration, rich lighting and smooth shading, "
        "bold clean dark ink outline, zero pixelation, no chunky pixels: "
        "{sujet}. Single centered object on plain solid flat pure magenta #FF00FF background, no text, no numbers"
    ),
    "texture": (
        "High-definition seamless tileable top-down hand-painted ground texture, Studio Ghibli Provencal illustration style, "
        "fine natural detail, zero pixelation: {sujet}, flat even daylight, seen from directly above, no objects, no text"
    ),
    "decor": (
        "High-definition 2D anime arcade panoramic background scenery, Studio Ghibli Provencal painted watercolor illustration, "
        "crisp fine architectural and foliage detail, zero pixelation: {sujet}, no people, no text"
    ),
}


def masque_fond_magenta(rgb):
    """Détecte le fond magenta connecté aux bords (identique à convertir.py)."""
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    magenta = (g * 10 < np.minimum(r, b) * 7) & (r > 60) & (b > 50) & (np.abs(r - b) < 120)
    h, w = magenta.shape
    fond = np.zeros_like(magenta)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if magenta[y, x] and not fond[y, x]:
                fond[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if magenta[y, x] and not fond[y, x]:
                fond[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and magenta[ny, nx] and not fond[ny, nx]:
                fond[ny, nx] = True
                q.append((ny, nx))
    return fond


def resolve_source(entry):
    """Retourne (chemin_source, target_w, target_h, prompt, seed, is_opaque) pour une entrée du catalogue."""
    sid = entry["id"]
    style = entry["style"]

    if style in ("sprite", "portrait", "icone", "texture", "decor"):
        src = os.path.join(REPO_SRC, "assets/brut", f"{sid}.png")
        if not os.path.exists(src):
            return None
        sujet = entry["sujet"]
        # Injecter l'ADN canonique Fanny Pétanque World Tour pour tous les sprites/portraits de Fanny
        if "fanny" in sid:
            if style == "portrait":
                sujet = f"{FANNY_ADN}, charismatic confident smile, head and shoulders portrait facing viewer"
            elif "joie" in sid:
                sujet = f"{FANNY_ADN}, seen from the front, celebrating, jumping with joy with both fists raised high in the air, big radiant happy smile, front view"
            elif "deception" in sid:
                sujet = f"{FANNY_ADN}, seen from the front, disappointed, both hands on her head, looking down with a pout, front view"
            else:
                sujet = f"{FANNY_ADN}, {sujet}"
        prompt = HD_PROMPTS[style].format(sujet=sujet)
        seed = int(entry.get("graine", 42))
        if style == "decor":
            # Décors déjà en 1280x448 peint — léger raffinement à 1440x512 ou 1280x448
            return (src, 1280, 448, prompt, seed, True)
        if sid.endswith("_joie") or sid.endswith("_deception"):
            # Format vertical 768x1024 + cadrage plein pied garanti (chaussures visibles)
            prompt = HD_PROMPTS["sprite"].format(
                sujet=f"full body head to toe standing character, shoes and feet clearly visible at bottom with margin around whole body, {sujet}"
            )
            return (src, 768, 1024, prompt, seed + 17, False)
        return (src, 1024, 1024, prompt, seed, style == "texture")

    if style == "anim":
        # 1) Poses d'attente = même source que *_pointe_1 (on évite de générer deux fois)
        if sid.endswith("_attente"):
            return None

        parts = sid.split("_")
        # 2) Frames d'intro (intro_fanny_1..7, intro_marius_1..7, etc.)
        if parts[0] == "intro" and len(parts) == 3:
            perso = parts[1]
            src = os.path.join(REPO_SRC, "assets", entry["fichier"])
            if not os.path.exists(src):
                return None
            sujet = (
                f"{CHAR_DESC.get(perso, perso)}, close-up arcade portrait, crystal-clear sharp focus, "
                "razor-sharp clean black ink lines, crisp detailed eyes and expression, clean French BD ligne claire"
            )
            prompt = HD_PROMPTS["portrait"].format(sujet=sujet)
            return (src, 768, 832, prompt, CHAR_SEED.get(perso, 300), False)

        # 3) Frames de jeu (fanny_pointe_1..9, marius_tir_1..9, etc.) -> frames brutes 640x640 Wan
        if len(parts) == 3 and (parts[0], parts[1]) in WAN_ANIM_MAP:
            perso, geste = parts[0], parts[1]
            idx = int(parts[2]) - 1
            pattern, indices = WAN_ANIM_MAP[(perso, geste)]
            files = sorted(glob.glob(os.path.join(REPO_PRIV, "build/essai_anim", pattern)))
            if files and 0 <= idx < len(indices) and indices[idx] - 1 < len(files):
                src = files[indices[idx] - 1]
            else:
                src = os.path.join(REPO_SRC, "assets", entry["fichier"])
            action = (
                "seen from behind, bending down gently to roll a steel petanque ball (pointing)"
                if geste == "pointe"
                else "seen from behind, swinging arm back and forward to throw a steel petanque ball (shooting)"
            )
            sujet = f"{CHAR_DESC.get(perso, perso)}, {action}"
            prompt = HD_PROMPTS["sprite"].format(sujet=sujet)
            return (src, 768, 768, prompt, CHAR_SEED.get(perso, 200), False)

    return None


def prepare_for_krea(src_path, tw, th, is_opaque, blur_radius, block_px=4.0, rgb_blur_cap=None):
    """Prépare l'image source : nettoyage fond magenta + lissage adaptatif des escaliers pixel-art."""
    raw = Image.open(src_path)
    if is_opaque:
        img = raw.convert("RGB").resize((tw, th), Image.BICUBIC)
        if blur_radius > 0:
            img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius * 0.6))
        return img

    # Si l'image source a déjà un canal alpha (ex: assets/anim/*.png), on l'utilise directement
    if raw.mode in ("RGBA", "LA") or ("transparency" in raw.info):
        rgba = raw.convert("RGBA")
        arr = np.array(rgba)
        rgb = arr[..., :3]
        alpha = (arr[..., 3] >= 128).astype(np.uint8) * 255
    else:
        rgb = np.array(raw.convert("RGB"))
        fond = masque_fond_magenta(rgb)
        r, g, b = (rgb[..., i].astype(int) for i in range(3))
        teinte = (r - g > 75) & (b - g > 55)
        alpha = np.where(fond | teinte, 0, 255).astype(np.uint8)

    rgba = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")
    # Redimensionnement en préservant exactement les proportions dans (tw, th)
    w, h = rgba.size
    scale = min(tw / w, th / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    # Redimensionnement prémultiplié pour zéro liseré
    f = np.array(rgba).astype(np.float32)
    f[..., :3] *= f[..., 3:4] / 255.0
    pre = Image.fromarray(f.clip(0, 255).astype(np.uint8), "RGBA").resize((nw, nh), Image.BICUBIC)

    # Lissage adaptatif : lisser le contour alpha sans flouter les détails du visage (rgb_blur_cap)
    eff_blur = max(blur_radius, block_px * 0.48)
    if rgb_blur_cap is not None:
        eff_blur = min(eff_blur, rgb_blur_cap)
    if eff_blur > 0 or block_px > 0:
        pre_rgb = pre.convert("RGB").filter(ImageFilter.GaussianBlur(radius=eff_blur)) if eff_blur > 0 else pre.convert("RGB")
        # Lisser la silhouette alpha avant seuillage transforme les marches en courbes propres
        sil_blur = max(1.0, block_px * 0.55)
        pre_a = pre.split()[3].filter(ImageFilter.GaussianBlur(radius=sil_blur))
        f2 = np.array(pre_rgb).astype(np.float32)
        a_rgb_img = pre.split()[3].filter(ImageFilter.GaussianBlur(radius=eff_blur)) if eff_blur > 0 else pre.split()[3]
        a_rgb = np.array(a_rgb_img).astype(np.float32)[..., None]
        f2 = np.where(a_rgb > 16, f2 * 255.0 / np.maximum(a_rgb, 1.0), 0.0)
        a2 = np.array(pre_a).astype(np.float32)[..., None]
        a_clean = np.where(a2 >= 128, 255.0, 0.0)
        pre = Image.fromarray(np.concatenate([f2, a_clean], axis=2).clip(0, 255).astype(np.uint8), "RGBA")
    else:
        f2 = np.array(pre).astype(np.float32)
        a2 = f2[..., 3:4]
        f2[..., :3] = np.where(a2 > 16, f2[..., :3] * 255.0 / np.maximum(a2, 1.0), 0.0)
        f2[..., 3:4] = np.where(a2 >= 128, 255.0, 0.0)
        pre = Image.fromarray(f2.clip(0, 255).astype(np.uint8), "RGBA")

    canvas = Image.new("RGB", (tw, th), (255, 0, 255))
    ox = (tw - nw) // 2
    oy = (th - nh) // 2
    canvas.paste(pre.convert("RGB"), (ox, oy), pre.split()[3])
    return canvas


def export_fanny_canon(sid, out_path):
    """Exporte directement un sprite canonique HD Fanny Pétanque World Tour (RGBA natif, zéro dérive)."""
    fname, mode = FANNY_CANON_MAP[sid]
    src = os.path.join(FANNY_CANON_DIR, fname)
    if not os.path.exists(src):
        return False
    im = Image.open(src).convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    w, h = im.size
    if mode == "portrait":
        # Tête + épaules (haut de la silhouette, cadrage carré 1024x1024)
        crop_h = int(h * 0.34)
        crop_w = int(crop_h * 1.0)
        cx = w // 2
        x0 = max(0, cx - crop_w // 2)
        x1 = min(w, x0 + crop_w)
        head = im.crop((x0, 0, x1, min(h, crop_h)))
        hbbox = head.getbbox()
        if hbbox:
            head = head.crop(hbbox)
        canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        scale = min(980 / head.width, 980 / head.height)
        nw, nh = round(head.width * scale), round(head.height * scale)
        head = head.resize((nw, nh), Image.LANCZOS)
        canvas.paste(head, ((1024 - nw) // 2, 1024 - nh), head)
        out = canvas
    else:
        # Silhouette complète centrée, ancrée en bas dans 1024x1024
        canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        scale = min(960 / w, 980 / h)
        nw, nh = round(w * scale), round(h * scale)
        body = im.resize((nw, nh), Image.LANCZOS)
        canvas.paste(body, ((1024 - nw) // 2, 1024 - nh), body)
        out = canvas
    tmp = out_path + ".tmp.png"
    out.save(tmp)
    os.replace(tmp, out_path)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="Liste d'IDs séparés par des virgules")
    ap.add_argument("--styles", default="sprite,portrait,icone,texture,anim", help="Styles à traiter")
    ap.add_argument("--shard", default="", help="Partition parallèle ex: 0/2 ou 1/2")
    ap.add_argument("--strength", type=float, default=0.60, help="Force de redessin Rectified Flow (0.45..0.78)")
    ap.add_argument("--steps", type=int, default=12, help="Nombre total de pas du schedule (seuls t<=strength tournent)")
    ap.add_argument("--blur", type=float, default=2.2, help="Lissage anti-escalier pixel art avant VAE")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--out-dir", default=os.path.join(REPO_HD, "assets/hd_brut"))
    args = ap.parse_args()

    only = set(filter(None, args.only.split(",")))
    styles = set(filter(None, args.styles.split(",")))
    os.makedirs(args.out_dir, exist_ok=True)

    cat = json.load(open(os.path.join(REPO_HD, "assets/sprites.json"), encoding="utf-8"))
    jobs = []
    canon_done = 0
    for entry in cat["sprites"]:
        sid = entry["id"]
        if only:
            if sid not in only:
                continue
        elif entry["style"] not in styles:
            continue
        out_path = os.path.join(args.out_dir, f"{sid}.png")
        if os.path.exists(out_path) and not args.force:
            continue
        if sid in FANNY_CANON_MAP and export_fanny_canon(sid, out_path):
            print(f"[canon] {sid} -> exporté directement depuis Fanny Pétanque World Tour (RGBA HD)", flush=True)
            canon_done += 1
            continue
        spec = resolve_source(entry)
        if spec is None:
            continue
        jobs.append((sid, out_path, spec, entry))

    if args.shard:
        idx_s, tot_s = (int(x) for x in args.shard.split("/"))
        jobs = [j for i, j in enumerate(jobs) if i % tot_s == idx_s]

    print(f"[krea2-hd] {canon_done} canonique(s) + {len(jobs)} sprite(s) Krea2 à upscaler (strength={args.strength}, steps={args.steps}, blur={args.blur})", flush=True)
    if not jobs:
        return

    # Initialiser Krea 2 + réserver GPU via l'ordonnanceur du labo
    krea_dir = os.environ.get("LABO_KREA", "/home/adm1/aitools/krea-2")
    os.chdir(krea_dir)
    sys.path.insert(0, krea_dir)
    os.environ.setdefault("OSS_TURBO", os.path.join(krea_dir, "checkpoints/krea2_turbo_fp8_scaled.safetensors"))
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

    import torch
    from einops import rearrange
    from k2_pipeline import K2Pipeline, DEVICE, CPU, DTYPE, MMDIT_CONFIG, _clear
    from sampling import prepare, roundup, timesteps

    sys.path.insert(0, OUTILS_LABO)
    from gpu import reserver_pour_le_script  # noqa: E402

    reserver_pour_le_script(f"NeoPetanque HD upscale ({len(jobs)})", "krea2")
    pipe = K2Pipeline()
    pipe._load_checkpoint("oss_turbo")

    @torch.no_grad()
    def encode_vae(pil_img):
        arr = np.array(pil_img.convert("RGB")).astype(np.float32) / 127.5 - 1.0
        t_img = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device=DEVICE, dtype=torch.bfloat16)
        x5 = rearrange(t_img, "b c h w -> b c 1 h w")
        pipe.ae.to(DEVICE)
        z = pipe.ae.ae.encode(x5).latent_dist.mode()
        mean = pipe.ae.latents_mean.to(device=z.device, dtype=z.dtype)
        std = pipe.ae.latents_std.to(device=z.device, dtype=z.dtype)
        z = (z - mean) / std
        z = rearrange(z, "b c 1 h w -> b c h w").to(dtype=DTYPE)
        pipe.ae.to(CPU)
        _clear()
        return z

    @torch.no_grad()
    def img2img_hd(pil_img, prompt, seed, strength, steps):
        patch = MMDIT_CONFIG.patch
        align = pipe.ae.compression * patch
        w, h = roundup(pil_img.width, align, "width"), roundup(pil_img.height, align, "height")
        if (w, h) != pil_img.size:
            pil_img = pil_img.resize((w, h), Image.BICUBIC)

        z0 = encode_vae(pil_img)
        noise = torch.randn(
            z0.shape, device=DEVICE, dtype=DTYPE,
            generator=torch.Generator(device=DEVICE).manual_seed(seed),
        )

        # Schedule Rectified Flow (t: 1 -> 0) et démarrage au pas le plus proche de strength
        seq_len = (h // align) * (w // align)
        x1 = (256 // align) ** 2
        x2 = (1280 // align) ** 2

        if strength >= 0.99:
            # Génération Krea 2 Turbo pure (8 pas complets) -> contours géométriques 100 % parfaits (icônes/boules)
            ts = timesteps(seq_len, 8, x1, x2, mu=1.15)
            start_idx = 0
            t_start = 1.0
            z_t = noise
        else:
            ts = timesteps(seq_len, steps, x1, x2, mu=1.15)
            start_idx = 0
            for i, tv in enumerate(ts[:-2]):
                if tv <= strength:
                    start_idx = i
                    break
            else:
                start_idx = max(0, len(ts) - 3)
            t_start = ts[start_idx]
            z_t = (1.0 - t_start) * z0 + t_start * noise

        txt, txtmask = pipe.encoder([prompt])
        txt, txtmask = txt.to(DEVICE), txtmask.to(DEVICE)
        img_tok, pos, mask = prepare(z_t, txt.shape[1], patch, txtmask)

        for tcurr, tprev in zip(ts[start_idx:-1], ts[start_idx + 1:]):
            t_vec = torch.full((len(img_tok),), tcurr, dtype=img_tok.dtype, device=img_tok.device)
            v = pipe.mmdit(img=img_tok, context=txt, t=t_vec, pos=pos, mask=mask)
            img_tok = img_tok + (tprev - tcurr) * v

        _clear()
        lat = rearrange(
            img_tok, "b (h w) (c ph pw) -> b c (h ph) (w pw)",
            ph=patch, pw=patch, h=h // align, w=w // align,
        )
        pipe.ae.to(DEVICE)
        out = pipe.ae.decode(lat.to(torch.bfloat16))
        pipe.ae.to(CPU)
        out = out.clamp(-1, 1) * 0.5 + 0.5
        out = rearrange(out * 255.0, "b c h w -> b h w c").cpu().byte().numpy()
        _clear()
        return Image.fromarray(out[0]), t_start, len(ts) - 1 - start_idx

    t0 = time.time()
    for i, (sid, out_path, spec, entry) in enumerate(jobs, 1):
        src_path, tw, th, prompt, seed, is_opaque = spec
        ti = time.time()
        style = entry["style"]
        # Estimer la taille des gros pixels d'origine pour dissoudre complètement l'escalier
        ref_dim = max(entry.get("taille", [96, 96]))
        rgb_blur_cap = None
        if style == "anim":
            if sid.startswith("intro_"):
                # Gros plans d'intro : contour lissé mais visage net (pas de flou destructeur), 7 pas Krea2
                block_px = 9.0
                rgb_blur_cap = 1.1
                st = 0.82
            else:
                block_px = 5.0
                st = min(args.strength, 0.65)
        elif style == "icone":
            # Icônes & boules : génération pure Krea 2 HD (zéro contour crénelé des anciens 16x16/32x32)
            block_px = 0.0
            st = 1.0
        elif style == "portrait":
            # Portraits d'écran de sélection : Krea 2 Turbo pur 8 pas -> netteté rasoir assortie à Fanny
            block_px = 0.0
            st = 1.0
        elif style == "sprite":
            if sid.endswith("_joie") or sid.endswith("_deception"):
                # Célébrations / déceptions : Krea 2 Turbo pur 8 pas -> netteté rasoir assortie à Fanny
                block_px = 0.0
                st = 1.0
            else:
                block_px = min(14.0, tw / max(64.0, float(ref_dim)))
                st = max(args.strength, 0.74)
        else:
            block_px = 4.0
            st = min(args.strength, 0.45)

        prep = prepare_for_krea(src_path, tw, th, is_opaque, args.blur, block_px=block_px, rgb_blur_cap=rgb_blur_cap)
        res, t_used, n_steps = img2img_hd(prep, prompt, seed, st, args.steps)
        tmp = out_path + ".tmp.png"
        res.save(tmp)
        os.replace(tmp, out_path)
        print(
            f"[ok] {i}/{len(jobs)} {sid} {res.width}x{res.height} "
            f"(t0={t_used:.2f}, {n_steps} pas, blk={block_px:.1f}, {time.time() - ti:.1f}s)",
            flush=True,
        )

    print(f"[krea2-hd] TERMINÉ ({len(jobs)} images en {(time.time() - t0) / 60:.1f} min)", flush=True)


if __name__ == "__main__":
    main()
