#!/bin/bash
# Installe Neo Pétanque dans le menu Ports de la Batocera :  ./batocera/installer.sh [hôte]
set -e
H="${1:-root@batocera.local}"
D="$(dirname "$(readlink -f "$0")")"
ssh "$H" 'flatpak info org.mozilla.firefox >/dev/null || { echo "Firefox (Flatpak) absent : installez-le depuis le menu Flatpak de Batocera"; exit 1; }; mkdir -p /userdata/roms/ports/.neopetanque /userdata/roms/ports/images'
scp "$D/neopetanque.sh" "$D/neopetanque.sh.keys" "$H:/userdata/roms/ports/"
scp "$D/.neopetanque/user.js" "$H:/userdata/roms/ports/.neopetanque/"
[ -f "$D/neopetanque.png" ] && scp "$D/neopetanque.png" "$H:/userdata/roms/ports/images/"
# fiche du jeu (nom, image) : seulement s'il n'y a pas déjà une liste des ports
ssh "$H" 'test -f /userdata/roms/ports/gamelist.xml' || scp "$D/gamelist.xml" "$H:/userdata/roms/ports/"
ssh "$H" 'chmod +x /userdata/roms/ports/neopetanque.sh; curl -s "http://localhost:1234/reloadgames" >/dev/null || true'
echo "Installé : Ports > neopetanque (relancez la liste des jeux si besoin)."
