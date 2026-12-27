# Ejecutar y compilar LoroPad · Building

## Ejecutar desde el código

LoroPad es un solo archivo de Python (`loropad.py`) que usa **PySide6** (Qt 6) y **python-evdev**.

| Distro | Dependencias |
|---|---|
| Arch, CachyOS, Manjaro | `sudo pacman -S pyside6 qt6-svg python-evdev` |
| Fedora | `sudo dnf install python3-pyside6 python3-evdev` |
| openSUSE | `sudo zypper install python3-pyside6 python3-evdev` |
| Ubuntu, Debian, Mint | Si la distro no trae PySide6: `python3 -m venv .venv && .venv/bin/pip install PySide6-Essentials evdev` (es lo que hace `install.sh`) |

```bash
git clone https://github.com/Mbejutactico/loropad-linux.git
cd loropad-linux
python3 loropad.py            # o .venv/bin/python loropad.py
python3 loropad.py --version
python3 loropad.py --tray     # arranca directo en la bandeja
```

Para instalarlo con menú de aplicaciones, permisos de `/dev/uinput` y la opción sin contraseña, usa `bash install.sh`.

## Pruebas

```bash
pip install pytest pyflakes            # o: sudo pacman -S python-pytest python-pyflakes
python -m pytest tests/                # funciones sin pantalla ni mando
python -m pyflakes loropad.py loropad-helper tests/*.py
shellcheck -S warning install.sh uninstall.sh scripts/build-appimage.sh tests/smoke.sh
tests/smoke.sh                         # arranca sin pantalla y comprueba que no se cae
sudo python3 tests/helper_root.py      # seguridad del ayudante (crea dispositivos de prueba)
```

GitHub Actions ejecuta todo esto en cada cambio (`.github/workflows/ci.yml`), en dos entornos: con pip en un venv (Ubuntu 24.04) y con los paquetes del sistema (Arch Linux).

## AppImage

Lo arma GitHub Actions en cada release (`.github/workflows/release.yml`). Para armarlo a mano hace falta gcc y los headers del kernel (evdev se compila):

1. Descarga un Python portable `cpython-3.12.*-x86_64-unknown-linux-gnu-install_only.tar.gz` de [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases).
2. Descarga `appimagetool-x86_64.AppImage` de [appimagetool](https://github.com/AppImage/appimagetool/releases).
3. Ejecuta:

```bash
chmod +x appimagetool-x86_64.AppImage
scripts/build-appimage.sh cpython-*-install_only.tar.gz ./appimagetool-x86_64.AppImage dist
tests/smoke.sh dist/LoroPad-*-x86_64.AppImage
```

Publicar una versión: ver [RELEASING.md](RELEASING.md).
