#!/usr/bin/env python3
"""Intègre au jeu la joie et la déception de Fanny dans chaque tenue du World Tour (atelier de sprites du labo, sans IA).

  web/assets/wt/fanny/bustes/NNN.webp : 3 colonnes x 4 rangées de cases L x 499 (joie 1-6, déception 1-6)
  web/assets/wt/manifest.json : gb = [version, L, demi-largeur joie, demi-largeur déception] (demi-largeurs en hauteurs de case)

Même taille de visage et même centrage que les bustes de Fanny en tenue classique (atlas du jeu).

  integrer_bustes_tenues.py --source DOSSIER                 état et planches des nouveautés (n'écrit rien dans web/)
  integrer_bustes_tenues.py --source DOSSIER --appliquer [--sauf nom,nom]     ce que montraient les dernières planches
"""
import argparse, glob, json, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
from integrer_gestes import WT, RACINE, nettoyer, premult

LOT = "lancers-fanny-bustes-2026-12-21"
GESTES = ("joie", "deception")
H, DEMI_MAX, DEF = 499, 600 / 1.85, {"joie": "18", "deception": "19"}


def boite(im):
    return im.getchannel("A").point(lambda v: 255 * (v > 60)).getbbox()


def reference():
    """Hauteur du buste de Fanny, 1re image, dans l'atlas du jeu : fixe la taille du visage."""
    d = os.path.join(RACINE, "web/assets/hd")
    m, r = json.load(open(os.path.join(d, "manifest.json"))), {}
    for g, k in DEF.items():
        t, x, y, w, h = m["anim"][k][0]
        b = boite(Image.open(os.path.join(d, f"atlas_{t}.webp")).convert("RGBA").crop((x, y, x + w, y + h)))
        r[g] = b[3] - b[1]
    return r


def faire(t):
    nom, dossiers, ref, dst = t
    G = []
    for g in GESTES:
        f = sorted(glob.glob(os.path.join(dossiers[g], "sprite_*.png")))
        if len(f) != 6:
            return nom, None, f"{g} : {len(f)} images au lieu de 6"
        ims = [Image.open(x).convert("RGBA") for x in f]
        b = [boite(im) for im in ims]
        cx, bas = (b[0][0] + b[0][2]) / 2, max(x[3] for x in b)
        demi = [max(cx - x[0], x[2] - cx) for x in b]
        e = min(ref[g] / (b[0][3] - b[0][1]), DEMI_MAX / max(demi[3:]), H / (bas - min(x[1] for x in b)))
        G.append((ims, cx, bas, demi, e))
    w = max(2 * int(np.ceil(max(d) * e)) + 4 for _, _, _, d, e in G)
    v = Image.new("RGBA", (3 * w, 4 * H))
    for r, (ims, cx, bas, _, e) in enumerate(G):
        for i, im in enumerate(ims):
            p = premult(im, round(im.width * e), round(im.height * e))
            c = Image.new("RGBA", (w, H))
            c.paste(p, (round(w / 2 - cx * e), H - round(bas * e)))
            v.paste(nettoyer(c), (i % 3 * w, (2 * r + i // 3) * H))
    v.save(dst)
    return nom, [w] + [round(d[5] * e / H, 3) for _, _, _, d, e in G], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--appliquer", action="store_true")
    ap.add_argument("--sauf", default="")
    a = ap.parse_args()
    s, tmp = a.source, os.path.join(a.source, "integration_tmp/bustes")
    os.makedirs(tmp, exist_ok=True)
    f_etat, f_vus = os.path.join(s, "bustes_integres.json"), os.path.join(tmp, "vus.json")
    fait = json.load(open(f_etat)) if os.path.exists(f_etat) else {}
    lot = json.load(open(os.path.join(s, LOT, "lot.json")))
    if a.appliquer:
        vus, sauf = json.load(open(f_vus)), set(filter(None, a.sauf.split(",")))
        f_man = os.path.join(WT, "manifest.json")
        man, n = json.load(open(f_man, encoding="utf-8")), 0
        os.makedirs(os.path.join(WT, "fanny/bustes"), exist_ok=True)
        for nom, (ids, mes) in vus.items():
            if nom in sauf or ids != [lot[f"{nom}:{g}"] for g in GESTES] or fait.get(nom) == ids:
                continue
            Image.open(os.path.join(tmp, f"{nom}.png")).save(os.path.join(WT, "fanny/bustes", nom[:3] + ".webp"), quality=84, method=6)
            c = man["countries"][int(nom[:3]) - 1]
            c["gb"] = [c.get("gb", [0])[0] + 1] + mes
            fait[nom] = ids
            n += 1
        json.dump(man, open(f_man, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        json.dump(fait, open(f_etat, "w"), indent=0)
        print(n, "tenues intégrées,", len(fait), "au total")
        return

    def etat(i):
        return json.load(open(os.path.join(s, "travaux", i, "job.json")))["etat"]
    et = {k: etat(i) for k, i in lot.items()}
    noms = sorted({k.split(":")[0] for k in lot})
    prets = [n for n in noms if all(et.get(f"{n}:{g}") == "termine" for g in GESTES)]
    neufs = [n for n in prets if fait.get(n) != [lot[f"{n}:{g}"] for g in GESTES]]
    ko = [k for k, v in et.items() if v in ("echec", "annule")]
    print(f"bustes : {len(prets)}/115 complets, {len(neufs)} à intégrer" + (f", ÉCHECS {ko}" if ko else ""))
    ref = reference()
    T = [(n, {g: os.path.join(s, "travaux", lot[f"{n}:{g}"]) for g in GESTES}, ref, os.path.join(tmp, f"{n}.png")) for n in neufs]
    with ProcessPoolExecutor(6) as ex:
        R = list(ex.map(faire, T))
    for n, _, err in R:
        if err:
            print("  !", n, err)
    R = [r for r in R if not r[2]]
    json.dump({n: [[lot[f"{n}:{g}"] for g in GESTES], m] for n, m, _ in R}, open(f_vus, "w"), indent=0)
    for f in glob.glob(os.path.join(tmp, "planche_*.png")):
        os.remove(f)
    for p in range(0, len(R), 7):
        v = Image.new("RGB", (12 * 165, 7 * 135), (34, 60, 46))
        d = ImageDraw.Draw(v)
        for r, (n, m, _) in enumerate(R[p:p + 7]):
            b, w = Image.open(os.path.join(tmp, f"{n}.png")), m[0]
            for i in range(12):
                c = b.crop((i % 3 * w, i // 3 * H, (i % 3 + 1) * w, (i // 3 + 1) * H))
                c.thumbnail((163, 133), Image.LANCZOS)
                v.paste(c, (i * 165 + (163 - c.width) // 2, r * 135 + 133 - c.height), c)
            d.text((2, r * 135 + 2), n, fill="white")
        f = os.path.join(tmp, f"planche_{p // 7}.png")
        v.save(f)
        print("planche", f)


if __name__ == "__main__":
    main()
