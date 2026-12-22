#!/usr/bin/env bash
# Prueba de arranque: LoroPad abre en la bandeja (sin pantalla), no se cae, y responde --version.
# Uso: tests/smoke.sh [comando]   (por defecto: python3 loropad.py; para el AppImage: ./LoroPad-…AppImage)
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
if [[ $# -gt 0 ]]; then CMD=("$@"); else CMD=(python3 "$REPO/loropad.py"); fi
EXPECTED="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' "$REPO/loropad.py")"
XDG_CONFIG_HOME="$(mktemp -d)"
export QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME

out="$("${CMD[@]}" --version)" || { echo "FALLA: --version terminó con error"; exit 1; }
[[ "$out" == "LoroPad $EXPECTED" ]] || { echo "FALLA: --version dijo '$out', se esperaba 'LoroPad $EXPECTED'"; exit 1; }
echo "OK   --version: $out"

log="$(mktemp)"
timeout 8 "${CMD[@]}" --tray >"$log" 2>&1
code=$?
if [[ $code -ne 124 ]]; then
  echo "FALLA: LoroPad se cerró solo (código $code) en vez de seguir abierto:"; cat "$log"; exit 1
fi
if grep -q "Traceback" "$log"; then echo "FALLA: error de Python al arrancar:"; cat "$log"; exit 1; fi
echo "OK   arranca en la bandeja y sigue abierto (8 s) sin errores"
