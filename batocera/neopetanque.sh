#!/bin/bash
# Neo Pétanque HD sur Batocera (menu Ports) : le jeu web dans Firefox (Flatpak) en plein écran.
# Manettes : la 1re pilote le joueur 1, la 2e le joueur 2 ; Hotkey + Start pour quitter (neopetanque.sh.keys).
# Le service worker garde le jeu en cache : partie locale possible sans internet une fois chargé.
URL="${NEOPETANQUE_URL:-https://guiraudjb.github.io/neopetanque-wasm-hd/}"
ICI="$(dirname "$(readlink -f "$0")")"
# Profil Firefox à part. Sous Batocera, le dossier personnel des Flatpak est /userdata/saves/flatpak/data :
# ~/.mozilla vu de l'intérieur = $FPHOME/.var/app/org.mozilla.firefox/.mozilla vu de la Batocera.
FPHOME=/userdata/saves/flatpak/data
PROFIL="$FPHOME/.mozilla/neopetanque"
PROFIL_HOTE="$FPHOME/.var/app/org.mozilla.firefox/.mozilla/neopetanque"
mkdir -p "$PROFIL_HOTE"
cp -f "$ICI/.neopetanque/user.js" "$PROFIL_HOTE/user.js"
rm -f "$PROFIL_HOTE/sessionstore.jsonlz4" "$PROFIL_HOTE/lock" "$PROFIL_HOTE/.parentlock"
export DISPLAY="${DISPLAY:-:0}"
# pointeur de la souris caché (on joue à la manette)
xdotool mousemove 99999 99999 2>/dev/null
unclutter -idle 1 -root 2>/dev/null &
CACHE=$!
flatpak run --command=firefox org.mozilla.firefox --kiosk --no-remote --profile "$PROFIL" "$URL"
kill "$CACHE" 2>/dev/null
