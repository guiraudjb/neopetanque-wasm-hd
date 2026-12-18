# Neo Pétanque HD 1080p — Native WebAssembly (60 FPS)

Édition **HD 1080p (1440×1080 centré en 16:9)** de **Neo Pétanque**, compilée nativement en **WebAssembly (C99 → Emscripten)** avec rendu GPU Canvas2D 60 FPS et sprites entièrement remastérisés en illustration 2D HD via le **pipeline Krea 2** + l'**ADN canonique de Fanny (*Fanny Pétanque World Tour*)**.

👉 **Jouer en ligne (TV LG, Xbox Edge, Mobile, PC)** : [https://guiraudjb.github.io/neopetanque-wasm-hd/](https://guiraudjb.github.io/neopetanque-wasm-hd/)

## Architecture 1080p @ 60 FPS

- **Zéro émulation matérielle** : le cœur C (`src/core/` + `src/neogeo/`) tourne nativement en WebAssembly et publie chaque frame une *display list* binaire ultra-légère (~7 Ko) via `src/web/hal_web.c`.
- **Rendu GPU 1440×1080** (`web/app.js`) : les 297 sprites HD sont empaquetés dans des atlas WebP (`web/assets/hd/atlas_*.webp`) dessinés par le GPU, accompagnés d'une typographie vectorielle HD 1080p et du reflet métallique animé du logo.
- **Pipeline graphique Krea 2 HD + ADN Fanny** (`tools/upscale_krea2_hd.py`, `tools/lancer_krea_hd.py`, `tools/pack_hd_assets.py`) :
  - **Fanny** : ADN canonique *Fanny Pétanque World Tour* (yeux bleus perçants, eyeliner, rouge à lèvres vif, chignon rockabilly à nœud rouge, chemise Vichy nouée et jupe rouge évasée) pour le portrait, les poses joie/déception, l'intro et les animations.
  - **Personnages, passants, animaux, icônes, boules & textures** : upscalés en illustration 2D BD / ligne claire HD par **Krea 2 Turbo** (Rectified Flow img2img + génération pure pour les icônes).
  - **Décors & sols 3D** : illustrations peintes originales (`decor_village`, `decor_parc`, `decor_plage`) en 1440×504 et 48 phases de sol 3D en perspective calculées nativement en HD.
- **Audio natif Web Audio API** : 10 bruitages MP3 + séquenceur rétro 4 voies fidèle aux 5 musiques originales.

## Contrôles

| Action | Manette (LG BT/USB, Xbox, PS) | Clavier PC | Télécommande LG webOS |
| :--- | :--- | :--- | :--- |
| **Diriger / Viser** | Stick gauche / Croix | Flèches / WASD | Flèches |
| **Valider / Lancer (A)** | A (Croix) | Espace / J / Z | OK |
| **Retour / Annuler (B)** | B (Rond) | K / X / Échap | Retour / Vert |
| **Vue / Caméra (C)** | X (Carré) | L / C | Jaune |
| **Type de tir / Effet (D)** | Y (Triangle) | I / V | Bleu |
| **Pause / Start** | Menu / Start | Entrée / 1 | Rouge / Play-Pause |
| **Aide commandes** | LB + RB | Bouton `?` | Bouton `?` |

## Batocera (borne de salon)

Le jeu tourne sur Batocera (testé sur la v43, Intel HD 510 : 60 FPS en 1080p) dans Firefox (Flatpak, menu Flatpak de Batocera) en plein écran, lancé depuis le menu **Ports** :

```bash
./batocera/installer.sh root@<adresse-de-la-batocera>
```

- Deux manettes : la première joue les Bleus, la seconde les Rouges ; le bouton « En ligne » ouvre le salon des parties en ligne.
- **Hotkey + Start** pour quitter et revenir à EmulationStation.
- Le jeu reste en cache : une partie locale se lance aussi sans internet une fois le jeu chargé.

## Reconstruire localement

```bash
# Tests unitaires physique & règles (80 tests)
gcc -std=c99 -O2 -Wall -Isrc/core tests/test_core.c src/core/*.c src/gen/portees.c -o /tmp/test_core && /tmp/test_core

# (Optionnel) Relancer l'upscale Krea2 sur gpu-a + gpu-b puis reconstruire les atlas WebP HD
python3 tools/lancer_krea_hd.py --parallel
python3 tools/pack_hd_assets.py

# Compiler le binaire WebAssembly -> web/core/neopetanque.{js,wasm}
./tools/build_wasm.sh
```
