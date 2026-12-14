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
SOL_W = 480          # sol3d / abords 16:9 plein écran (ultra-léger en VRAM LG webOS -> ~6 atlas max)
SOL_H = 162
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


def _load_hd_texture(ident, taille=512):
    if ident in _TEX_CACHE:
        return _TEX_CACHE[ident]
    p = os.path.join(HD_BRUT, f"{ident}.png")
    if not os.path.exists(p):
        p = os.path.join(SRC_BRUT, f"{ident}.png")
    img = Image.open(p).convert("RGB")
    w, h = img.size
    c = min(w, h)
    img = img.crop(((w - c) // 2, (h - c) // 2, (w - c) // 2 + c, (h - c) // 2 + c))
    t = np.array(img.resize((taille, taille), Image.LANCZOS)).astype(np.float32)

    # Raccord sans couture
    dec = np.roll(np.roll(t, taille // 2, 0), taille // 2, 1)
    y = np.abs(np.linspace(-1, 1, taille))[:, None]
    x = np.abs(np.linspace(-1, 1, taille))[None, :]
    poids = np.clip(np.maximum(x, y) * 2 - 1, 0, 1)[..., None] ** 2
    t = t * (1 - poids) + dec * poids

    moy = t.reshape(-1, 3).mean(0)
    t = moy + (t - moy) * (1.05 if ident == "sol_sable" else 1.45)

    # Micro-variations & petits cailloux répétés sur 1 m (échelle HD)
    n = taille
    rng = np.random.default_rng(sum(map(ord, ident)))
    yy, xx = np.mgrid[0:n, 0:n] / n
    taches = np.zeros((n, n))
    for _ in range(6):
        fx_, fy_ = rng.integers(1, 4, 2)
        taches += np.sin(2 * np.pi * (fx_ * xx + fy_ * yy) + rng.uniform(0, 6.28))
    t = t * (1 + 0.06 * taches / 3)[..., None]
    nb, rmin, rmax = {"sol_sable": (55, 3, 6), "sol_gravier": (340, 4, 10)}.get(ident, (200, 4, 11))
    for _ in range(nb):
        cx, cy = rng.uniform(0, n, 2)
        r = rng.uniform(rmin, rmax)
        teinte = rng.uniform(0.78, 1.22)
        ri = int(r) + 2
        for dy in range(-ri, ri + 1):
            for dx in range(-ri, ri + 1):
                py, px = int(cy + dy) % n, int(cx + dx) % n
                d2 = (dx / r) ** 2 + (dy / (r * 0.7)) ** 2
                if d2 <= 1:
                    k = teinte * (1.22 if dy < -r * 0.2 else 0.96)
                    t[py, px] = t[py, px] * 0.35 + t[py, px].mean() * 0.65 * k
                elif d2 <= 1.55 and dy > 0:
                    t[py, px] = t[py, px] * 0.74
    t = t.clip(0, 255)
    _TEX_CACHE[ident] = t
    return t


def render_sol3d_hd(texture, phase):
    """Sol 3D en perspective nativement projeté sur toute la largeur 16:9 (VIRT_WIDE_W = 398.2)."""
    OEIL, FOCALE, HORIZON = 1.35, 260.0, 96.0
    PHASES, TUILE_M = 16, 1.0
    W, H = SOL_W, SOL_H
    ss = 2

    tex = _load_hd_texture(texture, 512)
    n = tex.shape[0]
    voile = tex.reshape(-1, 3).mean(0) * 1.07 + 6.0

    # Couvre exactement 128 lignes virtuelles en hauteur et VIRT_WIDE_W unités en largeur (centré sur x=160)
    py = HORIZON + (np.arange(H * ss) + 0.5) * (128.0 / (H * ss))
    px = (np.arange(W * ss) + 0.5) * (VIRT_WIDE_W / (W * ss)) - (VIRT_WIDE_W - 320.0) / 2.0
    f = OEIL * FOCALE / (py - HORIZON)
    lat = (px[None, :] - 160.0) * f[:, None] / FOCALE
    v = f[:, None] + phase * TUILE_M / PHASES
    u = lat

    iu = ((u / TUILE_M) * n).astype(np.int64) % n
    iv = ((v / TUILE_M) * n).astype(np.int64) % n
    col = tex[iv, iu]
    k = np.clip((f[:, None] - 6.0) / 30.0, 0.0, 0.75)[..., None]
    col = col * (1.0 - k) + voile * k
    col = col.reshape(H, ss, W, ss, 3).mean((1, 3))
    a = np.full((H, W, 1), 255.0, np.float32)
    return Image.fromarray(np.concatenate([col, a], 2).clip(0, 255).astype(np.uint8), "RGBA")


def render_abords_hd(decor_rgba):
    W, H = SOL_W, SOL_H
    d = np.array(decor_rgba.convert("RGB").resize((W, round(H * 112.0 / 128.0)), Image.LANCZOS)).astype(np.float32)
    band_h = max(14, round(12 * (H / 128.0)))
    bande = d[-band_h:]
    out = np.zeros((H, W, 3), np.float32)
    for r in range(H):
        t = r / (H - 1)
        grossi = 1.0 + 3.0 * t
        src = int((r / grossi) % band_h)
        ligne = bande[band_h - 1 - src]
        xs = ((np.arange(W) - W / 2.0) / grossi + W / 2.0).astype(int).clip(0, W - 1)
        out[r] = ligne[xs] * (1.0 - 0.18 * t)
    a = np.full((H, W, 1), 255.0, np.float32)
    return Image.fromarray(np.concatenate([out, a], 2).clip(0, 255).astype(np.uint8), "RGBA")


def render_poutre_hd(tl, th):
    w, h = round(tl * SCALE), round(th * SCALE)
    rng = np.random.default_rng(7)
    im = np.zeros((h, w, 4), np.float32)
    top_h = round(4 * SCALE)
    bot_y = round(13 * SCALE)
    for y in range(h):
        if y < top_h:
            t = y / max(1, top_h)
            c = np.array(BOIS_CLAIR) * (1.05 - 0.1 * t)
        elif y < bot_y:
            t = (y - top_h) / max(1, bot_y - top_h)
            c = np.array(BOIS) * (1.06 - 0.18 * t)
        else:
            c = np.array(BOIS_NOIR)
        im[y, :, :3] = c
    im[..., 3] = 255
    # Veinures douces
    xs = np.arange(w, dtype=np.float32)
    for k in range(8):
        y0 = top_h + 2 + k * (bot_y - top_h - 4) / 8.0
        ph = rng.uniform(0, 6.28)
        ys = np.clip((y0 + 2.5 * np.sin(xs / (23 * SCALE) + ph)).astype(int), top_h + 1, bot_y - 1)
        for dy in (0, 1):
            im[np.clip(ys + dy, top_h, bot_y - 1), np.arange(w), :3] *= 0.84
    im[top_h:top_h + 3, :, :3] = BOIS_SOMBRE
    step = round(80 * SCALE)
    for x in range(0, w, step):
        im[:bot_y, x:min(w, x + 5), :3] = BOIS_NOIR
        for bx in (x + round(8 * SCALE), x + round(70 * SCALE)):
            if bx + 12 < w:
                by = round(7 * SCALE)
                im[by:by + 11, bx:bx + 11, :3] = (68, 68, 74)
                im[by + 1:by + 4, bx + 1:bx + 4, :3] = (185, 185, 195)
    return Image.fromarray(im.clip(0, 255).astype(np.uint8), "RGBA")


def render_bord_hd(index, taille):
    NB_BORDS, ANGLE_MAX = 16, 80.0
    angle_deg = -ANGLE_MAX + index * 2.0 * ANGLE_MAX / (NB_BORDS - 1)
    sz = round(taille * SCALE)
    a = math.radians(angle_deg)
    dx, dy = math.sin(a), math.cos(a)
    nx, ny = -dy, dx
    c = (sz - 1) / 2.0
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32)
    px, py = xx - c, yy - c
    dist = px * nx + py * ny
    le = px * dx + py * dy
    half_w = 3.2 * SCALE
    im = np.zeros((sz, sz, 4), np.uint8)
    inside = (np.abs(le) <= sz * 0.75) & (np.abs(dist) <= half_w)
    grain = ((np.floor((le + 20 * SCALE) / (3 * SCALE)).astype(np.int32) % 3) == 0)
    im[inside] = (*BOIS, 255)
    im[inside & grain] = (*BOIS_SOMBRE, 255)
    im[inside & (dist < -1.8 * SCALE)] = (*BOIS_CLAIR, 255)
    im[inside & (dist > 1.8 * SCALE)] = (*BOIS_NOIR, 255)
    return Image.fromarray(im, "RGBA")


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

def render_cine_txt_hd(tl, th, mot):
    w, h = round(tl * SCALE), round(th * SCALE)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    corps = round(38 * SCALE)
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
        }
        return render_cine_txt_hd(tl, th, mots[nom])

    if nom.startswith("cine_"):
        sys.path.insert(0, os.path.join(REPO_SRC, "outils/sprites"))
        import cine_tir
        if nom.startswith("cine_boule_a_"):
            return cine_tir.boule((w, h), int(nom[-1]), (-0.42, 0.0, 0.42), (215, 222, 235))
        if nom.startswith("cine_boule_b_"):
            return cine_tir.boule((w, h), int(nom[-1]), (-0.6, 0.6), (200, 190, 185))
        if nom == "cine_but":
            return cine_tir.cochonnet_gros((w, h))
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
        fond, ligne, trait, bord = {
            "bande_intro":       ((120, 10, 20), (200, 40, 30), (255, 120, 40), (255, 200, 80)),
            "bande_intro_bleu":  ((15, 30, 110), (40, 80, 200), (120, 180, 255), (200, 230, 255)),
            "bande_intro_vert":  ((10, 70, 30), (30, 140, 60), (120, 230, 120), (210, 255, 180)),
            "bande_intro_jaune": ((120, 80, 0), (210, 150, 20), (255, 220, 80), (255, 250, 200)),
        }[nom]
        d.rectangle((0, 0, w - 1, h - 1), fill=fond + (255,))
        step = round(12 * S)
        for k in range(-h, w + h, step):
            d.line((k, h - 1, k + h // 2, 0), fill=ligne + (255,), width=round(3 * S))
            d.line((k + round(5 * S), h - 1, k + round(5 * S) + h // 2, 0), fill=trait + (255,), width=round(1 * S))
        d.rectangle((0, 0, w - 1, round(1.5 * S)), fill=bord + (255,))
        d.rectangle((0, h - round(1.5 * S), w - 1, h - 1), fill=bord + (255,))
    elif nom == "curseur":
        d.polygon([(1*S, 2*S), (14*S, 2*S), (7.5*S, 12.5*S)], fill=blanc, outline=sombre, width=round(1.0*S))
    else:
        raise ValueError(f"sprite procédural inconnu : {nom}")
    return im


# ---------------------------------------------------------------- empaquetage en atlas WebP

def pack_atlases(images_by_idx, aliases, wide_ids, tile_wide_ids, out_dir, anim_frames=None):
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
        placements[idx] = [cur_idx, x, y, w, h]
        x += w + PAD
        if h > row_h:
            row_h = h

    if cur_img is not None:
        used_h = min(ATLAS_MAX, y + row_h + PAD)
        atlases.append(cur_img.crop((0, 0, ATLAS_MAX, max(16, used_h))))

    # Pré-calculer 16 frames de rotation (64x64) pour boules & cochonnet directement dans le dernier atlas
    # -> zéro canvas détaché (zéro stall GPU sur LG webOS), zéro setTransform, zéro texture supplémentaire.
    rot_manifest = {}
    ROT_SZ = 64
    ROT_STRIDE = ROT_SZ + PAD
    ROT_COUNT = 16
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

        last_idx = len(atlases) - 1
        last_im = atlases[last_idx]
        need_h = len(rot_defs) * ROT_STRIDE + PAD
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

        for row_i, did in enumerate(rot_defs):
            a_i, sx, sy, sw, sh = placements[did]
            src_crop = atlases[a_i].crop((sx, sy, sx + sw, sy + sh))
            ry = y0 + row_i * ROT_STRIDE
            for k in range(ROT_COUNT):
                frame_im = rotate_premult(src_crop, k * 360.0 / ROT_COUNT, ROT_SZ)
                target_im.paste(frame_im, (PAD + k * ROT_STRIDE, ry))
            rot_manifest[str(did)] = [target_idx, PAD, ry, ROT_SZ, ROT_STRIDE, ROT_COUNT]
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
        "rot": rot_manifest,
        "anim": anim_manifest,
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
    for perso in ("fanny", "marius", "kader", "lucien"):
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
    for perso in ("fanny", "marius", "kader", "lucien"):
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
    for perso in ("fanny", "marius", "kader", "lucien"):
        for emo in ("joie", "deception"):
            sid = f"{perso}_{emo}"
            if sid not in by_id:
                continue
            fpaths = [os.path.join(HD_BRUT, f"{sid}_{k}.png") for k in range(1, 7)]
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
                tw, th_px = round(tl * SPRITE_SCALE), round(th * SPRITE_SCALE)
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
            if r == "sol3d":
                images[idx] = render_sol3d_hd(s["texture"], s["phase"])
                wide_ids.add(idx)
            elif r == "abords":
                images[idx] = render_abords_hd(decors_hd[s["decor"]])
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
    pack_atlases(images, aliases, wide_ids, tile_wide_ids, OUT_DIR, anim_frames=anim_frames)


if __name__ == "__main__":
    main()
