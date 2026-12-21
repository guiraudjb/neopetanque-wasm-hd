#!/usr/bin/env python3
"""Génère le pack d'atlas HD allégé spécial Smart TV (web/assets/hd-tv/) :
- Atlas 1024x1024 max (4 Mo VRAM par atlas au lieu de 16 Mo)
- Sprites regroupés par contexte d'affichage (gameplay ensemble, intros/cinématiques séparées)
- Total VRAM ~28-35 Mo (vs 120 Mo en 1080p) -> tient entièrement dans le cache GPU LG webOS
- Inclut les 16 frames de rotation pré-cuites pour boules & cochonnet.
"""
import hashlib
import json
import os
import re
import numpy as np
from PIL import Image

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_HD = os.path.join(REPO_HD, "web/assets/hd")
OUT_TV = os.path.join(REPO_HD, "web/assets/hd-tv")
SPRITES_H = os.path.join(REPO_HD, "src/gen/sprites.h")

ATLAS_MAX = 1024
PAD = 2


def resize_premult(im, w, h):
    if im.width == w and im.height == h:
        return im
    a = np.array(im.convert("RGBA"), dtype=np.float32)
    af = a[..., 3:4] / 255.0
    pm = np.concatenate([a[..., :3] * af, a[..., 3:4]], axis=-1)
    pm_im = Image.fromarray(np.clip(pm, 0, 255).astype(np.uint8), "RGBA")
    pm_im = pm_im.resize((max(1, w), max(1, h)), Image.LANCZOS)
    r = np.array(pm_im, dtype=np.float32)
    ra = r[..., 3:4]
    out = np.zeros_like(r, dtype=np.uint8)
    m = ra[..., 0] > 0.5
    out[m, :3] = np.clip(r[m, :3] * 255.0 / np.maximum(ra[m], 1.0), 0, 255).astype(np.uint8)
    out[m, 3] = np.clip(ra[m, 0], 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def rotate_premult(src_im, deg, out_sz):
    a0 = np.array(src_im.convert("RGBA"), dtype=np.float32)
    af0 = a0[..., 3:4] / 255.0
    pm0 = np.concatenate([a0[..., :3] * af0, a0[..., 3:4]], axis=-1)
    up = Image.fromarray(np.clip(pm0, 0, 255).astype(np.uint8), "RGBA")
    if up.width < out_sz * 2:
        up = up.resize((out_sz * 2, out_sz * 2), Image.LANCZOS)
    rot_im = up.rotate(-deg, resample=Image.BICUBIC, expand=False)
    rot_im = rot_im.resize((out_sz, out_sz), Image.LANCZOS)
    r = np.array(rot_im, dtype=np.float32)
    ra = r[..., 3:4]
    out = np.zeros_like(r, dtype=np.uint8)
    m = ra[..., 0] > 0.5
    out[m, :3] = np.clip(r[m, :3] * 255.0 / np.maximum(ra[m], 1.0), 0, 255).astype(np.uint8)
    out[m, 3] = np.clip(ra[m, 0], 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def classify_sprite(name):
    """Regroupe les sprites par contexte pour minimiser les changements de texture GPU en jeu :
    0 = Terrain & objets de jeu (bordures, boules, sol3d, décors, HUD, passants)
    1 = Personnages en jeu (pointe, tir, attente, joie/déception)
    2 = Intros, portraits, logo titre, cinématiques (hors boucle de lancer)
    """
    if name.startswith(("SPR_SOL3D_", "SPR_DECOR_", "SPR_ABORDS_", "SPR_POUTRE", "SPR_BORD_",
                        "SPR_BOULE", "SPR_COCHONNET", "SPR_CERCLE", "SPR_OMBRE", "SPR_FICELLE",
                        "SPR_VISEUR", "SPR_POINT_", "SPR_JAUGE", "SPR_CURSEUR", "SPR_CHUTE",
                        "SPR_TRACE", "SPR_CARTE", "SPR_LUNETTE_", "SPR_ICONE_",
                        "SPR_VIEUX_", "SPR_DAME_", "SPR_JOGGEUSE_", "SPR_PROMENEUR_",
                        "SPR_POUSSETTE_", "SPR_VACANCIER_", "SPR_OISEAU_", "SPR_PIGEON_",
                        "SPR_MOUETTE_", "SPR_CHAT_", "SPR_CHIEN_", "SPR_CANARD_",
                        "SPR_GOELAND_", "SPR_PORTRAIT_", "SPR_HOMME_DAKAR_",
                        "SPR_CHEVRE_DAKAR_", "SPR_MOINE_BANGKOK_", "SPR_MARCHANDE_BANGKOK_",
                        "SPR_SINGE_BANGKOK_", "SPR_CINE_SOUCHE",
                        "SPR_CINE_BUCHE", "SPR_CINE_OEUF")):
        return 0
    if any(p in name for p in ("_POINTE_", "_TIR_", "_ATTENTE")):
        return 1
    return 2


def scale_factor_for(name, w, h):
    if name.startswith("SPR_DECOR_"):
        return min(1.0, (ATLAS_MAX - 2 * PAD) / w)        # 1600x450 -> 1020x287 (net en 720p)
    if name.startswith("SPR_SOL3D_"):
        return 0.45                                        # 720x240 -> 324x108 (net sur TV, zéro VRAM en plus)
    if name.startswith("SPR_ABORDS_"):
        return 0.45
    if name.startswith("SPR_INTRO_"):
        return 0.45                                        # 458x499 -> 206x225
    if name.startswith("SPR_PORTRAIT_"):
        return 0.60
    if name.startswith("SPR_LOGO_TITRE"):
        return min(0.65, (ATLAS_MAX - 2 * PAD) / w)
    if name.startswith("SPR_CINE_"):
        return min(0.50, (ATLAS_MAX - 2 * PAD) / w)
    if any(p in name for p in ("_POINTE_", "_TIR_", "_ATTENTE")):
        return 0.52                                        # 269x314 -> 140x163
    if any(p in name for p in ("_JOIE", "_DECEPTION")):
        return 0.45                                        # 458x500 -> 206x225 (gros plan buste)
    if name.startswith("SPR_BORD_"):
        return 0.50                                        # 64x64 -> 32x32
    if name in ("SPR_BOULE", "SPR_BOULE_ROUGE"):
        return 0.50                                        # 128x128 -> 64x64
    return min(0.60, (ATLAS_MAX - 2 * PAD) / max(w, h))


def main():
    os.makedirs(OUT_TV, exist_ok=True)
    for fn in os.listdir(OUT_TV):
        if fn.startswith("atlas_") and fn.endswith(".webp"):
            os.remove(os.path.join(OUT_TV, fn))

    manifest_hd = json.load(open(os.path.join(SRC_HD, "manifest.json"), encoding="utf-8"))
    hdr = open(SPRITES_H, encoding="utf-8").read()
    names = {int(v): k for k, v in re.findall(r"#define (SPR_\w+)\s+(\d+)", hdr)}

    src_atlases = [
        Image.open(os.path.join(SRC_HD, fn)).convert("RGBA")
        for fn in manifest_hd["atlases"]
    ]

    # Dédupliquer les alias (ex: *_attente -> *_pointe_1)
    rect_to_first = {}
    aliases = {}
    unique_imgs = {}
    unique_group = {}

    for idx, rect in enumerate(manifest_hd["sprites"]):
        if not rect:
            continue
        key = tuple(rect)
        if key in rect_to_first:
            aliases[idx] = rect_to_first[key]
            continue
        rect_to_first[key] = idx
        a_i, x, y, w, h = rect
        crop = src_atlases[a_i].crop((x, y, x + w, y + h))
        name = names.get(idx, f"SPR_{idx}")
        sf = scale_factor_for(name, w, h)
        nw = max(4, min(ATLAS_MAX - 2 * PAD, round(w * sf)))
        nh = max(4, min(ATLAS_MAX - 2 * PAD, round(h * sf)))
        unique_imgs[idx] = resize_premult(crop, nw, nh)
        unique_group[idx] = classify_sprite(name)

    # Extra frames d'animation (réactions joie/déception) -> placées dans le groupe 2 (0 Mo en gameplay actif)
    anim_hd = manifest_hd.get("anim", {})
    anim_keys_map = {}
    for k_str, flist in anim_hd.items():
        did = int(k_str)
        name = names.get(did, f"SPR_{did}")
        refs = []
        for fi, rect in enumerate(flist):
            key = tuple(rect)
            if key in rect_to_first:
                refs.append(rect_to_first[key])
            else:
                akey = ("anim", did, fi)
                rect_to_first[key] = akey
                a_i, x, y, w, h = rect
                crop = src_atlases[a_i].crop((x, y, x + w, y + h))
                sf = scale_factor_for(name, w, h)
                nw = max(4, min(ATLAS_MAX - 2 * PAD, round(w * sf)))
                nh = max(4, min(ATLAS_MAX - 2 * PAD, round(h * sf)))
                unique_imgs[akey] = resize_premult(crop, nw, nh)
                unique_group[akey] = classify_sprite(name)
                refs.append(akey)
        anim_keys_map[k_str] = refs

    # Emballage par groupe (0: terrain/gameplay, 1: persos, 2: intros/cinés) en atlas 1024x1024 max
    atlases = []
    placements = {}
    rot_manifest = {}

    cur_img = None
    cur_idx = -1
    x = PAD
    y = PAD
    row_h = 0

    def finish_atlas():
        nonlocal cur_img
        if cur_img is not None:
            used_h = min(ATLAS_MAX, max(16, y + row_h + PAD))
            atlases.append(cur_img.crop((0, 0, ATLAS_MAX, used_h)))
            cur_img = None

    def new_atlas():
        nonlocal cur_img, cur_idx, x, y, row_h
        finish_atlas()
        cur_img = Image.new("RGBA", (ATLAS_MAX, ATLAS_MAX), (0, 0, 0, 0))
        cur_idx += 1
        x = PAD
        y = PAD
        row_h = 0

    tile_wide_set = set(manifest_hd.get("tileWide", []))

    def place_image(im, wrap_x=False):
        nonlocal x, y, row_h
        w, h = im.size
        if cur_img is None:
            new_atlas()
        if x + w + PAD > ATLAS_MAX:
            x = PAD
            y += row_h + PAD
            row_h = 0
        if y + h + PAD > ATLAS_MAX:
            new_atlas()
        cur_img.paste(im, (x, y))
        if wrap_x:
            if x >= 1:
                cur_img.paste(im.crop((w - 1, 0, w, h)), (x - 1, y))
            if x + w < ATLAS_MAX:
                cur_img.paste(im.crop((0, 0, 1, h)), (x + w, y))
        pos = [cur_idx, x, y, w, h]
        x += w + PAD
        if h > row_h:
            row_h = h
        return pos

    # 1) Placer les 3 grilles 3D PBR de rotation (16 x 4 x 48x48 = 798x198 chacune) en haut du 1er atlas gameplay !
    ROT_SZ = 48
    ROT_STRIDE = ROT_SZ + PAD
    ROT_COUNT = 16
    rot_hd = manifest_hd.get("rot", {})
    new_atlas()
    for did in (14, 15, 16):
        rinfo = rot_hd.get(str(did))
        if rinfo and len(rinfo) >= 7 and rinfo[6] > 1:
            hd_ai, hd_x, hd_y, hd_sz, hd_stride, hd_cnt, hd_rows = rinfo
            hd_atlas = src_atlases[hd_ai]
            grid_im = Image.new(
                "RGBA",
                (hd_cnt * ROT_STRIDE - PAD, hd_rows * ROT_STRIDE - PAD),
                (0, 0, 0, 0),
            )
            for ri in range(hd_rows):
                for k in range(hd_cnt):
                    cell = hd_atlas.crop((
                        hd_x + k * hd_stride,
                        hd_y + ri * hd_stride,
                        hd_x + k * hd_stride + hd_sz,
                        hd_y + ri * hd_stride + hd_sz,
                    ))
                    fr = resize_premult(cell, ROT_SZ, ROT_SZ)
                    grid_im.paste(fr, (k * ROT_STRIDE, ri * ROT_STRIDE))
            ai, rx, ry, _, _ = place_image(grid_im)
            rot_manifest[str(did)] = [ai, rx, ry, ROT_SZ, ROT_STRIDE, hd_cnt, hd_rows]
            continue
        rect = manifest_hd["sprites"][did]
        if not rect:
            continue
        a_i, sx, sy, sw, sh = rect
        src_crop = src_atlases[a_i].crop((sx, sy, sx + sw, sy + sh))
        strip = Image.new("RGBA", (ROT_COUNT * ROT_STRIDE - PAD, ROT_SZ), (0, 0, 0, 0))
        for k in range(ROT_COUNT):
            fr = rotate_premult(src_crop, k * 360.0 / ROT_COUNT, ROT_SZ)
            strip.paste(fr, (k * ROT_STRIDE, 0))
        ai, rx, ry, _, _ = place_image(strip)
        rot_manifest[str(did)] = [ai, rx, ry, ROT_SZ, ROT_STRIDE, ROT_COUNT, 1]

    # 2) Emballer chaque groupe séparément (pour isoler gameplay vs intros/cinématiques)
    for grp in (0, 1, 2):
        items = [(idx, unique_imgs[idx]) for idx, g in unique_group.items() if g == grp]
        items.sort(key=lambda it: (-it[1].height, -it[1].width))
        if grp > 0 and cur_img is not None and y > ATLAS_MAX * 0.65:
            new_atlas()
        for idx, im in items:
            placements[idx] = place_image(im, wrap_x=(isinstance(idx, int) and idx in tile_wide_set))

    finish_atlas()

    atlas_names = []
    total_bytes = 0
    total_vram = 0
    for i, a_im in enumerate(atlases):
        name = f"atlas_{i}.webp"
        path = os.path.join(OUT_TV, name)
        a_im.save(path, "WEBP", quality=88, method=4)
        sz = os.path.getsize(path)
        vram = a_im.width * a_im.height * 4
        total_bytes += sz
        total_vram += vram
        atlas_names.append(name)
        print(f"  tv/{name}: {a_im.width}x{a_im.height} ({sz / 1024:.0f} Ko, {vram / (1024*1024):.2f} Mo VRAM)")

    total_sprites = len(manifest_hd["sprites"])
    manifest_sprites = [None] * total_sprites
    for idx, rect in placements.items():
        if isinstance(idx, int):
            manifest_sprites[idx] = rect
    for idx, target_idx in aliases.items():
        manifest_sprites[idx] = placements[target_idx]

    anim_tv = {
        k_str: [placements[ref] for ref in refs]
        for k_str, refs in anim_keys_map.items()
    }

    h = hashlib.sha256()
    for name in atlas_names:
        with open(os.path.join(OUT_TV, name), "rb") as af:
            h.update(af.read())

    manifest_tv = {
        "v": h.hexdigest()[:10],
        "scale": manifest_hd["scale"],
        "atlases": atlas_names,
        "sprites": manifest_sprites,
        "wide": manifest_hd.get("wide", []),
        "tileWide": manifest_hd.get("tileWide", []),
        "portraits": manifest_hd.get("portraits", []),
        "rot": rot_manifest,
        "anim": anim_tv,
        "reac": manifest_hd.get("reac", {}),
    }
    with open(os.path.join(OUT_TV, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest_tv, f, separators=(",", ":"))

    print(
        f"TV Pack OK : {len(atlas_names)} atlas 1024px, "
        f"{total_bytes / (1024*1024):.2f} Mo WebP, "
        f"{total_vram / (1024*1024):.1f} Mo VRAM total (vs 120.1 Mo en 1080p)"
    )


if __name__ == "__main__":
    main()
