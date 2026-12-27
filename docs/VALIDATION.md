# Validación de rendimiento · Performance validation

## Mediciones

| Medición | Resultado | Equipo |
|---|---|---|
| Memoria (RSS / PSS) con la ventana abierta | ≈ 157 MiB / ≈ 93 MiB | Ryzen 7 7800X3D, Arch, 0.2.5 (#2) |
| CPU en reposo | 0,4 % de un núcleo | Ídem |
| CPU usando la interfaz (cambiando de pestaña, mando en uso) | ≈ 13 % de un núcleo, sin fugas al navegar | Ídem |
| Prueba de resistencia: 1,5 millones de reportes del mando con el mando virtual activo | 0 errores, sin crecimiento de memoria | Simulación (0.2.5) |
| CPU de LoroPad con un mando a 250 Hz, ventana **oculta** (jugando con LoroPad junto al reloj) | 0.3.0: ≈ 6,5 % de un núcleo · **0.3.1: ≈ 0 %** (no dibuja) | Simulación (0.3.1) |
| Ídem, ventana abierta en **Prueba** (dibujando 60 veces por segundo) | 0.3.0: ≈ 7 % · **0.3.1: ≈ 1,3 %** | Ídem |
| Ícono vacío en la barra de tareas de Plasma | Reproducido: pasa si el panel lee el ícono a medio copiar. El instalador de la **0.3.2** lo arregla con la app abierta | KDE Frameworks 6.24 (Plasma 6.6) y 6.30, KWin Wayland (0.3.2) |
| Batería con la ventana minimizada o cerrada | Se ve en el ícono junto al reloj y en el título; un clic en el ícono abre la ventana minimizada, y minimizada no dibuja | Plasma con KDE Frameworks 6.30, KWin Wayland, mando de mentira (0.3.2) |
| Batería informada solo a BlueZ | Se lee bien con `busctl` real y un BlueZ de mentira (0.3.2). Falta probarlo con un mando real | Simulación (0.3.2) |

La memoria es la típica de una app con PySide6 / Qt 6: casi todo son las bibliotecas de Qt.

**Desde la 0.3.1** la pestaña Prueba se dibuja solo cuando alguien la ve: con la ventana oculta, minimizada o en otra pestaña no se dibuja nada (hasta la 0.3.0 se seguía dibujando 60 veces por segundo mientras el mando se usaba). El mando virtual, la calibración, los perfiles y Zeus no dependen del dibujo: reciben cada reporte del mando al instante. Además, los botones solo cambian de estilo cuando cambian, y la frecuencia de reporte se calcula con el último segundo y no con los 2000 reportes guardados. Las mediciones «simulación (0.3.1)» usan un mando de mentira a 250 Hz, descontando lo que gasta la simulación.

## Cómo medir

```bash
pid=$(pgrep -f loropad.py | head -1)        # con el AppImage: pgrep -f LoroPad
grep -E 'VmRSS' /proc/$pid/status
grep -E '^Pss:' /proc/$pid/smaps_rollup
top -b -d 1 -n 30 -p $pid | awk '/loropad|python/ {print $9}'   # % de CPU, 30 segundos
```

Para comprobar fugas, medir RSS al abrir, navegar unos minutos por las pestañas con el mando en uso y medir de nuevo. Debería estabilizarse.
