# Avisos de terceros · Third-party notices

LoroPad (`loropad.py`, `loropad-helper`, scripts) se distribuye bajo la licencia [MIT](../LICENSE).

Con `install.sh` o ejecutando desde el código, LoroPad usa las bibliotecas instaladas en el sistema o en un venv. Su código no incluye código de terceros.

El **AppImage** sí incluye componentes de terceros sin modificar. Sus textos de licencia (y la lista de componentes SBOM de Qt/PySide6) van dentro del AppImage, en `usr/share/licenses/`; los textos de la LGPL-3.0 y GPL-3.0 también están en [`LICENSES/`](../LICENSES/) de este repositorio; para verlos: `./LoroPad-*.AppImage --appimage-extract` y abrir `squashfs-root/usr/share/licenses/`.

| Componente | Licencia | Código fuente |
|---|---|---|
| Qt 6 (vía PySide6-Essentials) | LGPL-3.0 | https://download.qt.io/official_releases/qt/ |
| PySide6 / Shiboken6 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| python-evdev | BSD-3-Clause | https://github.com/gvalkov/python-evdev |
| CPython (python-build-standalone) | PSF-2.0, más las licencias de las bibliotecas que incluye (OpenSSL, zlib, libffi, SQLite, XZ, bzip2, libedit…) | https://github.com/astral-sh/python-build-standalone · https://github.com/python/cpython |
| Tiempo de ejecución del AppImage (appimagetool) | MIT | https://github.com/AppImage/type2-runtime |

**Sobre la LGPL (Qt / PySide6):** las bibliotecas de Qt van como bibliotecas compartidas (`.so`) sin modificar. Puedes reemplazarlas por otra versión compatible: extrae el AppImage (`--appimage-extract`), cambia los archivos en `squashfs-root/usr/lib/python3.*/site-packages/PySide6/` y ejecuta `squashfs-root/AppRun`. Si prefieres no usar las incluidas, instala LoroPad con `install.sh`, que usa las de tu sistema.
