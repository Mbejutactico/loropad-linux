# Cómo publicar una versión

Los releases los crea GitHub Actions (`.github/workflows/release.yml`) al subir una etiqueta. No se sube nada compilado a mano.

1. Cambiar `APP_VERSION` en `padlab.py` (por ejemplo `0.2.7`).
2. Escribir las notas en `docs/releases/v0.2.7.md` (opcional; si no existe, el release sale solo con la sección de descargas y hashes).
3. Subir a `master` y esperar que **CI** quede en verde.
4. Crear y subir la etiqueta:

   ```bash
   git tag -a v0.2.7 -m "PadLab 0.2.7"
   git push origin v0.2.7
   ```

El flujo comprueba que la etiqueta apunte a un commit de `master` y que coincida con `APP_VERSION`. Si algo no coincide, se detiene sin publicar. Después arma el AppImage y el paquete de código, prueba que el AppImage abra, calcula los SHA-256, firma la atestación y crea el release.

Si un release falla: corregir en `master`, borrar la etiqueta (`git tag -d v0.2.7 && git push origin :refs/tags/v0.2.7`) y volver a crearla.
