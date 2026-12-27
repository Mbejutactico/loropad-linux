# Cómo publicar una versión

Los releases los crea GitHub Actions (`.github/workflows/release.yml`) al subir una etiqueta. No se sube nada compilado a mano.

1. Cambiar `APP_VERSION` en `loropad.py` (por ejemplo `0.3.1`).
2. Escribir las notas en `docs/releases/v0.3.1.md` (opcional; si no existe, el release sale solo con la sección de descargas y hashes).
3. Subir a `master` y esperar que **CI** quede en verde.
4. Crear y subir la etiqueta:

   ```bash
   git tag -a v0.3.1 -m "LoroPad 0.3.1"
   git push origin v0.3.1
   ```

El flujo comprueba que la etiqueta apunte a un commit de `master` y que coincida con `APP_VERSION`. Si algo no coincide, se detiene sin publicar. Después arma el AppImage, el paquete de código y el `PKGBUILD` para AUR (con el SHA-256 del paquete de código), prueba que el AppImage abra, calcula los SHA-256, firma la atestación y crea el release.

Si un release falla: corregir en `master`, borrar la etiqueta (`git tag -d v0.3.1 && git push origin :refs/tags/v0.3.1`) y volver a crearla.

## Regla: el orden de los botones se respeta

Una actualización no puede cambiar la posición de los botones de un mando que ya andaba bien, ni perder lo que eligió el usuario (*Estilo*, *Nombres*, *Asignar botones*). La tabla `BOTONES` de `tests/test_perfiles.py` tiene la posición de cada botón en cada tipo de mando conocido: si un cambio la rompe, el CI queda en rojo y no se publica. Al agregar soporte para un mando nuevo, se agrega su fila.

## Publicar en AUR

El release trae un `PKGBUILD` listo (versión y SHA-256 completados). El CI ya lo prueba en cada cambio: arma el paquete con `makepkg` en Arch, lo instala y lo abre.

La primera vez: crea una cuenta en [aur.archlinux.org](https://aur.archlinux.org), agrega tu clave SSH pública en *My Account* y luego:

```bash
git clone ssh://aur@aur.archlinux.org/loropad.git ~/aur-loropad   # vacío la primera vez
```

En cada versión (ejemplo con la 0.3.1):

```bash
cd ~/aur-loropad
gh release download v0.3.1 --repo Mbejutactico/loropad-linux --pattern PKGBUILD --clobber
makepkg --verifysource            # baja el código y comprueba el SHA-256
makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD .SRCINFO
git commit -m "loropad 0.3.1"
git push
```
