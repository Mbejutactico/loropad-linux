# Validación de rendimiento · Performance validation

## Mediciones

| Medición | Resultado | Equipo |
|---|---|---|
| Memoria (RSS / PSS) con la ventana abierta | ≈ 157 MiB / ≈ 93 MiB | Ryzen 7 7800X3D, Arch, 0.2.5 (#2) |
| CPU en reposo | 0,4 % de un núcleo | Ídem |
| CPU usando la interfaz (cambiando de pestaña, mando en uso) | ≈ 13 % de un núcleo, sin fugas al navegar | Ídem |
| Prueba de resistencia: 1,5 millones de reportes del mando con el mando virtual activo | 0 errores, sin crecimiento de memoria | Simulación (0.2.5) |

La memoria es la típica de una app con PySide6 / Qt 6: casi todo son las bibliotecas de Qt. En la bandeja, con la ventana cerrada, no se dibuja nada y el uso de CPU es mínimo.

## Cómo medir

```bash
pid=$(pgrep -f loropad.py | head -1)        # con el AppImage: pgrep -f LoroPad
grep -E 'VmRSS' /proc/$pid/status
grep -E '^Pss:' /proc/$pid/smaps_rollup
top -b -d 1 -n 30 -p $pid | awk '/loropad|python/ {print $9}'   # % de CPU, 30 segundos
```

Para comprobar fugas, medir RSS al abrir, navegar unos minutos por las pestañas con el mando en uso y medir de nuevo. Debería estabilizarse.
