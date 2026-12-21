#!/usr/bin/env python3
"""Intègre au jeu les animations « pointer » et « tirer » produites par l'atelier de sprites du labo.

  - joueurs World Tour : cases attente + 9 pointe + 9 tir de web/assets/wt/persos/NNN_pays_{f,m}.webp
  - Fanny en tenue     : web/assets/wt/fanny/gestes/NNN.webp (mêmes cases, 1960x456)
  - web/assets/wt/manifest.json : versions gf / gm / gt du pays, reprises dans l'adresse des images

Un joueur n'est intégré que si ses deux gestes sont finis. Même échelle (taille debout) et mêmes pieds pour les
18 poses. Sans IA : recadrage et assemblage seulement.

  integrer_gestes.py --source DOSSIER                 état, contrôle et planche des nouveautés (n'écrit rien dans web/)
  integrer_gestes.py --source DOSSIER --appliquer [--sauf nom,nom]
"""
import argparse, glob, json, os, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WT = os.path.join(RACINE, "web/assets/wt")
LOTS = (("wt", "lancers-tous-personnages-2026-12-21"), ("fanny", "lancers-fanny-tenues-2026-12-21"))
CW, CH, DEBOUT, PIEDS = 196, 228, 214, 88


def premult(im, w, h):
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    al = a[..., 3:] / 255.0
    c = np.dstack([a[..., :3] * al, a[..., 3:]])
    c = np.dstack([np.asarray(Image.fromarray(c[..., k]).resize((w, h), Image.LANCZOS)) for k in range(4)])
    al = np.clip(c[..., 3:], 0, 255)
    rgb = np.where(al > 0.5, c[..., :3] * 255.0 / np.maximum(al, 0.5), 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), al]).round().astype(np.uint8), "RGBA")


def lire_geste(dossier):
    """(images, abscisse des pieds, sol, hauteur debout) d'un geste."""
    f = sorted(glob.glob(os.path.join(dossier, "sprite_*.png")))
    if len(f) != 9:
        raise ValueError(f"{len(f)} poses au lieu de 9")
    ims = [Image.open(x).convert("RGBA") for x in f]
    m = json.load(open(os.path.join(dossier, "00_sprites_manifest.json")))
    a = np.asarray(ims[0])[..., 3] > 128
    ys, xs = np.nonzero(a)
    bas = a[int(ys.max() - 0.06 * np.ptp(ys)):ys.max() + 1]
    px = np.nonzero(bas.any(0))[0]
    return ims, (px.min() + px.max()) / 2, m.get("sol_y", int(ys.max()) + 1), int(np.ptp(ys)) + 1


def nettoyer(c):
    """Efface les restes violets du fond détachés du corps (main floue en plein balancier)."""
    a = np.asarray(c).copy()
    p = a.astype(int)
    voile = (np.minimum(p[..., 0], p[..., 2]) - p[..., 1] > 30) & (p[..., 3] > 0)
    e, n = ndimage.label(voile)          # traînée violette translucide, même collée au corps
    for i in range(1, n + 1):
        z = e == i
        al, vif = a[z][:, 3].mean(), (np.minimum(p[z][:, 0], p[z][:, 2]) - p[z][:, 1]).mean() > 100
        if z.sum() > 80 and al < 140 or z.sum() > 40 and vif and al < 200:
            a[z] = 0
            a[ndimage.binary_dilation(z, iterations=2) & (a[..., 3] < 140)] = 0
    e, n = ndimage.label(a[..., 3] > 24)
    if n < 2:
        return Image.fromarray(a, "RGBA")
    t = ndimage.sum(np.ones_like(e), e, range(1, n + 1))
    p = a.astype(int)
    violet = np.minimum(p[..., 0], p[..., 2]) - p[..., 1] > 45
    for i in range(1, n + 1):
        z = e == i
        if i != 1 + int(np.argmax(t)) and (t[i - 1] < 12 or violet[z].mean() > 0.5):
            a[z] = 0
    return Image.fromarray(a, "RGBA")


def cases(d_pointe, d_tir):
    """19 cases (attente, pointe, tir) à la même échelle, pieds alignés."""
    G = [lire_geste(d_pointe), lire_geste(d_tir)]
    g = d = 0.0
    for ims, px, _, h in G:
        for im in ims:
            b = im.getbbox()
            g, d = max(g, (px - b[0]) / h), max(d, (b[2] - px) / h)
    t = min(DEBOUT, (CW - 4) / (g + d))
    x = min(max(PIEDS, 2 + g * t), CW - 2 - d * t)
    out = []
    for ims, px, sol, h in G:
        k = t / h
        for im in ims:
            p = premult(im, round(im.width * k), round(im.height * k))
            c = Image.new("RGBA", (CW, CH))
            c.paste(p, (round(x - px * k), CH - round(sol * k)))
            out.append(nettoyer(c))
    return [out[0]] + out


def bande(cs):
    b = Image.new("RGBA", (1960, 456))
    for i, c in enumerate(cs):
        b.paste(c, ((i % 10) * CW, i // 10 * CH))
    return b


def controle(cs):
    """Défauts repérables par calcul : pose vide, taille anormale, restes de magenta, morceaux détachés."""
    pb = []
    for i, c in enumerate(cs[1:], 1):
        a = np.asarray(c).astype(int)
        m = a[..., 3] > 128
        geste = f"{'pointe' if i < 10 else 'tir'} {(i - 1) % 9 + 1}"
        if m.sum() < 3000:
            pb.append(f"{geste} presque vide"); continue
        h = np.ptp(np.nonzero(m.any(1))[0]) + 1
        if i > 9 and h < 185 or h < 120:
            pb.append(f"{geste} haute de {h}")
        mag = m & (np.minimum(a[..., 0], a[..., 2]) - a[..., 1] > 110)
        if mag.sum() > 60:
            pb.append(f"{geste} {mag.sum()} px magenta")
        e, n = ndimage.label(m)
        if n > 1:
            t = sorted(ndimage.sum(m, e, range(1, n + 1)))
            if t[-2] > 60:
                pb.append(f"{geste} morceau détaché de {int(t[-2])} px")
    return pb


def faire(t):
    genre, nom, dp, dt, tmp = t
    try:
        cs = cases(dp, dt)
        pb = controle(cs)
        b = bande(cs)
        b.save(os.path.join(tmp, f"{genre}_{nom}.png"))
        return genre, nom, pb, None
    except Exception as e:  # noqa: BLE001
        return genre, nom, [], str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--appliquer", action="store_true")
    ap.add_argument("--sauf", default="")
    a = ap.parse_args()
    f_etat = os.path.join(a.source, "gestes_integres.json")
    fait = json.load(open(f_etat)) if os.path.exists(f_etat) else {}
    tmp = os.path.join(a.source, "integration_tmp")
    os.makedirs(tmp, exist_ok=True)
    f_vus = os.path.join(tmp, "vus.json")       # ce que montrent les planches du dernier contrôle
    vus = json.load(open(f_vus)) if a.appliquer and os.path.exists(f_vus) else {}
    taches, bilan, ids = [], {}, {}
    for genre, d in LOTS:
        lot = json.load(open(os.path.join(a.source, d, "lot.json")))

        def etat(i):
            return json.load(open(os.path.join(a.source, "travaux", i, "job.json")))["etat"]
        with ThreadPoolExecutor(16) as e:
            et = dict(zip(lot, e.map(etat, lot.values())))
        noms = sorted({k.split(":")[0] for k in lot})
        prets = [n for n in noms if et[f"{n}:pointe"] == et[f"{n}:tir"] == "termine"]
        neufs = [n for n in prets if fait.get(f"{genre}:{n}") != [lot[f"{n}:pointe"], lot[f"{n}:tir"]]]
        if a.appliquer:                         # rien de ce qui s'est terminé depuis, donc jamais regardé
            neufs = [n for n in neufs if vus.get(f"{genre}:{n}") == [lot[f"{n}:pointe"], lot[f"{n}:tir"]]]
        ids.update({f"{genre}:{n}": [lot[f"{n}:pointe"], lot[f"{n}:tir"]] for n in neufs})
        bilan[genre] = (len(noms), len(prets), len(neufs), [k for k, v in et.items() if v in ("echec", "annule")])
        taches += [(genre, n, *(os.path.join(a.source, "travaux", lot[f"{n}:{g}"]) for g in ("pointe", "tir")), tmp) for n in neufs]
    for genre, (n, p, f, ko) in bilan.items():
        print(f"{genre} : {p}/{n} complets, {f} à intégrer" + (f", ÉCHECS {ko}" if ko else ""))
    sauf = set(filter(None, a.sauf.split(",")))
    with ProcessPoolExecutor(6) as e:
        res = [r for r in e.map(faire, taches) if r[1] not in sauf]
    for g, n, pb, err in res:
        if err or pb:
            print(f"  ! {g}:{n} : {err or ' ; '.join(pb)}")
    res = [r for r in res if not r[3]]
    if not a.appliquer:
        json.dump({f"{g}:{n}": ids[f"{g}:{n}"] for g, n, _, _ in res}, open(f_vus, "w"), indent=0)
        for old in glob.glob(os.path.join(tmp, "planche_*.png")):
            os.remove(old)
        for p in range(0, len(res), 8):
            v = Image.new("RGB", (19 * 100, 8 * 118), (34, 60, 46))
            d = ImageDraw.Draw(v)
            for r, (g, n, _, _) in enumerate(res[p:p + 8]):
                b = Image.open(os.path.join(tmp, f"{g}_{n}.png"))
                for i in range(1, 19):
                    c = b.crop((i % 10 * CW, i // 10 * CH, i % 10 * CW + CW, i // 10 * CH + CH)).resize((101, 117), Image.LANCZOS)
                    v.paste(c, ((i - 1) * 105, r * 118), c)
                d.text((2, r * 118 + 2), f"{g}:{n}", fill="white")
            v.save(os.path.join(tmp, f"planche_{p // 8}.png"))
            print("planche", v.filename if hasattr(v, "filename") else os.path.join(tmp, f"planche_{p // 8}.png"))
        return
    f_man = os.path.join(WT, "manifest.json")
    man = json.load(open(f_man, encoding="utf-8"))
    os.makedirs(os.path.join(WT, "fanny/gestes"), exist_ok=True)
    for g, n, _, _ in res:
        b = Image.open(os.path.join(tmp, f"{g}_{n}.png"))
        c = man["countries"][int(n[:3]) - 1]
        if g == "wt":
            f = os.path.join(WT, "persos", f"{n}.webp")
            im = Image.open(f).convert("RGBA")
            assert im.size == (1960, 1176), f
            im.paste(b, (0, 720))
            cle = "gf" if n.endswith("_f") else "gm"
        else:
            f, im, cle = os.path.join(WT, "fanny/gestes", f"{n[:3]}.webp"), b, "gt"
        im.save(f + ".tmp", "WEBP", quality=82, method=5)
        os.replace(f + ".tmp", f)
        c[cle] = int(c.get(cle, 0)) + 1
        fait[f"{g}:{n}"] = ids[f"{g}:{n}"]
    with open(f_man + ".tmp", "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(f_man + ".tmp", f_man)
    json.dump(fait, open(f_etat, "w"), indent=0)
    print(f"{sum(r[0] == 'wt' for r in res)} joueurs et {sum(r[0] == 'fanny' for r in res)} tenues intégrés")


if __name__ == "__main__":
    sys.exit(main())
