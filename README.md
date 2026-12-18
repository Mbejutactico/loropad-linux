# PadLab

[![CI](https://github.com/Mbejutactico/padlab-linux/actions/workflows/ci.yml/badge.svg)](https://github.com/Mbejutactico/padlab-linux/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/Mbejutactico/padlab-linux)](https://github.com/Mbejutactico/padlab-linux/releases/latest)

**[Español](#español) · [English](#english)**

Probar, calibrar y diagnosticar mandos de juego en Linux: **genéricos, PlayStation, Xbox, Nintendo** y cualquier mando que reconozca el kernel.

> Proyecto **no oficial**. No está afiliado a Sony, Microsoft ni Nintendo; sus nombres y marcas pertenecen a sus dueños y se usan solo para identificar mandos compatibles.
>
> **Unofficial** project, not affiliated with Sony, Microsoft or Nintendo. Their names and trademarks belong to their owners and are used only to identify compatible controllers.

![PadLab — prueba del mando](screenshots/prueba.png)

### 🍷 Compatible con Proton / Wine · Proton / Wine compatible

El **mando Xbox virtual** de PadLab funciona en juegos que corren con **Proton o Wine**, incluidos los que **no reconocen tu mando** porque solo aceptan mandos de Xbox (XInput).
PadLab's **virtual Xbox controller** works in games running on **Proton or Wine**, including games that **don't recognize your controller** because they only accept Xbox pads (XInput).

| Dónde juegas · Where you play | ¿Funciona? · Works? |
|---|---|
| Steam con Proton (también juegos agregados como "no de Steam") · Steam with Proton (incl. non-Steam games) | ✅ |
| Launchers con Proton o Wine: Lutris, Heroic, Bottles, Faugus, umu-launcher y cualquier otro que use Proton o Wine · Proton/Wine launchers: Lutris, Heroic, Bottles, Faugus, umu-launcher and any other launcher that uses Proton or Wine | ✅ |
| Emuladores y juegos nativos de Linux · Emulators and native Linux games | ✅ |

> Activa el mando virtual **antes** de abrir el juego: muchos juegos solo buscan mandos al iniciar.
> Turn the virtual controller on **before** launching the game: many games only look for controllers at startup.

### 🎮 Mandos probados · Tested controllers

Probados con el **mando real** por usuarios de PadLab · Tested with the **real controller** by PadLab users:

| Mando · Controller | Conexión · Connection | Sistema · System | Versión · Version | Resultado · Result |
|---|---|---|---|---|
| 8BitDo Ultimate 2C Wired | Cable (xpad) | CachyOS · KDE Plasma | 0.2.5 | ✅ Prueba, mando Xbox virtual (Sekiro, juegos de Steam y fuera de Steam), opción sin contraseña · Test, virtual Xbox controller, password-free mode |
| GuliKit Controller XW (KingKong 2 Pro) | Bluetooth | Arch Linux · KDE Plasma (Wayland) | 0.2.4 | ✅ Orden de botones por Bluetooth, mando Xbox virtual (Elden Ring), idioma, desinstalación · Bluetooth button order, virtual Xbox controller, language switch, uninstall |

Probados **solo con mandos simulados** (los códigos que usa el kernel), sin el aparato real todavía · Tested **only with simulated controllers** (the codes the kernel uses), not yet with the real device: DualSense (PlayStation 5), Nintendo Switch Pro Controller, mandos genéricos tipo DragonRise · generic DragonRise-style pads, mandos con paletas traseras · controllers with back paddles.

**¿Tu mando no funciona bien, o funciona y no está en la lista?** Abre un [reporte de mando](https://github.com/Mbejutactico/padlab-linux/issues/new?template=02-mando.yml): el formulario te dice qué datos copiar. · **Your controller doesn't work right, or works and isn't listed?** Open a [controller report](https://github.com/Mbejutactico/padlab-linux/issues/new?template=02-mando.yml): the form tells you what to copy.

<details>
<summary><b>Más capturas / More screenshots</b></summary>

| Mando Xbox virtual | Calibración |
|---|---|
| ![Mando Xbox virtual](screenshots/xbox-virtual.png) | ![Calibración](screenshots/calibracion.png) |
| **Diagnóstico** | **Información** |
| ![Diagnóstico](screenshots/diagnostico.png) | ![Información](screenshots/informacion.png) |
| **Ajustes** | |
| ![Ajustes](screenshots/ajustes.png) | |

</details>

---

## Español

### Funciones

**🎮 Prueba**
- Dibujo del mando que reacciona en vivo: botones, cruceta, sticks (con su clic) y gatillos con porcentaje
- **Cuatro diseños** según el mando detectado, con la distribución de cada tipo:
  - *Estilo PlayStation*: sticks simétricos, panel táctil, **✕ ○ □ △**
  - *Estilo Xbox*: sticks desplazados, botón guía arriba, **A B X Y**
  - *Estilo Nintendo*: **− +** redondos, botón de captura, **B A Y X**
  - *Clásico* para mandos genéricos
- **Mandos profesionales**: si el mando tiene paletas traseras o botones extra, aparece una **vista trasera** con las paletas (P1–P4, L4/L5/R4/R5, GL/GR según el estilo), los botones extra y el **perfil activo**. Las paletas se ven cuando el driver las informa con los códigos estándar de Linux 6.17+ (`BTN_GRIP*`); si el firmware las reasigna a otro botón, el sistema solo ve ese botón
- Muestra el nombre del mando conectado y deja elegir el **color del cuerpo** (oscuro, claro, rojo, azul, verde, morado)
- **Cinco acabados** para el dibujo: *Relieve* (3D con brillos y sombras), *Plano técnico* (estilo plano de ingeniería con líneas que brillan), *Retro* (carcasa crema con franja de color), *Translúcido* (carcasa de vidrio con el circuito a la vista) y *Plano*
- Los dibujos son diseños propios de PadLab: no reproducen ningún mando comercial
- Lista de todos los ejes con su valor en bruto y de todos los botones, incluso en mandos genéricos (modo D-input) con botones no estándar
- Prueba de **vibración**: motor fuerte, débil o ambos
- **Frecuencia de reporte** del mando (Hz)

**🎮➜🟢 Mando Xbox virtual**
- Convierte **cualquier mando** (genérico, PlayStation, Nintendo…) en un **mando de Xbox 360 virtual**, como hace Steam Input pero sin Steam
- Para juegos **fuera de Steam**: Wine/Proton, Lutris, Heroic, Bottles, emuladores y juegos nativos
- **Asistente para asignar botones** en mandos genéricos (modo D-input): presionas cada botón y listo
- Aplica la calibración y zona muerta de PadLab, y **reenvía la vibración** de los juegos a tu mando
- Puede **ocultar el mando real** a los juegos para que no vean dos mandos
- Funciona con **Proton y Wine**: Steam, Lutris, Heroic, Bottles, Faugus, umu-launcher y cualquier launcher que use Proton o Wine
- Si se **desconecta el cable**, el mando virtual **sigue activo** (con todo suelto y los sticks centrados) y vuelve a responder al reconectar, **sin reiniciar el juego**
- Mantén PadLab abierto mientras juegas. Los sensores de movimiento no se copian al mando virtual

**🎯 Calibración**
- Mide la **deriva** (drift) de los sticks en reposo y el ruido
- Mide el **recorrido** real de cada stick
- Recomienda una **zona muerta** y la muestra en el dibujo (círculo naranja)
- **Aplicar ahora** (hasta desconectar el mando) o **guardar permanente** (lo aplica el sistema cada vez que lo conectas)
- La aplica el kernel, así que la respetan los juegos nativos, Wine/Proton y emuladores

**ℹ️ Información**
- Modelo, fabricante, VID:PID, conexión (USB / Bluetooth), **driver** en uso y modo (X-input / D-input), nodos, vibración y **batería** (si el mando la informa)

**🌙 Segundo plano, idiomas y temas**
- Al cerrar la ventana, PadLab **sigue funcionando junto al reloj** (bandeja del sistema): clic para abrirlo, clic derecho para activar el mando virtual o **salir**
- Puede **iniciarse con la PC**, directo en segundo plano, y **activar el mando virtual automáticamente** al conectar un mando
- **Español e inglés** (detecta el idioma del sistema)
- Tema **claro**, **oscuro** o **como el escritorio**

**🩺 Diagnóstico**
- Detecta dispositivos que **se hacen pasar por mando** (por ejemplo, controladores de luces RGB de algunas placas madre) y que hacen que los juegos tomen el dispositivo equivocado como “mando 1”
- Los oculta a los juegos con un clic, sin afectar su función normal
- Avisa si no hay permisos para leer un mando

### Requisitos

- Linux con systemd (Arch/CachyOS/Manjaro, Ubuntu/Debian/Mint, Fedora, openSUSE…)
- Python 3, PySide6 y python-evdev: el instalador los instala solo
- `pkexec` (polkit) para los cambios permanentes; viene en casi todos los escritorios

### Instalación

**Opción 1: instalación normal** (recomendada; agrega PadLab al menú de aplicaciones)

```bash
git clone https://github.com/Mbejutactico/padlab-linux.git
cd padlab-linux
bash install.sh
```

Busca **PadLab** en el menú de aplicaciones o ejecuta `padlab`.

> Si tu terminal usa **fish**, ejecuta igual `bash install.sh`.

**Opción 2: AppImage portable** (un solo archivo, no instala nada ni necesita Python)

Descarga `PadLab-…-x86_64.AppImage` de la página de [Releases](https://github.com/Mbejutactico/padlab-linux/releases/latest), márcalo como ejecutable y ábrelo:

```bash
chmod +x PadLab-*-x86_64.AppImage
./PadLab-*-x86_64.AppImage
```

> Si no abre y dice algo de **FUSE**, instala `fuse2` (Arch/CachyOS: `sudo pacman -S fuse2`; Ubuntu/Debian: `sudo apt install libfuse2`) o ábrelo con `APPIMAGE_EXTRACT_AND_RUN=1 ./PadLab-*-x86_64.AppImage`.

### Verificar una descarga

Cada release lo arma **GitHub Actions** a partir del código de `master` —nunca se sube un archivo compilado en una PC personal— y publica el **SHA-256** de cada archivo y una **atestación firmada** que indica de qué commit salió. Para comprobarlo:

```bash
sha256sum -c SHA256SUMS --ignore-missing                                    # el archivo no se dañó ni se cambió
gh attestation verify PadLab-*-x86_64.AppImage --repo Mbejutactico/padlab-linux   # lo armó este repositorio
```

### Preguntas frecuentes

**Mi mando no aparece.** Mira la pestaña *Diagnóstico*. Si dice *Sin permiso*, agrega tu usuario al grupo `input` (`sudo usermod -aG input $USER`) y vuelve a iniciar sesión. Si no aparece en absoluto, el kernel no lo reconoce: prueba otro cable o modo (muchos mandos cambian de modo manteniendo un botón al conectarlos).

**Los botones no coinciden con mi mando.** Arriba hay dos opciones: **Estilo** cambia el dibujo (Xbox, PlayStation, Nintendo, genérico) y **Nombres** cambia cómo se llaman los botones (por ejemplo *A B X Y + L, R, ZL, ZR*). Los nombres se recuerdan para cada modelo de mando. Si un botón enciende otro, usa **Asignar botones**.

**Tengo un GuliKit (KingKong, etc.).** PadLab lo reconoce: usa el dibujo tipo Nintendo con cada letra donde está en el mando, y en *Calibración* te recuerda su calibración interna (mantener **L + R + A + ←** 2 segundos hasta que vibre).

**Por Bluetooth, mi mando tiene botones cambiados (por ejemplo, LB enciende la X).** Algunos mandos tipo Xbox (como el GuliKit XW o mandos Xbox con firmware viejo) envían los botones en otro orden por Bluetooth. PadLab lo reconoce y aplica esa distribución; si aun así algún botón no coincide, usa **Asignar botones**: la corrección se aplica a la prueba y al mando virtual, y se recuerda para ese modelo.

**Por Bluetooth, al desconectarse, el personaje sigue caminando unos segundos.** Cuando se corta el Bluetooth, el sistema tarda unos segundos (unos 10) en darse cuenta de que el mando ya no está; hasta entonces no llegan datos nuevos y el juego mantiene lo último que recibió. Apenas el sistema lo detecta, PadLab suelta todos los botones. Por cable no pasa.

**Un juego con Proton/Wine no reconoce mi mando.** Muchos juegos de Windows solo aceptan mandos de Xbox (XInput). Activa el **mando Xbox virtual** en PadLab y después abre el juego. Funciona igual en Steam con Proton y en launchers como Lutris, Heroic, Bottles o Faugus.

**¿El mando Xbox virtual funciona en Wine, Lutris o emuladores?** Sí: es un dispositivo real del sistema que se presenta como un mando de Xbox 360, el tipo de mando que todos reconocen. Si un emulador o juego sigue viendo tu mando original, activa *Ocultar el mando real*.

**¿Por qué pide mi contraseña?** La primera vez, para permitir crear mandos virtuales (`/dev/uinput`), y al activar el modo, para ocultar el mando real a los juegos. PadLab nunca se ejecuta como administrador: solo esos comandos puntuales.

**¿Puede dejar de pedirla cada vez?** Sí: *Ajustes → Contraseña → Ocultar y volver a mostrar el mando sin pedir la contraseña*. Instala un ayudante (`/usr/local/libexec/padlab-helper`) que **solo** puede ocultar o volver a mostrar **mandos de juego** —comprueba que el dispositivo sea un mando y nunca toca teclados, ratones ni otros archivos— y una regla de polkit que deja usarlo sin contraseña a quien está frente a la PC. Pide la contraseña una vez; al desmarcar la opción (o con `uninstall.sh`) se quita.

**`uninstall.sh` me pidió la contraseña aunque activé el modo sin contraseña.** El modo sin contraseña vale solo para quien está sentado frente a la PC, en su sesión. Si `uninstall.sh` se ejecuta desde otro lugar (por SSH, un agente de IA, un script sin sesión), polkit pide la contraseña una vez. Es lo esperado.

**Mi mando aparece con otro nombre (por ejemplo, un KingKong 2 Pro sale como «GuliKit Controller XW»).** Algunos mandos se anuncian con un nombre genérico, y el sistema no tiene otro dato del modelo. En *Información → Cambiar nombre…* puedes ponerle el que quieras. Si el mando informa su dirección Bluetooth o su número de serie, el nombre se guarda para ese mando; si no, para todos los de ese modelo.

**El ícono junto al reloj casi no se ve.** PadLab elige el color según el panel: claro si el panel es oscuro y oscuro si es claro. Si no acierta, elige *Monocromo claro* u *Monocromo oscuro* en *Ajustes → Ícono junto al reloj*.

**¿La calibración afecta a Steam?** No: Steam Input usa su propia configuración de mandos.

**¿Cómo deshago una calibración guardada?** Pestaña *Calibración → Restaurar valores originales* y reconecta el mando.

**¿Cómo deshago un dispositivo ocultado?** Borra su archivo en `/etc/udev/rules.d/61-padlab-hide-*.rules`.

> La calibración permanente se guarda por **modelo** de mando (VID:PID): si tienes dos mandos iguales, se aplica a ambos.

### Desinstalación

```bash
bash uninstall.sh
```

Te pregunta si también quieres quitar las calibraciones guardadas y los dispositivos ocultados.

---

## English

**PadLab** lets you test, calibrate and troubleshoot game controllers on Linux — generic, PlayStation, Xbox, Nintendo and anything the kernel recognizes. *Interface in English and Spanish (follows your system language).*

- **Test:** live controller drawing (buttons, d-pad, sticks, analog triggers) with five finishes (raised 3D, blueprint, retro, translucent, flat) and six colors, raw axes and buttons list, rumble test, report rate
- **Calibrate:** measure stick drift and range, set dead zones, apply for the session or permanently (via udev hwdb, so native games, Wine/Proton and emulators honor it)
- **Info:** model, vendor, VID:PID, connection, kernel driver and mode (X-input/D-input), battery
- **Virtual Xbox controller:** turn any controller into a virtual Xbox 360 pad (like Steam Input, without Steam) for Proton/Wine (Steam, Lutris, Heroic, Bottles, Faugus, umu-launcher and any launcher using Proton or Wine) and emulators, with a button-mapping wizard for generic pads and rumble passthrough. If the cable is unplugged, the virtual controller stays alive and resumes on reconnect, so the game never loses it
- **Button names per controller:** the *Style* selector changes the drawing and *Names* changes the button names (e.g. A B X Y + L, R, ZL, ZR), remembered per model; GuliKit controllers get a Nintendo-style drawing with each letter in its real place and a reminder of their built-in calibration
- **Optional password-free mode:** a small helper that can only hide or show game controllers (it checks the device is a gamepad) plus a polkit rule, so the virtual controller can be toggled without typing your password. Opt-in from Settings; removed when unchecked
- **Bluetooth quirks:** recognizes Xbox-style controllers that send buttons in a different order over Bluetooth (e.g. GuliKit XW); the mapping wizard fixes both the test view and the virtual controller. When a Bluetooth link drops, the system takes ~10 s to notice; until then the game keeps the last input, then PadLab releases every button
- **Background mode:** keeps running in the system tray when you close the window; can start with your session and turn the virtual controller on automatically
- **Spanish and English** interface, **light / dark / system** themes
- **Diagnose:** detect devices that pretend to be joysticks (e.g. some motherboard RGB controllers) and hide them from games with one click

```bash
git clone https://github.com/Mbejutactico/padlab-linux.git
cd padlab-linux
bash install.sh      # bash uninstall.sh to remove
```

Requires Python 3, PySide6, python-evdev (installed automatically) and polkit for permanent changes.

**Portable AppImage:** download `PadLab-…-x86_64.AppImage` from [Releases](https://github.com/Mbejutactico/padlab-linux/releases/latest), `chmod +x` it and run it — no Python or install needed (if it complains about FUSE, install `fuse2`/`libfuse2` or run it with `APPIMAGE_EXTRACT_AND_RUN=1`).

**Verified builds:** every release is built by GitHub Actions from `master` (never on a personal PC) and ships SHA-256 hashes plus a signed build-provenance attestation:

```bash
sha256sum -c SHA256SUMS --ignore-missing
gh attestation verify PadLab-*-x86_64.AppImage --repo Mbejutactico/padlab-linux
```

---

## Más información / More

- [Ejecutar desde el código, pruebas y AppImage](docs/BUILDING.md)
- [Compatibilidad de mandos](docs/COMPATIBILITY.md)
- [Rendimiento medido](docs/VALIDATION.md)
- [Cómo se publica una versión](docs/RELEASING.md)

## Licencia / License

[MIT](LICENSE). El AppImage incluye componentes de terceros (Qt/PySide6 bajo LGPL-3.0, python-evdev, CPython): ver [avisos de terceros](docs/THIRD-PARTY-NOTICES.md).
