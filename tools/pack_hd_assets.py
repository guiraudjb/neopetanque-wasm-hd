#!/usr/bin/env python3
"""Construit les atlas WebP HD 1080p pour Neo Pétanque WASM HD (1440x1080 @ 60 FPS).

Assemble les 297 sprites de assets/sprites.json à résolution HD (facteur 4.5x pour
1440x1080, 3x pour les 48 phases de sol 3D en perspective) :
  - Sprites / portraits / icônes / animations : depuis assets/hd_brut/ (Krea2 HD + ADN Fanny)
    avec détourage magenta propre (bords + poches fermées) et anti-liseré rose (despill).
    Les 18 frames de jeu de chaque personnage partagent la même boîte englobante et le même
    ancrage au sol pour zéro sautillement.
  - Décors (3) : repris directement des illustrations peintes 1280x448 -> 1440x504.
  - Sols 3D (48), abords (3), poutre, bords (16), logo NEO PÉTANQUE & logo_boule (4) :
    calculés nativement en HD à partir des textures Krea2 HD et polices vectorielles.
  - Sprites procéduraux & cinématiques (71) : rendus nativement en HD 4.5x anti-aliasé.

Sorties :
  web/assets/hd/atlas_0.webp, atlas_1.webp, ...  (max 2048x2048, marge 2 px anti-bavure)
  web/assets/hd/manifest.json                    (index O(1) par SPR_* def 0..296)
"""
import hashlib
import json
import math
import os
import random
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

REPO_HD = "/home/adm1/Projets/Dépots_Publics/neopetanque-wasm-hd"
REPO_SRC = "/home/adm1/Projets/Dépots_Publics/forkAGYNeoPetanque"
HD_BRUT = os.path.join(REPO_HD, "assets/hd_brut")
SRC_BRUT = os.path.join(REPO_SRC, "assets/brut")
SRC_ASSETS = os.path.join(REPO_SRC, "assets")
OUT_DIR = os.path.join(REPO_HD, "web/assets/hd")

SCALE = 4.0          # icônes, logo, portraits (4.5x pour portraits)
ANIM_SCALE = 2.8     # 72 frames d'animation joueurs -> 269x314 (net + 2.6x moins de VRAM TV)
INTRO_SCALE = 2.6    # 28 frames d'intro -> 458x500 (visages nets + 3x moins de VRAM TV)
SPRITE_SCALE = 3.5   # célébrations & passants -> 224x392
PROC_SCALE = 3.0     # cinématiques & HUD HD
VIRT_WIDE_W = 1920.0 / (1080.0 / 224.0)  # 398.222 unités virtuelles sur toute la largeur 16:9
SOL_W = 720          # sol3d / abords 16:9 HD net (2.25x plus détaillé en 1080p; réduit à 324x108 sur TV)
SOL_H = 240
ATLAS_MAX = 2048
PAD = 2

FONT_LOGO = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-BoldOblique.ttf"
FONT_CINE = "/usr/share/fonts/opentype/urw-base35/NimbusSans-BoldItalic.otf"
ENCRE = (14, 12, 22, 255)
BOIS_CLAIR, BOIS, BOIS_SOMBRE, BOIS_NOIR = (206, 160, 98), (150, 98, 52), (104, 64, 32), (52, 32, 18)


# ---------------------------------------------------------------- détourage HD + anti-liseré

def chroma_key_hd(im, fond_extra=None):
    """Retourne une image RGBA HD propre (gère déjà-RGBA, fond magenta + poches fermées + despill)."""
    if im.mode == "RGBA" and im.getextrema()[3][0] < 250:
        return im

    rgb = np.array(im.convert("RGB"))
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    magenta = (g * 10 < np.minimum(r, b) * 7) & (r > 60) & (b > 50) & (np.abs(r - b) < 120)
    h, w = magenta.shape
    etiq_m, _ = ndimage.label(magenta)
    bords_m = set(np.unique(np.concatenate([etiq_m[0], etiq_m[-1], etiq_m[:, 0], etiq_m[:, -1]]))) - {0}
    fond = np.isin(etiq_m, list(bords_m)) if bords_m else np.zeros_like(magenta)

    # Poches magenta enfermées (entre jambes, sous un bras, mains sur la tête/hanches)
    vif = (r > 155) & (b > 145) & (g * 20 < np.minimum(r, b) * 9) & ~fond
    if fond.any():
        bg_med = np.median(rgb[fond], axis=0).astype(np.int32)
        dist_bg = np.abs(r - bg_med[0]) + np.abs(g - bg_med[1]) + np.abs(b - bg_med[2])
        vif = vif | ((dist_bg <= 64) & (g * 10 < np.minimum(r, b) * 7) & ~fond)
    etiq, n = ndimage.label(vif)
    if n:
        tailles = ndimage.sum(np.ones_like(etiq), etiq, range(1, n + 1))
        min_area = max(90, int((w * h) * 0.00018))
        vif = np.isin(etiq, 1 + np.nonzero(tailles >= min_area)[0])
    fond = fond | vif

    if fond_extra:
        proche = fond.copy()
        for coul, tol in fond_extra:
            proche |= np.abs(rgb.astype(int) - coul).max(axis=2) <= tol
        etiq2, _ = ndimage.label(proche)
        bords = set(np.unique(np.concatenate([etiq2[0], etiq2[-1], etiq2[:, 0], etiq2[:, -1]]))) - {0}
        fond = fond | np.isin(etiq2, list(bords))

    # Liseré magenta collé au bord du masque -> éroder légèrement le halo rose et dé-saturer le magenta résiduel
    bord_ext = ndimage.binary_dilation(fond, iterations=2) & ~fond
    teinte_rose = (r - g > 38) & (b - g > 32) & (np.abs(r - b) < 95)
    fond = fond | (bord_ext & teinte_rose)

    # Despill doux sur les 2 pixels frontaliers restants
    bord_in = ndimage.binary_dilation(fond, iterations=2) & ~fond
    out_rgb = rgb.astype(np.float32)
    spill = bord_in & (out_rgb[..., 0] > out_rgb[..., 1] + 15) & (out_rgb[..., 2] > out_rgb[..., 1] + 15)
    if spill.any():
        cap = np.minimum(out_rgb[..., 0], out_rgb[..., 2]) * 0.45 + out_rgb[..., 1] * 0.55
        out_rgb[spill, 0] = np.minimum(out_rgb[spill, 0], cap[spill] + 18)
        out_rgb[spill, 2] = np.minimum(out_rgb[spill, 2], cap[spill] + 18)

    alpha = np.where(fond, 0, 255).astype(np.uint8)
    # Anti-aliasing doux 0.5 px sur la frontière alpha
    a_img = Image.fromarray(alpha, "L").filter(ImageFilter.GaussianBlur(radius=0.5))
    return Image.fromarray(np.dstack([out_rgb.clip(0, 255).astype(np.uint8), np.array(a_img)]), "RGBA")


def resize_premult(rgba, nw, nh, sharpen=False):
    """Redimensionnement LANCZOS en alpha prémultiplié (zéro frange sombre ou rose)."""
    arr = np.array(rgba).astype(np.float32)
    a = arr[..., 3:4] / 255.0
    arr[..., :3] *= a
    pre = Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGBA").resize((nw, nh), Image.LANCZOS)
    out = np.array(pre).astype(np.float32)
    a2 = out[..., 3:4]
    out[..., :3] = np.where(a2 > 1.0, out[..., :3] * 255.0 / np.maximum(a2, 1.0), 0.0)
    res = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")
    if sharpen:
        rgb_s = res.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.0, percent=120, threshold=2))
        r, g, b = rgb_s.split()
        res = Image.merge("RGBA", (r, g, b, res.split()[3]))
    return res


def fit_sprite_hd(rgba, tl, th, ancre="centre", scale=SCALE, sharpen=False):
    """Recadre le sprite détouré sur sa boîte utile et le place dans (round(tl*scale), round(th*scale))."""
    tw, th_px = max(1, round(tl * scale)), max(1, round(th * scale))
    bb = rgba.getbbox()
    if bb:
        rgba = rgba.crop(bb)
    w, h = rgba.size
    k = min(tw / w, th_px / h)
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    petit = resize_premult(rgba, nw, nh, sharpen=sharpen)
    toile = Image.new("RGBA", (tw, th_px), (0, 0, 0, 0))
    x = (tw - nw) // 2
    y = th_px - nh if ancre == "bas" else (th_px - nh) // 2
    toile.paste(petit, (x, y), petit)
    return toile


def fit_decor_16_9(im):
    """Adapte le décor peint 1280x448 en panoramique 16:9 plein écran (1600x450) sans écraser le centre."""
    tw, th = 1600, 450
    im = im.convert("RGB")
    # Échelle uniforme sur la hauteur (448 -> 540 => largeur ~1543 px), puis extension miroir douce sur les bords
    cw = round(im.width * (th / im.height))
    center = im.resize((cw, th), Image.LANCZOS)
    if cw >= tw:
        x0 = (cw - tw) // 2
        return center.crop((x0, 0, x0 + tw, th)).convert("RGBA")
    arr = np.array(center)
    pad_l = (tw - cw) // 2
    pad_r = tw - cw - pad_l
    left = arr[:, :pad_l][:, ::-1]
    right = arr[:, cw - pad_r:][:, ::-1]
    out = np.concatenate([left, arr, right], axis=1)
    return Image.fromarray(out, "RGB").convert("RGBA")


def fit_opaque_hd(im, tl, th, scale=SCALE):
    """Recadre au rapport cible (sans détourage) et redimensionne en HD."""
    tw, th_px = max(1, round(tl * scale)), max(1, round(th * scale))
    im = im.convert("RGB")
    w, h = im.size
    if w / h > tw / th_px:
        nw = int(h * tw / th_px)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w * th_px / tw)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return im.resize((tw, th_px), Image.LANCZOS).convert("RGBA")


# ---------------------------------------------------------------- rendus HD (terrain, logo, poutre, bords)

_TEX_CACHE = {}
_BOIS_CACHE = None


def _bilerp_wrap(tex, fy, fx):
    """Échantillonnage bilinéaire périodique sur une texture (H, W, 3) float32."""
    th, tw = tex.shape[:2]
    x0 = np.floor(fx).astype(np.int64)
    y0 = np.floor(fy).astype(np.int64)
    tx = (fx - x0)[..., None]
    ty = (fy - y0)[..., None]
    x0m = x0 % tw
    x1m = (x0 + 1) % tw
    y0m = y0 % th
    y1m = (y0 + 1) % th
    c00 = tex[y0m, x0m]
    c10 = tex[y0m, x1m]
    c01 = tex[y1m, x0m]
    c11 = tex[y1m, x1m]
    return (c00 * (1.0 - tx) + c10 * tx) * (1.0 - ty) + (c01 * (1.0 - tx) + c11 * tx) * ty


def _load_bois_texture():
    """Charge la texture de chêne provençal HD (bois_poteau.png) en bande continue sans joints noirs."""
    global _BOIS_CACHE
    if _BOIS_CACHE is not None:
        return _BOIS_CACHE
    p = os.path.join(HD_BRUT, "bois_poteau.png")
    if os.path.exists(p):
        im = Image.open(p).convert("RGB")
        arr = np.array(im, dtype=np.float32)
        # Sélectionner la planche horizontale la plus propre (sans ligne noire horizontale de séparation)
        # On extrait 3 bandes propres du milieu de planches et on les empile sans couture
        h, w = arr.shape[:2]
        row_lum = arr.mean(axis=(1, 2))
        # Trouver les bandes claires (intérieurs de planches) où lum > 85 % de la médiane
        med = float(np.median(row_lum))
        good = row_lum > med * 0.78
        strips = []
        y = 0
        while y < h:
            if good[y]:
                y0 = y
                while y < h and good[y]:
                    y += 1
                if y - y0 >= 56:
                    strips.append(arr[y0 + 6:y - 6])
            else:
                y += 1
        if strips:
            # Garder la bande la plus riche en veinures et la rendre parfaitement cyclique en X
            best = max(strips, key=lambda s: float(s.std()))
            b_im = Image.fromarray(best.clip(0, 255).astype(np.uint8), "RGB").resize((1024, 128), Image.LANCZOS)
            t = np.array(b_im, dtype=np.float32)
        else:
            t = np.array(im.resize((1024, 128), Image.LANCZOS), dtype=np.float32)
        # Raccord horizontal sans couture (X périodique)
        dec = np.roll(t, t.shape[1] // 2, axis=1)
        wx = np.abs(np.linspace(-1.0, 1.0, t.shape[1]))[None, :, None]
        w_blend = np.clip(wx * 2.0 - 1.0, 0.0, 1.0) ** 2
        t = t * (1.0 - w_blend) + dec * w_blend
        # Harmoniser la teinte bois chaud provençal (entre chêne doré et châtaignier)
        moy = t.reshape(-1, 3).mean(0)
        target = np.array([154.0, 104.0, 58.0], dtype=np.float32)
        t = target + (t - moy) * 1.12
        _BOIS_CACHE = t.clip(0, 255)
    else:
        rng = np.random.default_rng(11)
        yy, xx = np.mgrid[0:128, 0:1024].astype(np.float32)
        grain = np.sin(yy * 0.45 + 2.2 * np.sin(xx * 0.025)) * 12.0 + rng.normal(0, 3.0, (128, 1024))
        base = np.array([154.0, 104.0, 58.0], dtype=np.float32)[None, None, :] + grain[..., None]
        _BOIS_CACHE = base.clip(0, 255)
    return _BOIS_CACHE


def _load_hd_texture(ident, taille=512):
    """Construit un couple (tex_near, tex_far) en bande large 4m x 1m (2048x512) sans aucune
    répétition latérale visible, passe-haut équilibré (zéro bande diagonale) et cailloux/grains HD."""
    if ident in _TEX_CACHE:
        return _TEX_CACHE[ident]
    p = os.path.join(HD_BRUT, f"{ident}.png")
    if not os.path.exists(p):
        p = os.path.join(SRC_BRUT, f"{ident}.png")
    img = Image.open(p).convert("RGB")
    w, h = img.size
    c = min(w, h)
    img = img.crop(((w - c) // 2, (h - c) // 2, (w - c) // 2 + c, (h - c) // 2 + c))
    raw = np.array(img.resize((taille, taille), Image.LANCZOS), dtype=np.float32)

    # 1) Passe-haut isotrope : supprime les grandes ombres/bandes diagonales qui créent des rayures en perspective
    low = np.stack([ndimage.gaussian_filter(raw[..., ch], sigma=22.0, mode="reflect") for ch in range(3)], axis=-1)
    detail = raw - low

    # Raccord sans couture périodique (1m x 1m) sur le micro-détail uniquement
    dec = np.roll(np.roll(detail, taille // 2, 0), taille // 2, 1)
    y = np.abs(np.linspace(-1.0, 1.0, taille))[:, None]
    x = np.abs(np.linspace(-1.0, 1.0, taille))[None, :]
    poids = (np.clip(np.maximum(x, y) * 2.0 - 1.0, 0.0, 1.0) ** 2)[..., None]
    detail = detail * (1.0 - poids) + dec * poids

    # 2) Étendre en bande large 4m x 1m (4*taille x taille) avec variations organiques uniques sur toute la largeur !
    W4 = taille * 4
    H1 = taille
    rng = np.random.default_rng(sum(map(ord, ident)) * 37 + 13)

    # Palettes calibrées sur chaque décor provençal (Village = ocre chaud, Parc = gravillon naturel, Plage = sable doré)
    PROFILES = {
        "sol_terre":    (np.array([186.0, 148.0, 102.0], np.float32), 1.15, 0.045, 560, (2.2, 6.2), 0.16),
        "sol_gravier":  (np.array([144.0, 147.0, 152.0], np.float32), 1.50, 0.044, 1950, (2.4, 7.2), 0.36),
        "sol_sable":    (np.array([234.0, 208.0, 154.0], np.float32), 0.72, 0.028, 300, (1.5, 3.6), 0.12),
        "sol_laterite": (np.array([188.0, 106.0, 66.0],  np.float32), 1.25, 0.050, 720, (2.2, 6.4), 0.22),
        "sol_temple":   (np.array([196.0, 190.0, 176.0], np.float32), 1.35, 0.036, 1450, (2.0, 5.6), 0.28),
    }
    base_col, det_gain, var_amp, nb_cailloux, (rmin, rmax), caillou_contrast = PROFILES.get(
        ident, (np.array([186.0, 148.0, 102.0], np.float32), 1.1, 0.04, 480, (2.2, 6.0), 0.15)
    )

    # Empiler 4 variantes décalées le long des 4 mètres en X -> zéro motif répétitif et zéro chevron au centre !
    strip_det = np.zeros((H1, W4, 3), dtype=np.float32)
    for k in range(4):
        if ident == "sol_sable":
            # Sur le sable, éviter rot90 pour que les micro-ondulations restent douces et horizontales
            tile_k = detail[:, ::-1] if (k % 2 == 1) else detail.copy()
        else:
            tile_k = np.rot90(detail, k)
        tile_k = np.roll(tile_k, int(rng.integers(0, H1)), axis=0)
        tile_k = np.roll(tile_k, int(rng.integers(0, H1)), axis=1)
        strip_det[:, k * H1:(k + 1) * H1] = tile_k
    # Fondre largement les 4 coutures verticales entre les blocs de 1 m (64 px de chaque côté)
    seam_w = 64
    for k in range(4):
        sx = (k * H1) % W4
        for dx in range(-seam_w, seam_w):
            px = (sx + dx) % W4
            alpha = 0.5 * (1.0 - math.cos(math.pi * (dx + seam_w) / (2 * seam_w)))
            alt = strip_det[:, (px + H1 // 2) % W4]
            strip_det[:, px] = strip_det[:, px] * (1.0 - 0.5 * alpha) + alt * (0.5 * alpha)

    # Grandes nuances organiques périodiques sur 4m (U) x 1m (V) : zones légèrement plus ensoleillées / tassées
    yy, xx = np.mgrid[0:H1, 0:W4].astype(np.float32)
    u_norm = xx / W4
    v_norm = yy / H1
    macro = np.zeros((H1, W4), dtype=np.float32)
    for freq_u, freq_v, amp in ((1, 1, 0.45), (2, 1, 0.30), (3, 1, 0.20), (5, 2, 0.15), (7, 2, 0.10)):
        ph = rng.uniform(0, 6.283)
        macro += amp * np.sin(2.0 * np.pi * (freq_u * u_norm + freq_v * v_norm) + ph)
        macro += (amp * 0.7) * np.cos(2.0 * np.pi * (freq_u * u_norm - freq_v * v_norm) + rng.uniform(0, 6.283))

    # Subtile allée centrale légèrement plus claire/tassée (zone de jeu) et bords un peu plus riches
    lane = np.cos(2.0 * np.pi * (u_norm - 0.5)) * 0.5 + 0.5
    t = base_col[None, None, :] * (1.0 + var_amp * macro[..., None] + 0.025 * lane[..., None])
    t += strip_det * det_gain

    # Fines traces de râteau / micro-grains organiques
    if ident == "sol_terre":
        # Subtiles stries longitudinales très douces de terre battue balayée + poudre calcaire
        rake = np.sin(2.0 * np.pi * (u_norm * 42.0 + 0.15 * np.sin(2.0 * np.pi * v_norm))) * 2.4
        t += rake[..., None]
    elif ident == "sol_sable":
        # Très douces ondulations transversales de vent sur la plage (non-répétitives sur 4 m)
        ripple = np.sin(2.0 * np.pi * (v_norm * 3.0 + 0.25 * np.sin(2.0 * np.pi * u_norm * 2.0))) * 4.5
        t += ripple[..., None] * np.array([1.0, 0.92, 0.72], dtype=np.float32)

    # Cailloux, gravillons ou éclats de coquillages anti-aliasés avec relief doux (lumière haut-gauche, ombre bas-droite)
    for _ in range(nb_cailloux):
        cx = rng.uniform(0, W4)
        cy = rng.uniform(0, H1)
        rx = rng.uniform(rmin, rmax)
        ry = rx * rng.uniform(0.65, 0.92)
        if ident == "sol_gravier":
            # Mix naturel de gravier gris de parc (quartz clair, granit moyen, gris froid et ardoise)
            palette_g = (
                np.array([196.0, 198.0, 202.0]),
                np.array([168.0, 171.0, 176.0]),
                np.array([138.0, 142.0, 148.0]),
                np.array([102.0, 106.0, 114.0]),
                np.array([154.0, 155.0, 156.0]),
            )
            p_col = palette_g[int(rng.integers(0, len(palette_g)))] * rng.uniform(0.92, 1.08)
        elif ident == "sol_sable":
            # Minuscules grains dorés & rares éclats de coquillages ivoire
            p_col = np.array([250.0, 242.0, 224.0]) if rng.random() < 0.35 else base_col * rng.uniform(0.86, 1.10)
        else:
            # Petits gravillons calcaires / ocres de terre battue provençale
            p_col = (
                np.array([224.0, 204.0, 172.0]) if rng.random() < 0.45
                else np.array([154.0, 118.0, 82.0]) * rng.uniform(0.90, 1.12)
            )
        ri = int(max(rx, ry)) + 2
        dxs = np.arange(-ri, ri + 1, dtype=np.float32)
        dys = np.arange(-ri, ri + 1, dtype=np.float32)
        gx, gy = np.meshgrid(dxs, dys)
        d2 = (gx / rx) ** 2 + (gy / ry) ** 2
        pxs = (int(cx) + gx.astype(np.int64)) % W4
        pys = (int(cy) + gy.astype(np.int64)) % H1

        # Ombre portée douce en bas-droite
        sh_mask = (d2 > 0.85) & (d2 <= 1.75) & (gy > -0.2 * ry) & (gx > -0.3 * rx)
        if sh_mask.any():
            sh_w = np.clip(1.0 - (d2[sh_mask] - 0.85) / 0.90, 0.0, 1.0) * (caillou_contrast * 1.1)
            t[pys[sh_mask], pxs[sh_mask]] *= (1.0 - sh_w)[..., None]

        # Corps du caillou anti-aliasé + léger reflet haut-gauche
        body = d2 <= 1.15
        if body.any():
            a_b = np.clip((1.15 - d2[body]) / 0.35, 0.0, 1.0) * (0.55 + caillou_contrast)
            lit = 1.0 + np.clip((-gy[body] / ry * 0.65 - gx[body] / rx * 0.35), -0.35, 0.55) * 0.24
            col_b = (p_col[None, :] * lit[:, None]).clip(0, 255)
            t[pys[body], pxs[body]] = t[pys[body], pxs[body]] * (1.0 - a_b[:, None]) + col_b * a_b[:, None]

    t_near = t.clip(0, 255)
    # Mip filtré pour l'horizon lointain -> zéro scintillement / zéro moiré en perspective
    t_far = np.stack([ndimage.gaussian_filter(t_near[..., ch], sigma=2.6, mode="wrap") for ch in range(3)], axis=-1)
    _TEX_CACHE[ident] = (t_near, t_far)
    return _TEX_CACHE[ident]


def render_sol3d_hd(texture, phase, decor_rgba=None):
    """Sol 3D en perspective HD 16:9 (720x240) avec échantillonnage bilinéaire, mip-filtering
    et bande 4m x 1m sans répétition latérale."""
    OEIL, FOCALE, HORIZON = 1.35, 260.0, 96.0
    PHASES, TUILE_V, TUILE_U = 16, 1.0, 4.0
    W, H = SOL_W, SOL_H
    ss = 2

    tex_near, tex_far = _load_hd_texture(texture, 512)
    nh, nw = tex_near.shape[:2]

    # Couleur d'atmosphère harmonisée sur le bas du décor correspondant
    moy_sol = tex_far.reshape(-1, 3).mean(0)
    if decor_rgba is not None:
        d_bot = np.array(decor_rgba.convert("RGB"), dtype=np.float32)[-18:, :, :].mean(axis=(0, 1))
        voile = moy_sol * 0.52 + d_bot * 0.48
    else:
        voile = moy_sol * 1.06 + 6.0

    py = HORIZON + (np.arange(H * ss) + 0.5) * (128.0 / (H * ss))
    px = (np.arange(W * ss) + 0.5) * (VIRT_WIDE_W / (W * ss)) - (VIRT_WIDE_W - 320.0) / 2.0
    f = OEIL * FOCALE / (py - HORIZON)
    lat = (px[None, :] - 160.0) * f[:, None] / FOCALE
    v = f[:, None] + phase * TUILE_V / PHASES
    u = lat + 2.0  # centre le terrain (u=0) au milieu de la bande 4 m

    fu = (u / TUILE_U) * nw
    fv = (v / TUILE_V) * nh
    col_near = _bilerp_wrap(tex_near, fv, fu)
    col_far = _bilerp_wrap(tex_far, fv, fu)

    # Transition douce vers la texture filtrée avec la distance -> net devant, soyeux au loin
    mip_k = np.clip((f[:, None] - 4.5) / 11.0, 0.0, 1.0)[..., None]
    col = col_near * (1.0 - mip_k) + col_far * mip_k

    # Voile atmosphérique progressif vers l'horizon
    k = np.clip((f[:, None] - 7.0) / 26.0, 0.0, 0.68)[..., None]
    col = col * (1.0 - k) + voile[None, None, :] * k
    col = col.reshape(H, ss, W, ss, 3).mean((1, 3))
    a = np.full((H, W, 1), 255.0, np.float32)
    return Image.fromarray(np.concatenate([col, a], 2).clip(0, 255).astype(np.uint8), "RGBA")


def render_abords_hd(decor_rgba, sol_id="sol_terre"):
    """Jointure sans couture entre le bas du paysage d'arrière-plan et le terrain de jeu :
    - Ligne supérieure r=0 : continuité exacte pixel à pixel avec le bas du décor (zéro cassure à l'horizon)
    - Diffusion horizontale progressive de la couleur d'ambiance du décor (zéro stries radiales !)
    - Texture de sol réelle projetée en perspective (cailloux/sable/terre) harmonisée avec l'éclairage du décor
    - Bord inférieur : fondu alpha organique progressif pour fusionner naturellement avec le sol 3D."""
    W, H = SOL_W, SOL_H
    dec_rgb = np.array(decor_rgba.convert("RGB").resize((W, round(H * 112.0 / 128.0)), Image.LANCZOS), dtype=np.float32)
    bot_strip = dec_rgb[-10:, :, :]
    weights = np.linspace(0.05, 0.25, 10, dtype=np.float32)[:, None, None]
    weights /= weights.sum()
    hor_row = (bot_strip * weights).sum(axis=0)        # (W, 3) : profil de l'horizon
    hor_exact = dec_rgb[-1, :, :]                       # (W, 3) : dernière ligne exacte du décor

    # Pré-calculer 4 niveaux de lissage horizontal de l'ambiance d'horizon (supprime 100 % des stries radiales !)
    hor_soft1 = np.stack([ndimage.gaussian_filter1d(hor_row[:, c], sigma=6.0, mode="nearest") for c in range(3)], axis=-1)
    hor_soft2 = np.stack([ndimage.gaussian_filter1d(hor_row[:, c], sigma=22.0, mode="nearest") for c in range(3)], axis=-1)
    hor_soft3 = np.stack([ndimage.gaussian_filter1d(hor_row[:, c], sigma=56.0, mode="nearest") for c in range(3)], axis=-1)

    tex_near, tex_far = _load_hd_texture(sol_id, 512)
    sol_mean = tex_far.reshape(-1, 3).mean(0)
    # Variation complète du sol centrée autour de 0 (grain + cailloux + teinte organique)
    sol_var_near = tex_near - sol_mean[None, None, :]
    sol_var_far = tex_far - sol_mean[None, None, :]

    rng = np.random.default_rng(sum(map(ord, sol_id)) + 99)
    xs_idx = np.arange(W, dtype=np.float32)
    out = np.zeros((H, W, 3), dtype=np.float32)
    alpha = np.full((H, W), 255.0, dtype=np.float32)

    nh, nw = tex_near.shape[:2]
    edge_jitter = ndimage.gaussian_filter1d(rng.uniform(-1.0, 1.0, W).astype(np.float32), sigma=10.0) * 0.045

    def sample_row(arr_1d, sx):
        x0 = np.floor(sx).astype(np.int64)
        fx = (sx - x0)[:, None]
        return arr_1d[x0] * (1.0 - fx) + arr_1d[x0 + 1] * fx

    for r in range(H):
        t = r / float(H - 1)
        grossi = 1.0 + 0.52 * (t ** 1.15)
        src_x = np.clip((xs_idx - W / 2.0) / grossi + W / 2.0, 0.0, W - 1.001)

        # Transition progressive de la ligne exacte du décor -> ambiance lumineuse douce (zéro stries radiales)
        if t < 0.06:
            u = t / 0.06
            amb = hor_exact * (1.0 - u) + sample_row(hor_soft1, src_x) * u
        elif t < 0.28:
            u = (t - 0.06) / 0.22
            amb = sample_row(hor_soft1, src_x) * (1.0 - u) + sample_row(hor_soft2, src_x) * u
        else:
            u = min(1.0, (t - 0.28) / 0.52)
            amb = sample_row(hor_soft2, src_x) * (1.0 - u) + sample_row(hor_soft3, src_x) * u

        # Harmonisation douce vers la couleur du terrain en approchant de la poutre (préserve ombres/pelouse sur les côtés)
        harm = 0.55 * (t ** 1.25)
        row_col = amb * (1.0 - harm) + sol_mean[None, :] * harm

        # Texture de sol perspective réelle (granulométrie & cailloux qui se précisent en se rapprochant)
        u_p = ((xs_idx - W / 2.0) / W) * (3.2 + 1.8 * t) + 2.0
        v_p = 1.6 * (1.0 - t) ** 0.72 * 5.0
        fu = (u_p / 4.0) * nw
        fv = np.full(W, v_p * nh, dtype=np.float32)
        g_near = _bilerp_wrap(sol_var_near, fv[:, None], fu[:, None])[:, 0, :]
        g_far = _bilerp_wrap(sol_var_far, fv[:, None], fu[:, None])[:, 0, :]
        g_mix = g_far * (1.0 - t) + g_near * t
        grain_amp = 0.20 + 0.85 * (t ** 0.75)
        out[r] = row_col * (1.0 - 0.05 * (t ** 1.4)) + g_mix * grain_amp

        # Fondu alpha organique sur le bas (t > 0.74) pour une fusion invisible avec sol3d hors poutre
        t_start = 0.74 + edge_jitter
        fade = np.clip((1.0 - t) / np.maximum(0.06, 1.0 - t_start), 0.0, 1.0)
        fade = fade * fade * (3.0 - 2.0 * fade)
        alpha[r] = np.where(t > t_start, 255.0 * fade, 255.0)

    rgba = np.concatenate([out.clip(0, 255), alpha[..., None].clip(0, 255)], axis=2).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def render_poutre_hd(tl, th):
    """Poutre de fond de terrain en traverse de chêne provençal HD :
    veinures bois réelles (bois_poteau.png), chanfrein supérieur ensoleillé, face verticale ombrée,
    contour encre BD, équerres & boulons en fer forgé et ombre portée douce au sol."""
    w, h = round(tl * SCALE), round(th * SCALE)
    bois = _load_bois_texture()
    bh, bw = bois.shape[:2]

    im = np.zeros((h, w, 4), dtype=np.float32)
    top_y = round(0.8 * SCALE)
    bevel_y = round(4.8 * SCALE)
    bot_y = round(12.2 * SCALE)
    sh_end = h

    # Échantillonnage continu de la texture bois sur toute la longueur de la poutre
    xs = np.arange(w, dtype=np.float32)
    ys = np.arange(h, dtype=np.float32)
    xx, yy = np.meshgrid(xs, ys)
    # Répétition douce du bois sur 160*SCALE px avec légère variation verticale
    u_bois = (xx * (bw / (180.0 * SCALE))) % bw
    v_bois = (yy * (bh / max(1.0, float(bot_y - top_y))) * 0.75) % bh
    wood_rgb = _bilerp_wrap(bois, v_bois, u_bois)

    # 1) Ombre portée douce au sol sous la poutre (y = bot_y..h)
    sh_zone = (yy >= bot_y) & (yy < sh_end)
    if sh_zone.any():
        t_sh = np.clip((yy[sh_zone] - bot_y) / max(1.0, float(sh_end - bot_y)), 0.0, 1.0)
        im[sh_zone, :3] = (22.0, 16.0, 12.0)
        im[sh_zone, 3] = 155.0 * ((1.0 - t_sh) ** 1.6)

    # 2) Face supérieure chanfreinée ensoleillée (y = top_y..bevel_y)
    top_zone = (yy >= top_y) & (yy < bevel_y)
    if top_zone.any():
        t_top = (yy[top_zone] - top_y) / max(1.0, float(bevel_y - top_y))
        # Teinte chêne doré lumineux + reflet arête supérieure
        lit = (1.30 - 0.14 * t_top)[:, None]
        im[top_zone, :3] = wood_rgb[top_zone] * lit + np.array([18.0, 12.0, 4.0]) * (1.0 - t_top[:, None])
        im[top_zone, 3] = 255.0

    # 3) Face frontale verticale ombrée (y = bevel_y..bot_y)
    front_zone = (yy >= bevel_y) & (yy < bot_y)
    if front_zone.any():
        t_fr = (yy[front_zone] - bevel_y) / max(1.0, float(bot_y - bevel_y))
        lit = (0.94 - 0.28 * t_fr)[:, None]
        im[front_zone, :3] = wood_rgb[front_zone] * lit
        im[front_zone, 3] = 255.0

    # 4) Arête de chanfrein lumineuse puis creux d'ombre sous le chanfrein
    im[max(0, bevel_y - 2):bevel_y, :, :3] = np.minimum(255.0, im[max(0, bevel_y - 2):bevel_y, :, :3] * 1.18 + 14.0)
    im[bevel_y:min(h, bevel_y + 2), :, :3] *= 0.62

    # 5) Joints de traverses en bois + ferrures et boulons forgés tous les 80*SCALE
    step = round(80 * SCALE)
    for x in range(0, w, step):
        # Fente verticale sombre entre deux traverses + chanfrein clair de chaque côté
        if x > 0:
            im[top_y:bot_y, max(0, x - 2):min(w, x + 3), :3] *= 0.30
            if x + 4 < w:
                im[top_y:bot_y, x + 3:x + 5, :3] = np.minimum(255.0, im[top_y:bot_y, x + 3:x + 5, :3] * 1.18)
        # Plaques d'attache en fer forgé & têtes de boulons arrondis
        for bx in (x + round(9 * SCALE), x + round(71 * SCALE)):
            if 6 < bx < w - 18:
                # Plaque métallique verticale discrète
                pw, ph = round(4.5 * SCALE), round(6.2 * SCALE)
                px0, py0 = bx - pw // 2, bevel_y + round(0.7 * SCALE)
                px1, py1 = min(w - 2, px0 + pw), min(bot_y - 2, py0 + ph)
                im[py0:py1, px0:px1, :3] = (54.0, 56.0, 62.0)
                im[py0:py0 + 2, px0:px1, :3] = (118.0, 122.0, 130.0)
                im[py1 - 2:py1, px0:px1, :3] = (28.0, 28.0, 32.0)
                # Tête de boulon circulaire anti-aliasée au centre de la plaque
                cx_b, cy_b = (px0 + px1) * 0.5, (py0 + py1) * 0.5
                rb = 1.65 * SCALE
                gy_b, gx_b = np.mgrid[py0:py1, px0:px1].astype(np.float32)
                d_b = np.sqrt((gx_b - cx_b) ** 2 + (gy_b - cy_b) ** 2)
                in_b = d_b <= rb
                if in_b.any():
                    hl = np.clip((-(gx_b - cx_b) - (gy_b - cy_b)) / (rb * 1.4), -0.5, 1.0)
                    col_b = (86.0 + 95.0 * np.clip(hl, 0.0, 1.0) - 42.0 * np.clip(-hl, 0.0, 1.0))
                    im[py0:py1, px0:px1, 0][in_b] = col_b[in_b]
                    im[py0:py1, px0:px1, 1][in_b] = col_b[in_b] + 2.0
                    im[py0:py1, px0:px1, 2][in_b] = col_b[in_b] + 8.0

    # 6) Contour encre BD fin sur le pourtour bois (haut, bas, extrémités)
    ink = np.array([34.0, 22.0, 14.0], dtype=np.float32)
    im[max(0, top_y - 2):top_y + 1, :, :3] = ink
    im[max(0, top_y - 2):top_y + 1, :, 3] = 255.0
    im[max(0, bot_y - 2):bot_y + 1, :, :3] = ink
    im[max(0, bot_y - 2):bot_y + 1, :, 3] = 255.0
    im[top_y:bot_y, :3, :3] = ink
    im[top_y:bot_y, :3, 3] = 255.0
    im[top_y:bot_y, w - 3:w, :3] = ink
    im[top_y:bot_y, w - 3:w, 3] = 255.0

    return Image.fromarray(im.clip(0, 255).astype(np.uint8), "RGBA")


def render_bord_hd(index, taille):
    """Morceau de bordure en traverse de chêne HD anti-aliasé (supersampling 4x) :
    - Texture bois réelle (bois_poteau.png) continue le long de la poutre (zéro blocs zébrés)
    - Éclairage zénithal cohérent à gauche ET à droite (face ensoleillée toujours vers le haut)
    - Contour encre BD fin + ombre portée douce au sol + fondu longitudinal sans couture."""
    NB_BORDS, ANGLE_MAX = 16, 80.0
    angle_deg = -ANGLE_MAX + index * 2.0 * ANGLE_MAX / (NB_BORDS - 1)
    sz = round(taille * SCALE)
    ss = 4
    S = sz * ss

    bois = _load_bois_texture()
    bh, bw = bois.shape[:2]

    a = math.radians(angle_deg)
    dx, dy = math.sin(a), math.cos(a)
    # Normale orientée vers le HAUT de l'écran (ny <= 0) -> la face ensoleillée est TOUJOURS au-dessus
    # sur la bordure gauche comme sur la bordure droite !
    nx, ny = -dy, dx
    if ny > 0.0 or (abs(ny) < 1e-4 and nx < 0.0):
        nx, ny = -nx, -ny

    c = (S - 1) / 2.0
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    px, py = (xx - c) / ss, (yy - c) / ss
    # dist > 0 : côté HAUT (ensoleillé), dist < 0 : côté BAS (ombré + ombre au sol)
    dist = px * nx + py * ny
    le = px * dx + py * dy

    half_w = 3.35 * SCALE
    half_len = sz * 0.56
    shadow_w = 2.6 * SCALE

    im = np.zeros((S, S, 4), dtype=np.float32)

    # Échantillonnage bois continu le long du poteau
    u_bois = ((le + index * 37.0) * (bw / (140.0 * SCALE))) % bw
    v_bois = (((dist + half_w) / (2.0 * half_w)) * bh * 0.72 + index * 11.0) % bh
    wood = _bilerp_wrap(bois, v_bois, u_bois)

    # Fondu longitudinal doux aux extrémités -> les 48 segments s'emboîtent en une poutre continue sans couture !
    len_fade = np.clip((half_len - np.abs(le)) / (2.2 * SCALE), 0.0, 1.0)

    # 1) Ombre portée douce au sol juste sous le bord inférieur (dist dans [-half_w - shadow_w, -half_w])
    in_sh = (dist < -half_w) & (dist >= -(half_w + shadow_w)) & (len_fade > 0.0)
    if in_sh.any():
        t_sh = np.clip((-half_w - dist[in_sh]) / shadow_w, 0.0, 1.0)
        im[in_sh, :3] = (24.0, 17.0, 12.0)
        im[in_sh, 3] = 135.0 * ((1.0 - t_sh) ** 1.7) * len_fade[in_sh]

    # 2) Corps de la traverse de bois (dist dans [-half_w, +half_w])
    in_beam = (np.abs(dist) <= half_w) & (len_fade > 0.0)
    if in_beam.any():
        # Profil normalisé s in [-1 (bas), +1 (haut)]
        s = dist[in_beam] / half_w
        # Face supérieure ensoleillée (s > 0.22) vs face latérale ombrée (s <= 0.22)
        is_top = s > 0.22
        lit = np.where(
            is_top,
            1.28 + 0.10 * ((s - 0.22) / 0.78),
            0.70 + 0.28 * ((s + 1.0) / 1.22),
        )
        col = wood[in_beam] * lit[:, None]
        # Reflet lumineux sur l'arête de chanfrein (s ~ 0.22..0.34)
        ridge = np.exp(-((s - 0.28) / 0.10) ** 2) * 26.0
        col += ridge[:, None]
        # Léger creux sombre juste sous le chanfrein (s ~ 0.12)
        crease = np.exp(-((s - 0.12) / 0.08) ** 2) * 0.24
        col *= (1.0 - crease[:, None])
        # Contour encre BD fin sur les deux bords longs (|s| > 0.84)
        edge_ink = np.clip((np.abs(s) - 0.82) / 0.18, 0.0, 1.0)
        ink = np.array([34.0, 22.0, 14.0], dtype=np.float32)
        col = col * (1.0 - edge_ink[:, None]) + ink[None, :] * edge_ink[:, None]

        # Anti-aliasing doux sur les bords transversaux
        edge_a = np.clip((half_w - np.abs(dist[in_beam])) / (0.35 * SCALE), 0.0, 1.0)
        im[in_beam, :3] = col
        im[in_beam, 3] = 255.0 * np.minimum(1.0, edge_a) * len_fade[in_beam]

    # Downsample 4x -> 1x en alpha prémultiplié pour des bords impeccables sans escalier
    a_f = im[..., 3:4] / 255.0
    pm = np.concatenate([im[..., :3] * a_f, im[..., 3:4]], axis=-1)
    pm_ds = pm.reshape(sz, ss, sz, ss, 4).mean(axis=(1, 3))
    out = np.zeros((sz, sz, 4), dtype=np.uint8)
    ra = pm_ds[..., 3:4]
    m = ra[..., 0] > 0.5
    out[m, :3] = np.clip(pm_ds[m, :3] * 255.0 / np.maximum(ra[m], 1.0), 0, 255).astype(np.uint8)
    out[m, 3] = np.clip(ra[m, 0], 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def render_logo_hd(tl, th):
    """Logo NEO PÉTANQUE en haute définition (1296x360) avec dégradés acier/or et relief 3D."""
    w, h = round(tl * SCALE), round(th * SCALE)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def draw_word(text, font_sz, x, y, top_col, mid_col, bot_col, relief=16):
        font = ImageFont.truetype(FONT_LOGO, round(font_sz * SCALE))
        ox, oy = round(x * SCALE), round(y * SCALE)
        sw = max(4, round(2.2 * SCALE))

        # Relief 3D extrudé (marron foncé / bronze)
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for k in range(relief, 0, -2):
            c = (86, 38, 10, 255) if k > relief // 2 else (138, 66, 18, 255)
            d.text((ox + k, oy + k), text, font=font, fill=c, stroke_width=sw, stroke_fill=c)
        # Contour sombre
        d.text((ox, oy), text, font=font, fill=(16, 16, 44, 255), stroke_width=sw + 2, stroke_fill=(16, 16, 44, 255))

        # Remplissage dégradé vertical lisse
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((ox, oy), text, font=font, fill=255)
        m_arr = np.array(mask)
        ys = np.where(m_arr.any(1))[0]
        if len(ys):
            y0, y1 = int(ys.min()), int(ys.max())
            grad = np.zeros((h, w, 4), np.uint8)
            for yy in range(y0, y1 + 1):
                t = (yy - y0) / max(1, y1 - y0)
                if t < 0.5:
                    u = t * 2.0
                    c = tuple(int(top_col[i] * (1 - u) + mid_col[i] * u) for i in range(3))
                else:
                    u = (t - 0.5) * 2.0
                    c = tuple(int(mid_col[i] * (1 - u) + bot_col[i] * u) for i in range(3))
                grad[yy, :, :3] = c
                grad[yy, :, 3] = 255
            # Liseré brillant en haut des lettres
            top_edge = (m_arr > 128) & ~(np.roll(m_arr > 128, 3, axis=0))
            grad[top_edge, :3] = (255, 255, 255)
            grad_im = Image.fromarray(grad, "RGBA")
            layer.paste(grad_im, (0, 0), mask)
        img.alpha_composite(layer)

    draw_word("NE", 30, 18, -4, (240, 248, 255), (150, 178, 224), (58, 68, 140), relief=14)
    draw_word("PÉTANQUE", 50, 14, 18, (255, 250, 196), (255, 196, 48), (196, 68, 12), relief=18)
    return img


def render_logo_boule_hd(phase, taille):
    sz = round(taille * SCALE)
    c = (sz - 1) / 2.0
    r = sz / 2.0 - 2.0 * SCALE
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32)
    dx, dy = (xx - c) / r, (yy - c) / r
    d2 = dx * dx + dy * dy
    dedans = d2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))
    lum = 0.35 + 0.65 * np.clip(-0.5 * dx - 0.6 * dy + 0.62 * nz, 0.0, 1.0)
    lon = np.arctan2(dx, nz) + phase * math.pi / 8.0
    strie = np.abs(np.sin(lon * 3.0)) < 0.16
    lum = np.where(strie, lum * 0.52, lum)
    v = np.clip(70.0 + 185.0 * np.clip(lum, 0.0, 1.0), 0, 255)

    im = np.zeros((sz, sz, 4), np.uint8)
    im[dedans, 0] = v[dedans].astype(np.uint8)
    im[dedans, 1] = v[dedans].astype(np.uint8)
    im[dedans, 2] = np.minimum(255, v[dedans] + 14).astype(np.uint8)
    im[dedans, 3] = 255
    # Reflet brillant
    spec = ((dx + 0.36) ** 2 + (dy + 0.40) ** 2) < 0.045
    im[dedans & spec] = (255, 255, 255, 255)
    # Contour net
    ring = (d2 <= (1.0 + 0.08) ** 2) & (d2 > 0.84)
    im[ring] = (16, 16, 44, 255)
    return Image.fromarray(im, "RGBA")


# ---------------------------------------------------------------- sprites procéduraux & cinématiques HD

def render_cine_txt_hd(tl, th, mot, corps_base=38):
    w, h = round(tl * SCALE), round(th * SCALE)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    corps = round(corps_base * SCALE)
    f = ImageFont.truetype(FONT_CINE, corps)
    while d.textlength(mot, font=f) > w - 24 and corps > 20:
        corps -= 4
        f = ImageFont.truetype(FONT_CINE, corps)
    bb = d.textbbox((0, 0), mot, font=f)
    x = (w - (bb[2] - bb[0])) // 2 - bb[0]
    y = (h - (bb[3] - bb[1])) // 2 - bb[1]
    d.text((x, y), mot, font=f, fill=ENCRE, stroke_width=round(5 * SCALE), stroke_fill=ENCRE)
    d.text((x, y), mot, font=f, fill=(225, 32, 32, 255), stroke_width=round(3 * SCALE), stroke_fill=(225, 32, 32, 255))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((x, y), mot, font=f, fill=255)
    grad = np.zeros((h, w, 4), np.uint8)
    for yy in range(h):
        t = yy / max(1, h - 1)
        grad[yy, :, 0] = 255
        grad[yy, :, 1] = int(252 - 125 * t)
        grad[yy, :, 2] = int(130 - 110 * t)
        grad[yy, :, 3] = 255
    im.paste(Image.fromarray(grad, "RGBA"), (0, 0), mask)
    return im


def render_cochonnet_gros_jaune(taille):
    """Cochonnet de profil pour les cinématiques : peint en jaune vif (comme en jeu), cel-shading."""
    l, h = taille
    r = l * 0.42
    c = (l - 1) / 2.0
    cy = h - r - 2
    y, x = np.mgrid[0:h, 0:l].astype(float)
    dx, dy = (x - c) / r, (y - cy) / r
    d2 = dx * dx + dy * dy
    dedans = d2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))
    lum = np.clip(-0.55 * dx - 0.6 * dy + 0.58 * nz, 0.0, 1.0)
    niv = np.select([lum > 0.9, lum > 0.55, lum > 0.25], [3, 2, 1], 0)
    tons = [(150, 105, 0), (235, 185, 0), (255, 228, 30), (255, 250, 180)]
    img = np.zeros((h, l, 4), np.uint8)
    for k, t in enumerate(tons):
        img[dedans & (niv == k)] = t + (255,)
    veine = dedans & (np.abs(np.sin(dy * 7.0 + dx * 1.5)) < 0.12) & (niv < 3)
    img[veine] = (165, 120, 0, 255)
    img[(d2 <= (1.0 + 2.2 / r) ** 2) & ~dedans] = ENCRE
    return Image.fromarray(img, "RGBA")


def render_proc_hd(nom, taille):
    """Rendu natif HD 3.0x de tous les sprites procéduraux et cinématiques."""
    tl, th = taille
    S = PROC_SCALE
    w, h = round(tl * S), round(th * S)

    # Cinématiques : réutiliser cine_tir.py pour les formes vectorielles simples ou HD natif
    if nom.startswith("cine_txt_"):
        mots = {
            "cine_txt_carreau": "CARREAU !",
            "cine_txt_tir": "TIR RÉUSSI !",
            "cine_txt_challenger": "NOUVEAU CHALLENGER !",
            "cine_txt_champion": "CHAMPIONNE !",
            "cine_txt_biberon": "BIBERON !",
            "cine_txt_parfait": "POINT PARFAIT !",
            "cine_txt_devant": "DEVANT DE BOULE !",
            "cine_txt_bonus": "ÉPREUVE BONUS !",
            "cine_txt_vs": "VS",
            "cine_txt_boule_devant": "BOULE DEVANT !",
            "cine_txt_bec": "JOLI BEC !",
            "cine_txt_poussee": "POUSSÉE DU BUT !",
            "cine_txt_palet": "PALET !",
            "cine_txt_casquette": "CASQUETTE !",
            "cine_txt_double": "DOUBLÉ !",
            "cine_txt_but_noye": "BUT NOYÉ !",
            "cine_txt_sautee": "SAUTÉE !",
            "cine_txt_mene_pleine": "MÈNE PLEINE !",
            "cine_txt_fanny": "FANNY ! 13 - 0 !",
        }
        return render_cine_txt_hd(tl, th, mots[nom], corps_base=64 if nom == "cine_txt_vs" else 38)

    if nom.startswith("cine_"):
        sys.path.insert(0, os.path.join(REPO_SRC, "outils/sprites"))
        import cine_tir
        if nom.startswith("cine_boule_a_"):
            return cine_tir.boule((w, h), int(nom[-1]), (-0.42, 0.0, 0.42), (215, 222, 235))
        if nom.startswith("cine_boule_b_"):
            return cine_tir.boule((w, h), int(nom[-1]), (-0.6, 0.6), (200, 190, 185))
        if nom == "cine_but":
            return render_cochonnet_gros_jaune((w, h))
        if nom == "cine_coeur":
            return cine_tir.coeur((w, h))
        if nom == "cine_oeuf":
            return cine_tir.oeuf((w, h))
        if nom.startswith("cine_etoile_"):
            return cine_tir.etoile((w, h), nom.endswith("1"))
        if nom.startswith("cine_concentration_"):
            return cine_tir.concentration((w, h), (w // 2, round(140 * S)), int(nom[-1]))
        # Autres cinématiques (souche, bûche, vitesse, sol, traînée, poussière, oeuf_casse) :
        # rendu x2 propre puis agrandissement doux HD
        base = cine_tir.dessiner(nom, (tl, th))
        return resize_premult(base, w, h)

    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    blanc, sombre = (248, 248, 238, 255), (26, 22, 34, 255)

    if nom == "cercle":
        d.ellipse((round(1*S), round(1*S), w - round(2*S), h - round(2*S)), outline=sombre, width=round(3.2*S))
        d.ellipse((round(1.5*S), round(1.5*S), w - round(2.5*S), h - round(2.5*S)), outline=blanc, width=round(1.8*S))
    elif nom == "ombre":
        # Ombre douce semi-transparente HD (impossible sur Neo Geo 1-bit alpha!)
        d.ellipse((round(2*S), round(3*S), w - round(3*S), h - round(3*S)), fill=(20, 16, 12, 135))
        im = im.filter(ImageFilter.GaussianBlur(radius=round(1.2*S)))
    elif nom == "ficelle":
        d.rounded_rectangle((round(6*S), h - round(4*S), round(10*S), h - 1), radius=round(1*S), fill=blanc, outline=sombre, width=2)
    elif nom == "viseur":
        jaune = (255, 222, 48, 255)
        c = w / 2.0
        gap, arm = round(2.5*S), round(7.2*S)
        for seg in ((c, 2, c, c - gap), (c, c + gap, c, h - 3), (2, c, c - gap, c), (c + gap, c, w - 3, c)):
            d.line(seg, fill=sombre, width=round(2.4*S))
            d.line(seg, fill=jaune, width=round(1.1*S))
        d.ellipse((c - round(1.5*S), c - round(1.5*S), c + round(1.5*S), c + round(1.5*S)), fill=jaune, outline=sombre, width=round(0.6*S))
    elif nom == "lunette_fond":
        rnd = random.Random(77)
        c = (w - 1) / 2.0
        d.ellipse((round(2*S), round(2*S), w - round(3*S), h - round(3*S)), fill=(154, 116, 76, 255))
        for _ in range(1800):
            x, y = rnd.uniform(round(4*S), w - round(5*S)), rnd.uniform(round(4*S), h - round(5*S))
            if (x - c) ** 2 + (y - c) ** 2 < (c - round(4*S)) ** 2:
                r = rnd.uniform(1.0, 2.8)
                d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice([(182, 140, 94, 255), (122, 88, 56, 255), (196, 166, 118, 255)]))
    elif nom == "lunette_reticule":
        c = (w - 1) / 2.0
        rouge = (235, 42, 42, 255)
        d.ellipse((2, 2, w - 3, h - 3), outline=sombre, width=round(4.6*S))
        d.ellipse((round(4*S), round(4*S), w - round(5*S), h - round(5*S)), outline=(110, 112, 128, 255), width=max(2, round(0.9*S)))
        for a0, a1 in ((round(5*S), round(c - 10*S)), (round(c + 10*S), w - round(6*S))):
            d.line((a0, c, a1, c), fill=sombre, width=max(2, round(0.8*S)))
            d.line((c, a0, c, a1), fill=sombre, width=max(2, round(0.8*S)))
        for k in (-8*S, 8*S):
            d.line((c + k, c - 2.5*S, c + k, c + 2.5*S), fill=rouge, width=max(2, round(0.9*S)))
            d.line((c - 2.5*S, c + k, c + 2.5*S, c + k), fill=rouge, width=max(2, round(0.9*S)))
        d.ellipse((c - round(1.2*S), c - round(1.2*S), c + round(1.2*S), c + round(1.2*S)), fill=rouge)
        for i in range(0, 360, 12):
            ang = math.radians(i)
            px, py = c + 15*S * math.cos(ang), c + 15*S * math.sin(ang)
            d.ellipse((px - 2.2, py - 2.2, px + 2.2, py + 2.2), fill=(245, 245, 235, 230))
    elif nom.startswith("point_"):
        coul = {"point_bleu": (60, 128, 255, 255), "point_rouge": (240, 52, 42, 255), "point_but": (255, 206, 42, 255)}[nom]
        d.ellipse((round(4.5*S), round(4.5*S), round(11.5*S), round(11.5*S)), fill=coul, outline=sombre, width=round(1.1*S))
    elif nom == "carte":
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=round(3*S), fill=(22, 32, 24, 230))
        d.rounded_rectangle((round(3*S), round(2*S), w - round(4*S), h - round(3*S)), radius=round(2*S), fill=(156, 120, 80, 255), outline=blanc, width=max(2, round(0.8*S)))
    elif nom == "jauge":
        d.rounded_rectangle((0, round(2*S), w - 1, h - round(3*S)), radius=round(3*S), fill=sombre)
        x0, x1 = round(2*S), w - round(2*S)
        for x in range(x0, x1):
            t = (x - x0) / max(1, x1 - x0 - 1)
            r, g = (int(510 * t), 220) if t < 0.5 else (255, int(220 * (2 - 2 * t)))
            d.line((x, round(4*S), x, h - round(5*S)), fill=(min(r, 255), g, 42, 255))
        xm = x0 + int(0.8 * (x1 - x0))
        d.rectangle((xm - round(4*S), 1, xm + round(4*S), h - 2), outline=blanc, width=max(2, round(0.9*S)))
        d.line((xm, round(2*S), xm, h - round(3*S)), fill=blanc, width=max(2, round(0.9*S)))
    elif nom in ("chute", "chute_vive"):
        col = (120, 230, 255, 255) if nom == "chute" else (255, 222, 42, 255)
        d.ellipse((round(1*S), round(2*S), w - round(2*S), h - round(3*S)), outline=sombre, width=round(3.0*S))
        d.ellipse((round(2*S), round(3*S), w - round(3*S), h - round(4*S)), outline=col, width=round(1.3*S))
    elif nom in ("trace", "trace_vive"):
        col = (120, 230, 255, 255) if nom == "trace" else (255, 222, 42, 255)
        d.ellipse((round(4.8*S), round(4.8*S), round(11.2*S), round(11.2*S)), fill=col, outline=sombre, width=round(1.0*S))
    elif nom.startswith(("oiseau_vol", "mouette_vol")):
        coul = (45, 40, 50, 255) if nom.startswith("oiseau") else (250, 250, 245, 255)
        bord = (26, 22, 32, 255) if nom.startswith("mouette") else coul
        haut = nom.endswith("_1")
        pts = [(1*S, 4*S), (5*S, 7*S), (8*S, 9*S), (11*S, 7*S), (15*S, 4*S)] if haut else [(1*S, 10*S), (5*S, 8*S), (8*S, 9*S), (11*S, 8*S), (15*S, 10*S)]
        d.line(pts, fill=bord, width=round(2.6*S), joint="curve")
        d.line(pts, fill=coul, width=round(1.1*S), joint="curve")
        d.ellipse((6*S, 7*S, 10*S, 10*S), fill=coul, outline=bord, width=2)
    elif nom.startswith("stick_"):
        dx, dy = {"stick_centre": (0, 0), "stick_haut": (0, -5), "stick_bas": (0, 4),
                  "stick_gauche": (-6, 0), "stick_droite": (6, 0)}[nom]
        d.ellipse((2*S, 20*S, 29*S, 31*S), fill=(25, 25, 30, 255), outline=(100, 102, 118, 255), width=3)
        d.ellipse((9*S, 23*S, 22*S, 28*S), fill=(10, 10, 12, 255))
        cx, cy = (16 + dx) * S, (11 + dy) * S
        d.line((16*S, 25*S, cx, cy + 4*S), fill=(180, 184, 196, 255), width=round(2.8*S))
        d.ellipse((cx - 7*S, cy - 7*S, cx + 7*S, cy + 7*S), fill=(215, 32, 32, 255), outline=sombre, width=3)
        d.ellipse((cx - 4.2*S, cy - 5*S, cx - 0.2*S, cy - 1.5*S), fill=(255, 165, 155, 255))
    elif nom.startswith("bouton_"):
        lettre, appui = nom[7], nom.endswith("_appui")
        coul = {"a": (225, 32, 32), "b": (242, 202, 24), "c": (32, 178, 64), "d": (42, 96, 236)}[lettre]
        if appui:
            coul = tuple(min(255, c + 55) for c in coul)
            d.ellipse((1, 2*S, w - 2, h - 2), outline=(255, 255, 230, 255), width=round(1.8*S))
        o = (4 if appui else 2) * S
        d.ellipse((3*S, 5*S, w - 4*S, h - 2*S), fill=(15, 15, 18, 255))
        d.ellipse((3*S, o, w - 4*S, o + h - 7*S), fill=coul + (255,), outline=sombre, width=3)
        d.ellipse((8*S, o + 3*S, 14*S, o + 7*S), fill=tuple(min(255, c + 90) for c in coul) + (255,))
    elif nom.startswith("etincelle_"):
        r = (7 if nom.endswith("_1") else 4) * S
        c = 8 * S
        k = 1.2 * S
        d.polygon([(c, c - r), (c + k, c - k), (c + r, c), (c + k, c + k), (c, c + r), (c - k, c + k), (c - r, c), (c - k, c - k)], fill=(255, 232, 96, 255))
        d.ellipse((c - k, c - k, c + k, c + k), fill=(255, 255, 255, 255))
    elif nom.startswith("bande_intro"):
        # Bandeau de vitesse arcade HD 100 % raccordable horizontalement (période exacte = w) :
        # dégradé vertical profond -> cœur incandescent, faisceaux diagonaux fluides sans couture,
        # lignes de vitesse horizontales façon Neo Geo / KOF, liserés métalliques biseautés + lueur.
        pal_map = {
            "bande_intro": (
                (68, 6, 18), (168, 18, 34), (235, 62, 42),
                (255, 148, 68), (255, 224, 120), (255, 246, 200),
            ),
            "bande_intro_bleu": (
                (8, 18, 66), (22, 58, 162), (56, 126, 232),
                (128, 198, 255), (196, 234, 255), (236, 248, 255),
            ),
            "bande_intro_vert": (
                (6, 42, 20), (16, 108, 48), (44, 174, 82),
                (118, 232, 134), (198, 252, 184), (236, 255, 224),
            ),
            "bande_intro_jaune": (
                (76, 44, 4), (178, 114, 12), (240, 176, 30),
                (255, 224, 96), (255, 244, 172), (255, 252, 226),
            ),
        }
        c_dark, c_mid, c_core, c_glow, c_bord, c_spec = [np.array(c, np.float32) for c in pal_map[nom]]

        yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]       # (h, 1)
        xx = np.arange(w, dtype=np.float32)[None, :]                    # (1, w)

        # 1) Dégradé vertical riche (bords sombres profonds -> centre lumineux incandescent)
        dist_c = np.abs(yy - 0.5) * 2.0                                 # 0 au centre, 1 aux bords
        t_mid = np.clip(1.0 - dist_c ** 1.45, 0.0, 1.0)
        t_core = np.clip(1.0 - (dist_c / 0.62) ** 1.8, 0.0, 1.0) ** 1.4
        rgb = c_dark[None, None, :] * (1.0 - t_mid[..., None]) + c_mid[None, None, :] * t_mid[..., None]
        rgb = rgb * (1.0 - 0.72 * t_core[..., None]) + c_core[None, None, :] * (0.72 * t_core[..., None])

        # 2) Bandes diagonales cinétiques 100 % périodiques sur w (zéro couture de tuile !)
        # Pente constante : u tourne exactement d'un tour sur w pixels horizontaux
        y_px = np.arange(h, dtype=np.float32)[:, None]
        phase = ((xx + y_px * 0.42) % float(w)) / float(w)              # [0, 1) parfaitement périodique
        # Large faisceau oblique doux + strie lumineuse fine + filet spéculaire
        band_a = np.exp(-((np.minimum(np.abs(phase - 0.28), 1.0 - np.abs(phase - 0.28))) / 0.14) ** 2)
        band_b = np.exp(-((np.minimum(np.abs(phase - 0.68), 1.0 - np.abs(phase - 0.68))) / 0.055) ** 2)
        band_sh = np.exp(-((np.minimum(np.abs(phase - 0.88), 1.0 - np.abs(phase - 0.88))) / 0.11) ** 2)
        edge_fade = np.clip(1.0 - (dist_c ** 3.2), 0.15, 1.0)
        rgb = rgb * (1.0 - 0.18 * band_sh[..., None] * edge_fade[..., None])
        rgb = rgb + (c_glow - rgb) * (0.36 * band_a[..., None] * edge_fade[..., None])
        rgb = rgb + (c_spec - rgb) * (0.34 * band_b[..., None] * edge_fade[..., None])

        # 3) Lignes de vitesse horizontales arcade (100 % continues sur toute la largeur 16:9)
        h_stripes = (
            (0.11, 0.008, 0.28), (0.18, 0.005, 0.42), (0.26, 0.011, 0.22),
            (0.36, 0.006, 0.35), (0.44, 0.014, 0.24), (0.52, 0.005, 0.46),
            (0.61, 0.009, 0.30), (0.72, 0.006, 0.38), (0.81, 0.010, 0.24),
            (0.89, 0.006, 0.32),
        )
        for yc, sig, amp in h_stripes:
            s_mask = np.exp(-((yy - yc) / sig) ** 2)[..., None]
            rgb = rgb + (c_spec[None, None, :] - rgb) * (amp * s_mask)

        # 4) Lueur d'énergie interne le long des bordures haut et bas
        rim_top = np.exp(-(yy / 0.055) ** 2)[..., None]
        rim_bot = np.exp(-((1.0 - yy) / 0.055) ** 2)[..., None]
        rgb = rgb + (c_glow[None, None, :] - rgb) * (0.48 * (rim_top + rim_bot))

        # 5) Liserés métalliques biseautés (ombre extérieure + barre métallique + reflet blanc + filet sombre)
        b_out = max(2, round(1.0 * S))
        b_bar = max(4, round(2.2 * S))
        b_in = max(2, round(0.8 * S))
        # Haut
        rgb[0:b_out, :] = c_dark * 0.22
        for r in range(b_out, b_out + b_bar):
            u_b = (r - b_out) / max(1.0, b_bar - 1.0)
            hi = math.sin(u_b * math.pi)
            rgb[r, :] = c_bord * (0.65 + 0.35 * hi) + c_spec * (0.45 * (hi ** 2))
        rgb[b_out + b_bar:b_out + b_bar + b_in, :] = c_dark * 0.45
        # Bas
        rgb[h - b_out:h, :] = c_dark * 0.22
        for r in range(h - b_out - b_bar, h - b_out):
            u_b = (r - (h - b_out - b_bar)) / max(1.0, b_bar - 1.0)
            hi = math.sin(u_b * math.pi)
            rgb[r, :] = c_bord * (0.65 + 0.35 * hi) + c_spec * (0.45 * (hi ** 2))
        rgb[h - b_out - b_bar - b_in:h - b_out - b_bar, :] = c_dark * 0.45

        rgba = np.concatenate([rgb.clip(0, 255), np.full((h, w, 1), 255.0, np.float32)], axis=-1).astype(np.uint8)
        return Image.fromarray(rgba, "RGBA")
    elif nom == "curseur":
        d.polygon([(1*S, 2*S), (14*S, 2*S), (7.5*S, 12.5*S)], fill=blanc, outline=sombre, width=round(1.0*S))
    else:
        raise ValueError(f"sprite procédural inconnu : {nom}")
    return im


# ---------------------------------------------------------------- empaquetage en atlas WebP

def pack_atlases(images_by_idx, aliases, wide_ids, tile_wide_ids, out_dir, anim_frames=None, portrait_ids=None, reac=None):
    """Empaquette les images RGBA dans des atlas WebP <= 2048x2048 (shelf packing trié par hauteur)."""
    os.makedirs(out_dir, exist_ok=True)
    # Nettoyer les anciens atlas
    for f in os.listdir(out_dir):
        if f.startswith("atlas_") and f.endswith(".webp"):
            os.remove(os.path.join(out_dir, f))

    items = list(images_by_idx.items())
    if anim_frames:
        for idx, flist in anim_frames.items():
            for k, fim in enumerate(flist):
                if idx in images_by_idx and images_by_idx[idx] is fim:
                    continue
                items.append((("anim", idx, k), fim))
    items.sort(key=lambda kv: (-kv[1].height, -kv[1].width))
    atlases = []        # list of PIL.Image
    placements = {}     # sprite_idx -> [atlas_idx, x, y, w, h]

    cur_img = None
    cur_idx = -1
    x = PAD
    y = PAD
    row_h = 0

    def new_atlas():
        nonlocal cur_img, cur_idx, x, y, row_h
        if cur_img is not None:
            # Recadrer la hauteur inutilisée du dernier atlas pour réduire le poids
            used_h = min(ATLAS_MAX, y + row_h + PAD)
            atlases.append(cur_img.crop((0, 0, ATLAS_MAX, used_h)))
        cur_img = Image.new("RGBA", (ATLAS_MAX, ATLAS_MAX), (0, 0, 0, 0))
        cur_idx += 1
        x = PAD
        y = PAD
        row_h = 0

    new_atlas()

    for idx, im in items:
        w, h = im.size
        if w > ATLAS_MAX - 2 * PAD or h > ATLAS_MAX - 2 * PAD:
            k = min((ATLAS_MAX - 2 * PAD) / w, (ATLAS_MAX - 2 * PAD) / h)
            im = resize_premult(im, max(1, round(w * k)), max(1, round(h * k)))
            w, h = im.size
        if x + w + PAD > ATLAS_MAX:
            x = PAD
            y += row_h + PAD
            row_h = 0
        if y + h + PAD > ATLAS_MAX:
            new_atlas()
        cur_img.paste(im, (x, y))
        if isinstance(idx, int) and idx in tile_wide_ids:
            # Répéter les colonnes de bord dans la marge PAD -> filtrage WebGL GL_LINEAR sans couture !
            if x >= 1:
                cur_img.paste(im.crop((w - 1, 0, w, h)), (x - 1, y))
            if x + w < ATLAS_MAX:
                cur_img.paste(im.crop((0, 0, 1, h)), (x + w, y))
        placements[idx] = [cur_idx, x, y, w, h]
        x += w + PAD
        if h > row_h:
            row_h = h

    if cur_img is not None:
        used_h = min(ATLAS_MAX, y + row_h + PAD)
        atlases.append(cur_img.crop((0, 0, ATLAS_MAX, max(16, used_h))))

    # Empaqueter les planches de rotation 3D PBR Blender (16 frames x 4 cinématiques : roule, droite, gauche, rétro)
    # pour boules & cochonnet directement dans le dernier atlas (repli rotation 2D si planche absente).
    rot_manifest = {}
    ROT_SZ = 64
    ROT_STRIDE = ROT_SZ + PAD
    ROT_COUNT = 16
    ROT_SHEETS = {
        14: os.path.join(HD_BRUT, "boule_rot_sheet.png"),
        15: os.path.join(HD_BRUT, "boule_rouge_rot_sheet.png"),
        16: os.path.join(HD_BRUT, "cochonnet_rot_sheet.png"),
    }
    rot_defs = [idx for idx in (14, 15, 16) if idx in placements]
    if rot_defs:
        def rotate_premult(src_im, deg, out_sz):
            if src_im.width < out_sz * 2:
                src_im = resize_premult(src_im, out_sz * 2, out_sz * 2)
            a = np.array(src_im, dtype=np.float32)
            af = a[..., 3:4] / 255.0
            pm = np.concatenate([a[..., :3] * af, a[..., 3:4]], axis=-1)
            pm_im = Image.fromarray(np.clip(pm, 0, 255).astype(np.uint8), "RGBA")
            rot_im = pm_im.rotate(-deg, resample=Image.BICUBIC, expand=False)
            rot_im = rot_im.resize((out_sz, out_sz), Image.LANCZOS)
            r = np.array(rot_im, dtype=np.float32)
            ra = r[..., 3:4]
            out = np.zeros_like(r, dtype=np.uint8)
            m = ra[..., 0] > 0.5
            out[m, :3] = np.clip(r[m, :3] * 255.0 / np.maximum(ra[m], 1.0), 0, 255).astype(np.uint8)
            out[m, 3] = np.clip(ra[m, 0], 0, 255).astype(np.uint8)
            return Image.fromarray(out, "RGBA")

        rows_per_def = {did: (4 if os.path.exists(ROT_SHEETS[did]) else 1) for did in rot_defs}
        need_h = sum(rows_per_def[did] * ROT_STRIDE + PAD for did in rot_defs) + PAD
        last_idx = len(atlases) - 1
        last_im = atlases[last_idx]
        if last_im.height + need_h <= ATLAS_MAX:
            y0 = last_im.height + PAD
            expanded = Image.new("RGBA", (ATLAS_MAX, last_im.height + need_h), (0, 0, 0, 0))
            expanded.paste(last_im, (0, 0))
            target_idx = last_idx
            target_im = expanded
        else:
            y0 = PAD
            target_idx = len(atlases)
            target_im = Image.new("RGBA", (ATLAS_MAX, need_h + PAD), (0, 0, 0, 0))
            atlases.append(target_im)

        cur_y = y0
        for did in rot_defs:
            nrows = rows_per_def[did]
            if nrows == 4:
                sh_im = Image.open(ROT_SHEETS[did]).convert("RGBA")
                fw = sh_im.width // ROT_COUNT
                fh = sh_im.height // nrows
                for r_i in range(nrows):
                    ry = cur_y + r_i * ROT_STRIDE
                    for k in range(ROT_COUNT):
                        cell = sh_im.crop((k * fw, r_i * fh, (k + 1) * fw, (r_i + 1) * fh))
                        frame_im = resize_premult(cell, ROT_SZ, ROT_SZ, sharpen=True)
                        target_im.paste(frame_im, (PAD + k * ROT_STRIDE, ry))
                rot_manifest[str(did)] = [target_idx, PAD, cur_y, ROT_SZ, ROT_STRIDE, ROT_COUNT, nrows]
            else:
                a_i, sx, sy, sw, sh = placements[did]
                src_crop = atlases[a_i].crop((sx, sy, sx + sw, sy + sh))
                for k in range(ROT_COUNT):
                    frame_im = rotate_premult(src_crop, k * 360.0 / ROT_COUNT, ROT_SZ)
                    target_im.paste(frame_im, (PAD + k * ROT_STRIDE, cur_y))
                rot_manifest[str(did)] = [target_idx, PAD, cur_y, ROT_SZ, ROT_STRIDE, ROT_COUNT, 1]
            cur_y += nrows * ROT_STRIDE + PAD
        atlases[target_idx] = target_im

    atlas_names = []
    total_bytes = 0
    for i, a_im in enumerate(atlases):
        name = f"atlas_{i}.webp"
        path = os.path.join(out_dir, name)
        a_im.save(path, "WEBP", quality=92, method=4)
        sz = os.path.getsize(path)
        total_bytes += sz
        atlas_names.append(name)
        print(f"  {name}: {a_im.width}x{a_im.height} ({sz / 1024:.0f} Ko)")

    int_keys = [k for k in placements.keys() if isinstance(k, int)]
    total_sprites = max(max(int_keys), max(aliases.keys(), default=0)) + 1
    manifest_sprites = [None] * total_sprites
    for idx in int_keys:
        manifest_sprites[idx] = placements[idx]
    for idx, target_idx in aliases.items():
        manifest_sprites[idx] = placements[target_idx]

    anim_manifest = {}
    if anim_frames:
        for idx, flist in sorted(anim_frames.items()):
            anim_manifest[str(idx)] = [
                placements[idx] if (idx in images_by_idx and images_by_idx[idx] is fim)
                else placements[("anim", idx, k)]
                for k, fim in enumerate(flist)
            ]

    h = hashlib.sha256()
    for name in atlas_names:
        with open(os.path.join(out_dir, name), "rb") as af:
            h.update(af.read())
    manifest = {
        "v": h.hexdigest()[:10],
        "scale": SCALE,
        "atlases": atlas_names,
        "sprites": manifest_sprites,
        "wide": sorted(wide_ids),
        "tileWide": sorted(tile_wide_ids),
        "portraits": sorted(portrait_ids or []),
        "rot": rot_manifest,
        "anim": anim_manifest,
        "reac": reac or {},
    }
    m_path = os.path.join(out_dir, "manifest.json")
    with open(m_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, separators=(",", ":"))
    print(f"Total : {len(atlas_names)} atlas WebP, {total_bytes / (1024 * 1024):.2f} Mo, {total_sprites} sprites indexés.")


def main():
    cat = json.load(open(os.path.join(REPO_HD, "assets/sprites.json"), encoding="utf-8"))
    sprites = cat["sprites"]
    by_id = {s["id"]: (i, s) for i, s in enumerate(sprites)}

    images = {}
    aliases = {}
    decors_hd = {}
    hd_hits = 0
    hd_fallbacks = 0

    # 1) Pré-traitement groupé des animations de jeu (boîte englobante unifiée par personnage -> zéro sautillement)
    for perso in ("fanny", "marius", "kader", "lucien", "amina", "mei"):
        frame_ids = [f"{perso}_pointe_{k}" for k in range(1, 10)] + [f"{perso}_tir_{k}" for k in range(1, 10)]
        raw_rgbas = {}
        boxes = []
        for fid in frame_ids:
            if fid not in by_id:
                continue
            p_hd = os.path.join(HD_BRUT, f"{fid}.png")
            if os.path.exists(p_hd):
                im = Image.open(p_hd)
                hd_hits += 1
            else:
                im = Image.open(os.path.join(SRC_ASSETS, by_id[fid][1]["fichier"]))
                hd_fallbacks += 1
            rgba = chroma_key_hd(im)
            # Boîte du plus grand morceau connexe (la boule lancée ne rétrécit pas le joueur)
            arr = np.array(rgba)
            etiq, n = ndimage.label(arr[..., 3] > 64)
            if n > 0:
                tailles = ndimage.sum(np.ones_like(etiq), etiq, range(1, n + 1))
                ys, xs = np.nonzero(etiq == 1 + int(np.argmax(tailles)))
                boxes.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
            raw_rgbas[fid] = rgba
        if boxes:
            ux0 = min(b[0] for b in boxes)
            uy0 = min(b[1] for b in boxes)
            ux1 = max(b[2] for b in boxes)
            uy1 = max(b[3] for b in boxes)
            tl, th = by_id[frame_ids[0]][1]["taille"]
            tw, th_px = round(tl * ANIM_SCALE), round(th * ANIM_SCALE)
            k = min(tw / max(1, ux1 - ux0), th_px / max(1, uy1 - uy0))
            nw, nh = max(1, round((ux1 - ux0) * k)), max(1, round((uy1 - uy0) * k))
            ox = (tw - nw) // 2
            oy = th_px - nh
            for fid, rgba in raw_rgbas.items():
                idx = by_id[fid][0]
                crop = rgba.crop((ux0, uy0, ux1, uy1))
                petit = resize_premult(crop, nw, nh, sharpen=True)
                toile = Image.new("RGBA", (tw, th_px), (0, 0, 0, 0))
                toile.paste(petit, (ox, oy), petit)
                images[idx] = toile
        # Alias *_attente -> *_pointe_1
        att = f"{perso}_attente"
        p1 = f"{perso}_pointe_1"
        if att in by_id and p1 in by_id:
            aliases[by_id[att][0]] = by_id[p1][0]

    # 1b) Pré-traitement groupé des intros animées Wan 2.2 (boîte englobante unifiée -> zéro tremblement)
    for perso in ("fanny", "marius", "kader", "lucien", "amina", "mei"):
        intro_ids = [f"intro_{perso}_{k}" for k in range(1, 8) if f"intro_{perso}_{k}" in by_id]
        if not intro_ids:
            continue
        raw_rgbas = {}
        boxes = []
        for fid in intro_ids:
            p_hd = os.path.join(HD_BRUT, f"{fid}.png")
            if os.path.exists(p_hd):
                im = Image.open(p_hd)
                hd_hits += 1
            else:
                im = Image.open(os.path.join(SRC_ASSETS, by_id[fid][1]["fichier"]))
                hd_fallbacks += 1
            rgba = chroma_key_hd(im)
            bb = rgba.getbbox()
            if bb:
                boxes.append(bb)
            raw_rgbas[fid] = rgba
        if boxes:
            ux0 = min(b[0] for b in boxes)
            uy0 = min(b[1] for b in boxes)
            ux1 = max(b[2] for b in boxes)
            uy1 = max(b[3] for b in boxes)
            tl, th = by_id[intro_ids[0]][1]["taille"]
            tw, th_px = round(tl * INTRO_SCALE), round(th * INTRO_SCALE)
            k = min(tw / max(1, ux1 - ux0), th_px / max(1, uy1 - uy0))
            nw, nh = max(1, round((ux1 - ux0) * k)), max(1, round((uy1 - uy0) * k))
            ox = (tw - nw) // 2
            oy = th_px - nh
            for fid, rgba in raw_rgbas.items():
                idx = by_id[fid][0]
                crop = rgba.crop((ux0, uy0, ux1, uy1))
                petit = resize_premult(crop, nw, nh, sharpen=True)
                toile = Image.new("RGBA", (tw, th_px), (0, 0, 0, 0))
                toile.paste(petit, (ox, oy), petit)
                images[idx] = toile

    # 1c) Pré-traitement groupé des réactions animées Wan 2.2 (joie & déception, 6 frames -> boîte unifiée)
    anim_frames = {}
    reac = {}           # demi-largeur de la pose finale / hauteur de case (bustes larges, voir integrer_bustes.py)
    for perso in ("fanny", "marius", "kader", "lucien", "amina", "mei"):
        for emo in ("joie", "deception"):
            sid = f"{perso}_{emo}"
            if sid not in by_id:
                continue
            fpaths = [os.path.join(HD_BRUT, f"{sid}_{k}.png") for k in range(1, 7)]
            if not all(os.path.exists(fp) for fp in fpaths):
                continue
            larges = [Image.open(fp) for fp in fpaths]
            if all(im.mode == "RGBA" for im in larges):      # calques larges déjà cadrés : la hauteur fait l'échelle
                idx, sp = by_id[sid]
                th_px = round(sp["taille"][1] * INTRO_SCALE)
                hd_hits += 6
                anim_frames[idx] = [resize_premult(im, round(im.width * th_px / im.height), th_px, sharpen=True) for im in larges]
                images[idx] = anim_frames[idx][-1]
                bb = images[idx].getchannel("A").point(lambda v: 255 * (v > 60)).getbbox()
                reac[str(idx)] = round(max(images[idx].width / 2 - bb[0], bb[2] - images[idx].width / 2) / th_px, 3)
                continue
            raw_list = []
            boxes = []
            for fp in fpaths:
                rgba = chroma_key_hd(Image.open(fp))
                hd_hits += 1
                bb = rgba.getbbox()
                if bb:
                    boxes.append(bb)
                raw_list.append(rgba)
            if boxes:
                ux0 = min(b[0] for b in boxes)
                uy0 = min(b[1] for b in boxes)
                ux1 = max(b[2] for b in boxes)
                uy1 = max(b[3] for b in boxes)
                idx, sp = by_id[sid]
                tl, th = sp["taille"]
                sc = INTRO_SCALE if tl >= 160 else SPRITE_SCALE
                tw, th_px = round(tl * sc), round(th * sc)
                k = min(tw / max(1, ux1 - ux0), th_px / max(1, uy1 - uy0))
                nw, nh = max(1, round((ux1 - ux0) * k)), max(1, round((uy1 - uy0) * k))
                ox = (tw - nw) // 2
                oy = th_px - nh
                packed_list = []
                for rgba in raw_list:
                    crop = rgba.crop((ux0, uy0, ux1, uy1))
                    petit = resize_premult(crop, nw, nh, sharpen=True)
                    toile = Image.new("RGBA", (tw, th_px), (0, 0, 0, 0))
                    toile.paste(petit, (ox, oy), petit)
                    packed_list.append(toile)
                images[idx] = packed_list[-1]
                anim_frames[idx] = packed_list

    # 1d) Pré-traitement groupé des animations d'ambiance Wan 2.2 (passants, animaux, oiseaux en vol, 6 frames)
    AMBIANCE_ANIMS = (
        "vieux_baguette", "dame_panier", "joggeuse", "promeneur", "poussette",
        "vacancier", "dame_ombrelle", "chat", "chien", "pigeon", "mouette",
        "oiseau_vol", "mouette_vol",
        "dame_dakar", "homme_dakar", "chevre_dakar",
        "moine_bangkok", "marchande_bangkok", "singe_bangkok",
    )
    for nom in AMBIANCE_ANIMS:
        sid = f"{nom}_1"
        if sid not in by_id:
            continue
        fpaths = [os.path.join(HD_BRUT, f"{nom}_anim_{k}.png") for k in range(1, 7)]
        if not all(os.path.exists(fp) for fp in fpaths):
            continue
        raw_list = []
        boxes = []
        for fp in fpaths:
            rgba = chroma_key_hd(Image.open(fp))
            hd_hits += 1
            bb = rgba.getbbox()
            if bb:
                boxes.append(bb)
            raw_list.append(rgba)
        if boxes:
            ux0 = min(b[0] for b in boxes)
            uy0 = min(b[1] for b in boxes)
            ux1 = max(b[2] for b in boxes)
            uy1 = max(b[3] for b in boxes)
            idx, sp = by_id[sid]
            tl, th = sp["taille"]
            sc = SCALE if nom.endswith("_vol") else SPRITE_SCALE
            tw, th_px = round(tl * sc), round(th * sc)
            k = min(tw / max(1, ux1 - ux0), th_px / max(1, uy1 - uy0))
            nw, nh = max(1, round((ux1 - ux0) * k)), max(1, round((uy1 - uy0) * k))
            ox = (tw - nw) // 2
            oy = (th_px - nh) // 2 if nom.endswith("_vol") else (th_px - nh)
            packed_list = []
            for rgba in raw_list:
                crop = rgba.crop((ux0, uy0, ux1, uy1))
                petit = resize_premult(crop, nw, nh, sharpen=True)
                toile = Image.new("RGBA", (tw, th_px), (0, 0, 0, 0))
                toile.paste(petit, (ox, oy), petit)
                packed_list.append(toile)
            images[idx] = packed_list[0]
            anim_frames[idx] = packed_list

    # 2) Décors (illustrations peintes 1280x448 -> panoramique 16:9 1920x540 HD)
    wide_ids = set()
    tile_wide_ids = set()
    portrait_ids = {i for i, s in enumerate(sprites) if s["id"].startswith("portrait_")}
    for idx, s in enumerate(sprites):
        if s["style"] != "decor":
            continue
        p = os.path.join(HD_BRUT, f"{s['id']}.png")
        if not os.path.exists(p):
            p = os.path.join(SRC_BRUT, f"{s['id']}.png")
        im = fit_decor_16_9(Image.open(p))
        images[idx] = im
        decors_hd[s["id"]] = im
        wide_ids.add(idx)

    # 3) Tous les autres sprites
    for idx, s in enumerate(sprites):
        if idx in images or idx in aliases:
            continue
        sid = s["id"]
        st = s["style"]
        tl, th = s["taille"]

        if st in ("sprite", "portrait", "icone"):
            p_hd = os.path.join(HD_BRUT, f"{sid}.png")
            if os.path.exists(p_hd):
                im = Image.open(p_hd)
                hd_hits += 1
            else:
                im = Image.open(os.path.join(SRC_BRUT, f"{sid}.png"))
                hd_fallbacks += 1
            rgba = chroma_key_hd(im, fond_extra=s.get("fond_extra"))
            sc = 4.5 if st == "portrait" else (SPRITE_SCALE if st == "sprite" else SCALE)
            images[idx] = fit_sprite_hd(rgba, tl, th, ancre=s.get("ancre", "centre"), scale=sc, sharpen=(st in ("portrait", "sprite")))

        elif st == "texture":
            p_hd = os.path.join(HD_BRUT, f"{sid}.png")
            if os.path.exists(p_hd):
                im = Image.open(p_hd)
                hd_hits += 1
            else:
                im = Image.open(os.path.join(SRC_BRUT, f"{sid}.png"))
                hd_fallbacks += 1
            images[idx] = fit_opaque_hd(im, tl, th, scale=SCALE)

        elif st == "anim":
            # Frames d'intro (intro_fanny_1..7, intro_marius_1..7, ...)
            p_hd = os.path.join(HD_BRUT, f"{sid}.png")
            if os.path.exists(p_hd):
                im = Image.open(p_hd)
                hd_hits += 1
            else:
                im = Image.open(os.path.join(SRC_ASSETS, s["fichier"]))
                hd_fallbacks += 1
            rgba = chroma_key_hd(im)
            images[idx] = fit_sprite_hd(rgba, tl, th, ancre="bas", scale=INTRO_SCALE, sharpen=True)

        elif st == "rendu":
            r = s["rendu"]
            SOL_TO_DECOR = {
                "sol_terre": "decor_village",
                "sol_gravier": "decor_parc",
                "sol_sable": "decor_plage",
                "sol_laterite": "decor_afrique",
                "sol_temple": "decor_asie",
            }
            DECOR_TO_SOL = {v: k for k, v in SOL_TO_DECOR.items()}
            if r == "sol3d":
                dec_im = decors_hd.get(SOL_TO_DECOR.get(s["texture"]))
                images[idx] = render_sol3d_hd(s["texture"], s["phase"], decor_rgba=dec_im)
                wide_ids.add(idx)
            elif r == "abords":
                images[idx] = render_abords_hd(decors_hd[s["decor"]], sol_id=DECOR_TO_SOL.get(s["decor"], "sol_terre"))
                wide_ids.add(idx)
            elif r == "poutre":
                images[idx] = render_poutre_hd(tl, th)
            elif r == "bord":
                images[idx] = render_bord_hd(s["index"], tl)
            elif r == "logo":
                images[idx] = render_logo_hd(tl, th)
            elif r == "logo_boule":
                images[idx] = render_logo_boule_hd(s["phase"], tl)
            else:
                raise ValueError(f"rendu inconnu : {r}")

        elif st == "proc":
            images[idx] = render_proc_hd(s["proc"], (tl, th))
            if s["proc"] in ("cine_concentration_1", "cine_concentration_2"):
                wide_ids.add(idx)
            elif s["proc"].startswith("bande_intro") or s["proc"] in ("cine_vitesse", "cine_sol"):
                tile_wide_ids.add(idx)

    print(f"Sprites HD Krea2/Canon utilisés : {hd_hits}, fallbacks : {hd_fallbacks}, anims réactions : {len(anim_frames)}")
    pack_atlases(images, aliases, wide_ids, tile_wide_ids, OUT_DIR, anim_frames=anim_frames, portrait_ids=portrait_ids, reac=reac)


if __name__ == "__main__":
    main()
