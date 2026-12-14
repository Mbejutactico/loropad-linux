#!/usr/bin/env bash
# Desinstalador de PadLab.
set -uo pipefail

info() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }

rm -f  "$HOME/.local/bin/padlab"
rm -f  "$HOME/.local/share/applications/padlab.desktop"
rm -f  "$HOME/.local/share/icons/hicolor/scalable/apps/padlab.svg"
rm -rf "$HOME/.local/share/padlab"
rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/padlab"
rm -f  "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/padlab.desktop"
pkill -f "padlab/padlab.py" 2>/dev/null
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1
info "PadLab desinstalado."

# Cambios del sistema hechos desde la app (calibraciones guardadas y dispositivos ocultados)
shopt -s nullglob
SYS=(/etc/udev/hwdb.d/61-padlab-calibration.hwdb /etc/udev/rules.d/61-padlab-hide-*.rules
     /etc/udev/rules.d/61-padlab-uinput.rules /etc/modules-load.d/padlab-uinput.conf)
EXIST=()
for f in "${SYS[@]}"; do [[ -e "$f" ]] && EXIST+=("$f"); done
if [[ ${#EXIST[@]} -gt 0 ]]; then
  echo
  echo "PadLab dejó estos ajustes del sistema (calibraciones, dispositivos ocultados, permiso de mandos virtuales):"
  printf '   %s\n' "${EXIST[@]}"
  read -rp "¿Quitarlos también? Los mandos volverán a sus valores de fábrica [s/N]: " r
  if [[ "$r" =~ ^[sSyY]$ ]]; then
    sudo rm -f "${EXIST[@]}" && sudo systemd-hwdb update && sudo udevadm control --reload-rules \
      && sudo udevadm trigger --subsystem-match=input --action=change
    info "Ajustes del sistema quitados. Reconecta los mandos para volver a los valores de fábrica."
  else
    info "Se mantienen; puedes borrarlos después con sudo rm."
  fi
fi
