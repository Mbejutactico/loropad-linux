#!/usr/bin/env bash
# Instalador de PadLab — prueba, calibración y diagnóstico de mandos para Linux.
# Uso:  bash install.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DATA_DIR="$HOME/.local/share/padlab"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

info()  { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
aviso() { printf '\033[1;33mAVISO:\033[0m %s\n' "$*"; }
error() { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] && error "No ejecutes el instalador con sudo; se instala para tu usuario."
[[ -f "$REPO_DIR/padlab.py" ]] || error "No encuentro padlab.py junto a install.sh."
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
  if   command -v pacman  >/dev/null; then sudo pacman -S --needed --noconfirm pyside6 python-evdev || true
  elif command -v apt-get >/dev/null; then sudo apt-get install -y python3-evdev python3-pyside6.qtwidgets \
                                             python3-pyside6.qtgui python3-pyside6.qtcore python3-pyside6.qtnetwork || true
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

mkdir -p "$DATA_DIR" "$BIN_DIR" "$APP_DIR" "$ICON_DIR"
install -m 644 "$REPO_DIR/padlab.py" "$DATA_DIR/padlab.py"
install -m 644 "$REPO_DIR/padlab.svg" "$ICON_DIR/padlab.svg"
install -m 644 "$REPO_DIR/padlab.svg" "$DATA_DIR/padlab.svg"
# Ayudante y regla opcionales (solo se instalan en el sistema si lo activas en Ajustes → Contraseña)
for f in padlab-helper io.github.mbejutactico.padlab.policy; do
  [[ -f "$REPO_DIR/$f" ]] && install -m 644 "$REPO_DIR/$f" "$DATA_DIR/$f"
done
if [[ -x /usr/local/libexec/padlab-helper ]] && ! cmp -s "$REPO_DIR/padlab-helper" /usr/local/libexec/padlab-helper; then
  aviso "El ayudante sin contraseña es de una versión anterior: actualízalo en PadLab → Ajustes → Contraseña."
fi

cat > "$BIN_DIR/padlab" <<EOF
#!/bin/sh
exec "$PYTHON" "$DATA_DIR/padlab.py" "\$@"
EOF
chmod +x "$BIN_DIR/padlab"

cat > "$APP_DIR/padlab.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=PadLab
GenericName=Prueba de mandos
Comment=Probar, calibrar y diagnosticar mandos de juego
Exec=$BIN_DIR/padlab
Icon=padlab
Terminal=false
Categories=Game;Utility;Settings;HardwareSettings;
Keywords=gamepad;joystick;mando;control;controller;xbox;playstation;dualsense;nintendo;calibrar;
StartupWMClass=padlab
EOF

update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
command -v kbuildsycoca5 >/dev/null && kbuildsycoca5 >/dev/null 2>&1 || true
command -v pkexec >/dev/null || aviso "Falta pkexec (polkit): podrás probar mandos, pero no guardar cambios permanentes."

echo
info "Listo. Busca \"PadLab\" en el menú de aplicaciones, o ejecuta: padlab"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) aviso "$BIN_DIR no está en tu PATH (bash/zsh: export PATH=\"\$HOME/.local/bin:\$PATH\" · fish: fish_add_path ~/.local/bin)" ;;
esac
