#!/usr/bin/env python3
"""Génère les 10 nouvelles voix d'annonceur arcade (coups remarquables de pétanque)
avec la même voix OmniVoice + chaîne de traitement ffmpeg que neopetanque-neogeo-hd/outils/sons/annonceur.py,
puis les encode en MP3 mono 24 kHz 64 kb/s dans web/assets/sons/.
"""
import os
import shlex
import subprocess
import sys

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_RAW = os.path.join(REPO_HD, "build/voix_coups_origine")
OUT_WAV = os.path.join(REPO_HD, "build/voix_coups_traite")
OUT_MP3 = os.path.join(REPO_HD, "web/assets/sons")

sys.path.insert(0, "/home/adm1/Projets/Dépots_Privés/RefonteRévisions/scripts/outils")
import noeuds  # noqa: E402

NOEUD = "gpu-b"
HOTE = "192.168.1.210"
VOIX = "male, middle-aged, low pitch"
TRAITEMENT = (
    "aresample=44100,asetrate=44100*0.90,aresample=44100,atempo=1.04,highpass=f=90,"
    "equalizer=f=180:t=q:w=1:g=5,equalizer=f=2800:t=q:w=1.2:g=6,"
    "acompressor=threshold=0.05:ratio=10:attack=2:release=80:makeup=4,"
    "asoftclip=type=tanh:param=1.6,aecho=0.85:0.55:70|140:0.30|0.15,apad=pad_dur=0.25,"
    "loudnorm=I=-10:TP=-1:LRA=5,aresample=44100"
)

NOUVELLES_VOIX = [
    ("voix_boule_devant", "Boule devant !"),
    ("voix_bec",          "Joli bec !"),
    ("voix_poussee",      "Poussée du but !"),
    ("voix_palet",        "Palet !"),
    ("voix_casquette",    "Casquette !"),
    ("voix_double",       "Doublé !"),
    ("voix_but_noye",     "But noyé !"),
    ("voix_sautee",       "Sautée !"),
    ("voix_mene_pleine",  "Mène pleine !"),
    ("voix_fanny",        "Fanny ! Treize à zéro !"),
]


def traiter_et_mp3(ident):
    raw_wav = os.path.join(OUT_RAW, f"{ident}.wav")
    trt_wav = os.path.join(OUT_WAV, f"{ident}.wav")
    mp3_dst = os.path.join(OUT_MP3, f"{ident}.mp3")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", raw_wav, "-ac", "1", "-af", TRAITEMENT, "-ar", "44100", trt_wav],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", trt_wav, "-ac", "1", "-ar", "24000", "-b:a", "64k", mp3_dst],
        check=True,
    )


def main():
    os.makedirs(OUT_RAW, exist_ok=True)
    os.makedirs(OUT_WAV, exist_ok=True)
    os.makedirs(OUT_MP3, exist_ok=True)

    deja = noeuds.vs_actif(NOEUD)
    if not deja:
        print(f"Démarrage VoiceStudio sur {NOEUD}...", flush=True)
        if not noeuds.vs_demarrer(NOEUD):
            sys.exit("VoiceStudio ne démarre pas")
    try:
        for ident, texte in NOUVELLES_VOIX:
            mp3_dst = os.path.join(OUT_MP3, f"{ident}.mp3")
            if os.path.exists(mp3_dst) and os.path.getsize(mp3_dst) > 4000:
                print(f"[skip] {ident} déjà présent", flush=True)
                continue
            remote_tmp = f"/tmp/{ident}.wav"
            local_raw = os.path.join(OUT_RAW, f"{ident}.wav")
            cmd = (
                f"curl -sf -m300 -X POST http://127.0.0.1:3900/generate "
                f"-F {shlex.quote('text=' + texte)} -F language=French "
                f"-F {shlex.quote('instruct=' + VOIX)} -F seed=1 -F effect_preset=broadcast "
                f"-o {shlex.quote(remote_tmp)}"
            )
            r = subprocess.run(["ssh", "-o", "BatchMode=yes", f"adm1@{HOTE}", cmd])
            if r.returncode != 0:
                raise RuntimeError(f"Échec génération {ident}")
            subprocess.run(["scp", "-q", "-o", "BatchMode=yes", f"adm1@{HOTE}:{remote_tmp}", local_raw], check=True)
            subprocess.run(["ssh", "-o", "BatchMode=yes", f"adm1@{HOTE}", f"rm -f {shlex.quote(remote_tmp)}"])
            traiter_et_mp3(ident)
            sz = os.path.getsize(mp3_dst)
            print(f"{ident}: OK ({sz // 1024} Ko) « {texte} »", flush=True)
    finally:
        if not deja:
            print("Arrêt VoiceStudio :", noeuds.vs_arreter(NOEUD) or "ok", flush=True)


if __name__ == "__main__":
    main()
