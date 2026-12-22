#!/usr/bin/env bash
# Desinstalador de LoroPad.
set -uo pipefail

info() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mAVISO:\033[0m %s\n' "$*"; }

# Ejecuta como administrador: sudo si hay terminal; si no (lanzado desde otra app o un agente sin
# terminal) la ventana de contraseña del sistema (pkexec). Devuelve error si no se puede.
as_root() {
  if [[ $EUID -eq 0 ]]; then "$@"
  elif [[ -t 0 ]] && command -v sudo >/dev/null; then sudo "$@"
  elif command -v pkexec >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then pkexec "$@"
  else return 1
  fi
}

CONF="${XDG_CONFIG_HOME:-$HOME/.config}/loropad"

# Cerrar LoroPad de forma ordenada (suelta el mando virtual) y esperar a que termine
if pkill -TERM -f "loropad/loropad.py" 2>/dev/null; then
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "loropad/loropad.py" >/dev/null || break; sleep 0.3; done
  pkill -KILL -f "loropad/loropad.py" 2>/dev/null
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
  if [[ ${#SYSS[@]} -gt 0 && -x /usr/local/libexec/loropad-helper ]] && command -v pkexec >/dev/null; then
    # Con la opción sin contraseña instalada, el ayudante lo hace sin pedirla
    ITEMS=()
    for ((i = 0; i < ${#CMDS[@]}; i += 2)); do ITEMS+=("${CMDS[i+1]}:${CMDS[i]}"); done
    info "Volviendo a mostrar a los juegos el mando que LoroPad tenía oculto..."
    pkexec /usr/local/libexec/loropad-helper restore "${ITEMS[@]}" && SYSS=()
  fi
  if [[ ${#SYSS[@]} -gt 0 ]]; then
    info "Volviendo a mostrar a los juegos el mando que LoroPad tenía oculto (pide tu contraseña)..."
    # Un solo pedido de contraseña para todo
    SCRIPT=""
    for ((i = 0; i < ${#CMDS[@]}; i += 2)); do SCRIPT+="chmod ${CMDS[i]} $(printf %q "${CMDS[i+1]}"); "; done
    SCRIPT+="udevadm trigger --action=add $(printf '%q ' "${SYSS[@]}") 2>/dev/null; true"
    if ! as_root /bin/sh -c "$SCRIPT"; then
      warn "No se pudo volver a mostrar el mando (hacía falta tu contraseña)."
      warn "Desconéctalo y vuelve a conectarlo para que funcione en los juegos."
    fi
  fi
fi

rm -f  "$HOME/.local/bin/loropad"
rm -f  "$HOME/.local/share/applications/loropad.desktop"
rm -f  "$HOME/.local/share/icons/hicolor/scalable/apps/loropad.svg"
rm -rf "$HOME/.local/share/loropad"
rm -rf "$CONF"
rm -f  "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/loropad.desktop"
# restos de PadLab (el nombre anterior)
rm -f  "$HOME/.local/bin/padlab" "$HOME/.local/share/applications/padlab.desktop" \
       "$HOME/.local/share/icons/hicolor/scalable/apps/padlab.svg" "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/padlab.desktop"
rm -rf "$HOME/.local/share/padlab" "${XDG_CONFIG_HOME:-$HOME/.config}/padlab"
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1
info "LoroPad desinstalado."

# Cambios del sistema hechos desde la app (calibraciones guardadas y dispositivos ocultados)
shopt -s nullglob
SYS=(/etc/udev/hwdb.d/61-loropad-calibration.hwdb /etc/udev/rules.d/61-loropad-hide-*.rules
     /etc/udev/rules.d/61-loropad-uinput.rules /etc/modules-load.d/loropad-uinput.conf
     /usr/local/libexec/loropad-helper /usr/share/polkit-1/actions/io.github.mbejutactico.loropad.policy
     # los de PadLab (el nombre anterior), si quedaron
     /etc/udev/hwdb.d/61-padlab-calibration.hwdb /etc/udev/rules.d/61-padlab-hide-*.rules
     /etc/udev/rules.d/61-padlab-uinput.rules /etc/modules-load.d/padlab-uinput.conf
     /usr/local/libexec/padlab-helper /usr/share/polkit-1/actions/io.github.mbejutactico.padlab.policy)
EXIST=()
for f in "${SYS[@]}"; do [[ -e "$f" ]] && EXIST+=("$f"); done
if [[ ${#EXIST[@]} -gt 0 ]]; then
  echo
  echo "LoroPad dejó estos ajustes del sistema (calibraciones, dispositivos ocultados, permiso de mandos virtuales,"
  echo "ayudante sin contraseña):"
  printf '   %s\n' "${EXIST[@]}"
  read -rp "¿Quitarlos también? Los mandos volverán a sus valores de fábrica [s/N]: " r
  if [[ "$r" =~ ^[sSyY]$ ]]; then
    if as_root /bin/sh -c "rm -f $(printf '%q ' "${EXIST[@]}") && systemd-hwdb update && udevadm control --reload-rules && udevadm trigger --subsystem-match=input --action=change"; then
      info "Ajustes del sistema quitados. Reconecta los mandos para volver a los valores de fábrica."
    else
      warn "No se pudieron quitar (hacía falta tu contraseña). Puedes borrarlos después con sudo rm."
    fi
  else
    info "Se mantienen; puedes borrarlos después con sudo rm."
  fi
fi
