#!/usr/bin/env python3
"""Pipeline complet Wan 2.2 14B + Qwen-Image-Edit 2511 (gpu-a & gpu-b en parallèle)
pour générer les 230 personnages animés du World Tour Neo Pétanque HD
(115 femmes + 115 hommes = 4 canon existants + 226 nouveaux personnages).

Pour chaque personnage :
  - Portrait gros plan (240x240)
  - Intro VS animée Wan 2.2 FLF 14B (7 frames 220x240)
  - Buste JOIE animé Wan 2.2 FLF 14B (6 frames 220x240)
  - Buste DECEPTION animé Wan 2.2 FLF 14B (6 frames 220x240)
  - Attente + 9 frames POINTE + 9 frames TIR de dos via Wan 2.2 Fun Control 14B OpenPose 3D (196x228)
  -> Empaqueté en 1 spritesheet WebP 1960x1176 RGBA chargée à la demande :
       web/assets/wt/persos/{001..115}_{slug}_{f|m}.webp
  -> Mise à jour atomique du bitmask `ps` dans web/assets/wt/manifest.json dès qu'un perso finit.

Reprise incrémentale 100 % automatique à chaque sous-étape.

Usage :
    python3 tools/gen_wt115_persos_wan.py --pack-canon        # packe Fanny/Marius/Amina/Mei (3s)
    python3 tools/gen_wt115_persos_wan.py                     # génère tous les 226 persos manquants
    python3 tools/gen_wt115_persos_wan.py --continent oceanie # un continent précis
    python3 tools/gen_wt115_persos_wan.py --limit 4           # limite à N personnages
"""
import argparse
import concurrent.futures
import glob
import json
import os
import queue
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid

import numpy as np
from PIL import Image
from scipy import ndimage

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

DATA_JSON = os.path.join(REPO, "assets/world_tour_115.json")
WEB_MANIFEST = os.path.join(REPO, "web/assets/wt/manifest.json")
HD_BRUT = os.path.join(REPO, "assets/hd_brut")
WORK_ROOT = os.path.join(REPO, "build/wt115_persos")
OUT_PERSOS = os.path.join(REPO, "web/assets/wt/persos")

REF_BASE_F = os.path.join(REPO, "build/wan_reactions_hd/fanny/base.png")
REF_BASE_M = os.path.join(REPO, "build/wan_reactions_hd/kader/base.png")
REF_PORT_F = os.path.join(HD_BRUT, "portrait_fanny.png")
REF_PORT_M = os.path.join(HD_BRUT, "portrait_kader.png")
REF_DOS_F = os.path.join(REPO, "build/world_tour_hd/amina/ref_dos.png")
REF_DOS_M = os.path.join(HD_BRUT, "kader_pointe_1.png")
SKEL_DIR = os.path.join(REPO, "build/openpose3d/fanny_v2")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {
    "gpu-a": "http://192.168.1.209:8188",
    "gpu-b": "http://192.168.1.210:8188",
}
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

CANON_MAP = {
    (13, "f"): "fanny",
    (13, "m"): "marius",
    (60, "f"): "amina",
    (87, "f"): "mei",
}

MANIFEST_LOCK = threading.Lock()

# ---- Helpers couleur & description ADN culturel authentique ----

COLOR_PALETTE_NAMES = [
    ("#111111", "jet-black"), ("#ffffff", "crisp white"), ("#dd0000", "crimson red"),
    ("#ed2939", "bright red"), ("#ce1126", "deep crimson red"), ("#002395", "royal blue"),
    ("#005eb8", "cobalt blue"), ("#0072ce", "cerulean blue"), ("#74acdf", "sky blue"),
    ("#009246", "emerald green"), ("#006a4e", "forest green"), ("#009e60", "vibrant green"),
    ("#ffce00", "golden yellow"), ("#fcd116", "sunshine yellow"), ("#f77f00", "vivid orange"),
    ("#00205b", "deep navy blue"), ("#00afca", "turquoise blue"), ("#9e3039", "burgundy maroon"),
]


def hex_to_color_name(hx: str) -> str:
    hx = hx.lstrip("#")
    r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    best_d = 10**9
    best_n = "cobalt blue"
    for ch, nm in COLOR_PALETTE_NAMES:
        ch = ch.lstrip("#")
        cr, cg, cb = int(ch[0:2], 16), int(ch[2:4], 16), int(ch[4:6], 16)
        d = (r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2
        if d < best_d:
            best_d = d
            best_n = nm
    return best_n


NORTH_AFRICA = {"algerie", "maroc", "tunisie", "libye", "egypte", "mauritanie"}
MIDDLE_EAST = {"iran", "israel", "liban", "turquie", "armenie", "afghanistan"}
SOUTH_ASIA = {"inde", "pakistan", "bangladesh", "nepal"}
CENTRAL_ASIA = {"kazakhstan", "kirghizistan", "mongolie", "turkmenistan"}
EAST_ASIA = {"chine", "coree_du_sud", "japon", "taiwan", "singapour"}
SE_ASIA = {"cambodge", "laos", "thailande", "vietnam", "malaisie", "indonesie", "myanmar", "brunei", "philippines"}
NORDIC = {"danemark", "finlande", "norvege", "suede", "estonie", "lettonie", "lituanie", "pays_bas", "allemagne", "autriche"}
MED_EUR = {"espagne", "italie", "portugal", "monaco", "saint_marin", "andorre", "france"}
POLYNESIA = {"tahiti", "nouvelle_caledonie", "wallis_et_futuna", "vanuatu"}
AFRO_CARIB = {"haiti", "cuba", "republique_dominicaine", "bresil"}


def region_traits(c, gender: str):
    slug = c["slug"]
    cont = c["continent"]
    num = c["num"]
    if cont == 1:  # Afrique
        if slug in NORTH_AFRICA:
            return (
                "North African",
                "warm olive-tan skin, dark expressive eyes",
                "wavy dark-brown hair tied in a neat ponytail" if gender == "f" else "short neat dark-brown hair and trimmed stubble",
            )
        return (
            "African",
            "luminous rich dark-brown skin, warm dark expressive eyes",
            (["stylish braided updo with a colorful headband", "short chic curly afro with sporty headband", "long black box braids tied high"][num % 3]
             if gender == "f" else ["short crisp faded black hair", "neat short black curls", "athletic close-cropped black hair"][num % 3]),
        )
    if cont == 2:  # Asie
        if slug in MIDDLE_EAST:
            return (
                "Middle Eastern",
                "warm Mediterranean-olive skin, expressive dark eyes",
                "long glossy dark-brown hair in a sleek ponytail" if gender == "f" else "neat dark wavy hair and short groomed beard",
            )
        if slug in SOUTH_ASIA:
            return (
                "South Asian",
                "warm golden-brown skin, dark expressive eyes",
                "long glossy black hair in a neat braid" if gender == "f" else "short glossy black hair and neat moustache",
            )
        if slug in CENTRAL_ASIA:
            return (
                "Central Asian",
                "warm light-tan skin, distinctive almond dark eyes",
                "long sleek black hair tied in a braid" if gender == "f" else "short straight black hair",
            )
        if slug in EAST_ASIA:
            return (
                "East Asian",
                "warm light-ivory skin, distinctive almond-shaped dark eyes",
                (["sleek glossy jet-black high ponytail", "chic chin-length black bob hair", "neat dark-brown updo bun"][num % 3]
                 if gender == "f" else ["neat stylish short black hair", "modern swept-back short black hair"][num % 2]),
            )
        return (
            "Southeast Asian",
            "warm sun-kissed tan skin, dark expressive almond eyes",
            (["long sleek black ponytail with sporty ribbon", "high black bun with neat bangs"][num % 2]
             if gender == "f" else ["short neat black athletic hair", "short spiked black hair"][num % 2]),
        )
    if cont == 3:  # Amérique
        if slug in ("canada", "etats_unis"):
            return (
                "North American",
                "fair sunlit skin, bright friendly eyes",
                "golden-brown hair in an athletic ponytail" if gender == "f" else "short tousled chestnut hair",
            )
        if slug in AFRO_CARIB:
            return (
                "Latin-Caribbean",
                "warm bronze-brown skin, bright joyful dark eyes",
                "voluminous dark curly hair tied half-up" if gender == "f" else "short neat curly black hair and sunny smile",
            )
        return (
            "Latin American",
            "warm sunlit tan-olive skin, expressive dark brown eyes",
            (["long dark-brown wavy ponytail", "glossy dark braided hair"][num % 2]
             if gender == "f" else ["neat short dark-brown hair", "athletic dark wavy hair"][num % 2]),
        )
    if cont == 4:  # Océanie
        if slug in POLYNESIA:
            return (
                "Pacific Islander",
                "warm golden-bronze skin, bright warm dark eyes",
                "long flowing wavy dark hair with a small tropical flower tucked behind one ear" if gender == "f" else "short wavy dark hair and warm confident grin",
            )
        return (
            "Oceanian",
            "sun-tanned fair skin, bright friendly eyes",
            "sun-kissed blonde-brown athletic ponytail" if gender == "f" else "short sun-bleached wavy brown hair",
        )
    # Europe
    if slug in NORDIC:
        return (
            "Northern European",
            "fair rosy sunlit skin, bright blue-grey eyes",
            (["golden-blonde hair in an athletic ponytail", "light-brown braided hair"][num % 2]
             if gender == "f" else ["neat short blonde hair", "short light-brown hair"][num % 2]),
        )
    if slug in MED_EUR:
        return (
            "Southern European",
            "warm sun-kissed Mediterranean skin, warm dark eyes",
            (["wavy dark-brown ponytail", "glossy chestnut hair in a chic bun"][num % 2]
             if gender == "f" else ["short dark wavy hair", "neat brown hair and light stubble"][num % 2]),
        )
    return (
        "European",
        "warm fair skin, expressive friendly eyes",
        (["chestnut-brown hair in a sporty ponytail", "auburn-brown hair tied in a bun"][num % 2]
         if gender == "f" else ["short neat brown hair", "athletic cropped dark-blonde hair"][num % 2]),
    )


def build_adn(c, gender: str):
    nom = c["joueuse"]["nom"] if gender == "f" else c["joueur"]["nom"]
    cols = c["flag"]["colors"]
    col1 = hex_to_color_name(cols[0])
    col2 = hex_to_color_name(cols[1] if len(cols) > 1 else "#ffffff")
    col3 = hex_to_color_name(cols[2] if len(cols) > 2 else cols[0])
    if col2 == col1:
        col2 = col3 if col3 != col1 else "crisp white"
    origin, skin_eyes, hair = region_traits(c, gender)
    sexe = "female" if gender == "f" else "male"
    bottom = (
        "tailored dark navy-blue athletic skirt" if (gender == "f" and c["num"] % 2 == 0)
        else "fitted cream-beige athletic trousers" if gender == "f"
        else ("tailored charcoal athletic trousers" if c["num"] % 2 == 0 else "classic khaki-beige casual trousers")
    )
    adn_buste = (
        f"{nom}, a charismatic young {origin} {sexe} petanque champion from {c['nom']} with {skin_eyes}, "
        f"{hair}, wearing a clean fitted {col1} short-sleeved athletic polo shirt "
        f"with neat {col2} collar and {col3} sleeve cuffs (strictly NO text, NO logos, NO numbers)"
    )
    adn = (
        f"{adn_buste}, confident friendly smile, {bottom}, and clean white athletic sneakers"
    )
    detail_dos = (
        f"the back of {'her' if gender == 'f' else 'his'} {hair}, "
        f"clean {col1} athletic polo shirt with {col2} collar and {col3} cuffs, {bottom}, and white sneakers"
    )
    return adn, adn_buste, detail_dos


# ---- Chroma-key & découpage spritesheet 1960x1176 ----

def chroma_bbox(im):
    arr = np.array(im.convert("RGB"), dtype=np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    magenta = (r > 180) & (b > 180) & (g < 120) & ((r + b) - 2 * g > 200)
    etiq, _ = ndimage.label(magenta)
    bords = set(np.unique(np.concatenate([etiq[0], etiq[-1], etiq[:, 0], etiq[:, -1]]))) - {0}
    fond = np.isin(etiq, list(bords)) if bords else np.zeros_like(magenta)
    ys, xs = np.nonzero(~fond)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def detourer_magenta(im):
    """Détourage adaptatif du fond magenta/rose-magenta (couleur réelle des 4 coins + poches internes) + despill."""
    arr = np.array(im.convert("RGBA"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Couleur de fond mesurée aux 4 coins (gère aussi bien #FF00FF que les dérives rosées Wan 2.2)
    corners = np.array([
        arr[2, 2, :3], arr[2, -3, :3], arr[-3, 2, :3], arr[-3, -3, :3],
        arr[6, 6, :3], arr[6, -7, :3], arr[-7, 6, :3], arr[-7, -7, :3],
    ], dtype=np.float32)
    bg_col = np.median(corners, axis=0)
    exces = np.minimum(r, b) - g

    # Le fond connecté aux bords : proche de bg_col OU magenta fort
    dist_bg = np.abs(r - bg_col[0]) + np.abs(g - bg_col[1]) + np.abs(b - bg_col[2])
    bg_is_magenta = (bg_col[0] > 140) and (bg_col[2] > 95) and (min(bg_col[0], bg_col[2]) - bg_col[1] > 50)
    cand_bord = (dist_bg < 90.0) if bg_is_magenta else ((r > 150) & (b > 150) & (exces > 75))
    etiq, _ = ndimage.label(cand_bord)
    bords = set(np.unique(np.concatenate([etiq[0], etiq[-1], etiq[:, 0], etiq[:, -1]]))) - {0}
    fond_bord = np.isin(etiq, list(bords)) if bords else np.zeros_like(cand_bord)

    # Poches fermées (entre jambes, sous bras repliés) : magenta/rose-néon franc
    poches_interieures = (
        ((r > 165) & (b > 165) & (exces > 85))
        | (bg_is_magenta & (dist_bg < 55.0) & (exces > 65.0))
    )
    fond = fond_bord | poches_interieures

    # Frange 2 px autour du fond pour adoucir l'alpha et supprimer le spill magenta
    dil = ndimage.binary_dilation(fond, iterations=2)
    frange = dil & (~fond)
    alpha = np.where(fond, 0.0, 255.0)
    frange_score = np.clip((exces - 24.0) / 55.0, 0.0, 1.0)
    alpha = np.where(frange, 255.0 * (1.0 - frange_score), alpha)

    spill = frange & (exces > 10.0)
    cap = np.minimum(255.0, g + 16.0)
    arr[:, :, 0] = np.where(spill, np.minimum(r, cap), r)
    arr[:, :, 2] = np.where(spill, np.minimum(b, cap), b)
    arr[:, :, 3] = np.clip(alpha, 0.0, 255.0)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def fit_cell(rgba, tw, th, ancre="bas", pad_top=0.04, pad_side=0.05):
    bbox = rgba.getchannel("A").getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    mw = max(1, round(tw * (1.0 - 2 * pad_side)))
    mh = max(1, round(th * (1.0 - pad_top)))
    k = min(mw / max(1, rgba.width), mh / max(1, rgba.height))
    nw, nh = max(1, round(rgba.width * k)), max(1, round(rgba.height * k))
    r = rgba.resize((nw, nh), Image.LANCZOS)
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    x = (tw - nw) // 2
    y = th - nh if ancre == "bas" else (th - nh) // 2
    out.paste(r, (x, y), r)
    return out


def fit_group_cells(rgbas, tw, th, ancre="bas", pad_top=0.04, pad_side=0.04):
    """Recadre une série de frames d'une même animation (même caméra) avec une boîte
    englobante unifiée -> taille de tête et ancrage des pieds 100 % stables entre frames."""
    if not rgbas:
        return []
    w0, h0 = rgbas[0].size
    same_size = all(im.size == (w0, h0) for im in rgbas)
    if not same_size:
        return [fit_cell(im, tw, th, ancre=ancre, pad_top=pad_top, pad_side=pad_side) for im in rgbas]
    x0, y0, x1, y1 = w0, h0, 0, 0
    for im in rgbas:
        bb = im.getchannel("A").getbbox()
        if bb:
            x0 = min(x0, bb[0]); y0 = min(y0, bb[1])
            x1 = max(x1, bb[2]); y1 = max(y1, bb[3])
    if x1 <= x0 or y1 <= y0:
        x0, y0, x1, y1 = 0, 0, w0, h0
    uw, uh = x1 - x0, y1 - y0
    mw = max(1, round(tw * (1.0 - 2 * pad_side)))
    mh = max(1, round(th * (1.0 - pad_top)))
    k = min(mw / max(1, uw), mh / max(1, uh))
    nw, nh = max(1, round(uw * k)), max(1, round(uh * k))
    ox = (tw - nw) // 2
    oy = th - nh if ancre == "bas" else (th - nh) // 2
    out_list = []
    for im in rgbas:
        crop = im.crop((x0, y0, x1, y1)).resize((nw, nh), Image.LANCZOS)
        cell = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        cell.paste(crop, (ox, oy), crop)
        out_list.append(cell)
    return out_list


def sample_frames(files, n_out):
    files = sorted(files)
    if not files:
        raise RuntimeError("Aucune frame trouvée")
    if len(files) <= n_out:
        return [files[min(i, len(files) - 1)] for i in range(n_out)]
    idxs = [round(i * (len(files) - 1) / (n_out - 1)) for i in range(n_out)]
    return [files[idx] for idx in idxs]


def pack_spritesheet(portrait_im, intro_ims, joie_ims, dec_ims, attente_im, pointe_ims, tir_ims, out_webp):
    """Assemble les 32 images dans une spritesheet WebP 1960x1176 fixe (boîtes unifiées par anim)."""
    sheet = Image.new("RGBA", (1960, 1176), (0, 0, 0, 0))

    def to_rgba(im):
        return detourer_magenta(im) if im.mode != "RGBA" else im

    # Row 0 : portrait (240x240) + 7 intro (220x240, boîte unifiée)
    sheet.paste(fit_cell(to_rgba(portrait_im), 240, 240, ancre="bas", pad_top=0.03, pad_side=0.03), (0, 0))
    for k, cell in enumerate(fit_group_cells([to_rgba(im) for im in intro_ims[:7]], 220, 240, ancre="bas", pad_top=0.04, pad_side=0.03)):
        sheet.paste(cell, (240 + k * 220, 0))

    # Row 1 : 6 joie (220x240, boîte unifiée)
    for k, cell in enumerate(fit_group_cells([to_rgba(im) for im in joie_ims[:6]], 220, 240, ancre="bas", pad_top=0.04, pad_side=0.03)):
        sheet.paste(cell, (k * 220, 240))

    # Row 2 : 6 deception (220x240, boîte unifiée)
    for k, cell in enumerate(fit_group_cells([to_rgba(im) for im in dec_ims[:6]], 220, 240, ancre="bas", pad_top=0.04, pad_side=0.03)):
        sheet.paste(cell, (k * 220, 480))

    # Rows 3 & 4 : attente + 9 pointe + 9 tir (boîte unifiée pour les 18 frames de lancer)
    att_cell = fit_cell(to_rgba(attente_im), 196, 228, ancre="bas", pad_top=0.06, pad_side=0.06)
    sheet.paste(att_cell, (0, 720))
    geste_rgbas = [to_rgba(im) for im in pointe_ims[:9]] + [to_rgba(im) for im in tir_ims[:9]]
    geste_cells = fit_group_cells(geste_rgbas, 196, 228, ancre="bas", pad_top=0.06, pad_side=0.06)
    for k, cell in enumerate(geste_cells[:9]):
        sheet.paste(cell, (196 + k * 196, 720))
    for k, cell in enumerate(geste_cells[9:18]):
        sheet.paste(cell, (k * 196, 948))

    os.makedirs(os.path.dirname(out_webp), exist_ok=True)
    tmp = out_webp + ".tmp.webp"
    sheet.save(tmp, "WEBP", quality=80, method=4)
    os.replace(tmp, out_webp)


def update_web_manifest_bit(country_id: int, gender: str):
    bit = 1 if gender == "f" else 2
    with MANIFEST_LOCK:
        m = json.load(open(WEB_MANIFEST, encoding="utf-8"))
        c = m["countries"][country_id]
        c["ps"] = int(c.get("ps", 0)) | bit
        tmp = WEB_MANIFEST + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, WEB_MANIFEST)


def pack_canon_characters(countries, force=False):
    """Empaquette les 4 personnages canon déjà présents dans assets/hd_brut/."""
    for (num, gender), pnom in CANON_MAP.items():
        c = countries[num - 1]
        out_webp = os.path.join(OUT_PERSOS, f"{num:03d}_{c['slug']}_{gender}.webp")
        if not force and os.path.isfile(out_webp) and os.path.getsize(out_webp) > 30000:
            update_web_manifest_bit(c["id"], gender)
            continue
        port = Image.open(os.path.join(HD_BRUT, f"portrait_{pnom}.png"))
        intros = [Image.open(os.path.join(HD_BRUT, f"intro_{pnom}_{k}.png")) for k in range(1, 8)]
        joies = [Image.open(os.path.join(HD_BRUT, f"{pnom}_joie_{k}.png")) for k in range(1, 7)]
        decs = [Image.open(os.path.join(HD_BRUT, f"{pnom}_deception_{k}.png")) for k in range(1, 7)]
        att_p = os.path.join(HD_BRUT, f"{pnom}_attente.png")
        if not os.path.isfile(att_p):
            att_p = os.path.join(HD_BRUT, f"{pnom}_pointe_1.png")
        att = Image.open(att_p)
        pointes = [Image.open(os.path.join(HD_BRUT, f"{pnom}_pointe_{k}.png")) for k in range(1, 10)]
        tirs = [Image.open(os.path.join(HD_BRUT, f"{pnom}_tir_{k}.png")) for k in range(1, 10)]
        pack_spritesheet(port, intros, joies, decs, att, pointes, tirs, out_webp)
        update_web_manifest_bit(c["id"], gender)
        print(f"Canon OK : {os.path.basename(out_webp)} ({os.path.getsize(out_webp)//1024} Ko)", flush=True)


# ---- Client ComfyUI / Ordonnanceur ----

def televerser(chemin, noeud):
    nom = f"npwtp-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    with open(chemin, "rb") as f:
        img_bytes = f.read()
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="subfolder"\r\n\r\nneopetanque_wt\r\n'.encode(),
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
    return f"neopetanque_wt/{nom}"


def exec_comfy(noeud, graphe, libelle, out_dir):
    body = json.dumps({"prompt": graphe, "client_id": CLIENT}).encode("utf-8")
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
        pid = json.loads(r.read().decode("utf-8"))["prompt_id"]

    base = f"{ORDO}/c/{CLIENT}/{noeud}"
    while True:
        try:
            with urllib.request.urlopen(f"{base}/history/{pid}", timeout=30) as r:
                rec = json.loads(r.read().decode("utf-8")).get(pid)
        except Exception:
            rec = None
        if rec:
            st = rec.get("status") or {}
            if st.get("status_str") == "error":
                raise RuntimeError(f"{noeud} {libelle}: {json.dumps(st.get('messages'), ensure_ascii=False)[:800]}")
            if st.get("completed"):
                break
        time.sleep(2.5)

    os.makedirs(out_dir, exist_ok=True)
    saved = []
    for s in rec["outputs"].values():
        for f in s.get("images") or []:
            if f.get("type") != "output":
                continue
            qs = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
            with urllib.request.urlopen(f"{base}/view?{qs}", timeout=180) as r:
                data = r.read()
            dst = os.path.join(out_dir, f["filename"])
            with open(dst, "wb") as fh:
                fh.write(data)
            saved.append(dst)
    return sorted(saved)


def graphe_qwen(img1_rem, prompt_txt, seed, prefixe, img2_rem=None):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src1 = n("img1", "LoadImage", image=img1_rem)
    ent1 = n("ech1", "FluxKontextImageScale", image=src1)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")

    enc = {"image1": ent1}
    if img2_rem:
        src2 = n("img2", "LoadImage", image=img2_rem)
        ent2 = n("ech2", "FluxKontextImageScale", image=src2)
        enc["image2"] = ent2

    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, **enc)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_txt, vae=vae, **enc)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=(enc["image2"] if img2_rem else ent1), vae=vae)
    s = n("ks", "KSampler", model=m, positive=pos, negative=neg, latent_image=lat,
          seed=seed, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0)
    im = n("dec", "VAEDecode", samples=s, vae=vae)
    n("sav", "SaveImage", images=im, filename_prefix=prefixe)
    return g


def graphe_flf(img_debut, img_fin, prompt_txt, prefixe, w, h, images=17, graine=13):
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
    a = n("ks1", "KSamplerAdvanced", model=hi, positive=["flf", 0], negative=["flf", 1], latent_image=["flf", 2],
          add_noise="enable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
          start_at_step=0, end_at_step=4, return_with_leftover_noise="enable")
    b = n("ks2", "KSamplerAdvanced", model=lo, positive=["flf", 0], negative=["flf", 1], latent_image=a,
          add_noise="disable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
          start_at_step=4, end_at_step=10000, return_with_leftover_noise="disable")
    vid = n("dec", "VAEDecode", samples=b, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=prefixe)
    return g


def graphe_fun_control(ref_rem, ctrl_rems, prompt_txt, prefixe, taille=640, graine=13):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    ref = n("ref", "LoadImage", image=ref_rem)
    ref = n("ref_s", "ImageScale", image=ref, upscale_method="lanczos", width=taille, height=taille, crop="center")

    ctrl_batch = None
    for idx, cr in enumerate(ctrl_rems):
        im = n(f"c{idx}", "LoadImage", image=cr)
        ctrl_batch = im if ctrl_batch is None else n(f"cb{idx}", "ImageBatch", image1=ctrl_batch, image2=im)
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
            "width": taille, "height": taille, "length": len(ctrl_rems), "batch_size": 1,
            "ref_image": ref, "control_video": ctrl_batch,
        },
    }
    a = n("ks1", "KSamplerAdvanced", model=hi, positive=["fc", 0], negative=["fc", 1], latent_image=["fc", 2],
          add_noise="enable", noise_seed=graine, steps=20, cfg=3.5, sampler_name="euler", scheduler="simple",
          start_at_step=0, end_at_step=10, return_with_leftover_noise="enable")
    b = n("ks2", "KSamplerAdvanced", model=lo, positive=["fc", 0], negative=["fc", 1], latent_image=a,
          add_noise="disable", noise_seed=graine, steps=20, cfg=3.5, sampler_name="euler", scheduler="simple",
          start_at_step=10, end_at_step=10000, return_with_leftover_noise="disable")
    vid = n("dec", "VAEDecode", samples=b, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=prefixe)
    return g


def preparer_buste_base(port_path, dst_path):
    """Prépare un grand gros plan buste/torse 768x768 sur fond magenta pur #FF00FF,
    avec marge haute/latérale pour les poings levés et bas du torse collé au bord inférieur."""
    src_rgb = Image.open(port_path).convert("RGB")
    arr = np.array(src_rgb, dtype=np.int16)
    # Détecter la couleur de fond réelle aux 4 coins (fonctionne même si le magenta est un peu rosé)
    corners = np.array([arr[2, 2], arr[2, -3], arr[-3, 2], arr[-3, -3]], dtype=np.float32)
    bg_col = np.median(corners, axis=0)
    dist = np.abs(arr - bg_col[None, None, :]).sum(axis=2)
    is_bg = dist < 75
    etiq, _ = ndimage.label(is_bg)
    bords = set(np.unique(np.concatenate([etiq[0], etiq[-1], etiq[:, 0], etiq[:, -1]]))) - {0}
    fond = np.isin(etiq, list(bords)) if bords else np.zeros_like(is_bg)
    fg = ~fond
    ys, xs = np.nonzero(fg)
    rgba = np.dstack([arr.astype(np.uint8), np.where(fond, 0, 255).astype(np.uint8)])
    im_rgba = Image.fromarray(rgba, "RGBA")
    if len(xs) > 0:
        im_rgba = im_rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    tw, th = 768, 768
    k = min((tw * 0.70) / max(1, im_rgba.width), (th * 0.86) / max(1, im_rgba.height))
    nw, nh = max(1, round(im_rgba.width * k)), max(1, round(im_rgba.height * k))
    crop_r = im_rgba.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (tw, th), (255, 0, 255))
    bg.paste(crop_r, ((tw - nw) // 2, th - nh), crop_r)
    bg.save(dst_path)
    return dst_path


def generate_one_character(noeud, shared_refs, c, gender: str, keep_tmp=False):
    num = c["num"]
    slug = c["slug"]
    tag = f"{num:03d}_{slug}_{gender}"
    out_webp = os.path.join(OUT_PERSOS, f"{tag}.webp")
    if os.path.isfile(out_webp) and os.path.getsize(out_webp) > 30000:
        update_web_manifest_bit(c["id"], gender)
        return ("cached", 0.0)

    t0 = time.time()
    wdir = os.path.join(WORK_ROOT, tag)
    os.makedirs(wdir, exist_ok=True)
    adn, adn_buste, detail_dos = build_adn(c, gender)
    pron = "she" if gender == "f" else "he"
    poss = "her" if gender == "f" else "his"
    seed = 2000 + num * 19 + (0 if gender == "f" else 7)

    # 1. Base standing full-body
    p_base = os.path.join(wdir, "1_base.png")
    if not os.path.isfile(p_base):
        ref_b = shared_refs["base_f"] if gender == "f" else shared_refs["base_m"]
        pr = (
            f"Replace the person in Picture 1 with {adn}. "
            "Keep the EXACT same full-body standing upright front-facing pose, exact same height, scale, "
            "bottom foot position, generous headroom above the head, and exact same crisp HD 2D comic "
            "cel-shaded art style with clean dark ink outlines. Arms relaxed naturally at sides, "
            "friendly confident expression looking straight at the viewer. " + STYLE_PERSO
        )
        res = exec_comfy(noeud, graphe_qwen(ref_b, pr, seed, f"wt115/{tag}_base"), f"WT base {tag}", os.path.join(wdir, "_tmp_base"))
        shutil.copyfile(res[0], p_base)

    base_rem = televerser(p_base, noeud)

    # 2. Portrait / grand buste de départ (cadrage torse/épaules identique à portrait_fanny.png sur fond magenta pur)
    p_port = os.path.join(wdir, "2_portrait.png")
    if not os.path.isfile(p_port):
        pr = (
            f"Waist-up bust close-up portrait of {adn_buste} from Picture 1, matching the exact "
            "close-up framing, large head size, full shoulders and upper torso cut off cleanly at the bottom edge of Picture 2. "
            "Looking directly at the viewer with a charismatic confident champion expression. " + STYLE_PERSO
        )
        res = exec_comfy(noeud, graphe_qwen(base_rem, pr, seed + 1, f"wt115/{tag}_port", img2_rem=shared_refs["port_f"]), f"WT port {tag}", os.path.join(wdir, "_tmp_port"))
        shutil.copyfile(res[0], p_port)

    port_rem = televerser(p_port, noeud)

    # 3. Intro fin
    p_ifin = os.path.join(wdir, "3_intro_fin.png")
    if not os.path.isfile(p_ifin):
        pr = (
            f"Keep the EXACT same waist-up close-up bust portrait of {adn_buste} from Picture 1, "
            "exact same large head scale, position, and framing cut off at the torso bottom edge. "
            f"{pron.capitalize()} flashes a radiant, charismatic proud champion smile with sparkling confident eyes! " + STYLE_PERSO
        )
        res = exec_comfy(noeud, graphe_qwen(port_rem, pr, seed + 2, f"wt115/{tag}_ifin"), f"WT ifin {tag}", os.path.join(wdir, "_tmp_ifin"))
        shutil.copyfile(res[0], p_ifin)
    ifin_rem = televerser(p_ifin, noeud)

    # 4. Buste base + peaks joie & deception (STRICTEMENT grand gros plan buste/torse comme v28!)
    p_buste = os.path.join(wdir, "4_buste_base.png")
    if not os.path.isfile(p_buste):
        preparer_buste_base(p_port, p_buste)
    buste_rem = televerser(p_buste, noeud)

    keep_buste = (
        f"Keep the EXACT same waist-up bust close-up portrait of {adn_buste} from Picture 1: "
        "exact same face identity, large head scale, head position, chest and torso cut off cleanly at the bottom edge of the frame "
        "(STRICTLY waist-up close-up bust ONLY, NO legs, NO trousers, NO skirt, NO hips, NO knees, NO shoes, NO full body), "
        "staying comfortably inside the left, right, and top frame edges (hands and elbows fully visible, NOT clipped). "
        + STYLE_PERSO
    )

    p_joie = os.path.join(wdir, "5_peak_joie.png")
    if not os.path.isfile(p_joie):
        pr = keep_buste + (
            f"{pron.capitalize()} celebrates joyfully in close-up: BOTH bent arms raised with fists pumped enthusiastically "
            "at shoulder/cheek height on either side of the face, big radiant open-mouthed laugh showing teeth, "
            "sparkling eyes, triumphant arcade victory expression!"
        )
        res = exec_comfy(noeud, graphe_qwen(buste_rem, pr, seed + 3, f"wt115/{tag}_joie"), f"WT joie {tag}", os.path.join(wdir, "_tmp_joie"))
        shutil.copyfile(res[0], p_joie)
    joie_rem = televerser(p_joie, noeud)

    p_dec = os.path.join(wdir, "6_peak_deception.png")
    if not os.path.isfile(p_dec):
        pr = keep_buste + (
            f"{pron.capitalize()} reacts with expressive disappointment in close-up: shoulders slightly slumped, "
            f"both hands raised to {poss} cheeks or temples in dismay, sad furrowed eyebrows, disappointed frown."
        )
        res = exec_comfy(noeud, graphe_qwen(buste_rem, pr, seed + 4, f"wt115/{tag}_dec"), f"WT dec {tag}", os.path.join(wdir, "_tmp_dec"))
        shutil.copyfile(res[0], p_dec)
    dec_rem = televerser(p_dec, noeud)

    # 7. Ref 3/4 dos orientée STRICTEMENT À GAUCHE (copie exacte de la pose/orientation de Picture 2 = ref_dos F/M)
    p_dos = os.path.join(wdir, "7_ref_dos.png")
    if not os.path.isfile(p_dos):
        ref_dos_rem = shared_refs["ref_dos_f"] if gender == "f" else shared_refs["ref_dos_m"]
        pr = (
            f"Replace the person in Picture 2 with the exact character from Picture 1 ({adn}). "
            "Copy the EXACT three-quarter back-view pose, body orientation, camera angle, scale, head turn toward the LEFT, "
            "and BOTH feet pointing STRICTLY toward the LEFT from Picture 2 (NEVER mirror, NEVER face right). "
            "Standing upright and relaxed, both arms hanging straight down along sides, both hands completely EMPTY (NO ball). "
            f"We clearly see {detail_dos}. Full body visible head to shoes, "
            "plain flat solid magenta #FF00FF background. " + STYLE_PERSO
        )
        res = exec_comfy(noeud, graphe_qwen(base_rem, pr, seed + 5, f"wt115/{tag}_dos", img2_rem=ref_dos_rem),
                         f"WT dos {tag}", os.path.join(wdir, "_tmp_dos"))
        shutil.copyfile(res[0], p_dos)
    dos_rem = televerser(p_dos, noeud)

    # 8. Wan 2.2 FLF : Intro (512x512, 17f -> 7f)
    d_intro = os.path.join(wdir, "8_flf_intro")
    if len(glob.glob(os.path.join(d_intro, "*.png"))) < 7:
        pr = (
            f"Smooth crisp HD 2D comic cel-shaded animation, waist-up close-up bust portrait of {adn_buste}. "
            f"{poss.capitalize()} expression shifts into a dazzling proud champion smile with confident eyes. "
            "Head stays almost still, clean dark ink lines, static camera, plain flat solid magenta background."
        )
        exec_comfy(noeud, graphe_flf(port_rem, ifin_rem, pr, f"wt115/{tag}_flf_intro", 512, 512, 17, 13), f"WT Wan intro {tag}", d_intro)

    # 9. Wan 2.2 FLF : Buste Joie (640x640, 17f -> 6f)
    d_joie = os.path.join(wdir, "9_flf_joie")
    if len(glob.glob(os.path.join(d_joie, "*.png"))) < 6:
        pr = (
            f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Waist-up bust close-up of {adn_buste}. "
            f"Starting from a calm front-facing bust pose cut off at the waist, {pron} bursts into an energetic joyful victory celebration, "
            "raising both bent arms and pumping fists at shoulder height with a huge radiant smile. "
            "Clean dark ink outlines, static camera, no zoom out, plain flat solid magenta background."
        )
        exec_comfy(noeud, graphe_flf(buste_rem, joie_rem, pr, f"wt115/{tag}_flf_joie", 640, 640, 17, 13), f"WT Wan joie {tag}", d_joie)

    # 10. Wan 2.2 FLF : Buste Deception (640x640, 17f -> 6f)
    d_dec = os.path.join(wdir, "10_flf_dec")
    if len(glob.glob(os.path.join(d_dec, "*.png"))) < 6:
        pr = (
            f"Smooth crisp HD 2D comic cel-shaded animation (NOT pixel art). Waist-up bust close-up of {adn_buste}. "
            f"Starting from a calm front-facing bust pose cut off at the waist, {pron} reacts with clear disappointment, "
            f"slumping {poss} shoulders and raising both hands to {poss} cheeks/temples in dismay with a sad frown. "
            "Clean dark ink outlines, static camera, no zoom out, plain flat solid magenta background."
        )
        exec_comfy(noeud, graphe_flf(buste_rem, dec_rem, pr, f"wt115/{tag}_flf_dec", 640, 640, 17, 13), f"WT Wan dec {tag}", d_dec)

    # 11. Wan 2.2 Fun Control : Pointe (640x640, 33f -> 9f)
    d_pointe = os.path.join(wdir, "11_fc_pointe")
    if len(glob.glob(os.path.join(d_pointe, "*.png"))) < 9:
        pr = (
            f"Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines (NOT pixel art). "
            f"Seen from behind in a three-quarter back view facing the LEFT of the image, {adn}. "
            f"{pron.capitalize()} bends knees into a petanque crouch with both feet planted together pointing left, "
            f"swings {poss} straight right arm back like a pendulum, then swings it forward smoothly underhand "
            "in front of the body toward the left. Empty hands (no ball), feet stay pointed left, "
            "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
        )
        exec_comfy(noeud, graphe_fun_control(dos_rem, shared_refs["skel_pointe"], pr, f"wt115/{tag}_fc_pointe", 640, 13),
                   f"WT FC pointe {tag}", d_pointe)

    # 12. Wan 2.2 Fun Control : Tir (640x640, 33f -> 9f)
    d_tir = os.path.join(wdir, "12_fc_tir")
    if len(glob.glob(os.path.join(d_tir, "*.png"))) < 9:
        pr = (
            f"Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines (NOT pixel art). "
            f"Seen from behind in a three-quarter back view facing the LEFT of the image, {adn}. "
            f"Standing upright with both feet planted together pointing left, {pron} swings {poss} straight right arm "
            "far back like a pendulum, then swings it forward underhand with power in front of the torso toward the upper left. "
            "Empty hands (no ball), feet stay pointed left, "
            "static camera, plain flat solid magenta #FF00FF background, no shadow, no ground, no skeleton lines."
        )
        exec_comfy(noeud, graphe_fun_control(dos_rem, shared_refs["skel_tir"], pr, f"wt115/{tag}_fc_tir", 640, 13),
                   f"WT FC tir {tag}", d_tir)

    # Pack en 1 spritesheet WebP 1960x1176 + mise à jour manifest.json
    intro_fs = sample_frames(glob.glob(os.path.join(d_intro, "*.png")), 7)
    joie_fs = sample_frames(glob.glob(os.path.join(d_joie, "*.png")), 6)
    dec_fs = sample_frames(glob.glob(os.path.join(d_dec, "*.png")), 6)
    pointe_fs = sample_frames(glob.glob(os.path.join(d_pointe, "*.png")), 9)
    tir_fs = sample_frames(glob.glob(os.path.join(d_tir, "*.png")), 9)

    pack_spritesheet(
        Image.open(p_port),
        [Image.open(p) for p in intro_fs],
        [Image.open(p) for p in joie_fs],
        [Image.open(p) for p in dec_fs],
        Image.open(p_dos),
        [Image.open(p) for p in pointe_fs],
        [Image.open(p) for p in tir_fs],
        out_webp,
    )
    update_web_manifest_bit(c["id"], gender)

    # Nettoyer les frames vidéo intermédiaires lourdes (garder les keyframes + le WebP final)
    if not keep_tmp:
        for sub in ("_tmp_base", "_tmp_port", "_tmp_ifin", "_tmp_joie", "_tmp_dec", "_tmp_dos",
                    "8_flf_intro", "9_flf_joie", "10_flf_dec", "11_fc_pointe", "12_fc_tir"):
            shutil.rmtree(os.path.join(wdir, sub), ignore_errors=True)

    return ("ok", time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack-canon", action="store_true", help="Empaquette uniquement les 4 persos canon (Fanny/Marius/Amina/Mei)")
    ap.add_argument("--continent", choices=["europe", "afrique", "asie", "amerique", "oceanie"], default=None)
    ap.add_argument("--limit", type=int, default=0, help="Limite à N personnages manquants (0 = tous)")
    ap.add_argument("--only", nargs="*", default=None, help="Tags précis ex. 001_allemagne_f 110_tahiti_m")
    ap.add_argument("--nodes", nargs="+", default=["gpu-a", "gpu-b"])
    ap.add_argument("--keep-tmp", action="store_true")
    args = ap.parse_args()

    os.makedirs(WORK_ROOT, exist_ok=True)
    os.makedirs(OUT_PERSOS, exist_ok=True)
    countries = json.load(open(DATA_JSON, encoding="utf-8"))["countries"]

    # Toujours s'assurer que les 4 persos canon sont packés
    pack_canon_characters(countries)
    if args.pack_canon:
        return

    cont_map = {"europe": 0, "afrique": 1, "asie": 2, "amerique": 3, "oceanie": 4}
    todo = []
    for c in countries:
        if args.continent is not None and c["continent"] != cont_map[args.continent]:
            continue
        for gender in ("f", "m"):
            tag = f"{c['num']:03d}_{c['slug']}_{gender}"
            if args.only and tag not in args.only:
                continue
            out_webp = os.path.join(OUT_PERSOS, f"{tag}.webp")
            if os.path.isfile(out_webp) and os.path.getsize(out_webp) > 30000:
                update_web_manifest_bit(c["id"], gender)
                continue
            todo.append((c, gender))

    if args.limit > 0:
        todo = todo[:args.limit]

    print(f"Personnages World Tour à générer (Wan 2.2 14B complet) : {len(todo)} sur {args.nodes}", flush=True)
    if not todo:
        print("Tous les 230 personnages sont déjà générés et packés !")
        return

    # Upload des références partagées (1 fois par GPU)
    pt_files = sorted(glob.glob(os.path.join(SKEL_DIR, "pointe", "*.png")))
    tr_files = sorted(glob.glob(os.path.join(SKEL_DIR, "tir", "*.png")))
    att_file = os.path.join(SKEL_DIR, "attente.png")

    shared = {}
    active = []
    for nd in args.nodes:
        try:
            print(f"[{nd}] upload références + squelettes OpenPose 3D ({len(pt_files)}+{len(tr_files)})...", flush=True)
            shared[nd] = {
                "base_f": televerser(REF_BASE_F, nd),
                "base_m": televerser(REF_BASE_M, nd),
                "port_f": televerser(REF_PORT_F, nd),
                "port_m": televerser(REF_PORT_M, nd),
                "ref_dos_f": televerser(REF_DOS_F, nd),
                "ref_dos_m": televerser(REF_DOS_M, nd),
                "skel_att": televerser(att_file, nd),
                "skel_pointe": [televerser(f, nd) for f in pt_files],
                "skel_tir": [televerser(f, nd) for f in tr_files],
            }
            active.append(nd)
            print(f"[{nd}] prêt !", flush=True)
        except Exception as e:
            print(f"[{nd}] indisponible : {e}", flush=True)

    if not active:
        raise SystemExit("Aucun GPU accessible !")

    q = queue.Queue()
    for item in todo:
        q.put(item)

    stats = {"ok": 0, "err": 0}
    t_all = time.time()

    def worker(nd):
        while True:
            try:
                c, gender = q.get_nowait()
            except queue.Empty:
                return
            tag = f"{c['num']:03d}_{c['slug']}_{gender}"
            ok = False
            for tent in range(1, 4):
                try:
                    st, dt = generate_one_character(nd, shared[nd], c, gender, keep_tmp=args.keep_tmp)
                    stats["ok"] += 1
                    sz = os.path.getsize(os.path.join(OUT_PERSOS, f"{tag}.webp")) // 1024
                    elapsed = time.time() - t_all
                    eta_h = (elapsed / max(1, stats["ok"])) * (len(todo) - stats["ok"]) / 3600.0
                    print(
                        f"[{nd}] OK {tag} ({st}, {dt/60:.1f} min, {sz} Ko) "
                        f"[{stats['ok']}/{len(todo)}, ETA {eta_h:.1f}h]",
                        flush=True,
                    )
                    ok = True
                    break
                except Exception as e:
                    print(f"[{nd}] WARN {tag} essai {tent}/3 : {e}", flush=True)
                    time.sleep(5)
            if not ok:
                stats["err"] += 1
                print(f"[{nd}] FAIL définitif {tag}", flush=True)
            q.task_done()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active)) as ex:
        futs = [ex.submit(worker, nd) for nd in active]
        for f in futs:
            f.result()

    print(f"Terminé : {stats['ok']} OK, {stats['err']} erreurs en {(time.time() - t_all)/3600:.2f}h.", flush=True)


if __name__ == "__main__":
    main()
