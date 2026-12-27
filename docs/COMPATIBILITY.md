# Compatibilidad de mandos · Controller compatibility

La lista de mandos probados está en el [README](../README.md#-mandos-probados--tested-controllers). Para agregar uno, usa la plantilla [Reporte de mando](https://github.com/Mbejutactico/loropad-linux/issues/new?template=02-mando.yml).

## Notas por tipo de mando

**Mandos tipo Xbox con el driver `xpad` / `xpadneo`** (8BitDo en modo X-input, Xbox por cable…). El kernel envía X e Y según la **letra** y no según la posición. LoroPad lo tiene en cuenta (`LETTER_ORDER_DRIVERS`).

**Mandos tipo Xbox por Bluetooth con botones "en orden"** (GuliKit XW, Xbox con firmware viejo). Llegan por el driver HID genérico con los botones numerados en orden: X = `BTN_C`, LB = `BTN_WEST`, RB = `BTN_Z`, Vista/Menú = `BTN_TL`/`BTN_TR`, L3/R3 = `BTN_TL2`/`BTN_TR2`, Xbox = `KEY_MENU`. Gatillos en `ABS_Z`/`ABS_RZ` (0–1023). LoroPad los reconoce porque tienen `BTN_C` y `BTN_Z` pero no `BTN_THUMBL`. Si algún modelo difiere, **Asignar botones** lo corrige. (#1)

**Mandos con el formato de Android** (GameSir T4n Lite / Nova Lite `3537:1041`, 8BitDo en modo D-input, Xbox por Bluetooth sin `xpadneo`, Stadia, Luna…). Llegan por el driver HID genérico, con los gatillos en `ABS_BRAKE`/`ABS_GAS` y el stick derecho en `ABS_Z`/`ABS_RZ`. También mandan X e Y según la **letra** (X = `BTN_X`/`BTN_NORTH`, Y = `BTN_Y`/`BTN_WEST`). LoroPad los reconoce por esos ejes desde la 0.3.2; antes mostraba X e Y al revés, también en el mando Xbox virtual.
- **GameSir con receptor USB:** manteniendo *View + Menu* cambia entre el modo Android (`3537:1041`, «Zikway HID gamepad», sin vibración en Linux) y el modo Xbox (`3537:1040`, driver `xpad`). Por el receptor no se informa la batería.

**GuliKit (KingKong 2 Pro, etc.).**
- En modo PC/Xbox envían cada botón según su letra; la distribución física es tipo Nintendo (X arriba, Y izquierda, A derecha, B abajo). LoroPad usa el dibujo tipo Nintendo con los nombres *A B X Y + L, R, ZL, ZR*, cada letra en su lugar.
- El KingKong 2 Pro por Bluetooth se anuncia como **«GuliKit Controller XW»** con VID:PID de Microsoft (`045E:02E0`). El sistema no informa ningún otro dato del modelo, así que se puede renombrar en *Información → Cambiar nombre…* (se guarda por MAC). (#2)
- El KingKong 2 Pro viene con los botones como en Nintendo, y también se vende con repuestos para ponerlos como en Xbox. El mando no dice cómo está: LoroPad lo pregunta una vez (*¿Dónde está la A?*) y lo recuerda para ese mando, en modo Xbox y en modo Switch.
- Por cable o con receptor, el GuliKit se presenta como «Microsoft X-Box 360 pad» y se dibuja como un Xbox. Si no coincide, se elige en *Estilo*.
- Calibración interna: mantener **L + R + A + ←** 2 segundos hasta que vibre.
- **Batería:** en modo Xbox no se puede leer. Por cable, el driver `xpad` no la lee. Por Bluetooth (con `xpadneo`), el KingKong 2 Pro dice que tiene batería, pero no manda el reporte con la carga, ni solo ni cuando se le pide, y tampoco se la informa a BlueZ. En modo Switch (`hid-nintendo`, por Bluetooth, se presenta como «Pro Controller») informa un nivel aproximado, de cinco escalones: comprobado con un KingKong 2 Pro. Ahí los gatillos son botones, sin recorrido.

**Mandos Nintendo con `hid-nintendo`** (Pro Controller, Joy-Con). El kernel ya los ordena por posición; los nombres por defecto son los de Nintendo (B abajo, A a la derecha).

**Sensores de movimiento y touchpad.** Mandos como DualSense o Pro Controller crean varios dispositivos (mando, sensores, touchpad). La calibración permanente solo se aplica al que tiene botones de mando: la regla de hwdb compara también un código de botón, no solo el VID:PID.

**Dispositivos que no son mandos.** Algunos controladores de luces RGB de placas madre (por ejemplo, ASRock) se registran como joystick, y los juegos los toman como "mando 1". Se ocultan desde *Diagnóstico*.

## Bluetooth

La batería se lee del kernel (`/sys/class/power_supply`). Si no está ahí, LoroPad se la pregunta a BlueZ (`org.bluez.Battery1`), porque algunos mandos solo la informan por ese lado. No hace falta permiso de administrador.

Cuando se corta el enlace, el kernel tarda unos **10 segundos** en dar el mando por desconectado. Mientras tanto no llegan datos y el juego mantiene la última entrada. Después LoroPad suelta todos los botones del mando virtual, y si el mando vuelve, el mismo mando virtual sigue funcionando.

## Juegos

- Muchos juegos de Windows (Proton/Wine) solo aceptan XInput: el **mando Xbox virtual** lo resuelve.
- Algunos juegos de Steam (probados: Hollow Knight: Silksong, Blasphemous) necesitan **Steam Input** activado para ese juego. No depende de LoroPad: en *Propiedades → Mando* elige "Activar Steam Input".
- El mando virtual también funciona en Lutris, Heroic, Bottles, Faugus, umu-launcher y emuladores. Si un juego ve dos mandos, activa *Ocultar el mando real*.
