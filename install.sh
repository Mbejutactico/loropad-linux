#!/usr/bin/env bash
# Instalador de LoroPad (antes PadLab) — prueba, calibración y diagnóstico de mandos para Linux.
# Si tenías PadLab, pasa tu configuración y tus ajustes del sistema a LoroPad y quita PadLab.
# Uso:  bash install.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DATA_DIR="$HOME/.local/share/loropad"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

info()  { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
aviso() { printf '\033[1;33mAVISO:\033[0m %s\n' "$*"; }
error() { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] && error "No ejecutes el instalador con sudo; se instala para tu usuario."
[[ -f "$REPO_DIR/loropad.py" ]] || error "No encuentro loropad.py junto a install.sh."
command -v python3 >/dev/null || [[ -x /usr/bin/python3 ]] || error "Falta python3."

# Se prefiere el Python del sistema (donde el gestor de paquetes instala PySide6 y evdev), aunque haya
# otro python3 antes en el PATH (pyenv, conda, el de un agente…).
pick_python() {
  local c
  for c in /usr/bin/python3 "$(command -v python3 2>/dev/null)"; do
    [[ -x "$c" ]] && "$c" -c "import PySide6.QtWidgets, PySide6.QtNetwork, evdev" 2>/dev/null && { echo "$c"; return 0; }
  done
  return 1
}
deps_ok() { pick_python >/dev/null; }

if ! deps_ok; then
  info "Instalando dependencias (PySide6 y python-evdev)..."
  if   command -v pacman  >/dev/null; then sudo pacman -S --needed --noconfirm pyside6 qt6-svg python-evdev || true
  elif command -v apt-get >/dev/null; then sudo apt-get install -y python3-evdev python3-pyside6.qtwidgets \
                                             python3-pyside6.qtgui python3-pyside6.qtcore python3-pyside6.qtnetwork || true
       # el lector de SVG (el ícono de la app) cambia de nombre según la versión de la distro
       sudo apt-get install -y qt6-svg-plugins || sudo apt-get install -y libqt6svg6 || true
  elif command -v dnf     >/dev/null; then sudo dnf install -y python3-pyside6 python3-evdev || true
  elif command -v zypper  >/dev/null; then sudo zypper --non-interactive install python3-pyside6 python3-evdev || true
  fi
fi

PYTHON="$(pick_python || true)"
if deps_ok && [[ -d "$DATA_DIR/venv" ]]; then
  info "Las dependencias ya están en el sistema; borro el entorno aparte que ya no hace falta."
  rm -rf "$DATA_DIR/venv"
fi
if ! deps_ok; then
  aviso "Tu distribución no trae los paquetes necesarios; los instalo en un entorno aparte (puede tardar)."
  BASE_PY=/usr/bin/python3; [[ -x $BASE_PY ]] || BASE_PY="$(command -v python3)"
  "$BASE_PY" -m venv "$DATA_DIR/venv" || error "No pude crear el entorno de Python (instala python3-venv)."
  "$DATA_DIR/venv/bin/pip" install --upgrade pip >/dev/null
  "$DATA_DIR/venv/bin/pip" install PySide6-Essentials evdev \
    || error "No pude instalar PySide6/evdev. Para evdev hace falta gcc y los headers del kernel."
  PYTHON="$DATA_DIR/venv/bin/python"
fi

# ---- PadLab (el nombre anterior): cerrarlo para que devuelva el mando que tuviera oculto a los juegos
OLD_DATA="$HOME/.local/share/padlab"
if pkill -TERM -f "padlab/padlab.py" 2>/dev/null; then
  info "Cerrando PadLab..."
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "padlab/padlab.py" >/dev/null || break; sleep 0.3; done
  pkill -KILL -f "padlab/padlab.py" 2>/dev/null || true
fi

mkdir -p "$DATA_DIR" "$BIN_DIR" "$APP_DIR" "$ICON_DIR"
install -m 644 "$REPO_DIR/loropad.py" "$DATA_DIR/loropad.py"
install -m 644 "$REPO_DIR/zeus.jpg" "$DATA_DIR/zeus.jpg"
# Primero completo con otro nombre y después en su lugar, de una vez: si Plasma lee el ícono a medio copiar,
# se guarda «nada» y la barra de tareas muestra un cuadro vacío hasta que se reinicia el panel
install -m 644 "$REPO_DIR/loropad.svg" "$ICON_DIR/.loropad.svg.nuevo"
mv -f "$ICON_DIR/.loropad.svg.nuevo" "$ICON_DIR/loropad.svg"
install -m 644 "$REPO_DIR/loropad.svg" "$DATA_DIR/loropad.svg"
# Ayudante y regla opcionales (solo se instalan en el sistema si lo activas en Ajustes → Contraseña)
for f in loropad-helper io.github.mbejutactico.loropad.policy; do
  [[ -f "$REPO_DIR/$f" ]] && install -m 644 "$REPO_DIR/$f" "$DATA_DIR/$f"
done
if [[ -x /usr/local/libexec/loropad-helper ]] && ! cmp -s "$REPO_DIR/loropad-helper" /usr/local/libexec/loropad-helper; then
  aviso "El ayudante sin contraseña es de una versión anterior: actualízalo en LoroPad → Ajustes → Contraseña."
fi

cat > "$BIN_DIR/loropad" <<EOF
#!/bin/sh
exec "$PYTHON" "$DATA_DIR/loropad.py" "\$@"
EOF
chmod +x "$BIN_DIR/loropad"

cat > "$APP_DIR/loropad.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=LoroPad
GenericName=Prueba de mandos
Comment=Probar, calibrar y diagnosticar mandos de juego
Exec=$BIN_DIR/loropad
Icon=loropad
Terminal=false
Categories=Game;Utility;Settings;HardwareSettings;
Keywords=gamepad;joystick;mando;control;controller;xbox;playstation;dualsense;nintendo;calibrar;
StartupWMClass=loropad
EOF

# ---- De PadLab a LoroPad: configuración (calibraciones, nombres, ajustes) y ajustes del sistema
if [[ -d "${XDG_CONFIG_HOME:-$HOME/.config}/padlab" || -d "$OLD_DATA" || -e /usr/local/libexec/padlab-helper ]] \
   || compgen -G "/etc/udev/hwdb.d/61-padlab-*" >/dev/null || compgen -G "/etc/udev/rules.d/61-padlab-*" >/dev/null \
   || [[ -e /etc/modules-load.d/padlab-uinput.conf ]]; then
  info "PadLab ahora se llama LoroPad: paso tu configuración y quito PadLab."
  "$PYTHON" "$DATA_DIR/loropad.py" --migrar-padlab \
    || aviso "Algunos ajustes del sistema de PadLab quedaron; LoroPad te lo vuelve a ofrecer al abrirlo."
  rm -f "$BIN_DIR/padlab" "$APP_DIR/padlab.desktop" "$ICON_DIR/padlab.svg"
  rm -rf "$OLD_DATA"
fi

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
command -v kbuildsycoca5 >/dev/null && kbuildsycoca5 >/dev/null 2>&1 || true
# Que Plasma olvide los íconos que tenía en memoria: arregla el cuadro vacío de una versión anterior
if command -v gdbus >/dev/null; then
  gdbus emit --session --object-path /KIconLoader --signal org.kde.KIconLoader.iconChanged 0 >/dev/null 2>&1 || true
elif command -v dbus-send >/dev/null; then
  dbus-send --session --type=signal /KIconLoader org.kde.KIconLoader.iconChanged int32:0 >/dev/null 2>&1 || true
fi
command -v pkexec >/dev/null || aviso "Falta pkexec (polkit): podrás probar mandos, pero no guardar cambios permanentes."

echo
info "Listo. Busca \"LoroPad\" en el menú de aplicaciones, o ejecuta: loropad"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) aviso "$BIN_DIR no está en tu PATH (bash/zsh: export PATH=\"\$HOME/.local/bin:\$PATH\" · fish: fish_add_path ~/.local/bin)" ;;
esac
