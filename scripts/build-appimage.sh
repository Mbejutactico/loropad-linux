#!/usr/bin/env bash
# Arma PadLab-<versión>-x86_64.AppImage: Python portable + PySide6 + evdev + PadLab, en un solo archivo.
# Lo usa el flujo de GitHub Actions (release.yml); también sirve a mano.
#
# Uso: scripts/build-appimage.sh <python-install_only.tar.gz> <appimagetool> [carpeta-salida]
#   python: un "install_only" de https://github.com/astral-sh/python-build-standalone (relocalizable)
#   appimagetool: https://github.com/AppImage/appimagetool
set -euo pipefail

PY_TARBALL="$(readlink -f "$1")"
APPIMAGETOOL="$(readlink -f "$2")"
OUT="$(readlink -m "${3:-dist}")"
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' "$REPO/padlab.py")"
[[ -n "$VERSION" ]] || { echo "No encuentro APP_VERSION en padlab.py" >&2; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/PadLab.AppDir"
mkdir -p "$APPDIR/usr" "$APPDIR/opt/padlab" "$OUT"

echo "==> Python portable"
tar -xzf "$PY_TARBALL" -C "$WORK"
cp -a "$WORK/python/." "$APPDIR/usr/"
PY="$APPDIR/usr/bin/python3"
"$PY" --version

echo "==> PySide6 y evdev"
# evdev se compila (no hay ruedas precompiladas): hace falta gcc y los headers del kernel
"$PY" -m pip install --no-cache-dir --disable-pip-version-check -r "$REPO/scripts/appimage-requirements.txt"
"$PY" -c "import PySide6.QtWidgets, PySide6.QtNetwork, evdev; print('PySide6', PySide6.__version__, '| evdev OK')"

echo "==> PadLab $VERSION"
install -m 644 "$REPO/padlab.py" "$REPO/padlab.svg" "$REPO/padlab-helper" \
        "$REPO/io.github.mbejutactico.padlab.policy" "$APPDIR/opt/padlab/"
install -m 644 "$REPO/padlab.svg" "$APPDIR/padlab.svg"
ln -s padlab.svg "$APPDIR/.DirIcon"
cat > "$APPDIR/padlab.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=PadLab
GenericName=Gamepad tester
Comment=Test, calibrate and diagnose game controllers
Comment[es]=Probar, calibrar y diagnosticar mandos de juego
Exec=padlab
Icon=padlab
Terminal=false
Categories=Utility;
Keywords=gamepad;joystick;controller;mando;xbox;playstation;nintendo;
StartupWMClass=padlab
X-AppImage-Version=$VERSION
DESKTOP
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
# Arranca PadLab con el Python que viene adentro, sin mezclar paquetes del sistema ni del usuario
HERE="$(dirname "$(readlink -f "$0")")"
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1
exec "$HERE/usr/bin/python3" -s "$HERE/opt/padlab/padlab.py" "$@"
APPRUN
chmod 755 "$APPDIR/AppRun"

echo "==> Licencias de terceros"
LIC="$APPDIR/usr/share/licenses"
mkdir -p "$LIC/python" "$LIC/padlab"
install -m 644 "$REPO/LICENSE" "$LIC/padlab/LICENSE"
install -m 644 "$REPO/docs/THIRD-PARTY-NOTICES.md" "$LIC/THIRD-PARTY-NOTICES.md"
mkdir -p "$LIC/qt-pyside6"                  # las ruedas de PySide6 no traen el texto de la LGPL
install -m 644 "$REPO"/LICENSES/*.txt "$LIC/qt-pyside6/"
find "$APPDIR/usr/lib" -maxdepth 2 -name "LICENSE.txt" -path "*python3.*" -exec install -m 644 {} "$LIC/python/" \; 2>/dev/null || true
for info in "$APPDIR"/usr/lib/python3.*/site-packages/*.dist-info; do
  pkg="$(basename "$info" .dist-info)"
  files="$(find "$info" -type f \( -iname "LICEN[CS]E*" -o -iname "COPYING*" -o -iname "NOTICE*" -o -path "*/sboms/*" \))"
  [[ -n "$files" ]] || continue
  mkdir -p "$LIC/$pkg"
  while IFS= read -r f; do install -m 644 "$f" "$LIC/$pkg/"; done <<< "$files"
done
ls "$LIC"

echo "==> Limpieza (achica el AppImage)"
find "$APPDIR/usr" -depth -type d \( -name __pycache__ -o -name test -o -name tests -o -name idle_test \) \
     -exec rm -rf {} + 2>/dev/null || true
rm -rf "$APPDIR/usr/lib/python3."*/ensurepip "$APPDIR/usr/lib/python3."*/idlelib \
       "$APPDIR/usr/lib/python3."*/tkinter "$APPDIR/usr/lib/"libtcl* "$APPDIR/usr/lib/"libtk* 2>/dev/null || true

echo "==> AppImage"
TARGET="$OUT/PadLab-$VERSION-x86_64.AppImage"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$APPIMAGETOOL" --no-appstream "$APPDIR" "$TARGET"
chmod 755 "$TARGET"
ls -la "$TARGET"
