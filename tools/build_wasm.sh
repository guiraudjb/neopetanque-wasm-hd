#!/usr/bin/env bash
set -euo pipefail

# Compile Neo Pétanque HD 1080p nativement en WebAssembly (Display-List 60 FPS).
# Zéro émulation matérielle, rendu GPU 1440x1080 sur Smart TV LG, Xbox, Mobile, PC.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT_DIR="${1:-${REPO_ROOT}/web/core}"

if ! command -v emcc >/dev/null 2>&1; then
  echo "Erreur : emcc (Emscripten) introuvable dans le PATH." >&2
  exit 1
fi

mkdir -p "${OUT_DIR}"

SOURCES=(
  "${REPO_ROOT}/src/web/hal_web.c"
  "${REPO_ROOT}/src/core/ia.c"
  "${REPO_ROOT}/src/core/physique.c"
  "${REPO_ROOT}/src/core/portees.c"
  "${REPO_ROOT}/src/core/regles.c"
  "${REPO_ROOT}/src/gen/portees.c"
  "${REPO_ROOT}/src/gen/sprites.c"
  "${REPO_ROOT}/src/gen/world_tour_data.c"
  "${REPO_ROOT}/src/gen/quiz_fanny.c"
  "${REPO_ROOT}/src/gen/ambiance_pays.c"
  "${REPO_ROOT}/src/gen/ambiance_placement.c"
  "${REPO_ROOT}/src/gen/speciaux_data.c"
  "${REPO_ROOT}/src/neogeo/aide.c"
  "${REPO_ROOT}/src/neogeo/ambiance.c"
  "${REPO_ROOT}/src/neogeo/camera.c"
  "${REPO_ROOT}/src/neogeo/cine.c"
  "${REPO_ROOT}/src/neogeo/classement.c"
  "${REPO_ROOT}/src/neogeo/ihm.c"
  "${REPO_ROOT}/src/neogeo/intro.c"
  "${REPO_ROOT}/src/neogeo/jeu.c"
  "${REPO_ROOT}/src/neogeo/main.c"
  "${REPO_ROOT}/src/neogeo/menu.c"
  "${REPO_ROOT}/src/neogeo/prefs.c"
  "${REPO_ROOT}/src/neogeo/scene.c"
  "${REPO_ROOT}/src/neogeo/world_tour.c"
)

echo "Compilation de Neo Pétanque HD 1080p en WebAssembly natif..."
emcc -std=c99 -O3 -DNDEBUG -DWEB_WASM \
  -I"${REPO_ROOT}/src/web" \
  -I"${REPO_ROOT}/src/core" \
  -I"${REPO_ROOT}/src/neogeo" \
  -I"${REPO_ROOT}/src/gen" \
  -Wall \
  --no-entry \
  -s MODULARIZE=1 \
  -s EXPORT_NAME="createNeoPetanqueModule" \
  -s ENVIRONMENT=web \
  -s ASYNCIFY=1 \
  -s ASYNCIFY_STACK_SIZE=65536 \
  -s ALLOW_MEMORY_GROWTH=1 \
  -s INITIAL_MEMORY=8388608 \
  -s EXPORTED_FUNCTIONS='["_web_get_frame_packet","_web_get_logo_def","_web_set_fps_mode","_web_start_game","_web_online_get_name_buf","_web_online_get_team_buf","_web_online_launch","_web_online_push_aim","_web_online_push_shot","_web_online_abort","_web_triche_gagner"]' \
  -s EXPORTED_RUNTIME_METHODS='["HEAPU8","HEAP16","HEAPU16","HEAPU32","UTF8ToString"]' \
  "${SOURCES[@]}" \
  -o "${OUT_DIR}/neopetanque.js"

ls -lh "${OUT_DIR}/neopetanque.js" "${OUT_DIR}/neopetanque.wasm"
