#!/usr/bin/env python3
"""Lance upscale_krea2_hd.py sur gpu-a / gpu-b (séquentiel ou parallèle 50/50 sur les deux GPU).

Exemples :
  # Échantillon de validation (4 sprites)
  python3 tools/lancer_krea_hd.py --only fanny_joie,portrait_fanny,boule,fanny_pointe_1 --force

  # Lot complet en parallèle sur gpu-a et gpu-b
  python3 tools/lancer_krea_hd.py --parallel
"""
import argparse
import os
import subprocess
import sys

OUTILS_LABO = "/home/adm1/Projets/Dépots_Privés/RefonteRévisions/scripts/outils"
sys.path.insert(0, OUTILS_LABO)
import noeuds  # noqa: E402

ICI = os.path.dirname(os.path.abspath(__file__))
KREA = noeuds.CONF.get("krea", "/home/adm1/aitools/krea-2")
VRAM_KREA_MO = 13500


def build_argv(args, shard=""):
    argv = [KREA + "/.venv/bin/python3", os.path.join(ICI, "upscale_krea2_hd.py")]
    if args.only:
        argv += ["--only", args.only]
    if args.styles:
        argv += ["--styles", args.styles]
    if shard:
        argv += ["--shard", shard]
    if args.strength is not None:
        argv += ["--strength", str(args.strength)]
    if args.steps is not None:
        argv += ["--steps", str(args.steps)]
    if args.blur is not None:
        argv += ["--blur", str(args.blur)]
    if args.force:
        argv.append("--force")
    return argv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--noeud", default="")
    ap.add_argument("--parallel", action="store_true", help="Lance 2 shards en parallèle sur gpu-a et gpu-b")
    ap.add_argument("--only", default="")
    ap.add_argument("--styles", default="sprite,portrait,icone,texture,anim")
    ap.add_argument("--strength", type=float, default=0.60)
    ap.add_argument("--steps", type=int, default=12)
    ap.add_argument("--blur", type=float, default=2.2)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    env = {"PYTHONUNBUFFERED": "1", "LABO_KREA": KREA}

    if args.parallel:
        nodes = ["gpu-a", "gpu-b"]
        procs = []
        for idx, n in enumerate(nodes):
            argv = build_argv(args, shard=f"{idx}/{len(nodes)}")
            cmd = noeuds.commande(n, argv, KREA, env)
            print(f"[lanceur] démarrage shard {idx}/{len(nodes)} sur {n}", flush=True)
            procs.append((n, subprocess.Popen(cmd)))
        rc = 0
        for n, p in procs:
            code = p.wait()
            print(f"[lanceur] {n} terminé (code {code})", flush=True)
            if code != 0:
                rc = code
        sys.exit(rc)

    n = args.noeud or noeuds.choisir("icone", VRAM_KREA_MO)
    print(f"[lanceur] nœud choisi : {n}", flush=True)
    argv = build_argv(args)
    cmd = noeuds.commande(n, argv, KREA, env)
    sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
