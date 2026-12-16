#!/usr/bin/env bash
# Desinstalador de PadLab.
set -uo pipefail

info() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }

CONF="${XDG_CONFIG_HOME:-$HOME/.config}/padlab"

# Cerrar PadLab de forma ordenada (suelta el mando virtual) y esperar a que termine
if pkill -TERM -f "padlab/padlab.py" 2>/dev/null; then
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "padlab/padlab.py" >/dev/null || break; sleep 0.3; done
  pkill -KILL -f "padlab/padlab.py" 2>/dev/null
fi

# Si quedó algún mando oculto a los juegos, devolverle sus permisos originales
# (solo nodos de mandos y permisos normales: la anotación se usa con sudo)
if [[ -s "$CONF/hidden.list" ]]; then
  CMDS=(); SYSS=()
  while IFS=$'\t' read -r dev mode sysp; do
    [[ "$dev" =~ ^/dev/(input/(event|js)[0-9]+|hidraw[0-9]+)$ ]] || continue
    [[ "$sysp" =~ ^/sys/class/(input/(event|js)[0-9]+|hidraw/hidraw[0-9]+)$ ]] || continue
    [[ "$mode" =~ ^6[0246][0246]$ ]] || continue
    [[ -e "$dev" && $(stat -c %a "$dev") == 600 ]] || continue
    CMDS+=("$mode" "$dev"); SYSS+=("$sysp")
  done < "$CONF/hidden.list"
  if [[ ${#SYSS[@]} -gt 0 ]]; then
    info "Volviendo a mostrar a los juegos el mando que PadLab tenía oculto (pide tu contraseña)..."
    for ((i = 0; i < ${#CMDS[@]}; i += 2)); do sudo chmod "${CMDS[i]}" "${CMDS[i+1]}"; done
    sudo udevadm trigger --action=add "${SYSS[@]}" 2>/dev/null || true
  fi
fi

rm -f  "$HOME/.local/bin/padlab"
rm -f  "$HOME/.local/share/applications/padlab.desktop"
rm -f  "$HOME/.local/share/icons/hicolor/scalable/apps/padlab.svg"
rm -rf "$HOME/.local/share/padlab"
rm -rf "$CONF"
rm -f  "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/padlab.desktop"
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
