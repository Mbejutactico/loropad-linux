#!/usr/bin/env python3
"""
LoroPad (antes PadLab) — probar, calibrar y diagnosticar mandos de juego en Linux.
Mandos genéricos, PlayStation, Xbox, Nintendo y cualquier otro que el kernel vea.
Se llama así por Zeus, el loro de la casa.

Proyecto no oficial: no está afiliado a Sony, Microsoft ni Nintendo.
"""
import glob
import html
import json
import math
import os
import re
import shlex
import signal
import stat
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from collections import deque

try:
    import evdev
    from evdev import ecodes as e
    from evdev import ff
except ImportError:  # pragma: no cover
    print("Falta python-evdev. Instálalo (Arch: python-evdev · Debian/Ubuntu: python3-evdev).")
    sys.exit(1)

from PySide6.QtCore import (QEvent, QEventLoop, QLibraryInfo, QLocale, QPointF, QProcess, QRectF, QSettings,
                            QSocketNotifier, Qt, QTimer, QTranslator, QUrl, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QDesktopServices, QFont, QIcon, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPalette, QPen, QPixmap, QRadialGradient, QTextLayout)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGridLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QTableWidget,
    QSystemTrayIcon, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

APP_NAME = "LoroPad"
APP_VERSION = "0.3.3"
APP_URL = "https://github.com/Mbejutactico/loropad-linux"
CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "loropad")
CALIB_FILE = os.path.join(CONF_DIR, "calibration.json")
MAPPINGS_FILE = os.path.join(CONF_DIR, "mappings.json")
PROFILES_FILE = os.path.join(CONF_DIR, "profiles.json")
HIDDEN_FILE = os.path.join(CONF_DIR, "hidden.list")
# Opción "sin contraseña": ayudante restringido + regla de polkit (ver loropad-helper)
HELPER_PATH = "/usr/local/libexec/loropad-helper"
POLICY_PATH = "/usr/share/polkit-1/actions/io.github.mbejutactico.loropad.policy"
HERE = os.path.dirname(os.path.abspath(__file__))
# Si LoroPad corre desde un AppImage, esta es la ruta del archivo .AppImage (la carpeta interna es temporal)
APPIMAGE = os.environ.get("APPIMAGE") if os.path.isfile(os.environ.get("APPIMAGE", "")) else None


def relaunch_command():
    """(programa, argumentos) para volver a abrir LoroPad: el .AppImage, el lanzador instalado o el script."""
    if APPIMAGE:
        return APPIMAGE, []
    return sys.executable, [os.path.abspath(__file__)]   # mandos ocultados que hay que volver a mostrar
HWDB_FILE = "/etc/udev/hwdb.d/61-loropad-calibration.hwdb"
HIDE_RULE_FMT = "/etc/udev/rules.d/61-loropad-hide-{}.rules"
AUTOSTART_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                              "autostart", "loropad.desktop")
SERVER_NAME = f"loropad-{os.getuid()}"
ISSUES_URL = APP_URL + "/issues/new"
RELEASES_URL = APP_URL + "/releases/latest"
RELEASES_API = "https://api.github.com/repos/Mbejutactico/loropad-linux/releases/latest"
ZEUS_IMAGE = os.path.join(HERE, "zeus.jpg")

# Hasta la 0.2.6 se llamaba PadLab: lo que quedó con el nombre viejo se pasa a LoroPad
_XDG_CONFIG = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
LEGACY_CONF_DIR = os.path.join(_XDG_CONFIG, "padlab")
LEGACY_AUTOSTART = os.path.join(_XDG_CONFIG, "autostart", "padlab.desktop")
LEGACY_HELPER = "/usr/local/libexec/padlab-helper"
LEGACY_POLICY = "/usr/share/polkit-1/actions/io.github.mbejutactico.padlab.policy"
LEGACY_HWDB = "/etc/udev/hwdb.d/61-padlab-calibration.hwdb"
LEGACY_UINPUT_RULE = "/etc/udev/rules.d/61-padlab-uinput.rules"
LEGACY_UINPUT_MODULE = "/etc/modules-load.d/padlab-uinput.conf"
LEGACY_HIDE_GLOB = "/etc/udev/rules.d/61-padlab-hide-*.rules"

# ----------------------------------------------------------------------------------
#  Datos de referencia
# ----------------------------------------------------------------------------------
VENDORS = {
    0x045E: "Microsoft", 0x054C: "Sony", 0x057E: "Nintendo", 0x2DC8: "8BitDo",
    0x28DE: "Valve", 0x046D: "Logitech", 0x0E6F: "PDP", 0x24C6: "PowerA",
    0x20D6: "PowerA", 0x0F0D: "Hori", 0x1532: "Razer", 0x0738: "Mad Catz",
    0x0079: "DragonRise (genérico)", 0x2563: "ShanWan (genérico)", 0x0810: "Genérico",
    0x11C0: "Betop", 0x3537: "GameSir", 0x0955: "NVIDIA", 0x2F24: "Flydigi",
}
FAMILIES = {"auto": "Automático", "xbox": "Xbox", "playstation": "PlayStation",
            "nintendo": "Nintendo", "generic": "Genérico"}

LABELS = {
    "xbox": dict(south="A", east="B", west="X", north="Y", tl="LB", tr="RB", tl2="LT", tr2="RT",
                 select="View", start="Menu", mode="Guía", thumbl="LS", thumbr="RS"),
    "playstation": dict(south="✕", east="○", west="□", north="△", tl="L1", tr="R1", tl2="L2",
                        tr2="R2", select="Create", start="Options", mode="PS", thumbl="L3", thumbr="R3"),
    "nintendo": dict(south="B", east="A", west="Y", north="X", tl="L", tr="R", tl2="ZL", tr2="ZR",
                     select="−", start="+", mode="Home", thumbl="LS", thumbr="RS"),
    "generic": dict(south="1", east="2", west="3", north="4", tl="L1", tr="R1", tl2="L2", tr2="R2",
                    select="Select", start="Start", mode="Home", thumbl="L3", thumbr="R3"),
    # Letras A/B/X/Y en posición Xbox con gatillos al estilo Nintendo (GuliKit, varios 8BitDo…)
    "lr": dict(south="A", east="B", west="X", north="Y", tl="L", tr="R", tl2="ZL", tr2="ZR",
               select="−", start="+", mode="Home", thumbl="LS", thumbr="RS"),
}
# Nombres de los botones, independientes del dibujo (se recuerdan por modelo de mando)
NAME_SETS = {"auto": "Según el mando", "xbox": "Xbox (LB, RB, LT, RT)", "playstation": "PlayStation (✕ ○ □ △)",
             "nintendo": "Nintendo (B abajo, A a la derecha)", "lr": "A B X Y + L, R, ZL, ZR",
             "generic": "Genéricos (1, 2, 3, 4)"}


def is_gulikit(pad_name):
    return "gulikit" in (pad_name or "").lower()


# En modo Switch, un GuliKit se presenta como «Pro Controller»: se lo reconoce por el principio de su dirección Bluetooth
GULIKIT_MACS = ("98:B6:E8", "98:B6:EA", "98:B6:EC")


def is_gulikit_pad(pad):
    return is_gulikit(pad.name) or pad.uniq.upper().startswith(GULIKIT_MACS)


def auto_draw_family(pad_name, family):
    """Dibujo según la marca: los GuliKit (KingKong, etc.) tienen forma y distribución tipo Nintendo."""
    return "nintendo" if is_gulikit(pad_name) else family


def auto_names(pad_name, family, driver="", layout=None):
    """Nombres según la marca. Un GuliKit en modo PC/Xbox envía cada botón según su LETRA (la X del mando
    llega como la X de Xbox): se usan sus letras con L, R, ZL, ZR. En modo Switch (driver de Nintendo)
    el sistema ya los ordena como un mando de Nintendo."""
    if is_gulikit(pad_name) and driver not in ("nintendo", "hid-nintendo"):
        return "lr"
    if driver in ("nintendo", "hid-nintendo") and family == "xbox":
        return "lr"                                    # mando de Switch con las letras puestas como en Xbox
    if layout == "android" and family == "generic":
        return "xbox"                                  # ese formato manda letras: mejor A B X Y que 1 2 3 4
    return family if family in LABELS else "generic"


def face_positions(names, family):
    """Dónde se dibuja cada botón frontal (rol -> posición). Con letras A B X Y + L/R sobre un dibujo tipo
    Nintendo, cada letra va donde está en ese mando: X arriba, Y izquierda, A derecha, B abajo."""
    if names == "lr" and family == "nintendo":
        return {"south": "east", "east": "south", "west": "north", "north": "west"}
    return {"south": "south", "east": "east", "west": "west", "north": "north"}
ROLE_CODES = dict(south=e.BTN_SOUTH, east=e.BTN_EAST, west=e.BTN_WEST, north=e.BTN_NORTH,
                  tl=e.BTN_TL, tr=e.BTN_TR, tl2=e.BTN_TL2, tr2=e.BTN_TR2, select=e.BTN_SELECT,
                  start=e.BTN_START, mode=e.BTN_MODE, thumbl=e.BTN_THUMBL, thumbr=e.BTN_THUMBR)
CODE_ROLE = {v: k for k, v in ROLE_CODES.items()}

# El driver xpad (mandos tipo Xbox) envía X e Y según la LETRA, no según la posición:
# la Y (arriba) llega como BTN_Y = 0x134 (mismo número que BTN_WEST) y la X (izquierda) como
# BTN_X = 0x133 (mismo número que BTN_NORTH). Los demás drivers siguen la posición (spec del kernel).
LETTER_ORDER_DRIVERS = ("xpad", "xpadneo")
XPAD_ROLE_CODES = dict(ROLE_CODES, north=e.BTN_Y, west=e.BTN_X)


def role_codes_for(driver):
    return dict(XPAD_ROLE_CODES) if driver in LETTER_ORDER_DRIVERS else dict(ROLE_CODES)


# Algunos mandos tipo Xbox por Bluetooth (p. ej. GuliKit XW, mandos Xbox con firmware viejo) llegan por el
# driver HID genérico con los botones numerados en orden, no por su función: X = BTN_C, Y = BTN_NORTH,
# LB = BTN_WEST, RB = BTN_Z… Se reconoce porque un mando Xbox no tiene botones C ni Z.
# Vista, Menú, L3, R3 y Xbox siguen ese mismo orden; si algún modelo difiere, el asistente lo corrige.
BT_HID_ROLE_CODES = dict(south=e.BTN_SOUTH, east=e.BTN_EAST, west=e.BTN_C, north=e.BTN_NORTH,
                         tl=e.BTN_WEST, tr=e.BTN_Z, select=e.BTN_TL, start=e.BTN_TR,
                         thumbl=e.BTN_TL2, thumbr=e.BTN_TR2, mode=e.KEY_MENU)


# El formato de mando de Android por HID genérico: gatillos en BRAKE / GAS y stick derecho en Z / RZ. Lo usan
# los GameSir, los 8BitDo (modo D-input), los Xbox por Bluetooth sin xpadneo, Stadia, Luna… Mandan X e Y según
# la LETRA, igual que xpad: así están los 98 mandos de Linux con ese formato en la base de datos de SDL.
ANDROID_AXES = {e.ABS_GAS, e.ABS_BRAKE, e.ABS_Z, e.ABS_RZ}
POSITION_DRIVERS = ("nintendo", "hid-nintendo", "playstation", "sony")     # estos ordenan por posición


def button_layout(vid, family, keys, axes=(), driver=""):
    """'bt-hid' si el mando usa la numeración en orden de arriba; 'android' si usa el formato de Android;
    None si usa la estándar."""
    if (vid == 0x045E or family == "xbox") and e.BTN_C in keys and e.BTN_Z in keys \
            and e.BTN_THUMBL not in keys:
        return "bt-hid"
    if ANDROID_AXES <= set(axes) and e.BTN_SOUTH in keys and e.BTN_THUMBL in keys and driver not in POSITION_DRIVERS:
        return "android"
    return None

GAMEPAD_BTN_RANGE = range(0x120, 0x140)        # BTN_JOYSTICK (0x120) … BTN_THUMBR (0x13e)
DPAD_BTNS = (e.BTN_DPAD_UP, e.BTN_DPAD_DOWN, e.BTN_DPAD_LEFT, e.BTN_DPAD_RIGHT)
INPUT_PROP_ACCELEROMETER = 6

# Botones traseros / paletas (Linux 6.17+). Valores del kernel; python-evdev puede no conocerlos aún.
BTN_GRIPL = getattr(e, "BTN_GRIPL", 0x224)
BTN_GRIPR = getattr(e, "BTN_GRIPR", 0x225)
BTN_GRIPL2 = getattr(e, "BTN_GRIPL2", 0x226)
BTN_GRIPR2 = getattr(e, "BTN_GRIPR2", 0x227)
GRIP_BTNS = (BTN_GRIPL, BTN_GRIPL2, BTN_GRIPR, BTN_GRIPR2)
EXTRA_BTN_RANGE = range(0x2C0, 0x2E8)          # BTN_TRIGGER_HAPPY1…40: botones extra de algunos drivers
ABS_PROFILE = getattr(e, "ABS_PROFILE", 0x21)
EXTRA_NAMES = {BTN_GRIPL: "BTN_GRIPL", BTN_GRIPR: "BTN_GRIPR",
               BTN_GRIPL2: "BTN_GRIPL2", BTN_GRIPR2: "BTN_GRIPR2"}
REAR_LABELS = {  # nombres de las paletas según el estilo (arriba / abajo de cada lado)
    "xbox": {BTN_GRIPL: "P3", BTN_GRIPL2: "P4", BTN_GRIPR: "P1", BTN_GRIPR2: "P2"},
    "playstation": {BTN_GRIPL: "L4", BTN_GRIPL2: "L5", BTN_GRIPR: "R4", BTN_GRIPR2: "R5"},
    "nintendo": {BTN_GRIPL: "GL", BTN_GRIPL2: "GL2", BTN_GRIPR: "GR", BTN_GRIPR2: "GR2"},
    "generic": {BTN_GRIPL: "L4", BTN_GRIPL2: "L5", BTN_GRIPR: "R4", BTN_GRIPR2: "R5"},
}

AXIS_DESC = {e.ABS_X: "Stick izquierdo X", e.ABS_Y: "Stick izquierdo Y",
             e.ABS_HAT0X: "Cruceta X", e.ABS_HAT0Y: "Cruceta Y",
             e.ABS_GAS: "Acelerador", e.ABS_BRAKE: "Freno", ABS_PROFILE: "Perfil activo"}

COL_WARN = QColor("#f67400")

# ----------------------------------------------------------------------------------
#  Idioma: los textos se escriben en español y T() los traduce al inglés si hace falta
# ----------------------------------------------------------------------------------
LANG = "es"


def T(text, **kw):
    s = EN.get(text, text) if LANG == "en" else text
    return s.format(**kw) if kw else s


def labels(family):
    return {k: T(v) for k, v in LABELS[family].items()}


# Traducciones al inglés (clave = texto original en español)
EN = {
    # --- generales / información
    "No informada por el mando": "Not reported by the controller",
    "No encontré pkexec (polkit); no puedo pedir permisos de administrador.":
        "pkexec (polkit) was not found; cannot ask for administrator permissions.",
    "Se canceló la autorización.": "Authorization was cancelled.",
    "Error desconocido": "Unknown error",
    "cargando": "charging", "descargando": "discharging", "llena": "full",
    "Desconocido": "Unknown", "DragonRise (genérico)": "DragonRise (generic)", "ShanWan (genérico)": "ShanWan (generic)",
    "Automático": "Automatic", "Genérico": "Generic",
    "Oscuro": "Dark", "Claro": "Light", "Rojo": "Red", "Azul": "Blue", "Verde": "Green", "Morado": "Purple",
    "Guía": "Guide", "Sí": "Yes", "No": "No", "otro": "other",
    "prueba y calibración de mandos": "controller testing and calibration",
    "<b>Mando:</b>": "<b>Controller:</b>", "Estilo del mando:": "Controller style:", "Color:": "Color:",
    "⚠ No tengo permiso para leer: <b>{names}</b>.<br>Normalmente el sistema da acceso a los mandos automáticamente. "
    "Si no, agrega tu usuario al grupo <i>input</i> con <code>sudo usermod -aG input $USER</code> y vuelve a iniciar sesión.":
        "⚠ No permission to read: <b>{names}</b>.<br>The system normally grants access to controllers automatically. "
        "If not, add your user to the <i>input</i> group with <code>sudo usermod -aG input $USER</code> and log in again.",
    # --- dibujo
    "panel táctil": "touchpad", "VISTA TRASERA": "BACK VIEW", "Perfil {n}": "Profile {n}",
    "+{n} más en la lista": "+{n} more in the list",
    # --- pestaña Prueba
    "Prueba": "Test",
    "Conecta un mando (cable, Bluetooth o dongle).\nAparecerá aquí automáticamente.":
        "Connect a controller (cable, Bluetooth or dongle).\nIt will show up here automatically.",
    "⚠ Este mando usa botones genéricos (modo D-input), sin un orden estándar: mira cuál se ilumina en la lista de "
    "botones. Si tu mando tiene modo X-input (por ejemplo, manteniendo X al conectarlo), los botones se verán en el dibujo.":
        "⚠ This controller uses generic buttons (D-input mode) with no standard order: check which one lights up in the "
        "button list. If your controller has an X-input mode (e.g. holding X while plugging it in), the buttons will "
        "show on the drawing.",
    "Vibrar: motor fuerte": "Rumble: strong motor", "Motor débil": "Weak motor", "Ambos": "Both",
    "Ejes": "Axes", "Eje": "Axis", "Función": "Function", "Valor": "Value", "Rango": "Range",
    "Botones (se iluminan al presionarlos)": "Buttons (light up when pressed)", "Botones": "Buttons",
    "Este mando (o su driver) no informa soporte de vibración.": "This controller (or its driver) reports no rumble support.",
    "Captura": "Capture", "Paleta": "Paddle", "Botón": "Button",
    "No se pudo vibrar el mando:": "Could not rumble the controller:",
    "Frecuencia de reporte: ~{n} Hz": "Report rate: ~{n} Hz",
    "Frecuencia de reporte: mueve un stick sin parar para medirla": "Report rate: keep moving a stick to measure it",
    "Stick izquierdo X": "Left stick X", "Stick izquierdo Y": "Left stick Y",
    "Stick derecho X": "Right stick X", "Stick derecho Y": "Right stick Y",
    "Gatillo izquierdo": "Left trigger", "Gatillo derecho": "Right trigger",
    "Cruceta X": "D-pad X", "Cruceta Y": "D-pad Y", "Acelerador": "Gas", "Freno": "Brake", "Perfil activo": "Active profile",
    # --- Xbox virtual
    "Xbox virtual": "Virtual Xbox",
    "Convierte tu mando en un <b>mando de Xbox 360 virtual</b>, igual que hace Steam Input pero sin Steam. Los juegos "
    "fuera de Steam, <b>Wine/Proton, Lutris, Heroic, Bottles y emuladores</b> lo ven como un mando de Xbox estándar. "
    "La calibración y la zona muerta de LoroPad se aplican, y la vibración de los juegos se reenvía a tu mando.":
        "Turns your controller into a <b>virtual Xbox 360 controller</b>, just like Steam Input but without Steam. "
        "Games outside Steam, <b>Wine/Proton, Lutris, Heroic, Bottles and emulators</b> see it as a standard Xbox "
        "controller. LoroPad's calibration and dead zone are applied, and game rumble is forwarded to your controller.",
    "⚠ Tu sistema todavía no permite crear mandos virtuales (falta acceso a <i>/dev/uinput</i>).":
        "⚠ Your system doesn't allow virtual controllers yet (no access to <i>/dev/uinput</i>).",
    "Permitir (pide tu contraseña)…": "Allow (asks for your password)…",
    "Ocultar el mando real a los juegos mientras está activo (recomendado: evita que vean dos mandos; pide tu contraseña)":
        "Hide the real controller from games while active (recommended: avoids games seeing two controllers; "
        "asks for your password)",
    "Activar automáticamente cada vez que se conecte este mando": "Turn on automatically whenever this controller connects",
    "Asignar botones…": "Map buttons…", "Restablecer asignación": "Reset mapping",
    "Volver a mostrar el mando real…": "Show the real controller again…",
    "⚠ Tu mando es genérico (modo D-input): usa <b>Asignar botones…</b> antes de activar, para decirle a LoroPad qué "
    "botón es cada uno.":
        "⚠ Your controller is generic (D-input mode): use <b>Map buttons…</b> before turning it on, to tell LoroPad "
        "which button is which.",
    "Botón del mando Xbox virtual": "Virtual Xbox controller button", "Botón de tu mando": "Your controller's button",
    "LoroPad sigue funcionando en segundo plano aunque cierres la ventana (ícono junto al reloj). Si usas Steam al mismo "
    "tiempo, desactiva Steam Input para este mando para no tener controles duplicados. Los sensores de movimiento "
    "(giroscopio) no se copian al mando virtual.":
        "LoroPad keeps running in the background even if you close the window (icon next to the clock). If you use "
        "Steam at the same time, disable Steam Input for this controller to avoid duplicated controls. Motion sensors "
        "(gyro) are not copied to the virtual controller.",
    "🟢 <b>Mando Xbox virtual activo</b> — los juegos ven un mando de Xbox 360":
        "🟢 <b>Virtual Xbox controller on</b> — games see an Xbox 360 controller",
    " · mando real oculto": " · real controller hidden",
    "⚪ Mando Xbox virtual desactivado": "⚪ Virtual Xbox controller off",
    " · ⚠ el mando real sigue oculto": " · ⚠ the real controller is still hidden",
    "Desactivar mando Xbox virtual": "Turn off virtual Xbox controller",
    "Activar mando Xbox virtual": "Turn on virtual Xbox controller",
    "Tu mando ya funciona en modo Xbox (X-input); el virtual solo hace falta si quieres usar la calibración de LoroPad "
    "o algún juego no lo detecta.":
        "Your controller already works in Xbox mode (X-input); you only need the virtual one to use LoroPad's "
        "calibration or if a game doesn't detect it.",
    "Gatillo analógico": "Analog trigger", "— sin asignar —": "— unassigned —",
    "Mando virtual desactivado.\n\nEl mando real sigue oculto a los juegos: usa «Volver a mostrar el mando real» o "
    "desconéctalo y vuelve a conectarlo.":
        "Virtual controller turned off.\n\nThe real controller is still hidden from games: use “Show the real "
        "controller again” or unplug it and plug it back in.",
    "Para crear mandos virtuales hay que habilitar /dev/uinput una sola vez (pide tu contraseña). ¿Hacerlo ahora?":
        "To create virtual controllers, /dev/uinput must be enabled once (asks for your password). Do it now?",
    "No se pudo crear el mando virtual:": "Could not create the virtual controller:",
    "El mando virtual está activo, pero no se pudo ocultar el mando real (los juegos podrían ver dos mandos):":
        "The virtual controller is on, but the real controller could not be hidden (games may see two controllers):",
    "No se pudo volver a mostrar el mando real:": "Could not show the real controller again:",
    "También puedes desconectarlo y volver a conectarlo.": "You can also unplug it and plug it back in.",
    "No se pudo habilitar uinput:": "Could not enable uinput:",
    "Listo. Si sigue sin funcionar, cierra sesión y vuelve a entrar.":
        "Done. If it still doesn't work, log out and log back in.",
    "Mando Xbox virtual activado": "Virtual Xbox controller turned on",
    "A (abajo)": "A (bottom)", "B (derecha)": "B (right)", "X (izquierda)": "X (left)", "Y (arriba)": "Y (top)",
    "LB (hombro izq.)": "LB (left bumper)", "RB (hombro der.)": "RB (right bumper)",
    "LT (gatillo izq.)": "LT (left trigger)", "RT (gatillo der.)": "RT (right trigger)",
    "Back / Select": "Back / Select", "Guía / Home": "Guide / Home",
    "Clic stick izquierdo": "Left stick click", "Clic stick derecho": "Right stick click",
    # --- asistente
    "asignar botones": "map buttons",
    "Presiona en tu mando el botón que quieres usar para este botón de Xbox.\nLa cruceta y los sticks se copian solos.":
        "Press the button on your controller you want to use for this Xbox button.\n"
        "The d-pad and sticks are copied automatically.",
    "Saltar (dejar sin asignar)": "Skip (leave unassigned)", "Cancelar": "Cancel",
    "Paso {a} de {b}": "Step {a} of {b}", "Presiona:": "Press:",
    # --- calibración
    "Calibración": "Calibration",
    "<b>1.</b> Suelta los sticks y mide el reposo: así se detecta la <i>deriva</i> (drift).<br><b>2.</b> Gira los dos "
    "sticks en círculos completos, llegando a los bordes, para medir el recorrido.<br><b>3.</b> Ajusta la zona muerta "
    "y aplica. <i>Aplicar</i> dura hasta que desconectes el mando; <i>Guardar permanente</i> lo deja para siempre "
    "(pide tu contraseña).":
        "<b>1.</b> Let go of the sticks and measure the rest position: this detects <i>drift</i>.<br><b>2.</b> Rotate "
        "both sticks in full circles, reaching the edges, to measure their range.<br><b>3.</b> Adjust the dead zone "
        "and apply. <i>Apply</i> lasts until you unplug the controller; <i>Save permanently</i> keeps it for good "
        "(asks for your password).",
    "1. Medir reposo (3 s)": "1. Measure rest (3 s)", "2. Medir recorrido (6 s)": "2. Measure range (6 s)",
    "Mín. medido": "Measured min", "Máx. medido": "Measured max", "Reposo": "Rest", "Ruido": "Noise",
    "Deriva": "Drift", "Zona muerta actual": "Current dead zone",
    "Zona muerta stick izquierdo:": "Left stick dead zone:", "Stick derecho:": "Right stick:",
    "Aplicar ahora": "Apply now", "Guardar permanente…": "Save permanently…",
    "Restaurar valores originales…": "Restore original values…",
    "La calibración la aplica el sistema (kernel/udev), así que la respetan los juegos nativos, Wine/Proton y los "
    "emuladores. Steam Input usa su propia configuración.":
        "Calibration is applied by the system (kernel/udev), so native games, Wine/Proton and emulators honor it. "
        "Steam Input uses its own settings.",
    "No toques los sticks…": "Don't touch the sticks…", "Gira los sticks en círculos completos…": "Rotate the sticks in full circles…",
    "✔ Reposo medido. Zona muerta recomendada ajustada abajo.": "✔ Rest measured. Recommended dead zone set below.",
    "✔ Recorrido medido.": "✔ Range measured.",
    "✔ Calibración aplicada (hasta desconectar el mando).": "✔ Calibration applied (until you unplug the controller).",
    "✔ Calibración guardada de forma permanente para este modelo de mando.":
        "✔ Calibration saved permanently for this controller model.",
    "No se pudo aplicar la calibración:": "Could not apply the calibration:",
    "No se guardó de forma permanente:": "It was not saved permanently:",
    "No se pudo quitar la calibración guardada:": "Could not remove the saved calibration:",
    "Se quitó la calibración guardada.\nDesconecta y vuelve a conectar el mando para volver a los valores de fábrica.":
        "The saved calibration was removed.\nUnplug and replug the controller to return to factory values.",
    # --- información
    "Información": "Information", "Nombre": "Name", "Tipo detectado": "Detected type", "Fabricante": "Vendor",
    "Conexión": "Connection", "Driver": "Driver", "Nodo evdev": "evdev node", "Nodo joystick": "Joystick node",
    "Vibración": "Rumble", "Batería": "Battery", "Calibración guardada": "Saved calibration",
    "USB (cable o dongle)": "USB (cable or dongle)", "(mostrando estilo {x})": "(showing {x} style)",
    "(modo X-input)": "(X-input mode)", "(modo D-input / HID genérico)": "(D-input mode / generic HID)",
    # --- diagnóstico
    "Diagnóstico": "Diagnostics",
    "Dispositivos que el sistema trata como <b>mando de juegos</b>. A veces aparatos que no lo son (luces RGB de la "
    "placa, teclados, ratones) se registran como joystick, y los juegos los toman como “mando 1” en lugar del tuyo.":
        "Devices the system treats as a <b>game controller</b>. Sometimes things that aren't (motherboard RGB lights, "
        "keyboards, mice) register as joysticks, and games take them as “controller 1” instead of yours.",
    "Dispositivo": "Device", "Nodo": "Node", "Estado": "Status", "Lectura": "Readable",
    "Actualizar": "Refresh", "Ocultar a los juegos el dispositivo seleccionado…": "Hide the selected device from games…",
    "🎮 Mando Xbox virtual de LoroPad (lo que ven los juegos)": "🎮 LoroPad virtual Xbox controller (what games see)",
    "🔒 Mando real oculto a los juegos (se usa el virtual)": "🔒 Real controller hidden from games (the virtual one is used)",
    "⚠ Se hace pasar por mando (los juegos pueden confundirse)": "⚠ Pretends to be a controller (games may get confused)",
    "✔ Oculto a los juegos (por una regla del sistema)": "✔ Hidden from games (by a system rule)",
    "🎮 Mando": "🎮 Controller", "Joystick / otro control": "Joystick / other control", "Sin permiso": "No permission",
    "Selecciona primero un dispositivo de la lista.": "Select a device from the list first.",
    "“{name}” parece un mando real. ¿Seguro que quieres ocultarlo a los juegos?":
        "“{name}” looks like a real controller. Are you sure you want to hide it from games?",
    "Se creará la regla <code>{dest}</code> para que “{name}” deje de verse como mando.<br><br>No afecta a su función "
    "normal (por ejemplo, las luces RGB siguen funcionando).<br>Para deshacerlo, borra ese archivo. ¿Continuar?":
        "The rule <code>{dest}</code> will be created so that “{name}” is no longer seen as a controller.<br><br>It "
        "doesn't affect its normal function (e.g. RGB lights keep working).<br>To undo it, delete that file. Continue?",
    "Listo. Si algún juego ya estaba abierto, reinícialo.": "Done. If a game was already open, restart it.",
    "No se pudo crear la regla:": "Could not create the rule:",
    # --- bandeja, ajustes
    "Abrir LoroPad": "Open LoroPad", "Salir de LoroPad": "Quit LoroPad",
    "Mando Xbox virtual: conecta un mando": "Virtual Xbox controller: connect a controller",
    "{n} mando(s) conectado(s)": "{n} controller(s) connected", "sin mandos conectados": "no controllers connected",
    "Xbox virtual activo": "virtual Xbox on", "Mando conectado": "Controller connected",
    "Mando desconectado": "Controller disconnected",
    "El mando Xbox virtual sigue activo: reconecta el mando para seguir jugando.":
        "The virtual Xbox controller is still on: reconnect the controller to keep playing.",
    "Mando reconectado": "Controller reconnected",
    "El mando Xbox virtual vuelve a responder.": "The virtual Xbox controller is responding again.",
    "Xbox virtual esperando al mando": "virtual Xbox waiting for the controller",
    "Apagar mando Xbox virtual en espera": "Turn off the waiting virtual Xbox controller",
    "Asignar botones": "Map buttons",
    "Nombres:": "Names:",
    "Estilo:": "Style:",
    "Según el mando": "Per controller",
    "Xbox (LB, RB, LT, RT)": "Xbox (LB, RB, LT, RT)",
    "PlayStation (✕ ○ □ △)": "PlayStation (✕ ○ □ △)",
    "Nintendo (B abajo, A a la derecha)": "Nintendo (B bottom, A right)",
    "A B X Y + L, R, ZL, ZR": "A B X Y + L, R, ZL, ZR",
    "Genéricos (1, 2, 3, 4)": "Generic (1, 2, 3, 4)",
    "El dibujo y la posición de los botones: en Xbox la A va abajo; en Nintendo, a la derecha. Se recuerda para cada mando.":
        "The drawing and the button positions: on Xbox, A is at the bottom; on Nintendo, on the right. Remembered for "
        "each controller.",
    "¿Dónde está la <b>A</b> en este mando?": "Where is the <b>A</b> button on this controller?",
    "A la derecha (como Nintendo)": "On the right (like Nintendo)",
    "Abajo (como Xbox)": "At the bottom (like Xbox)",
    "Cómo se llaman los botones en tu mando. Se recuerda para cada modelo.":
        "What the buttons are called on your controller. Remembered for each model.",
    "Contraseña": "Password",
    "Ocultar y volver a mostrar el mando sin pedir la contraseña":
        "Hide and show the controller again without asking for the password",
    "Instala un ayudante que <b>solo</b> puede ocultar o volver a mostrar <b>mandos de juego</b> (nunca "
    "teclados, ratones ni otros archivos) y deja usarlo sin contraseña a quien está frente a la PC. "
    "Pide tu contraseña una vez para instalarlo; al desmarcar se quita.":
        "Installs a helper that can <b>only</b> hide or show <b>game controllers</b> (never keyboards, mice or "
        "other files) and lets whoever is sitting at the PC use it without a password. It asks for your password "
        "once to install it; unchecking removes it.",
    "Actualizar el ayudante a esta versión de LoroPad": "Update the helper to this LoroPad version",
    "Falta loropad-helper junto a LoroPad: reinstala con install.sh.":
        "loropad-helper is missing next to LoroPad: reinstall with install.sh.",
    "Listo: el mando se ocultará y se mostrará sin pedir la contraseña.":
        "Done: the controller will be hidden and shown without asking for the password.",
    "No se pudo cambiar la opción:": "The option could not be changed:",
    "Monocromo (como los demás íconos de la bandeja)": "Monochrome (like the other tray icons)",
    "A color": "Color",
    "Monocromo claro (para panel oscuro)": "Light monochrome (for a dark panel)",
    "Monocromo oscuro (para panel claro)": "Dark monochrome (for a light panel)",
    "Cambiar nombre…": "Rename…",
    "Cambiar nombre": "Rename controller",
    "Algunos mandos se anuncian con un nombre genérico (por ejemplo, un GuliKit KingKong 2 Pro aparece como «GuliKit Controller XW»). Ponle el nombre que quieras.":
        "Some controllers report a generic name (e.g. a GuliKit KingKong 2 Pro shows up as “GuliKit Controller XW”). Give it any name you like.",
    "Se recuerda para este mando (lo reconoce por su dirección Bluetooth o número de serie).":
        "It's remembered for this controller (recognized by its Bluetooth address or serial number).",
    "Se recuerda para todos los mandos de este modelo ({id}).": "It's remembered for every controller of this model ({id}).",
    "Nombre para «{x}»:": "Name for “{x}”:",
    "Déjalo vacío para volver al nombre original.": "Leave it empty to go back to the original name.",
    "(el mando se anuncia como «{x}»)": "(the controller reports itself as “{x}”)",
    "Ícono junto al reloj:": "Tray icon:",
    "ℹ Los mandos GuliKit tienen su propia calibración interna: con el mando encendido, mantén "
    "<b>L + R + A + ← (izquierda de la cruceta)</b> durante 2 segundos, hasta que vibre una vez. "
    "Conviene hacerla antes de calibrar aquí, y el fabricante la pide siempre después de "
    "actualizar el firmware.":
        "ℹ GuliKit controllers have their own built-in calibration: with the controller on, hold "
        "<b>L + R + A + ← (D-pad left)</b> for 2 seconds until it vibrates once. It's best to do it before "
        "calibrating here, and the manufacturer asks for it after every firmware update.",
    "ℹ Este mando envía los botones en un orden distinto al habitual (pasa con algunos mandos por "
    "Bluetooth). LoroPad aplicó la distribución conocida; si algún botón no coincide en la prueba o "
    "en el mando virtual, usa <b>Asignar botones</b>.":
        "ℹ This controller sends its buttons in an unusual order (some controllers do this over Bluetooth). "
        "LoroPad applied the known layout; if any button doesn't match in the test or in the virtual "
        "controller, use <b>Map buttons</b>.",
    "LoroPad sigue en segundo plano": "LoroPad is still running in the background",
    "Haz clic en el ícono junto al reloj para abrirlo, o clic derecho → Salir.":
        "Click the icon next to the clock to open it, or right-click → Quit.",
    "Ajustes": "Settings", "Idioma": "Language", "Tema": "Theme",
    "Automático (idioma del sistema)": "Automatic (system language)",
    "Sistema (como el escritorio)": "System (match the desktop)",
    "Segundo plano": "Background",
    "Al cerrar la ventana, seguir funcionando en segundo plano (ícono junto al reloj)":
        "When closing the window, keep running in the background (icon next to the clock)",
    "Iniciar LoroPad al encender la PC (directo en segundo plano)": "Start LoroPad when the computer starts (in the background)",
    "Mostrar avisos (mando virtual, perfiles de juego, batería baja, Steam Input)":
        "Show notifications (virtual controller, game profiles, low battery, Steam Input)",
    "Mostrar la batería del mando en el ícono junto al reloj": "Show the controller battery on the tray icon",
    "Se ve también con la ventana minimizada o cerrada. Solo aparece si el mando informa su batería.":
        "It is visible even when the window is minimized or closed. It only appears if the controller reports "
        "its battery.",
    "El porcentaje en número (rojo con poca carga, azul cargando)":
        "The percentage as a number (red when low, blue while charging)",
    "Una barrita (verde, amarilla o roja; azul cargando)": "A small bar (green, yellow or red; blue while charging)",
    "Batería del mando: {x}": "Controller battery: {x}",
    "Batería baja": "Low battery",
    "Por cable o con receptor USB, el driver de los mandos tipo Xbox (xpad) no lee la batería. "
    "Si el mando tiene Bluetooth, prueba conectarlo así: muchos la informan.":
        "Over a cable or USB receiver, the driver for Xbox-style controllers (xpad) doesn't read the battery. "
        "If the controller has Bluetooth, try connecting it that way: many report it.",
    "Por cable o con receptor USB, este mando no le informa su batería al sistema. "
    "Si tiene Bluetooth, prueba conectarlo así.":
        "Over a cable or USB receiver, this controller doesn't report its battery to the system. "
        "If it has Bluetooth, try connecting it that way.",
    "Este GuliKit, en modo Xbox, no le manda al sistema cuánta batería le queda. "
    "En modo Switch puede informar un nivel aproximado, pero ahí los gatillos funcionan como "
    "botones, sin punto medio.":
        "This GuliKit, in Xbox mode, does not tell the system how much battery is left. "
        "In Switch mode it may report an approximate level, but there the triggers work as buttons, "
        "with nothing in between.",
    "El mando no le mandó su batería al sistema. Algunos tardan unos segundos después de conectarse, "
    "y otros no la mandan nunca.":
        "The controller hasn't sent its battery to the system. Some take a few seconds after connecting, "
        "and others never send it.",
    "sin cargar": "not charging",
    # --- perfiles por juego
    "Steam (AppId {n})": "Steam (AppId {n})",
    "Guardar para un juego…": "Save for a game…",
    "Crea un perfil: estos valores se usan solo mientras ese juego está abierto.":
        "Creates a profile: these values are used only while that game is open.",
    "Guarda una <b>calibración y zona muerta distinta para cada juego</b>. LoroPad la aplica sola cuando "
    "abres el juego y vuelve a la tuya cuando lo cierras. Detecta los juegos de <b>Steam</b> (por su "
    "AppId), <b>Wine/Proton, Lutris, Heroic, Bottles</b> y juegos nativos (por el nombre del ejecutable).":
        "Save a <b>different calibration and dead zone for each game</b>. LoroPad applies it by itself when you "
        "open the game and goes back to yours when you close it. It detects <b>Steam</b> games (by their AppId), "
        "<b>Wine/Proton, Lutris, Heroic, Bottles</b> and native games (by the executable name).",
    "Aplicar los perfiles automáticamente al abrir un juego": "Apply profiles automatically when a game opens",
    "Nuevo con la calibración actual…": "New with the current calibration…",
    "Usa el recorrido y la zona muerta de la pestaña Calibración para el mando elegido.":
        "Uses the range and dead zone from the Calibration tab for the selected controller.",
    "Poner la calibración actual de este mando": "Use this controller's current calibration",
    "Cambiar nombre o juego…": "Change name or game…",
    "Quitar": "Remove",
    "Ajusta el recorrido y la zona muerta en la pestaña <b>Calibración</b> (no hace falta guardarla permanente) "
    "y pulsa <b>Guardar para un juego…</b> allí. Un perfil puede tener un ajuste distinto para cada mando. Con el "
    "mando Xbox virtual activo, el perfil también se aplica a lo que ven los juegos.":
        "Adjust the range and dead zone in the <b>Calibration</b> tab (no need to save it permanently) and press "
        "<b>Save for a game…</b> there. A profile can have a different setting for each controller. With the virtual "
        "Xbox controller on, the profile also applies to what games see.",
    "Perfiles": "Profiles",
    "eldenring.exe, hl2_linux o el AppId de Steam": "eldenring.exe, hl2_linux or the Steam AppId",
    "Por ejemplo: Elden Ring": "For example: Elden Ring",
    "Elige un juego abierto o escribe el nombre del ejecutable. Para un juego de Steam también sirve su AppId "
    "(el número que aparece en la dirección de su página en la tienda).":
        "Pick an open game or type the executable name. For a Steam game its AppId also works (the number in "
        "the address of its store page).",
    "Guardar": "Save",
    "Guardar calibración para un juego": "Save calibration for a game",
    "Cambiar perfil": "Change profile",
    "Perfil «{x}» aplicado": "Profile “{x}” applied",
    "🎯 Perfil: {x}": "🎯 Profile: {x}",
    "Juego": "Game",
    "Se detecta por": "Detected by",
    "Mandos y zona muerta": "Controllers and dead zone",
    "— sin mandos —": "— no controllers —",
    "✔ Guardado en el perfil «{x}».": "✔ Saved in profile “{x}”.",
    "Ese juego ya tiene el perfil «{x}».": "That game already has the profile “{x}”.",
    "¿Quitar el perfil «{x}»?": "Remove the profile “{x}”?",
    "🎯 <b>Perfil activo: {x}</b>": "🎯 <b>Active profile: {x}</b>",
    "⏸ Perfiles en pausa: no se aplican al abrir juegos.": "⏸ Profiles paused: they are not applied when games open.",
    "⚪ Ningún perfil activo (no hay un juego con perfil abierto).":
        "⚪ No active profile (no game with a profile is open).",
    "🎯 Ahora se está usando el perfil «{x}» del juego abierto. «Aplicar ahora» lo reemplaza por los valores de "
    "abajo hasta que cierres el juego.":
        "🎯 The profile “{x}” of the open game is in use now. “Apply now” replaces it with the values below until "
        "you close the game.",
    "Elige o escribe el juego.": "Pick or type the game.",
    "No se pudieron guardar los perfiles:": "Could not save the profiles:",
    "ningún mando conectado tiene ajuste en este perfil": "no connected controller has a setting in this profile",
    "izq.": "left",
    "der.": "right",
    # --- Steam Input
    "⚠ Steam Input choca con el mando virtual": "⚠ Steam Input clashes with the virtual controller",
    "Steam Input choca con el mando virtual": "Steam Input clashes with the virtual controller",
    "El juego puede recibir cada botón dos veces. Desactiva Steam Input para ese juego (más detalles en la "
    "pestaña Xbox virtual).":
        "The game may get every button twice. Disable Steam Input for that game (more details in the Virtual "
        "Xbox tab).",
    "⚠ <b>Steam Input está activo</b> y creó su propio mando ({x}) mientras el mando Xbox virtual de LoroPad "
    "está encendido: el juego puede ver dos mandos o recibir cada botón dos veces.":
        "⚠ <b>Steam Input is active</b> and created its own controller ({x}) while LoroPad's virtual Xbox "
        "controller is on: the game may see two controllers or get every button twice.",
    "<b>Cómo arreglarlo:</b> en Steam, clic derecho en el juego → <i>Propiedades</i> → <i>Mando</i> → "
    "<i>Desactivar Steam Input</i>. O apaga el mando virtual de LoroPad si prefieres que lo maneje Steam.":
        "<b>How to fix it:</b> in Steam, right-click the game → <i>Properties</i> → <i>Controller</i> → "
        "<i>Disable Steam Input</i>. Or turn off LoroPad's virtual controller if you prefer Steam to handle it.",
    "Steam también lee tu mando real directamente ({x}): marca «Ocultar el mando real a los juegos» para que no "
    "lo vea.":
        "Steam also reads your real controller directly ({x}): tick “Hide the real controller from games” so it "
        "can't see it.",
    "🎮 Mando virtual de Steam Input": "🎮 Steam Input virtual controller",
    "⚠ Tu escritorio no tiene bandeja del sistema: al cerrar la ventana, LoroPad se cerrará.":
        "⚠ Your desktop has no system tray: closing the window will quit LoroPad.",
    "El idioma cambia al reiniciar LoroPad. ¿Reiniciar ahora?": "The language changes when LoroPad restarts. Restart now?",
    "Se desactivará el mando Xbox virtual durante el reinicio.": "The virtual Xbox controller will be turned off during the restart.",
    "Probar, calibrar y diagnosticar mandos de juego en Linux.": "Test, calibrate and troubleshoot game controllers on Linux.",
    "Proyecto no oficial: no está afiliado a Sony, Microsoft ni Nintendo.":
        "Unofficial project: not affiliated with Sony, Microsoft or Nintendo.",
    "Prueba y calibración de mandos (segundo plano)": "Controller testing and calibration (background)",
    "Si LoroPad lo ocultó para el mando virtual, desconéctalo y vuelve a conectarlo.":
        "If LoroPad hid it for the virtual controller, unplug it and plug it back in.",
    "Acabado:": "Finish:", "Relieve": "Raised", "Plano": "Flat", "Plano técnico": "Blueprint", "Retro": "Retro",
    "Translúcido": "Translucent",
    # --- 0.3.0: LoroPad (antes PadLab), Zeus, versiones nuevas y reportes
    "antes PadLab": "formerly PadLab",
    "Actualizaciones y ayuda": "Updates and help",
    "Avisarme cuando haya una versión nueva (consulta GitHub una vez al día)":
        "Tell me when there's a new version (checks GitHub once a day)",
    "Buscar ahora": "Check now", "Buscando…": "Checking…",
    "Reportar un problema…": "Report a problem…",
    "Abre GitHub con tu versión de LoroPad, tu sistema y el mando elegido ya completados.":
        "Opens GitHub with your LoroPad version, your system and the selected controller already filled in.",
    "Hay una versión nueva: <b>{v}</b> · <a href='{url}'>ver novedades y descargar</a>":
        "A new version is available: <b>{v}</b> · <a href='{url}'>see what's new and download</a>",
    "LoroPad {v} disponible": "LoroPad {v} is available",
    "Mira las novedades en Ajustes.": "See what's new in Settings.",
    "Tienes la última versión ({v}).": "You have the latest version ({v}).",
    "No pude consultar GitHub (¿sin internet?).": "Couldn't reach GitHub (no internet?).",
    "PadLab ahora se llama <b>LoroPad</b> 🦜<br><br>Quedaron ajustes del sistema con el nombre viejo: "
    "tus calibraciones guardadas, los dispositivos ocultados, el permiso para el mando virtual o la opción "
    "sin contraseña.<br><br>¿Pasarlos a LoroPad? Se mantienen igual y se borran los de PadLab. "
    "Pide tu contraseña una vez.":
        "PadLab is now called <b>LoroPad</b> 🦜<br><br>Some system settings still use the old name: your saved "
        "calibrations, hidden devices, the virtual controller permission or the password-free option.<br><br>"
        "Move them to LoroPad? They stay the same and PadLab's copies are removed. Asks for your password once.",
    "Pasar a LoroPad": "Move to LoroPad", "Ahora no": "Not now", "No volver a preguntar": "Don't ask again",
    "Listo: los ajustes de PadLab ahora son de LoroPad.": "Done: PadLab's settings now belong to LoroPad.",
    "No se pudieron pasar:": "Couldn't move them:",
    "¡Encontraste a Zeus!": "You found Zeus!",
    "¡Hola, hola! Soy <b>Zeus</b> 🦜, el loro de la casa y el que le da nombre a LoroPad."
    "<br><br>↑ ↑ ↓ ↓ ← → ← → B A… ¡yo también me lo sé!":
        "Hello, hello! I'm <b>Zeus</b> 🦜, the family parrot and the one LoroPad is named after."
        "<br><br>↑ ↑ ↓ ↓ ← → ← → B A… I know it too!",
    "¡Hola, Zeus!": "Hi, Zeus!",
}


def code_name(etype, code, letters=False):
    if etype == e.EV_KEY and code in EXTRA_NAMES:
        return EXTRA_NAMES[code]
    table = {e.EV_KEY: {**e.KEY, **e.BTN}, e.EV_ABS: e.ABS}.get(etype, {})
    n = table.get(code, f"0x{code:x}")
    if isinstance(n, (list, tuple)):
        names = ("BTN_A", "BTN_B", "BTN_X", "BTN_Y") if letters else ("BTN_SOUTH", "BTN_EAST", "BTN_NORTH", "BTN_WEST")
        prefer = [x for x in n if x in names]
        n = prefer[0] if prefer else n[0]
    return n


# ----------------------------------------------------------------------------------
#  Lectura de sysfs / udev (sin abrir el dispositivo: no requiere permisos)
# ----------------------------------------------------------------------------------
LONG_BITS = struct.calcsize("l") * 8


def sys_bits(event_name, kind):
    """Bitmask de capacidades (key, abs, ff, ...) o propiedades del dispositivo."""
    path = (f"/sys/class/input/{event_name}/device/properties" if kind == "props"
            else f"/sys/class/input/{event_name}/device/capabilities/{kind}")
    try:
        with open(path, encoding="ascii", errors="replace") as fh:
            words = fh.read().split()
    except OSError:
        return 0
    val = 0
    try:
        for w in words:
            val = (val << LONG_BITS) | int(w, 16)
    except ValueError:
        return 0
    return val


def has_bit(mask, bit):
    return bool((mask >> bit) & 1)


def sys_read(path, default=""):
    """Lee un archivo de /sys. Algunos mandos baratos traen nombres con bytes que no son UTF-8: se
    reemplazan en vez de cortar el escaneo de mandos."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return default


def udev_props(dev_path):
    try:
        rdev = os.stat(dev_path).st_rdev
        with open(f"/run/udev/data/c{os.major(rdev)}:{os.minor(rdev)}", encoding="utf-8", errors="replace") as fh:
            data = fh.read()
    except OSError:
        return {}
    props = {}
    for line in data.splitlines():
        if line.startswith("E:") and "=" in line:
            k, v = line[2:].split("=", 1)
            props[k] = v
    return props


def describe_node(dev_path):
    """Clasifica un /dev/input/eventN leyendo sysfs y udev."""
    ev = os.path.basename(dev_path)
    keys, absb = sys_bits(ev, "key"), sys_bits(ev, "abs")
    props = sys_bits(ev, "props")
    pad_buttons = any(has_bit(keys, b) for b in GAMEPAD_BTN_RANGE) or any(has_bit(keys, b) for b in DPAD_BTNS)
    sticks = has_bit(absb, e.ABS_X) and has_bit(absb, e.ABS_Y)
    hat = has_bit(absb, e.ABS_HAT0X)
    kb_keys = sum(1 for b in range(1, 249) if has_bit(keys, b))
    touch_only = has_bit(keys, e.BTN_TOUCH) and not has_bit(keys, e.BTN_SOUTH)
    accel = has_bit(props, INPUT_PROP_ACCELEROMETER)
    js_nodes = [os.path.basename(p) for p in glob.glob(f"/sys/class/input/{ev}/device/js*")]
    udev = udev_props(dev_path)
    is_joy = udev.get("ID_INPUT_JOYSTICK") == "1"
    return dict(
        path=dev_path, event=ev, name=sys_read(f"/sys/class/input/{ev}/device/name", ev),
        is_gamepad=pad_buttons and (sticks or hat) and not accel and not touch_only,
        is_joystick=is_joy, js=js_nodes,
        js_visible=[j for j in js_nodes if os.path.exists(f"/dev/input/{j}")],
        suspicious=is_joy and not pad_buttons and (kb_keys > 0 or not (sticks or hat)),
        hidden=bool(js_nodes) and not is_joy and (not pad_buttons or not os.access(dev_path, os.R_OK)),
        readable=os.access(dev_path, os.R_OK),
        vendor=sys_read(f"/sys/class/input/{ev}/device/id/vendor"),
        product=sys_read(f"/sys/class/input/{ev}/device/id/product"),
        is_virtual=sys_read(f"/sys/class/input/{ev}/device/phys") == "loropad-virtual",
    )


def hidraw_nodes(event_name):
    """Nodos /dev/hidrawN del mismo mando (algunos programas leen el mando por ahí)."""
    base = os.path.realpath(f"/sys/class/input/{event_name}/device/device")
    return [f"/dev/{os.path.basename(p)}" for p in glob.glob(os.path.join(base, "hidraw", "hidraw*"))]


def sys_driver(event_name):
    p = os.path.realpath(f"/sys/class/input/{event_name}/device/device/driver")
    return os.path.basename(p) if os.path.exists(p) else "—"


BATTERY_LEVELS = {"critical": 5, "low": 15, "normal": 55, "high": 85, "full": 100}   # capacity_level aproximado
BATTERY_LOW = 15            # % para el aviso de batería baja
BATTERY_STATUS = {"Charging": "cargando", "Discharging": "descargando", "Full": "llena",
                  "Not charging": "sin cargar"}


def battery_level(event_name, sys_root="/sys"):
    """Batería del mando según el kernel: {'percent': int o None, 'approx': bool, 'status': str} o None.
    Algunos drivers solo dan un nivel aproximado (capacity_level) en vez del porcentaje."""
    base = os.path.realpath(f"{sys_root}/class/input/{event_name}/device")
    for _ in range(4):
        for ps in sorted(glob.glob(os.path.join(base, "power_supply", "*"))):
            cap = sys_read(os.path.join(ps, "capacity"))
            level = sys_read(os.path.join(ps, "capacity_level")).lower()
            status = sys_read(os.path.join(ps, "status"))
            if not (cap or status or level in BATTERY_LEVELS):
                continue
            percent, approx = None, False
            if cap.isdigit():
                percent = max(0, min(100, int(cap)))
            elif level in BATTERY_LEVELS:
                percent, approx = BATTERY_LEVELS[level], True
            return {"percent": percent, "approx": approx, "status": status}
        if base in ("/", sys_root):
            break
        base = os.path.dirname(base)
    return None


def battery_text(info):
    """«85 % (cargando)»; «≈ 15 %» si el driver solo da un nivel aproximado."""
    if not info:
        return T("No informada por el mando")
    pct = info["percent"]
    text = ("≈ " if info["approx"] else "") + (f"{pct} %" if pct is not None else "? %")
    status = info["status"]
    if status:
        text += f" ({T(BATTERY_STATUS.get(status, status.lower()))})"
    return text


def battery_short(info):
    """«85», o «≈55» si el nivel es aproximado: para el ícono junto al reloj. «100» va solo, para que se lea."""
    return ("≈" if info["approx"] and info["percent"] < 100 else "") + str(info["percent"])


def battery_info(event_name):
    return battery_text(battery_level(event_name))


# Por qué falta la batería: el motivo depende de por dónde y con qué driver llega el mando
BATTERY_WHY_USB_XPAD = ("Por cable o con receptor USB, el driver de los mandos tipo Xbox (xpad) no lee la batería. "
                        "Si el mando tiene Bluetooth, prueba conectarlo así: muchos la informan.")
BATTERY_WHY_USB = ("Por cable o con receptor USB, este mando no le informa su batería al sistema. "
                   "Si tiene Bluetooth, prueba conectarlo así.")
BATTERY_WHY_GULIKIT = ("Este GuliKit, en modo Xbox, no le manda al sistema cuánta batería le queda. "
                       "En modo Switch puede informar un nivel aproximado, pero ahí los gatillos funcionan como "
                       "botones, sin punto medio.")
BATTERY_WHY_BT = ("El mando no le mandó su batería al sistema. Algunos tardan unos segundos después de conectarse, "
                  "y otros no la mandan nunca.")


def battery_why_missing(name, driver, bus):
    if bus == e.BUS_USB:
        return T(BATTERY_WHY_USB_XPAD if driver == "xpad" else BATTERY_WHY_USB)
    if is_gulikit(name) and driver not in ("nintendo", "hid-nintendo"):
        return T(BATTERY_WHY_GULIKIT)
    return T(BATTERY_WHY_BT)


# Algunos mandos por Bluetooth (los Xbox con firmware nuevo, por ejemplo) no se la informan al kernel sino al
# servicio de Bluetooth del sistema (BlueZ). Se le pregunta con busctl, que viene con systemd.
_BT_ADDRESS = re.compile(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}")
BLUEZ_COMMAND = ["busctl", "--system", "--json=short", "--timeout=2", "--auto-start=no", "call", "org.bluez", "/",
                 "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"]


def is_bt_address(text):
    return bool(_BT_ADDRESS.fullmatch(text or ""))


def parse_bluez_battery(output, address):
    """Batería del dispositivo con esa dirección en la respuesta de BLUEZ_COMMAND, o None."""
    tail = "/dev_" + address.upper().replace(":", "_")
    try:
        for path, ifaces in json.loads(output)["data"][0].items():
            if path.endswith(tail) and "org.bluez.Battery1" in ifaces:
                percent = ifaces["org.bluez.Battery1"]["Percentage"]["data"]
                if isinstance(percent, int) and 0 <= percent <= 100:
                    return {"percent": percent, "approx": False, "status": ""}
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        pass
    return None


def battery_is_low(info):
    return bool(info) and info["percent"] is not None and info["percent"] <= BATTERY_LOW \
        and info["status"] not in ("Charging", "Full")


# ---------------------------------------------------------------- juegos abiertos (perfiles)
_APPID_RE = re.compile(r"(?:^|\s)AppId=(\d+)(?:\s|$)")
# Programas que no son juegos aunque tengan .exe o vengan de Steam / Wine.
NOT_GAMES = {"steam", "steamwebhelper", "reaper", "pressure-vessel-wrap", "pressure-vessel-adverb", "srt-bwrap",
             "wineserver", "wine", "wine64", "wine-preloader", "wine64-preloader", "wineboot.exe", "services.exe",
             "winedevice.exe", "plugplay.exe", "explorer.exe", "rpcss.exe", "svchost.exe", "tabtip.exe",
             "conhost.exe", "start.exe", "steam.exe", "rundll32.exe", "winemenubuilder.exe", "mscorsvw.exe",
             "proton", "python3", "python", "bwrap", "lutris", "heroic", "bottles", "gamemoded",
             "crashpad_handler", "unitycrashhandler64.exe", "unitycrashhandler32.exe", "easyanticheat",
             "upc.exe", "uplaywebcore.exe", "epicgameslauncher.exe", "eosoverlayrenderer-win64-shipping.exe"}


def exe_name(path):
    """Nombre del ejecutable sin carpeta, también para rutas de Wine (C:\\Juegos\\juego.exe)."""
    return re.split(r"[\\/]", path.strip())[-1].strip().lower()


def running_processes(proc_root="/proc"):
    """[(pid, nombre, línea de comandos)] de los programas del usuario (sin leer su entorno)."""
    uid = os.getuid()
    out = []
    for d in sorted((d for d in os.listdir(proc_root) if d.isdigit()), key=int):
        base = os.path.join(proc_root, d)
        try:
            if os.stat(base).st_uid != uid:
                continue
            with open(os.path.join(base, "cmdline"), "rb") as fh:
                args = [a.decode("utf-8", "replace") for a in fh.read().split(b"\0") if a]
            with open(os.path.join(base, "comm"), encoding="utf-8", errors="replace") as fh:
                comm = fh.read().strip()
        except OSError:
            continue
        if args:
            out.append((int(d), comm, args))
    return out


def game_keys(procs):
    """Claves de juego que se pueden detectar ahora: 'steam:APPID' y 'exe:nombre'. Orden estable."""
    keys = []
    for _pid, comm, args in procs:
        line = " ".join(args)
        for appid in _APPID_RE.findall(line):          # reaper SteamLaunch AppId=1245620 -- …
            if appid != "0" and f"steam:{appid}" not in keys:
                keys.append(f"steam:{appid}")
        exe = exe_name(args[0])
        for name in (exe, comm.lower()):
            if name and name not in NOT_GAMES and f"exe:{name}" not in keys:
                keys.append(f"exe:{name}")
    return keys


def normalize_match(text):
    """Lo que escribe el usuario -> clave de detección. «1245620» o «steam:1245620» = juego de Steam."""
    text = text.strip()
    if not text:
        return ""
    low = text.lower()
    if low.startswith("steam:") and low[6:].strip().isdigit():
        return "steam:" + low[6:].strip()
    if text.isdigit():
        return "steam:" + text
    if low.startswith("exe:"):
        text = text[4:]
    name = exe_name(text)
    return f"exe:{name}" if name else ""


def match_profile(profiles, keys):
    """Primer perfil (en el orden de la lista) cuyo juego está abierto. El nombre del proceso (comm) en
    Linux se corta a 15 letras, así que un ejecutable largo también vale si coinciden sus primeras 15."""
    keyset = set(keys)
    short = {k[4:19] for k in keys if k.startswith("exe:")}
    for prof in profiles:
        if not prof.get("enabled", True):
            continue
        for m in prof.get("match", []):
            if m in keyset or (m.startswith("exe:") and len(m) > 19 and m[4:19] in short):
                return prof
    return None


def steam_library_dirs(home=None):
    home = home or os.path.expanduser("~")
    roots = [os.path.join(home, p) for p in (".local/share/Steam", ".steam/steam", ".steam/root",
                                              ".var/app/com.valvesoftware.Steam/.local/share/Steam")]
    libs = []
    for root in roots:
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        candidates = [root]
        try:
            with open(vdf, encoding="utf-8", errors="replace") as fh:
                candidates += re.findall(r'"path"\s+"([^"]+)"', fh.read())
        except OSError:
            pass
        for c in candidates:
            real = os.path.realpath(os.path.join(c, "steamapps"))
            if os.path.isdir(real) and real not in libs:
                libs.append(real)
    return libs


def steam_game_name(appid, home=None):
    for lib in steam_library_dirs(home):
        try:
            with open(os.path.join(lib, f"appmanifest_{appid}.acf"), encoding="utf-8", errors="replace") as fh:
                m = re.search(r'"name"\s+"([^"]+)"', fh.read())
        except OSError:
            continue
        if m:
            return m.group(1)
    return ""


def match_label(key, home=None):
    if key.startswith("steam:"):
        name = steam_game_name(key[6:], home)
        return (f"{name} · " if name else "") + T("Steam (AppId {n})", n=key[6:])
    return key[4:] if key.startswith("exe:") else key


def load_profiles(path=None):
    """Lee profiles.json y descarta lo que esté roto (un perfil dañado no debe impedir abrir LoroPad)."""
    try:
        with open(path or PROFILES_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    out, seen = [], set()
    for prof in data.get("profiles", []) if isinstance(data, dict) else []:
        try:
            if not isinstance(prof["match"], list) or not isinstance(prof.get("pads", {}), dict):
                continue
            match = [normalize_match(str(m)) for m in prof["match"]]
            match = [m for m in match if m]
            pads = {}
            for key, entry in prof.get("pads", {}).items():
                try:                                   # un mando dañado no se lleva al perfil entero
                    axes = {str(int(c)): [int(x) for x in v] for c, v in entry["axes"].items() if len(v) == 3}
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
                axes = {c: v for c, v in axes.items() if v[0] < v[1] and v[2] >= 0}
                if axes:
                    pads[str(key).upper()] = {"name": str(entry.get("name", "")), "axes": axes}
            pid = str(prof.get("id") or "") or f"p{len(out)}"
            while pid in seen:
                pid += "_"
            seen.add(pid)
            if match:
                out.append({"id": pid, "name": str(prof.get("name") or match_label(match[0])),
                            "match": match, "enabled": bool(prof.get("enabled", True)), "pads": pads})
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def save_profiles(profiles, path=None):
    save_json(path or PROFILES_FILE, {"version": 1, "profiles": profiles})


def new_profile_id(profiles):
    used = {p["id"] for p in profiles}
    n = len(profiles) + 1
    while f"p{n}" in used:
        n += 1
    return f"p{n}"


def profile_deadzones(entry):
    """«izq. 8 % · der. 6 %» a partir de los ejes guardados de un mando."""
    parts = []
    for codes, text in (((e.ABS_X, e.ABS_Y), "izq."), ((e.ABS_RX, e.ABS_RY, e.ABS_Z, e.ABS_RZ), "der.")):
        for c in codes:
            v = entry["axes"].get(str(c))
            if v:
                half = (v[1] - v[0]) / 2 or 1
                parts.append(f"{T(text)} {v[2] / half * 100:.0f} %")
                break
    return " · ".join(parts)


# ---------------------------------------------------------------- Steam Input
STEAM_VID = "28de"
STEAM_VIRTUAL_PIDS = {"11ff"}      # mando virtual que crea Steam Input para los juegos


def is_steam_virtual(info):
    return (info.get("vendor", "").lower() == STEAM_VID and info.get("product", "").lower() in STEAM_VIRTUAL_PIDS) \
        or info.get("name", "").lower().startswith("steam virtual")


def steam_virtual_pads(sys_root="/sys"):
    """Nombres de los mandos virtuales de Steam Input conectados ahora."""
    out = []
    for dev in sorted(glob.glob(f"{sys_root}/class/input/event*")):
        d = os.path.join(dev, "device")
        vid = sys_read(os.path.join(d, "id", "vendor")).lower()
        pid = sys_read(os.path.join(d, "id", "product")).lower()
        name = sys_read(os.path.join(d, "name"))
        if (vid == STEAM_VID and pid in STEAM_VIRTUAL_PIDS) or name.lower().startswith("steam virtual"):
            out.append(name or os.path.basename(dev))
    return out


def steam_open_nodes(nodes, proc_root="/proc"):
    """De los nodos /dev dados, cuáles tiene abiertos Steam ahora (None si Steam no está abierto)."""
    wanted = set(nodes)
    found, running = set(), False
    for pid, comm, args in running_processes(proc_root):
        if comm != "steam" and exe_name(args[0]) not in ("steam", "steam.sh"):
            continue
        running = True
        fd_dir = os.path.join(proc_root, str(pid), "fd")
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                continue
            if target in wanted:
                found.add(target)
    return sorted(found) if running else None


def detect_family(vid, name, driver):
    n = name.lower()
    if driver in ("xpad", "xpadneo", "microsoft") or "xbox" in n or "x-box" in n or vid == 0x045E:
        return "xbox"
    if driver in ("playstation", "sony") or vid == 0x054C or any(
            k in n for k in ("dualsense", "dualshock", "playstation", "ps4", "ps5")):
        return "playstation"
    if driver == "nintendo" or vid == 0x057E or any(k in n for k in ("pro controller", "joy-con", "nintendo")):
        return "nintendo"
    if vid == 0x3537:                                  # GameSir: forma y letras de Xbox, en cualquiera de sus modos
        return "xbox"
    return "generic"


# ----------------------------------------------------------------------------------
#  Permisos de administrador (solo para cambios permanentes)
# ----------------------------------------------------------------------------------
def save_json(path, data):
    """Escribe el JSON en un archivo aparte y lo reemplaza de una vez: si se corta la luz a mitad,
    queda el archivo anterior entero en vez de uno roto."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


_NODE_RE = re.compile(r"^/dev/(input/(event|js)\d+|hidraw\d+)$")
_SYS_RE = re.compile(r"^/sys/class/(input/(event|js)\d+|hidraw/hidraw\d+)$")


def safe_hidden_entry(dev, mode, sysp):
    """La anotación se usa como administrador: solo nodos de mandos y permisos normales (sin ejecución
    ni bits especiales), para que nadie pueda usarla para cambiar permisos de otros archivos."""
    return bool(_NODE_RE.fullmatch(dev) and _SYS_RE.fullmatch(sysp)) and mode & ~0o666 == 0 and mode & 0o600 == 0o600


def helper_ready():
    """True si está instalada la opción sin contraseña (ayudante + regla de polkit)."""
    return os.access(HELPER_PATH, os.X_OK) and os.path.exists(POLICY_PATH)


def bundled(name):
    """Contenido de un archivo que viene con LoroPad (loropad-helper, la regla de polkit)."""
    try:
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def helper_outdated():
    try:
        with open(HELPER_PATH, encoding="utf-8") as fh:
            return bundled("loropad-helper") not in (None, fh.read())
    except OSError:
        return False


def _wait(proc):
    """Espera un proceso (pkexec) sin congelar la ventana mientras se escribe la contraseña."""
    app = QApplication.instance()
    while proc.poll() is None:
        if app is not None:
            app.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
        time.sleep(0.03)
    return proc.communicate()


def run_helper(args):
    """Ejecuta el ayudante con pkexec (sin contraseña si la regla de polkit está instalada)."""
    if not shutil.which("pkexec"):
        return False, T("No encontré pkexec (polkit); no puedo pedir permisos de administrador.")
    proc = subprocess.Popen(["pkexec", HELPER_PATH] + list(args), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    out, err = _wait(proc)
    if proc.returncode in (126, 127):
        return False, T("Se canceló la autorización.")
    if proc.returncode != 0:
        return False, (err or out or T("Error desconocido")).strip()
    return True, ""


def hide_nodes(devs):
    if helper_ready():
        return run_helper(["hide"] + list(devs))
    return run_as_root({}, "chmod 600 " + " ".join(shlex.quote(d) for d in devs))


def restore_nodes(entries):
    """entries = [(nodo, permiso original, ruta /sys)]: devuelve cada permiso y avisa 'conectado'."""
    entries = [en for en in entries if safe_hidden_entry(*en)]
    if not entries:
        return True, ""
    if helper_ready():
        return run_helper(["restore"] + [f"{d}:{m & 0o777:o}" for d, m, _ in entries])
    return run_as_root({}, restore_cmd(entries))


def restore_cmd(entries):
    """Comando (como root) que devuelve a cada nodo su permiso original y avisa al sistema que el mando
    "se conectó" otra vez (como al enchufarlo), para que Steam/SDL/Wine lo vuelvan a abrir."""
    q = shlex.quote
    entries = [en for en in entries if safe_hidden_entry(*en)]
    chmods = " ; ".join(f"{{ [ -e {q(d)} ] && chmod {m & 0o777:o} {q(d)} ; }}" for d, m, _ in entries)
    syss = " ".join(q(sp) for _, _, sp in entries)
    return f"{chmods} ; udevadm trigger --action=add {syss} ; true"


def run_as_root(files, after_cmd, elevate=("pkexec",)):
    """Copia {destino: contenido} (None = borrar) y ejecuta after_cmd como administrador, con pkexec
    (ventana de contraseña) o con sudo (en la terminal). Devuelve (ok, mensaje)."""
    if not shutil.which(elevate[0]):
        return False, T("No encontré pkexec (polkit); no puedo pedir permisos de administrador.")
    tmpdir = tempfile.mkdtemp(prefix="loropad-")
    parts = []
    for i, (dest, content) in enumerate(files.items()):
        if content is None:
            parts.append(f"rm -f {shlex.quote(dest)}")
            continue
        tmp = os.path.join(tmpdir, f"{i}-{os.path.basename(dest)}")    # dos destinos con el mismo nombre no se pisan
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp, 0o644)
        parts.append(f"install -D -m 644 {shlex.quote(tmp)} {shlex.quote(dest)}")
    parts.append(after_cmd)
    proc = subprocess.Popen(list(elevate) + ["/bin/sh", "-c", " && ".join(parts)], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    out, err = _wait(proc)
    r = subprocess.CompletedProcess(proc.args, proc.returncode, out, err)
    shutil.rmtree(tmpdir, ignore_errors=True)
    if r.returncode in (126, 127):
        return False, T("Se canceló la autorización.")
    if r.returncode != 0:
        return False, (r.stderr or r.stdout or T("Error desconocido")).strip()
    return True, ""


# ----------------------------------------------------------------------------------
#  De PadLab a LoroPad (hasta la 0.2.6 se llamaba PadLab)
# ----------------------------------------------------------------------------------
def migrate_user_config():
    """Pasa la configuración de PadLab (calibraciones, asignaciones, nombres, ajustes, mandos ocultos) a
    LoroPad y quita su inicio automático. Devuelve True si PadLab se iniciaba al encender la PC."""
    if os.path.isdir(LEGACY_CONF_DIR) and not os.path.exists(CONF_DIR):
        try:
            os.rename(LEGACY_CONF_DIR, CONF_DIR)
            old, new = os.path.join(CONF_DIR, "padlab.conf"), os.path.join(CONF_DIR, "loropad.conf")
            if os.path.exists(old) and not os.path.exists(new):
                os.rename(old, new)
        except OSError:
            pass
    if os.path.lexists(LEGACY_AUTOSTART):
        try:
            os.remove(LEGACY_AUTOSTART)
            return True
        except OSError:
            pass
    return False


def legacy_system_files():
    """Archivos del sistema que dejó PadLab (ayudante, calibraciones, permisos de mandos virtuales…)."""
    fixed = [p for p in (LEGACY_HELPER, LEGACY_POLICY, LEGACY_HWDB, LEGACY_UINPUT_RULE, LEGACY_UINPUT_MODULE)
             if os.path.lexists(p)]
    return fixed + sorted(glob.glob(LEGACY_HIDE_GLOB))


def _renamed_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().replace("PadLab", APP_NAME)
    except OSError:
        return None


def legacy_migration_plan():
    """Lo que hay que hacer como administrador para pasar a LoroPad los archivos del sistema de PadLab:
    ({destino: contenido, o None para borrar}, comando final). Primero se instalan los nuevos y recién
    después se borran los viejos: si algo falla, no se pierde nada. (None, None) si no queda nada."""
    import fnmatch
    old = legacy_system_files()
    if not old:
        return None, None
    files, cmds = {}, []
    if LEGACY_HELPER in old:                     # tenía la opción sin contraseña: sigue igual con LoroPad
        helper, policy = bundled("loropad-helper"), bundled("io.github.mbejutactico.loropad.policy")
        if helper and policy:
            files[HELPER_PATH], files[POLICY_PATH] = helper, policy
            cmds.append(f"chown root:root {HELPER_PATH} && chmod 755 {HELPER_PATH}")
    uinput = LEGACY_UINPUT_RULE in old or LEGACY_UINPUT_MODULE in old
    if uinput:
        files[UINPUT_RULE], files[UINPUT_MODULE] = UINPUT_RULE_TEXT, "uinput\n"
    hwdb = LEGACY_HWDB in old
    if hwdb and not os.path.exists(HWDB_FILE):  # las calibraciones guardadas se conservan
        text = _renamed_text(LEGACY_HWDB)
        if text is not None:
            files[HWDB_FILE] = text
    hides = [p for p in old if fnmatch.fnmatch(p, LEGACY_HIDE_GLOB)]
    for p in hides:                              # dispositivos ocultados a los juegos
        new = os.path.join(os.path.dirname(p), os.path.basename(p).replace("61-padlab-hide-", "61-loropad-hide-"))
        text = _renamed_text(p)
        if text is not None and not os.path.exists(new):
            files[new] = text
    for p in old:
        files[p] = None
    if hwdb:
        cmds.append("systemd-hwdb update")
    # Avisarle a udev es para no tener que reconectar los mandos: si falla, lo importante ya está hecho
    soft = (["udevadm control --reload-rules"] if uinput or hides else []) + \
        (["udevadm trigger --subsystem-match=input --action=change"] if hwdb or hides else [])
    if soft:
        cmds.append("{ " + "; ".join(soft) + "; true; }")
    return files, " && ".join(cmds) or "true"


def autostart_exec():
    """Cómo abrir LoroPad en segundo plano al encender la PC."""
    launcher = shutil.which("loropad") or os.path.expanduser("~/.local/bin/loropad")
    if APPIMAGE:                       # desde un AppImage: el archivo .AppImage, no su carpeta temporal
        return f'"{APPIMAGE}" --tray'
    if os.path.exists(launcher):
        return f'"{launcher}" --tray'
    return f'"{sys.executable}" "{os.path.abspath(__file__)}" --tray'


def write_autostart():
    os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
    with open(AUTOSTART_FILE, "w", encoding="utf-8") as fh:
        fh.write(f"[Desktop Entry]\nType=Application\nName={APP_NAME}\n"
                 f"Comment={T('Prueba y calibración de mandos (segundo plano)')}\n"
                 f"Exec={autostart_exec()}\nIcon=loropad\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def migrate_from_padlab_cli():
    """loropad --migrar-padlab (lo usa install.sh): configuración y archivos del sistema, con sudo."""
    if migrate_user_config():
        write_autostart()
        print("Inicio automático: ahora abre LoroPad.")
    old = legacy_system_files()
    files, after = legacy_migration_plan()
    if not files:
        print("No quedan ajustes del sistema de PadLab.")
        return 0
    print("Ajustes del sistema de PadLab que pasan a LoroPad (calibraciones, mandos ocultos, permisos):")
    for f in old:
        print("   " + f)
    elevate = ("sudo",) if sys.stdin.isatty() and shutil.which("sudo") else ("pkexec",)
    ok, msg = run_as_root(files, after, elevate)
    print("Listo: ahora son de LoroPad." if ok else
          "No se pudieron pasar: " + msg + "\nLoroPad te lo va a ofrecer de nuevo al abrirlo.")
    return 0 if ok else 1


# ----------------------------------------------------------------------------------
#  Versiones nuevas y reportes
# ----------------------------------------------------------------------------------
def parse_version(text):
    nums = [int(n) for n in re.findall(r"\d+", text or "")[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(latest, current=APP_VERSION):
    return bool(re.search(r"\d", latest or "")) and parse_version(latest) > parse_version(current)


def fetch_latest_release(timeout=8):
    """(versión, página) del último release publicado en GitHub. Solo se envía la versión de LoroPad."""
    import urllib.request
    req = urllib.request.Request(RELEASES_API, headers={"Accept": "application/vnd.github+json",
                                                        "User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return str(data.get("tag_name", "")).lstrip("vV"), data.get("html_url") or RELEASES_URL


def os_pretty_name():
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"')
        except OSError:
            continue
    return "Linux"


def report_url(pad=None):
    """Página para reportar un fallo en GitHub, con la versión, el sistema y el mando ya completados."""
    import platform
    import urllib.parse
    how = "AppImage" if APPIMAGE else "AUR" if HERE.startswith("/usr/share/") else "install.sh"
    lines = [f"{APP_NAME} {APP_VERSION} ({how})", os_pretty_name(), f"kernel {platform.release()}",
             f"{os.environ.get('XDG_SESSION_TYPE', '?')} {os.environ.get('XDG_CURRENT_DESKTOP', '?')}"]
    if pad is not None:
        lines.append(f"Mando: {pad.name} ({pad.vid:04x}:{pad.pid:04x}, driver {pad.driver or '?'})")
    params = {"template": "01-fallo.yml", "sistema": "\n".join(lines), "forma": how}
    return ISSUES_URL + "?" + urllib.parse.urlencode(params)


# ----------------------------------------------------------------------------------
#  Zeus (↑ ↑ ↓ ↓ ← → ← → B A con el mando)
# ----------------------------------------------------------------------------------
KONAMI_DIRS = ("up", "up", "down", "down", "left", "right", "left", "right")
# B y A: en un mando de Xbox la B es la de la derecha y la A la de abajo; con nombres de Nintendo, al revés
KONAMI_CODES = (KONAMI_DIRS + ("east", "south"), KONAMI_DIRS + ("south", "east"))


class KonamiTracker:
    """Reconoce el código Konami: cada botón NUEVO que se aprieta entra a la lista; si se tarda mucho
    entre uno y otro, se empieza de nuevo."""

    def __init__(self, timeout=2.0):
        self.timeout = timeout
        self.history = deque(maxlen=len(KONAMI_CODES[0]))
        self.held = set()
        self.last = 0.0

    def feed(self, held, now=None):
        now = time.monotonic() if now is None else now
        pressed = [t for t in ("up", "down", "left", "right", "south", "east") if t in held and t not in self.held]
        self.held = set(held)
        for token in pressed:
            if now - self.last > self.timeout:
                self.history.clear()
            self.last = now
            self.history.append(token)
            if tuple(self.history) in KONAMI_CODES:
                self.history.clear()
                return True
        return False


def pad_tokens(pad):
    """Lo que el código Konami mira del mando: la cruceta y los botones de abajo y de la derecha."""
    x, y = pad.dpad()
    held = {name for name, on in (("up", y < 0), ("down", y > 0), ("left", x < 0), ("right", x > 0)) if on}
    for role in ("south", "east"):
        code = pad.role_codes.get(role)
        if code is not None and code in pad.pressed:
            held.add(role)
    return held


# ----------------------------------------------------------------------------------
#  Un mando abierto
# ----------------------------------------------------------------------------------
class Pad:
    def __init__(self, info):
        self.info = info
        self.path = info["path"]
        self.event = info["event"]
        self.dev = evdev.InputDevice(self.path)
        self.name = self.dev.name          # nombre que da el mando (se usa para detectar marca y modelo)
        self.label = self.name             # nombre que se muestra (el usuario puede cambiarlo)
        self.uniq = (getattr(self.dev, "uniq", "") or "").strip()
        self.vid, self.pid = self.dev.info.vendor, self.dev.info.product
        self.bus = self.dev.info.bustype
        self.driver = sys_driver(self.event)
        self.auto_family = detect_family(self.vid, self.name, self.driver)
        caps = self.dev.capabilities(absinfo=True)
        self.keys = sorted(caps.get(e.EV_KEY, []))
        self.layout = button_layout(self.vid, self.auto_family, self.keys,
                                    [code for code, _ai in caps.get(e.EV_ABS, [])], self.driver)
        self.letter_names = self.driver in LETTER_ORDER_DRIVERS or self.layout == "android"
        if self.layout == "bt-hid":
            self.base_role_codes = {r: c for r, c in BT_HID_ROLE_CODES.items() if c in self.keys}
        else:
            self.base_role_codes = dict(XPAD_ROLE_CODES) if self.letter_names else role_codes_for(self.driver)
        self.custom_map = False
        self.set_role_codes(self.base_role_codes)
        self.absinfo = {code: ai for code, ai in caps.get(e.EV_ABS, [])}
        self.original_absinfo = dict(self.absinfo)
        self.can_rumble = e.FF_RUMBLE in self.dev.capabilities().get(e.EV_FF, [])
        self.abs = {code: ai.value for code, ai in self.absinfo.items()}
        self.pressed = set()
        self.syn_times = deque(maxlen=2000)
        self._rum_id = None
        self.listeners = []
        self.dirty = True
        self.notifier = QSocketNotifier(self.dev.fd, QSocketNotifier.Read)
        self.notifier.activated.connect(self._read)
        self.disconnected = False
        self._map_axes()

    def set_role_codes(self, codes):
        self.role_codes = dict(codes)
        self.code_role = {v: k for k, v in self.role_codes.items()}
        self.dirty = True

    def apply_mapping(self, mapping):
        """Asignación hecha con el asistente (botón de Xbox -> código): la usan la pantalla y el mando virtual."""
        if not mapping:
            self.custom_map = False
            self.set_role_codes(self.base_role_codes)
            return
        used = set(mapping.values())
        codes = {r: c for r, c in self.base_role_codes.items() if c not in used and r not in mapping}
        codes.update({r: int(c) for r, c in mapping.items()})
        self.custom_map = True
        self.set_role_codes(codes)

    # --- ejes según el tipo de mando ---
    def _map_axes(self):
        a = self.absinfo
        self.left = (e.ABS_X, e.ABS_Y) if e.ABS_X in a and e.ABS_Y in a else None
        if e.ABS_RX in a and e.ABS_RY in a:
            self.right = (e.ABS_RX, e.ABS_RY)
            self.triggers = (e.ABS_Z if e.ABS_Z in a else None, e.ABS_RZ if e.ABS_RZ in a else None)
        elif e.ABS_Z in a and e.ABS_RZ in a:
            self.right = (e.ABS_Z, e.ABS_RZ)
            self.triggers = (e.ABS_BRAKE if e.ABS_BRAKE in a else None, e.ABS_GAS if e.ABS_GAS in a else None)
        else:
            self.right = None
            self.triggers = (None, None)
        self.hat = (e.ABS_HAT0X, e.ABS_HAT0Y) if e.ABS_HAT0X in a else None
        self.standard_buttons = e.BTN_SOUTH in self.keys
        self.axis_role = {}
        if self.left:
            self.axis_role.update({self.left[0]: "Stick izquierdo X", self.left[1]: "Stick izquierdo Y"})
        if self.right:
            self.axis_role.update({self.right[0]: "Stick derecho X", self.right[1]: "Stick derecho Y"})
        if self.triggers[0] is not None:
            self.axis_role[self.triggers[0]] = "Gatillo izquierdo"
        if self.triggers[1] is not None:
            self.axis_role[self.triggers[1]] = "Gatillo derecho"

    def refresh_absinfo(self):
        for code in list(self.absinfo):
            try:
                self.absinfo[code] = self.dev.absinfo(code)
            except OSError:
                pass
        self.dirty = True

    def _read(self):
        try:
            for ev in self.dev.read():
                if ev.type == e.EV_ABS:
                    self.abs[ev.code] = ev.value
                elif ev.type == e.EV_KEY:
                    (self.pressed.add if ev.value else self.pressed.discard)(ev.code)
                elif ev.type == e.EV_SYN and ev.code == e.SYN_REPORT:
                    self.syn_times.append(ev.timestamp())
                    self.dirty = True
                    for cb in self.listeners:
                        cb(self)
        except BlockingIOError:
            pass
        except OSError:
            self.close()

    def close(self):
        self.disconnected = True
        try:
            self.notifier.setEnabled(False)
            self.dev.close()
        except Exception:
            pass

    # --- valores normalizados ---
    def norm(self, code):
        """-1..1 (sticks)."""
        if code is None or code not in self.absinfo:
            return 0.0
        ai = self.absinfo[code]
        half = (ai.max - ai.min) / 2 or 1
        mid = (ai.max + ai.min) / 2
        return max(-1.0, min(1.0, (self.abs.get(code, mid) - mid) / half))

    def norm01(self, code):
        """0..1 (gatillos)."""
        if code is None or code not in self.absinfo:
            return 0.0
        ai = self.absinfo[code]
        rng = (ai.max - ai.min) or 1
        return max(0.0, min(1.0, (self.abs.get(code, ai.min) - ai.min) / rng))

    def deadzone(self, code):
        if code is None or code not in self.absinfo:
            return 0.0
        ai = self.absinfo[code]
        half = (ai.max - ai.min) / 2 or 1
        return min(1.0, ai.flat / half)

    def dpad(self):
        if self.hat:
            return (self.abs.get(self.hat[0], 0), self.abs.get(self.hat[1], 0))
        x = (e.BTN_DPAD_RIGHT in self.pressed) - (e.BTN_DPAD_LEFT in self.pressed)
        y = (e.BTN_DPAD_DOWN in self.pressed) - (e.BTN_DPAD_UP in self.pressed)
        return (x, y)

    def report_rate(self):
        times = self.syn_times
        if len(times) < 5:
            return None
        now = times[-1]
        if time.time() - now > 0.5:
            return None
        # Solo el último segundo, recorriendo desde el final (antes se recorrían los 2000 guardados, 60 veces
        # por segundo). Los reportes llegan en orden, así que al primero más viejo que 1 s se puede parar.
        count, first = 0, now
        for t in reversed(times):
            if now - t > 1.0:
                break
            count += 1
            first = t
        if count < 5:
            return None
        span = now - first
        return (count - 1) / span if span > 0 else None

    # --- vibración ---
    def rumble(self, strong, weak, ms=900):
        rum = ff.Rumble(strong_magnitude=int(strong * 0xFFFF), weak_magnitude=int(weak * 0xFFFF))
        effect = ff.Effect(e.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(ms, 0),
                           ff.EffectType(ff_rumble_effect=rum))
        eid = self.dev.upload_effect(effect)
        self.dev.write(e.EV_FF, eid, 1)
        QTimer.singleShot(ms + 200, lambda: self._erase(eid))

    def _erase(self, eid):
        try:
            self.dev.erase_effect(eid)
        except OSError:
            pass

    def set_rumble(self, strong, weak, ms):
        """Vibración continua reutilizando un solo efecto (para reenviar la de los juegos)."""
        if not self.can_rumble:
            return
        try:
            if strong <= 0 and weak <= 0:
                if self._rum_id is not None:
                    self.dev.write(e.EV_FF, self._rum_id, 0)
                return
            rum = ff.Rumble(strong_magnitude=int(strong), weak_magnitude=int(weak))
            rid = self._rum_id
            effect = ff.Effect(e.FF_RUMBLE, -1 if rid is None else rid, 0, ff.Trigger(0, 0),
                               ff.Replay(max(1, min(int(ms), 30000)), 0), ff.EffectType(ff_rumble_effect=rum))
            self._rum_id = self.dev.upload_effect(effect)
            self.dev.write(e.EV_FF, self._rum_id, 1)
        except OSError:
            self._rum_id = None

    @property
    def key_id(self):
        return f"{self.vid:04X}:{self.pid:04X}"

    @property
    def alias_key(self):
        """Clave del nombre personalizado: por mando (MAC de Bluetooth o número de serie) si el mando la
        informa; si no, por modelo (VID:PID)."""
        ident = re.sub(r"[^0-9A-Za-z:._-]", "_", self.uniq)[:64]
        return f"alias/{ident or self.key_id}"

    @property
    def style_key(self):
        """Clave del estilo elegido (dibujo y posición de los botones): por mando, igual que el nombre."""
        return "style/" + self.alias_key.split("/", 1)[1].upper()     # cada driver escribe la dirección a su modo

    @property
    def match_key(self):
        """Un botón de mando de este dispositivo (en hex, como en el modalias del kernel), para que la
        calibración guardada no se aplique a otros dispositivos con el mismo VID:PID."""
        pad_keys = [k for k in self.keys if 0x120 <= k <= 0x13F]
        keys = pad_keys or self.keys
        return f"{min(keys):X}" if keys else None


# ----------------------------------------------------------------------------------
#  Mando Xbox virtual (uinput)
# ----------------------------------------------------------------------------------
VIRTUAL_PHYS = "loropad-virtual"
VIRTUAL_ROLES = ("south", "east", "west", "north", "tl", "tr", "tl2", "tr2",
                 "select", "start", "mode", "thumbl", "thumbr")
ROLE_TEXT = dict(south="A (abajo)", east="B (derecha)", west="X (izquierda)", north="Y (arriba)",
                 tl="LB (hombro izq.)", tr="RB (hombro der.)", tl2="LT (gatillo izq.)",
                 tr2="RT (gatillo der.)", select="Back / Select", start="Start", mode="Guía / Home",
                 thumbl="Clic stick izquierdo", thumbr="Clic stick derecho")
UINPUT_RULE = "/etc/udev/rules.d/61-loropad-uinput.rules"
UINPUT_MODULE = "/etc/modules-load.d/loropad-uinput.conf"
UINPUT_RULE_TEXT = ('# Creado por LoroPad: permite al usuario de la sesión crear mandos virtuales\n'
                    'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n')


def uinput_ready():
    return os.access("/dev/uinput", os.W_OK)


def default_mapping(pad):
    """Mapeo rol -> código. Mandos estándar: directo. Genéricos: una suposición (mejor usar el asistente)."""
    if pad.standard_buttons:
        return {r: pad.role_codes[r] for r in VIRTUAL_ROLES if pad.role_codes.get(r) in pad.keys}
    generic = [c for c in pad.keys if c in GAMEPAD_BTN_RANGE]
    order = ("south", "east", "west", "north", "tl", "tr", "tl2", "tr2", "select", "start", "thumbl", "thumbr", "mode")
    return dict(zip(order, generic))


class VirtualXbox:
    """Crea un mando de Xbox 360 virtual que copia en tiempo real a un mando físico."""
    STICK = evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)
    TRIG = evdev.AbsInfo(0, 0, 255, 0, 0, 0)
    HAT = evdev.AbsInfo(0, -1, 1, 0, 0, 0)
    KEYS = [XPAD_ROLE_CODES[r] for r in VIRTUAL_ROLES if r not in ("tl2", "tr2")]

    def __init__(self, pad, mapping, grab=True):
        self.pad, self.map = pad, dict(mapping)
        caps = {
            e.EV_KEY: self.KEYS,
            e.EV_ABS: [(e.ABS_X, self.STICK), (e.ABS_Y, self.STICK), (e.ABS_RX, self.STICK),
                       (e.ABS_RY, self.STICK), (e.ABS_Z, self.TRIG), (e.ABS_RZ, self.TRIG),
                       (e.ABS_HAT0X, self.HAT), (e.ABS_HAT0Y, self.HAT)],
            e.EV_FF: [e.FF_RUMBLE],
        }
        # Mismo nombre e ID que un mando de Xbox 360 con cable: así lo reconocen juegos, Wine y emuladores.
        self.ui = evdev.UInput(caps, name="Microsoft X-Box 360 pad", vendor=0x045E, product=0x028E,
                               version=0x0110, bustype=e.BUS_USB, phys=VIRTUAL_PHYS, max_effects=16)
        self.last = {}
        self.effects = {}
        self.grabbed = False
        if grab:
            try:
                pad.dev.grab()          # el mando real deja de enviar eventos a otros programas
                self.grabbed = True
            except OSError:
                pass
        self.notifier = QSocketNotifier(self.ui.fd, QSocketNotifier.Read)
        self.notifier.activated.connect(self._ff_events)
        pad.listeners.append(self.on_report)
        self.on_report(pad)

    # --- entrada: mando real -> virtual ---
    def _stick(self, axes):
        if not axes:
            return 0, 0
        x, y = self.pad.norm(axes[0]), self.pad.norm(axes[1])
        dz = max(self.pad.deadzone(axes[0]), 0.01)   # mínimo 1 %: los sticks de 8 bits no tienen centro exacto
        m = (x * x + y * y) ** 0.5
        if m <= dz or m == 0:
            return 0, 0
        k = min(1.0, (m - dz) / (1 - dz if dz < 1 else 1)) / m
        return int(round(max(-1, min(1, x * k)) * 32767)), int(round(max(-1, min(1, y * k)) * 32767))

    def _trigger(self, axis, role):
        if axis is not None:
            return int(round(self.pad.norm01(axis) * 255))
        code = self.map.get(role)
        return 255 if code is not None and code in self.pad.pressed else 0

    def values(self):
        pad = self.pad
        out = {}
        if pad is None:                  # mando real desconectado: todo suelto y centrado
            for r in VIRTUAL_ROLES:
                if r not in ("tl2", "tr2"):
                    out[(e.EV_KEY, XPAD_ROLE_CODES[r])] = 0
            for code in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY, e.ABS_Z, e.ABS_RZ, e.ABS_HAT0X, e.ABS_HAT0Y):
                out[(e.EV_ABS, code)] = 0
            return out
        for r in VIRTUAL_ROLES:
            if r in ("tl2", "tr2"):
                continue
            code = self.map.get(r)
            out[(e.EV_KEY, XPAD_ROLE_CODES[r])] = int(code is not None and code in pad.pressed)
        lx, ly = self._stick(pad.left)
        rx, ry = self._stick(pad.right)
        hx, hy = pad.dpad()
        out.update({(e.EV_ABS, e.ABS_X): lx, (e.EV_ABS, e.ABS_Y): ly,
                    (e.EV_ABS, e.ABS_RX): rx, (e.EV_ABS, e.ABS_RY): ry,
                    (e.EV_ABS, e.ABS_Z): self._trigger(pad.triggers[0], "tl2"),
                    (e.EV_ABS, e.ABS_RZ): self._trigger(pad.triggers[1], "tr2"),
                    (e.EV_ABS, e.ABS_HAT0X): int(hx), (e.EV_ABS, e.ABS_HAT0Y): int(hy)})
        return out

    def on_report(self, _pad):
        changed = False
        for (etype, code), val in self.values().items():
            if self.last.get((etype, code)) != val:
                self.ui.write(etype, code, val)
                self.last[(etype, code)] = val
                changed = True
        if changed:
            self.ui.syn()

    # --- salida: vibración de los juegos -> mando real ---
    def _ff_events(self):
        try:
            for ev in self.ui.read():
                if ev.type == e.EV_UINPUT and ev.code == e.UI_FF_UPLOAD:
                    up = self.ui.begin_upload(ev.value)
                    eff = up.effect
                    if eff.type == e.FF_RUMBLE:
                        r = eff.u.ff_rumble_effect
                        self.effects[eff.id] = (r.strong_magnitude, r.weak_magnitude, eff.ff_replay.length or 1000)
                    up.retval = 0
                    self.ui.end_upload(up)
                elif ev.type == e.EV_UINPUT and ev.code == e.UI_FF_ERASE:
                    er = self.ui.begin_erase(ev.value)
                    self.effects.pop(er.effect_id, None)
                    er.retval = 0
                    self.ui.end_erase(er)
                elif ev.type == e.EV_FF and ev.code in self.effects:
                    s, w, ms = self.effects[ev.code]
                    if self.pad is None:
                        continue
                    if ev.value > 0:
                        self.pad.set_rumble(s, w, ms)
                    else:
                        self.pad.set_rumble(0, 0, 0)
        except (BlockingIOError, OSError):
            pass

    def detach(self):
        """El mando real se desconectó: el virtual SIGUE existiendo (el juego no lo pierde),
        con todos los botones soltados y los sticks centrados, a la espera de que vuelva."""
        pad = self.pad
        if pad is None:
            return
        if self.on_report in pad.listeners:
            pad.listeners.remove(self.on_report)
        if self.grabbed:
            try:
                pad.dev.ungrab()
            except (OSError, ValueError):
                pass
        self.grabbed = False
        self.pad = None
        self.on_report(None)

    def attach(self, pad, mapping=None, grab=True):
        """El mando real volvió: el mismo mando virtual vuelve a copiarlo."""
        self.detach()
        self.pad = pad
        if mapping is not None:
            self.map = dict(mapping)
        if grab:
            try:
                pad.dev.grab()
                self.grabbed = True
            except OSError:
                pass
        pad.listeners.append(self.on_report)
        self.on_report(pad)

    def close(self):
        pad = self.pad
        self.detach()
        try:
            self.notifier.setEnabled(False)
        except Exception:
            pass
        if pad is not None:
            pad.set_rumble(0, 0, 0)
        try:
            self.ui.close()
        except Exception:
            pass


# ----------------------------------------------------------------------------------
#  Dibujo del mando
# ----------------------------------------------------------------------------------
# Colores del cuerpo (el usuario elige uno; "on" es el color de lo presionado)
BODY_COLORS = {
    "oscuro": dict(name="Oscuro", body="#2f333a", edge="#4b515b", part="#454a53", knob="#5b616b",
                   text="#eceff4", dim="#9aa3ad", on="#3daee9", panel="#3a3f47"),
    "claro": dict(name="Claro", body="#e8ebef", edge="#a9b1bb", part="#c9ced6", knob="#b3bac4",
                  text="#262a30", dim="#6b737d", on="#2f8fd0", panel="#d6dae0"),
    "rojo": dict(name="Rojo", body="#8c2a2a", edge="#b85454", part="#6b1f1f", knob="#a33e3e",
                 text="#fbeaea", dim="#e0a9a9", on="#ffc94d", panel="#7a2525"),
    "azul": dict(name="Azul", body="#1f4c86", edge="#4a76b0", part="#163a68", knob="#2f5e9c",
                 text="#eaf2fc", dim="#a7c2e3", on="#ffb43c", panel="#1b4377"),
    "verde": dict(name="Verde", body="#24614a", edge="#4f8c72", part="#1b4a38", knob="#2f7559",
                  text="#e9f7f0", dim="#a3d1bd", on="#ffd166", panel="#205540"),
    "morado": dict(name="Morado", body="#55358a", edge="#7f62b3", part="#41276c", knob="#6646a0",
                   text="#f1ecfa", dim="#c3b3e2", on="#5ee0c8", panel="#4b2f7a"),
}

# Diseños propios inspirados en la DISTRIBUCIÓN de cada tipo de mando (no son copias de mandos reales).
# Coordenadas sobre un lienzo de 620 x 380.
LAYOUTS = {
    "xbox": dict(  # sticks desplazados, botón guía arriba al centro
        body=[("rrect", 80, 92, 460, 212, 84), ("ellipse", 66, 150, 170, 215), ("ellipse", 384, 150, 170, 215)],
        lt=(110, 8, 110, 30), rt=(400, 8, 110, 30), lb=(105, 48, 125, 26), rb=(390, 48, 125, 26),
        lstick=(165, 172), dpad=(238, 262), rstick=(382, 262), face=(455, 172), gap=35,
        select=("pill", (255, 160, 46, 20)), start=("pill", (319, 160, 46, 20)), mode=((310, 120), 19),
        capture=None, panel=None, badge=(230, 196, 160, 16)),
    "playstation": dict(  # sticks simétricos abajo, panel central
        body=[("rrect", 68, 90, 484, 222, 70), ("ellipse", 48, 140, 170, 236), ("ellipse", 402, 140, 170, 236)],
        lt=(100, 8, 112, 30), rt=(408, 8, 112, 30), lb=(96, 48, 124, 24), rb=(400, 48, 124, 24),
        lstick=(238, 262), dpad=(148, 160), rstick=(382, 262), face=(472, 160), gap=35,
        select=("pill", (196, 102, 38, 16)), start=("pill", (386, 102, 38, 16)), mode=((310, 224), 13),
        capture=None, panel=(240, 98, 140, 74), badge=(230, 180, 160, 16)),
    "nintendo": dict(  # cuerpo más plano, − y + redondos, botón de captura
        body=[("rrect", 76, 88, 468, 216, 72), ("ellipse", 72, 168, 150, 190), ("ellipse", 398, 168, 150, 190)],
        lt=(112, 8, 108, 30), rt=(400, 8, 108, 30), lb=(108, 48, 118, 24), rb=(394, 48, 118, 24),
        lstick=(165, 165), dpad=(236, 255), rstick=(384, 255), face=(455, 165), gap=34,
        select=("circle", (262, 122), 12), start=("circle", (358, 122), 12), mode=((340, 176), 14),
        capture=(266, 166, 20, 20), panel=None, badge=(230, 194, 160, 16)),
    "generic": dict(  # clásico: cruceta y botones arriba, sticks abajo al centro
        body=[("rrect", 72, 96, 476, 212, 75), ("ellipse", 64, 150, 150, 200), ("ellipse", 406, 150, 150, 200)],
        lt=(112, 10, 108, 30), rt=(400, 10, 108, 30), lb=(108, 52, 118, 26), rb=(394, 52, 118, 26),
        lstick=(246, 252), dpad=(162, 168), rstick=(374, 252), face=(458, 168), gap=34,
        select=("pill", (260, 150, 46, 20)), start=("pill", (314, 150, 46, 20)), mode=((310, 196), 14),
        capture=None, panel=None, badge=(230, 116, 160, 16)),
}


def build_shape(spec):
    path = QPainterPath()
    for kind, *a in spec:
        part = QPainterPath()
        if kind == "rrect":
            part.addRoundedRect(QRectF(*a[:4]), a[4], a[4])
        else:
            part.addEllipse(QRectF(*a))
        path = part if path.isEmpty() else path.united(part)
    return path


FINISHES = {"relieve": "Relieve", "plano": "Plano", "contorno": "Plano técnico",
            "retro": "Retro", "translucido": "Translúcido"}


def _alpha(color, a):
    c = QColor(color)
    c.setAlpha(a)
    return c


class PadView(QWidget):
    W, BASE_H, REAR_H = 620, 380, 104
    BLUE = QColor("#7fd4ff")            # líneas del plano técnico

    @property
    def H(self):
        return self.BASE_H + (self.REAR_H if self._rear_parts() else 0)

    def _rear_parts(self):
        """Paletas, botones extra y perfil del mando conectado (vacío si no tiene)."""
        pad = self.pad
        if pad is None:
            return {}
        grips = [c for c in GRIP_BTNS if c in pad.keys]
        extras = [c for c in pad.keys if c in EXTRA_BTN_RANGE]
        profile = ABS_PROFILE in pad.absinfo
        if not (grips or extras or profile):
            return {}
        return dict(grips=grips, extras=extras, profile=profile)

    def __init__(self):
        super().__init__()
        self.pad = None
        self.family = "generic"
        self.names = "generic"
        self.colors = "oscuro"
        self.finish = "relieve"
        self._shapes = {k: build_shape(v["body"]) for k, v in LAYOUTS.items()}
        self._shadow_cache = {}
        self.setMinimumSize(420, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_pad(self, pad, family, names=None):
        self.pad, self.family = pad, family
        self.names = names if names in LABELS else family
        self.update()

    def set_colors(self, key):
        self.colors = key if key in BODY_COLORS else "oscuro"
        self.update()

    def set_finish(self, key):
        self.finish = key if key in FINISHES else "relieve"
        self.update()

    def _pressed(self, role):
        return self.pad is not None and self.pad.role_codes.get(role) in self.pad.pressed

    # ------------------------------------------------------------------ dibujo
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        s = min(self.width() / self.W, self.height() / self.H)
        p.translate((self.width() - self.W * s) / 2, (self.height() - self.H * s) / 2)
        p.scale(s, s)
        self.c = {k: QColor(v) for k, v in BODY_COLORS[self.colors].items() if k != "name"}
        self._prepare_finish()
        L = LAYOUTS[self.family]
        lab = labels(self.names)
        pad = self.pad
        body = self._shapes[self.family]

        if self.finish == "contorno":
            self._blueprint_grid(p)

        lt = rt = 0.0
        if pad:
            lt = pad.norm01(pad.triggers[0]) if pad.triggers[0] is not None else float(self._pressed("tl2"))
            rt = pad.norm01(pad.triggers[1]) if pad.triggers[1] is not None else float(self._pressed("tr2"))
        self._trigger(p, QRectF(*L["lt"]), lt, lab["tl2"])
        self._trigger(p, QRectF(*L["rt"]), rt, lab["tr2"])
        self._pill(p, QRectF(*L["lb"]), lab["tl"], self._pressed("tl"))
        self._pill(p, QRectF(*L["rb"]), lab["tr"], self._pressed("tr"))

        self._body(p, body, L)

        if L["panel"]:
            self._touchpad(p, QRectF(*L["panel"]))
        if pad:
            r = QRectF(*L["badge"])
            self._font(p, 7, bold=True)
            name = p.fontMetrics().elidedText(getattr(pad, "label", pad.name).upper(), Qt.ElideRight, int(r.width()))
            p.setPen(self.t["badge"])
            p.drawText(r, Qt.AlignCenter, name)

        lx = ly = rx = ry = ldz = rdz = 0.0
        if pad and pad.left:
            lx, ly, ldz = pad.norm(pad.left[0]), pad.norm(pad.left[1]), pad.deadzone(pad.left[0])
        if pad and pad.right:
            rx, ry, rdz = pad.norm(pad.right[0]), pad.norm(pad.right[1]), pad.deadzone(pad.right[0])
        self._stick(p, QPointF(*L["lstick"]), lx, ly, ldz, self._pressed("thumbl"), lab["thumbl"],
                    enabled=pad is None or pad.left is not None)
        self._stick(p, QPointF(*L["rstick"]), rx, ry, rdz, self._pressed("thumbr"), lab["thumbr"],
                    enabled=pad is None or pad.right is not None)

        dx, dy = pad.dpad() if pad else (0, 0)
        self._dpad(p, QPointF(*L["dpad"]), dx, dy)

        face, g = QPointF(*L["face"]), L["gap"]
        std = pad is None or pad.standard_buttons
        spot = dict(north=(0, -g), south=(0, g), west=(-g, 0), east=(g, 0))
        where = face_positions(self.names, self.family)
        for role in ("north", "south", "west", "east"):
            self._round(p, face + QPointF(*spot[where[role]]), 17, lab[role] if std else "", self._pressed(role),
                        symbol=self.family == "playstation", face=True)

        for role in ("select", "start"):
            kind, *geo = L[role]
            if kind == "pill":
                self._pill(p, QRectF(*geo[0]), lab[role], self._pressed(role), small=True)
            else:
                self._round(p, QPointF(*geo[0]), geo[1], lab[role], self._pressed(role), size=13)
        (mx, my), mr = L["mode"]
        self._round(p, QPointF(mx, my), mr, lab["mode"], self._pressed("mode"), size=7 if mr < 16 else 8,
                    accent_ring=True)
        if L["capture"]:
            r = QRectF(*L["capture"])
            # BTN_Z es "captura" en el driver de Nintendo; si el mando lo usa para otro botón (R en los
            # GuliKit por Bluetooth), la captura no se enciende con él
            on = pad is not None and e.BTN_Z in pad.pressed and e.BTN_Z not in pad.code_role
            self._key(p, r, 4, on)
            p.setPen(Qt.NoPen)
            p.setBrush(self.t["label"])
            p.drawEllipse(r.center(), 3.5, 3.5)
        rear = self._rear_parts()
        if rear:
            self._draw_rear(p, rear)
        p.end()

    # --------------------------------------------------------------- acabados
    def _prepare_finish(self):
        """Colores de cada acabado (self.t), derivados del color elegido."""
        c, f = self.c, self.finish
        accent = c["on"]
        if f == "contorno":
            self.t = dict(label=QColor("#bfe9ff"), badge=_alpha(self.BLUE, 150), key=QColor("#0e2236"),
                          on=self.BLUE, dim=_alpha(self.BLUE, 110))
        elif f == "retro":
            stripe = c["body"] if self.colors not in ("oscuro", "claro") else QColor("#d8572a")
            self.t = dict(label=QColor("#ffffff"), badge=QColor("#ffffff"), key=QColor("#3b3f46"),
                          face=QColor("#6a5fd0"), stripe=stripe, on=QColor("#ffb43c"), dim=QColor("#8a8170"))
        elif f == "translucido":
            self.t = dict(label=QColor("#f4fbff"), badge=_alpha(QColor("#ffffff"), 170), key=QColor("#ffffff"),
                          on=accent, dim=_alpha(QColor("#ffffff"), 150))
        else:
            self.t = dict(label=c["text"], badge=c["dim"], key=c["part"], on=accent, dim=c["dim"])

    def _glass(self):
        return self.c["body"] if self.colors not in ("oscuro", "claro") else QColor("#2fa39a")

    def _soft_shadow(self, p, path, dy=10, alpha=120, key=None):
        """Sombra difusa: el contorno se pinta en baja resolución y se amplía con suavizado."""
        k = (key, dy, alpha)
        if k not in self._shadow_cache:
            br = path.boundingRect().adjusted(-24, -24, 24, 24)
            sc = 0.12
            img = QImage(max(1, int(br.width() * sc)), max(1, int(br.height() * sc)), QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            q.scale(sc, sc)
            q.translate(-br.x(), -br.y())
            q.fillPath(path, QColor(0, 0, 0, alpha))
            q.end()
            self._shadow_cache[k] = (img, br)
        img, br = self._shadow_cache[k]
        p.drawImage(br.translated(0, dy), img)

    def _blueprint_grid(self, p):
        r = QRectF(14, 2, self.W - 28, self.BASE_H - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0b1e31"))
        p.drawRoundedRect(r, 14, 14)
        p.save()
        p.setClipRect(r.adjusted(1, 1, -1, -1))
        for i, x in enumerate(range(int(r.left()), int(r.right()), 20)):
            p.setPen(QPen(QColor("#1d4468") if i % 5 == 0 else QColor("#13304d"), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        for i, y in enumerate(range(int(r.top()), int(r.bottom()), 20)):
            p.setPen(QPen(QColor("#1d4468") if i % 5 == 0 else QColor("#13304d"), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.restore()

    def _glow_stroke(self, p, path, color, width=1.6):
        for w, a in ((9, 26), (5, 55), (width, 255)):
            p.setPen(QPen(_alpha(color, a), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)

    def _body(self, p, body, L):
        c, f = self.c, self.finish
        br = body.boundingRect()
        if f == "plano":
            p.setPen(QPen(c["edge"], 3))
            p.setBrush(c["body"])
            p.drawPath(body)
            return
        if f == "contorno":
            p.setBrush(_alpha(self.BLUE, 14))
            p.setPen(Qt.NoPen)
            p.drawPath(body)
            p.setBrush(Qt.NoBrush)
            self._glow_stroke(p, body, self.BLUE, 1.8)
            # líneas de cota
            p.setPen(QPen(_alpha(self.BLUE, 120), 1, Qt.DashLine))
            p.drawLine(QPointF(br.center().x(), br.top() - 6), QPointF(br.center().x(), br.bottom() + 6))
            y = br.bottom() + 4
            p.setPen(QPen(_alpha(self.BLUE, 150), 1))
            p.drawLine(QPointF(br.left(), y), QPointF(br.right(), y))
            for x in (br.left(), br.right()):
                p.drawLine(QPointF(x, y - 5), QPointF(x, y + 5))
            return

        self._soft_shadow(p, body, dy=12, alpha=45 if f == "translucido" else 150, key=(self.family, "body", f))
        if f == "relieve":
            g = QLinearGradient(br.topLeft(), br.bottomLeft())
            g.setColorAt(0.0, c["body"].lighter(150))
            g.setColorAt(0.35, c["body"].lighter(112))
            g.setColorAt(1.0, c["body"].darker(165))
            p.setPen(QPen(c["body"].darker(190), 2))
            p.setBrush(g)
            p.drawPath(body)
            # brillo del borde superior y textura de agarre
            p.save()
            p.setClipRect(QRectF(br.left(), br.top(), br.width(), br.height() * 0.42))
            p.setPen(QPen(QColor(255, 255, 255, 60), 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(body.translated(0, 2))
            p.restore()
            p.save()
            p.setClipPath(body)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 38))
            for gx in (br.left() + 40, br.right() - 40):
                for i in range(7):
                    for j in range(4):
                        p.drawEllipse(QPointF(gx + (j - 1.5) * 9 + (4 if i % 2 else 0), br.bottom() - 70 + i * 9), 1.6, 1.6)
            p.restore()
        elif f == "retro":
            g = QLinearGradient(br.topLeft(), br.bottomLeft())
            g.setColorAt(0, QColor("#f6f1e7"))
            g.setColorAt(1, QColor("#d6cdbb"))
            p.setPen(QPen(QColor("#b0a691"), 2))
            p.setBrush(g)
            p.drawPath(body)
            p.save()
            p.setClipPath(body)
            by = QRectF(*L["badge"]).center().y()
            band = QRectF(br.left(), by - 12, br.width(), 24)
            sg = QLinearGradient(band.topLeft(), band.bottomLeft())
            sg.setColorAt(0, self.t["stripe"].lighter(115))
            sg.setColorAt(1, self.t["stripe"].darker(115))
            p.fillRect(band, sg)
            p.setPen(QPen(QColor(0, 0, 0, 50), 1.5))
            p.drawLine(band.topLeft(), band.topRight())
            p.drawLine(band.bottomLeft(), band.bottomRight())
            p.restore()
        elif f == "translucido":
            base = self._glass()
            g = QLinearGradient(br.topLeft(), br.bottomLeft())
            g.setColorAt(0, _alpha(base.lighter(135), 175))
            g.setColorAt(1, _alpha(base, 125))
            p.setPen(QPen(_alpha(base.lighter(170), 210), 2))
            p.setBrush(g)
            p.drawPath(body)
            self._pcb(p, body, L)
            p.save()
            p.setClipRect(QRectF(br.left(), br.top(), br.width(), br.height() * 0.35))
            p.setPen(QPen(QColor(255, 255, 255, 90), 3))
            p.setBrush(Qt.NoBrush)
            p.drawPath(body.translated(0, 3))
            p.restore()

    def _pcb(self, p, body, L):
        """Placa de circuito visible a través de la carcasa translúcida."""
        lit = self.pad is not None and bool(self.pad.pressed)
        p.save()
        p.setClipPath(body)
        board = QPainterPath()
        board.addRoundedRect(QRectF(120, 110, 380, 150), 18, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(8, 60, 45, 120))
        p.drawPath(board)
        trace = _alpha(QColor("#6ff0c4"), 255 if lit else 120)
        pts = [L["lstick"], L["dpad"], L["rstick"], L["face"], L["mode"][0]]
        chip = QPointF(310, 168)
        p.setBrush(Qt.NoBrush)
        for (x, y) in pts:
            path = QPainterPath(chip)
            path.lineTo(QPointF(x, chip.y()) if abs(x - chip.x()) > 30 else QPointF(chip.x(), y))
            path.lineTo(QPointF(x, y))
            if lit:
                self._glow_stroke(p, path, QColor("#6ff0c4"), 1.4)
            else:
                p.setPen(QPen(trace, 1.4))
                p.drawPath(path)
        p.setPen(QPen(QColor(200, 200, 200, 120), 1))
        p.setBrush(QColor(20, 24, 28, 230))
        p.drawRoundedRect(QRectF(chip.x() - 26, chip.y() - 14, 52, 28), 3, 3)
        p.setPen(QPen(QColor(200, 200, 200, 140), 1.5))
        for i in range(6):
            x = chip.x() - 21 + i * 8.4
            p.drawLine(QPointF(x, chip.y() - 18), QPointF(x, chip.y() - 14))
            p.drawLine(QPointF(x, chip.y() + 14), QPointF(x, chip.y() + 18))
        for sx in (145, 475):
            p.setPen(QPen(QColor(220, 220, 220, 170), 1.5))
            p.setBrush(QColor(160, 165, 170, 140))
            p.drawEllipse(QPointF(sx, 300), 6, 6)
            p.drawLine(QPointF(sx - 3.5, 300), QPointF(sx + 3.5, 300))
            p.drawLine(QPointF(sx, 296.5), QPointF(sx, 303.5))
        p.restore()

    def _touchpad(self, p, r):
        f = self.finish
        if f == "contorno":
            path = QPainterPath()
            path.addRoundedRect(r, 10, 10)
            p.setBrush(Qt.NoBrush)
            self._glow_stroke(p, path, self.BLUE, 1.2)
        elif f == "plano":
            p.setPen(QPen(self.c["edge"], 2))
            p.setBrush(self.c["panel"])
            p.drawRoundedRect(r, 10, 10)
        else:
            base = QColor("#e9e3d6") if f == "retro" else self.c["panel"]
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, base.darker(118) if f != "translucido" else _alpha(QColor("#ffffff"), 40))
            g.setColorAt(1, base.lighter(112) if f != "translucido" else _alpha(QColor("#ffffff"), 15))
            p.setPen(QPen(base.darker(150) if f != "translucido" else _alpha(QColor("#ffffff"), 120), 1.5))
            p.setBrush(g)
            p.drawRoundedRect(r, 10, 10)
        p.setPen(self.t["dim"])
        self._font(p, 8, bold=False)
        p.drawText(r, Qt.AlignCenter, T("panel táctil"))

    # ------------------------------------------------------------------ piezas
    def _font(self, p, size, bold=True):
        f = QFont(self.font().family(), size)
        f.setBold(bold)
        p.setFont(f)

    def _text(self, p, r, text, size, color=None):
        self._font(p, size)
        if self.finish in ("relieve", "retro", "translucido"):
            p.setPen(QColor(0, 0, 0, 110))
            p.drawText(r.translated(0, 1), Qt.AlignCenter, text)
        p.setPen(color or self.t["label"])
        p.drawText(r, Qt.AlignCenter, text)

    def _glow(self, p, center, radius, color):
        g = QRadialGradient(center, radius)
        g.setColorAt(0.0, _alpha(color, 150))
        g.setColorAt(1.0, _alpha(color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(center, radius, radius)

    def _key(self, p, r, radius, on, base=None):
        """Tecla genérica (rectángulo redondeado) con el acabado actual."""
        f, c = self.finish, self.c
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        if f == "plano":
            p.setPen(QPen(c["edge"], 2))
            p.setBrush(c["on"] if on else c["part"])
            p.drawPath(path)
            return
        if f == "contorno":
            p.setBrush(_alpha(self.BLUE, 90) if on else Qt.NoBrush)
            if on:
                self._glow_stroke(p, path, self.BLUE, 1.4)
            else:
                p.setPen(QPen(_alpha(self.BLUE, 200), 1.3))
                p.drawPath(path)
            return
        col = self.t["on"] if on else (base or (QColor("#3b3f46") if f == "retro" else c["part"]))
        if f == "translucido" and not on:
            gl = self._glass()
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, _alpha(gl.lighter(150), 200))
            g.setColorAt(1, _alpha(gl, 150))
            p.setPen(QPen(_alpha(gl.lighter(180), 230), 1.3))
            p.setBrush(g)
            p.drawPath(path)
            return
        if on:
            p.setBrush(Qt.NoBrush)
            for w, a in ((16, 22), (9, 45), (4, 80)):
                p.setPen(QPen(_alpha(col, a), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
        if not on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 70))
            p.drawPath(path.translated(0, 2.5))
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, col.darker(115) if on else col.lighter(150))
        g.setColorAt(1, col.lighter(110) if on else col.darker(135))
        p.setPen(QPen(col.darker(170), 1.2))
        p.setBrush(g)
        p.drawPath(path)

    def _pill(self, p, r, text, on, small=False):
        self._key(p, r, r.height() / 2, on)
        self._text(p, r, text, 7 if r.height() < 18 else 8 if small else 10)

    def _round(self, p, c, rad, text, on, size=13, symbol=False, face=False, accent_ring=False):
        f = self.finish
        if f == "plano":
            p.setPen(QPen(self.c["edge"], 2))
            p.setBrush(self.c["on"] if on else self.c["part"])
            p.drawEllipse(c, rad, rad)
        elif f == "contorno":
            path = QPainterPath()
            path.addEllipse(c, rad, rad)
            p.setBrush(_alpha(self.BLUE, 90) if on else Qt.NoBrush)
            if on:
                self._glow_stroke(p, path, self.BLUE, 1.4)
            else:
                p.setPen(QPen(_alpha(self.BLUE, 210), 1.3))
                p.drawPath(path)
        else:
            if f == "retro":
                base = self.t["face"] if face else QColor("#3b3f46")
            elif f == "translucido":
                base = QColor(255, 255, 255)
            else:
                base = self.c["part"]
            col = self.t["on"] if on else base
            if on:
                self._glow(p, c, rad * 1.9, col)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 80))
                p.drawEllipse(c + QPointF(0, 2.5), rad, rad)
            if f == "translucido" and not on:
                gl = self._glass()
                g = QRadialGradient(c + QPointF(-rad * 0.3, -rad * 0.4), rad * 1.5)
                g.setColorAt(0, _alpha(gl.lighter(190), 235))
                g.setColorAt(1, _alpha(gl.lighter(110), 170))
                p.setPen(QPen(_alpha(gl.lighter(200), 240), 1.3))
            else:
                g = QRadialGradient(c + QPointF(-rad * 0.35, -rad * 0.45), rad * 1.6)
                if on:
                    g.setColorAt(0, col.darker(110))
                    g.setColorAt(1, col.lighter(125))
                else:
                    g.setColorAt(0, col.lighter(165))
                    g.setColorAt(0.55, col)
                    g.setColorAt(1, col.darker(170))
                p.setPen(QPen(col.darker(185), 1.2))
            p.setBrush(g)
            p.drawEllipse(c, rad, rad)
            if f in ("retro", "translucido") or (f == "relieve" and not on):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 120 if f != "relieve" else 55))
                p.drawEllipse(QRectF(c.x() - rad * 0.55, c.y() - rad * 0.78, rad * 0.9, rad * 0.5))
            if accent_ring and f == "relieve":
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(_alpha(self.t["on"], 160), 1.5))
                p.drawEllipse(c, rad + 2.5, rad + 2.5)
        label_col = self.t["label"]
        if f == "translucido" and not on:
            label_col = QColor("#e9fbff")
        self._text(p, QRectF(c.x() - rad, c.y() - rad, 2 * rad, 2 * rad), text, size + (2 if symbol else 0), label_col)

    def _trigger(self, p, r, val, text):
        f = self.finish
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)
        self._key(p, r, 9, False)
        if val > 0.01:
            p.save()
            p.setClipPath(path)
            fill = QRectF(r.x(), r.y(), r.width() * val, r.height())
            on = self.BLUE if f == "contorno" else self.t["on"]
            g = QLinearGradient(fill.topLeft(), fill.bottomLeft())
            g.setColorAt(0, on.lighter(125))
            g.setColorAt(1, on.darker(120))
            p.setPen(Qt.NoPen)
            p.setBrush(g if f != "contorno" else _alpha(on, 120))
            p.drawRect(fill)
            p.restore()
        self._text(p, r, f"{text}  {int(val * 100)} %", 9)

    def _stick(self, p, c, x, y, dz, clicked, text, enabled=True):
        R, f = 44, self.finish
        moving = clicked or abs(x) > 0.02 or abs(y) > 0.02
        # cavidad
        if f == "plano":
            p.setPen(QPen(self.c["edge"], 2))
            p.setBrush(self.c["part"])
            p.drawEllipse(c, R, R)
        elif f == "contorno":
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.addEllipse(c, R, R)
            self._glow_stroke(p, path, self.BLUE, 1.3)
            p.setPen(QPen(_alpha(self.BLUE, 70), 1, Qt.DotLine))
            p.drawEllipse(c, R * 0.66, R * 0.66)
        else:
            base = QColor("#2b2e33") if f == "retro" else (QColor(255, 255, 255) if f == "translucido" else self.c["part"])
            g = QRadialGradient(c, R)
            if f == "translucido":
                g.setColorAt(0, QColor(255, 255, 255, 30))
                g.setColorAt(1, QColor(255, 255, 255, 80))
                p.setPen(QPen(QColor(255, 255, 255, 170), 1.3))
            else:
                g.setColorAt(0.0, base.darker(190))
                g.setColorAt(0.8, base.darker(130))
                g.setColorAt(1.0, base.lighter(115))
                p.setPen(QPen(base.darker(200), 1.5))
            p.setBrush(g)
            p.drawEllipse(c, R, R)
        if dz > 0.005:
            p.setPen(QPen(COL_WARN, 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, R * dz, R * dz)
        guide = _alpha(self.BLUE, 90) if f == "contorno" else _alpha(self.t["dim"], 110)
        p.setPen(QPen(guide, 1))
        p.drawLine(QPointF(c.x() - R + 6, c.y()), QPointF(c.x() + R - 6, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R + 6), QPointF(c.x(), c.y() + R - 6))
        if not enabled:
            return
        k = QPointF(c.x() + x * (R - 16), c.y() + y * (R - 16))
        kr = 18
        if f == "plano":
            p.setPen(QPen(self.c["text"] if clicked else self.c["edge"], 2))
            p.setBrush(self.c["on"] if moving else self.c["knob"])
            p.drawEllipse(k, kr - 2, kr - 2)
        elif f == "contorno":
            path = QPainterPath()
            path.addEllipse(k, kr - 2, kr - 2)
            p.setBrush(_alpha(self.BLUE, 110 if moving else 30))
            self._glow_stroke(p, path, self.BLUE, 1.5)
            p.setPen(QPen(_alpha(self.BLUE, 200), 1))
            p.drawLine(QPointF(k.x() - 5, k.y()), QPointF(k.x() + 5, k.y()))
            p.drawLine(QPointF(k.x(), k.y() - 5), QPointF(k.x(), k.y() + 5))
        else:
            cap = QColor("#2f3237") if f in ("retro", "translucido") else self.c["knob"]
            if moving:
                self._glow(p, k, kr * 1.9, self.t["on"])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 90))
            p.drawEllipse(k + QPointF(x * 3, 4 + y * 3), kr, kr)
            g = QRadialGradient(k + QPointF(-6, -7), kr * 1.7)
            g.setColorAt(0, cap.lighter(175))
            g.setColorAt(0.5, cap)
            g.setColorAt(1, cap.darker(190))
            p.setPen(QPen(self.t["on"] if moving else cap.darker(200), 2 if moving else 1.2))
            p.setBrush(g)
            p.drawEllipse(k, kr, kr)
            # parte superior cóncava con textura de agarre
            g2 = QRadialGradient(k + QPointF(3, 4), kr * 0.8)
            g2.setColorAt(0, cap.darker(120))
            g2.setColorAt(1, cap.lighter(130))
            p.setPen(Qt.NoPen)
            p.setBrush(g2)
            p.drawEllipse(k, kr * 0.66, kr * 0.66)
            p.setBrush(QColor(0, 0, 0, 70))
            for i in range(14):
                a = i * 3.14159 * 2 / 14
                p.drawEllipse(QPointF(k.x() + (kr * 0.83) * math.cos(a), k.y() + (kr * 0.83) * math.sin(a)), 1.1, 1.1)
        self._text(p, QRectF(k.x() - kr, k.y() - kr, 2 * kr, 2 * kr), text, 8)

    def _dpad(self, p, c, dx, dy):
        a, b, f = 15, 42, self.finish
        cross = QPainterPath()
        cross.addRoundedRect(QRectF(c.x() - a, c.y() - b, 2 * a, 2 * b), 5, 5)
        h = QPainterPath()
        h.addRoundedRect(QRectF(c.x() - b, c.y() - a, 2 * b, 2 * a), 5, 5)
        cross = cross.united(h)
        arms = {
            "up": (QRectF(c.x() - a, c.y() - b, 2 * a, b - a), dy < 0),
            "down": (QRectF(c.x() - a, c.y() + a, 2 * a, b - a), dy > 0),
            "left": (QRectF(c.x() - b, c.y() - a, b - a, 2 * a), dx < 0),
            "right": (QRectF(c.x() + a, c.y() - a, b - a, 2 * a), dx > 0),
        }
        if f == "plano":
            for r, on in arms.values():
                p.setPen(QPen(self.c["edge"], 2))
                p.setBrush(self.c["on"] if on else self.c["part"])
                p.drawRoundedRect(r, 4, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(self.c["part"])
            p.drawRect(QRectF(c.x() - a, c.y() - a, 2 * a, 2 * a))
            return
        if f == "contorno":
            p.setBrush(Qt.NoBrush)
            self._glow_stroke(p, cross, self.BLUE, 1.4)
            for r, on in arms.values():
                if on:
                    p.setPen(Qt.NoPen)
                    p.setBrush(_alpha(self.BLUE, 120))
                    p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 3, 3)
        else:
            base = QColor("#2f3237") if f in ("retro", "translucido") else self.c["part"]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 85))
            p.drawPath(cross.translated(0, 3))
            br = cross.boundingRect()
            g = QLinearGradient(br.topLeft(), br.bottomRight())
            g.setColorAt(0, base.lighter(150))
            g.setColorAt(1, base.darker(160))
            p.setPen(QPen(base.darker(200), 1.2))
            p.setBrush(g)
            p.drawPath(cross)
            for r, on in arms.values():
                if on:
                    self._glow(p, r.center(), 22, self.t["on"])
                    p.setPen(Qt.NoPen)
                    p.setBrush(self.t["on"])
                    p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), 3, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 60))
            p.drawEllipse(c, 6, 6)
        # flechas en relieve
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(self.BLUE, 200) if f == "contorno" else QColor(255, 255, 255, 110))
        for (ox, oy) in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            tip = QPointF(c.x() + ox * (b - 8), c.y() + oy * (b - 8))
            base_c = QPointF(c.x() + ox * (b - 16), c.y() + oy * (b - 16))
            perp = QPointF(-oy * 5, ox * 5)
            tri = QPainterPath(tip)
            tri.lineTo(base_c + perp)
            tri.lineTo(base_c - perp)
            tri.closeSubpath()
            p.drawPath(tri)

    # ------------------------------------------------------------ vista trasera
    def _draw_rear(self, p, rear):
        """Vista trasera: paletas (arriba/abajo de cada lado), botones extra y perfil."""
        pad, y0 = self.pad, self.BASE_H
        p.setPen(QPen(self.t["dim"], 1, Qt.DashLine))
        p.drawLine(QPointF(40, y0 + 2), QPointF(580, y0 + 2))
        p.setPen(self.t["dim"])
        self._font(p, 8)
        p.drawText(QRectF(40, y0 + 6, 200, 14), Qt.AlignLeft, T("VISTA TRASERA"))

        body = QPainterPath()
        body.addRoundedRect(QRectF(130, y0 + 22, 360, 76), 38, 38)
        if self.finish == "contorno":
            p.setBrush(Qt.NoBrush)
            self._glow_stroke(p, body, self.BLUE, 1.4)
        elif self.finish == "plano":
            p.setPen(QPen(self.c["edge"], 3))
            p.setBrush(self.c["body"])
            p.drawPath(body)
        else:
            br = body.boundingRect()
            g = QLinearGradient(br.topLeft(), br.bottomLeft())
            top = QColor("#f6f1e7") if self.finish == "retro" else self.c["body"].lighter(140)
            g.setColorAt(0, top if self.finish != "translucido" else _alpha(top, 110))
            g.setColorAt(1, top.darker(150) if self.finish != "translucido" else _alpha(top.darker(140), 60))
            p.setPen(QPen(top.darker(180), 1.5))
            p.setBrush(g)
            p.drawPath(body)

        names = REAR_LABELS[self.family]
        slots = {BTN_GRIPL: QRectF(148, y0 + 32, 84, 24), BTN_GRIPL2: QRectF(148, y0 + 64, 84, 24),
                 BTN_GRIPR: QRectF(388, y0 + 32, 84, 24), BTN_GRIPR2: QRectF(388, y0 + 64, 84, 24)}
        for code in rear["grips"]:
            self._pill(p, slots[code], names[code], code in pad.pressed)

        cx = QRectF(244, y0 + 28, 132, 64)
        row_y = cx.y()
        if rear["profile"]:
            prof = pad.abs.get(ABS_PROFILE, 0)
            self._pill(p, QRectF(cx.x() + 6, row_y, cx.width() - 12, 20), T("Perfil {n}", n=prof), False, small=True)
            row_y += 26
        extras = rear["extras"]
        shown = extras[:6]
        for i, code in enumerate(shown):
            r = QRectF(cx.x() + (i % 3) * 44, row_y + (i // 3) * 22, 40, 18)
            self._pill(p, r, f"X{code - 0x2C0 + 1}", code in pad.pressed, small=True)
        if len(extras) > len(shown):
            p.setPen(self.t["dim"])
            self._font(p, 7, bold=False)
            p.drawText(QRectF(cx.x(), y0 + 92, cx.width(), 12), Qt.AlignCenter,
                       T("+{n} más en la lista", n=len(extras) - len(shown)))


class MapWizard(QDialog):
    """Asistente: pide presionar, uno por uno, el botón de tu mando para cada botón del mando Xbox."""

    def __init__(self, parent, pad, family):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME + " — " + T("asignar botones"))
        self.setMinimumWidth(460)
        self.pad, self.mapping, self.step = pad, {}, 0
        self.prev = set(pad.pressed)
        # los gatillos analógicos no necesitan asignarse
        self.roles = [r for r in VIRTUAL_ROLES
                      if not (r == "tl2" and pad.triggers[0] is not None)
                      and not (r == "tr2" and pad.triggers[1] is not None)]
        v = QVBoxLayout(self)
        self.lbl_step = QLabel()
        self.lbl_step.setStyleSheet("color:#9aa3ad;")
        v.addWidget(self.lbl_step)
        self.lbl = QLabel()
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setStyleSheet("font-size:20px;padding:18px;")
        v.addWidget(self.lbl)
        hint = QLabel(T("Presiona en tu mando el botón que quieres usar para este botón de Xbox.\n"
                        "La cruceta y los sticks se copian solos."))
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        v.addWidget(hint)
        row = QHBoxLayout()
        skip = QPushButton(T("Saltar (dejar sin asignar)"))
        skip.clicked.connect(lambda: self._next(None))
        cancel = QPushButton(T("Cancelar"))
        cancel.clicked.connect(self.reject)
        row.addWidget(skip)
        row.addStretch(1)
        row.addWidget(cancel)
        v.addLayout(row)
        pad.listeners.append(self._on_report)
        self.finished.connect(lambda _: pad.listeners.remove(self._on_report)
                              if self._on_report in pad.listeners else None)
        self._show()

    def _show(self):
        role = self.roles[self.step]
        self.lbl_step.setText(T("Paso {a} de {b}", a=self.step + 1, b=len(self.roles)))
        self.lbl.setText(T("Presiona:") + f"  <b>{T(ROLE_TEXT[role])}</b>")

    def _on_report(self, pad):
        new = pad.pressed - self.prev
        self.prev = set(pad.pressed)
        codes = [c for c in new if c not in self.mapping.values()]
        if codes:
            self._next(min(codes))

    def _next(self, code):
        role = self.roles[self.step]
        if code is not None:
            self.mapping[role] = code
        self.step += 1
        if self.step >= len(self.roles):
            self.accept()
        else:
            self._show()


class ClickLabel(QLabel):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()


# ----------------------------------------------------------------------------------
#  Ventana principal
# ----------------------------------------------------------------------------------
class Main(QMainWindow):
    update_result = Signal(str, str, str)       # (estado, versión, página): llega desde otro hilo

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME + " — " + T("prueba y calibración de mandos"))
        self.setWindowIcon(app_icon())
        self.resize(1100, 700)
        self.pads = {}            # path -> Pad
        self.ignored = set()      # paths que no son mandos
        self.denied = set()       # mandos que no se pudieron abrir
        self.current = None
        self.calib = self._load_calib()
        self.virtuals = {}        # path -> VirtualXbox activo
        self.waiting = {}         # key_id -> [VirtualXbox] cuyo mando real se desconectó (siguen vivos)
        self.hidden = {}          # path -> nodos del mando real ocultados a los juegos
        self.mappings = self._load_json(MAPPINGS_FILE)
        self.konami = {}          # path -> KonamiTracker (Zeus)
        self.profiles = load_profiles()
        self.active_profile = None   # perfil del juego abierto ahora
        self.profile_base = {}    # path -> {código: AbsInfo} de antes de aplicar el perfil (para volver)
        self.battery = {}         # path -> battery_level()
        self.battery_low = set()  # paths ya avisados de batería baja
        self.bt_battery = {}      # path -> batería que informa BlueZ, para los que no se la dan al kernel
        self._bt_asking = {}      # path -> QProcess preguntándole a BlueZ
        self.pad_since = {}       # path -> cuándo se conectó: la batería suele llegar unos segundos después
        self.steam_clash = None   # Steam Input choca con el mando virtual: {"pads": [...], "open": [...]}
        self._tray_icon_key = None
        self._unseen = False      # visible para Qt, pero el escritorio dice que nadie la ve (ver _on_screen)
        self._watch_n = 0
        self.quitting = False
        self.tray = None
        self._restore_leftovers()

        root = QWidget()
        lay = QVBoxLayout(root)
        top = QHBoxLayout()
        top.addWidget(QLabel(T("<b>Mando:</b>")))
        self.cb_pad = QComboBox()
        self.cb_pad.setMinimumWidth(200)
        self.cb_pad.currentIndexChanged.connect(self._select)
        top.addWidget(self.cb_pad, 1)
        self.lbl_batt = ClickLabel()                 # al pulsarla, el detalle (o por qué no hay dato)
        self.lbl_batt.hide()
        self.lbl_batt.clicked.connect(lambda: self.tabs.setCurrentWidget(self.info_tab))
        top.addWidget(self.lbl_batt)
        top.addSpacing(16)
        self.settings = QSettings("loropad", "loropad")
        top.addWidget(QLabel(T("Estilo:")))
        self.cb_family = QComboBox()
        for k, v in FAMILIES.items():
            self.cb_family.addItem(T(v), k)
        self.cb_family.setToolTip(T("El dibujo y la posición de los botones: en Xbox la A va abajo; en Nintendo, a la "
                                    "derecha. Se recuerda para cada mando."))
        self.cb_family.currentIndexChanged.connect(self._family_changed)
        top.addWidget(self.cb_family)
        top.addSpacing(8)
        top.addWidget(QLabel(T("Nombres:")))
        self.cb_names = QComboBox()
        for k, v in NAME_SETS.items():
            self.cb_names.addItem(T(v), k)
        self.cb_names.setToolTip(T("Cómo se llaman los botones en tu mando. Se recuerda para cada modelo."))
        self.cb_names.currentIndexChanged.connect(self._names_changed)
        top.addWidget(self.cb_names)
        # Que la barra no obligue a una ventana ancha: los selectores se achican y la lista desplegable
        # sigue mostrando el texto completo.
        for cb, chars in ((self.cb_pad, 16), (self.cb_names, 9)):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(chars)
            cb.view().setTextElideMode(Qt.ElideNone)
        self._fit_popup(self.cb_names)
        top.addSpacing(8)
        top.addWidget(QLabel(T("Color:")))
        self.cb_color = QComboBox()
        for k, v in BODY_COLORS.items():
            self.cb_color.addItem(T(v["name"]), k)
        self.cb_color.setCurrentIndex(max(0, self.cb_color.findData(self.settings.value("color", "oscuro"))))
        self.cb_color.currentIndexChanged.connect(self._color_changed)
        top.addWidget(self.cb_color)
        top.addSpacing(8)
        top.addWidget(QLabel(T("Acabado:")))
        self.cb_finish = QComboBox()
        for k, v in FINISHES.items():
            self.cb_finish.addItem(T(v), k)
        self.cb_finish.setCurrentIndex(max(0, self.cb_finish.findData(self.settings.value("finish", "relieve"))))
        self.cb_finish.currentIndexChanged.connect(self._finish_changed)
        top.addWidget(self.cb_finish)
        lay.addLayout(top)

        # Los GuliKit se venden con los botones como en Nintendo, y con repuestos para ponerlos como en Xbox: el
        # mando no dice cómo está, así que se pregunta una vez.
        self.face_note = QWidget()
        fn = QHBoxLayout(self.face_note)
        fn.setContentsMargins(10, 6, 10, 6)
        self.face_note.setObjectName("faceNote")
        self.face_note.setStyleSheet("#faceNote{background:#123a5c;border-radius:6px;}")
        self.face_note_lbl = QLabel(T("¿Dónde está la <b>A</b> en este mando?"))
        self.face_note_lbl.setStyleSheet("color:#d6ecff;")
        fn.addWidget(self.face_note_lbl, 1)
        self.btn_a_right = QPushButton(T("A la derecha (como Nintendo)"))
        self.btn_a_right.clicked.connect(lambda: self._set_style("nintendo"))
        self.btn_a_down = QPushButton(T("Abajo (como Xbox)"))
        self.btn_a_down.clicked.connect(lambda: self._set_style("xbox"))
        fn.addWidget(self.btn_a_right)
        fn.addWidget(self.btn_a_down)
        self.face_note.hide()

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet("background:#5c3b00;color:#ffd9a0;padding:8px;border-radius:6px;")
        self.banner.hide()
        lay.addWidget(self.banner)

        self.layout_note = QWidget()
        ln = QHBoxLayout(self.layout_note)
        ln.setContentsMargins(10, 6, 10, 6)
        self.layout_note.setObjectName("layoutNote")       # el color solo para el fondo, no para el botón
        self.layout_note.setStyleSheet("#layoutNote{background:#123a5c;border-radius:6px;}")
        self.layout_note_lbl = QLabel()
        self.layout_note_lbl.setWordWrap(True)
        self.layout_note_lbl.setStyleSheet("color:#d6ecff;")
        ln.addWidget(self.layout_note_lbl, 1)
        self.layout_note_btn = QPushButton(T("Asignar botones"))
        self.layout_note_btn.clicked.connect(self._virtual_wizard)
        ln.addWidget(self.layout_note_btn)
        self.layout_note.hide()
        lay.addWidget(self.layout_note)
        lay.addWidget(self.face_note)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._build_test_tab()
        self._build_virtual_tab()
        self._build_calib_tab()
        self._build_profiles_tab()
        self._build_info_tab()
        self.diag_tab = self._build_diag_tab()
        # pestañas que necesitan un mando: Xbox virtual, Calibración e Información (Perfiles no)
        self.need_pad = [self.tabs.widget(i) for i in (1, 2, 4)]
        self._setup_tray()
        self._build_settings_tab()
        self._start_server()
        self.setCentralWidget(root)

        # Dibuja la pestaña Prueba 60 veces por segundo, pero solo cuando alguien la ve (ver _sync_ui_timer):
        # con la ventana oculta o en otra pestaña no hace falta, y jugando se ahorra CPU. El mando virtual,
        # la calibración, los perfiles y Zeus no dependen de esto: reciben cada reporte del mando al instante.
        self.calib_state = None
        self.ui_timer = QTimer(self, interval=16, timeout=self._tick)
        self.tabs.currentChanged.connect(self._sync_ui_timer)
        self.scan_timer = QTimer(self, interval=1500, timeout=self.scan)
        self.scan_timer.start()
        self.watch_timer = QTimer(self, interval=3000, timeout=self._watch)   # juegos, Steam y batería
        self.watch_timer.start()
        self.axis_rows, self.btn_labels = {}, {}
        self._chips_painted = {}
        self._rebuild_combo()
        self.scan()
        self.update_result.connect(self._on_update_result)
        QTimer.singleShot(300, self, self._watch)            # con «self»: si la ventana ya no existe, no se llaman
        QTimer.singleShot(1500, self, self._offer_legacy_migration)
        QTimer.singleShot(5000, self, lambda: self.check_updates(manual=False))
        # En segundo plano LoroPad puede quedar abierto días: volver a mirar cada 6 h (consulta 1 vez al día)
        self.update_timer = QTimer(self, interval=6 * 3600 * 1000, timeout=lambda: self.check_updates(manual=False))
        self.update_timer.start()

    # ------------------------------------------------------------------ escaneo
    def scan(self):
        paths = set(glob.glob("/dev/input/event*"))
        # quitar desconectados
        for path in list(self.pads):
            if path not in paths or self.pads[path].disconnected:
                if path in self.virtuals:
                    vx = self.virtuals.pop(path)
                    vx.detach()
                    self.waiting.setdefault(self.pads[path].key_id, []).append(vx)
                    self.notify(T("Mando desconectado"),
                                T("El mando Xbox virtual sigue activo: reconecta el mando para seguir jugando."))
                    QTimer.singleShot(0, self._update_tray)
                was_hidden = self.hidden.pop(path, None) is not None
                self.profile_base.pop(path, None)
                self.konami.pop(path, None)
                self.battery.pop(path, None)
                self.battery_low.discard(path)
                self.bt_battery.pop(path, None)
                self.pad_since.pop(path, None)
                self.pads[path].close()
                del self.pads[path]
                if was_hidden:
                    self._persist_hidden()      # al reconectarlo, el kernel crea un nodo nuevo y visible
                self._rebuild_combo()
        self.ignored &= paths
        self.denied &= paths
        for path in sorted(paths - set(self.pads) - self.ignored):
            info = describe_node(path)
            if not info["is_gamepad"] or info.get("is_virtual") or is_steam_virtual(info):
                self.ignored.add(path)          # mandos virtuales (de LoroPad o de Steam Input): no son tuyos
                continue
            try:
                self.pads[path] = Pad(info)
                self.pads[path].label = str(self.settings.value(self.pads[path].alias_key, "") or "") or self.pads[path].name
                self.denied.discard(path)
                self.ignored.discard(path)
                self._rebuild_combo(select=path)
                self._on_pad_connected(self.pads[path])
            except PermissionError:
                if info["is_joystick"]:
                    self.denied.add(path)
                else:                      # ocultado a propósito (regla udev): no es un mando para los juegos
                    self.ignored.add(path)
            except OSError:
                pass
        self._update_banner()

    def _on_pad_connected(self, pad):
        pad.listeners.append(self._konami_feed)
        saved = self.mappings.get(pad.key_id) if isinstance(getattr(self, "mappings", None), dict) else None
        if saved:
            pad.apply_mapping({r: int(c) for r, c in saved.items()})
        if self.active_profile and self._apply_profile_to(pad):
            self.notify(T("Perfil «{x}» aplicado", x=self.active_profile["name"]), pad.label)
            self._refresh_profile_ui()
        entry = self.calib.get(pad.key_id) if isinstance(getattr(self, "calib", None), dict) else None
        if entry is not None and not entry.get("key") and pad.match_key:
            entry["key"] = pad.match_key        # se usa la próxima vez que se escriba la regla del sistema
            try:
                save_json(CALIB_FILE, self.calib)
            except OSError:
                pass
        queue = self.waiting.get(pad.key_id)
        vx = queue.pop(0) if queue else None    # el primero que se desconectó vuelve primero
        if queue is not None and not queue:
            del self.waiting[pad.key_id]
        if vx:                                  # vuelve a un mando virtual que seguía activo
            vx.attach(pad, self._mapping_for(pad))
            self.virtuals[pad.path] = vx
            if self.chk_hide.isChecked() and pad.driver not in ("xpad", "xpadneo", "hid-generic"):
                self._hide_real(pad)            # solo los que los juegos leen por hidraw (PlayStation, Nintendo)
            self.notify(T("Mando reconectado"), T("El mando Xbox virtual vuelve a responder."))
            self._after_virtual_change()
            return
        if not self.isVisible():
            self.notify(T("Mando conectado"), pad.label)
        if pad.key_id in self._auto_virtual_ids():
            QTimer.singleShot(300, lambda: self._activate_virtual(pad, auto=True) if pad.path in self.pads else None)

    def _auto_virtual_ids(self):
        val = self.settings.value("auto_virtual", [])
        return [val] if isinstance(val, str) else list(val or [])

    def _update_banner(self):
        if self.denied:
            names = ", ".join(sorted(describe_node(p)["name"] for p in self.denied))
            self.banner.setText(
                T("⚠ No tengo permiso para leer: <b>{names}</b>.<br>"
                  "Normalmente el sistema da acceso a los mandos automáticamente. Si no, agrega tu usuario "
                  "al grupo <i>input</i> con <code>sudo usermod -aG input $USER</code> y vuelve a iniciar sesión.",
                  names=names) + "<br>" + T("Si LoroPad lo ocultó para el mando virtual, desconéctalo y vuelve a conectarlo."))
            self.banner.show()
        else:
            self.banner.hide()

    def _rebuild_combo(self, select=None):
        keep = select or (self.current.path if self.current and self.current.path in self.pads else None)
        self.cb_pad.blockSignals(True)
        self.cb_pad.clear()
        for path, pad in sorted(self.pads.items()):
            conn = {e.BUS_USB: "USB", e.BUS_BLUETOOTH: "Bluetooth"}.get(pad.bus, T("otro"))
            self.cb_pad.addItem(f"{pad.label}  ·  {conn}  ·  {pad.key_id}", path)
        self.cb_pad.blockSignals(False)
        self._fit_popup(self.cb_pad)
        self._refresh_battery()
        self._update_tray()
        if self.pads:
            idx = max(0, self.cb_pad.findData(keep)) if keep else 0
            self.cb_pad.setCurrentIndex(idx)
            self._select(idx)
            self.test_stack.setCurrentIndex(1)
        else:
            self.current = None
            self.calib_state = None
            self.test_stack.setCurrentIndex(0)
        for wdg in self.need_pad:
            self.tabs.setTabEnabled(self.tabs.indexOf(wdg), bool(self.pads))
        self._refresh_diag()

    def _select(self, idx):
        path = self.cb_pad.itemData(idx)
        if not path or path not in self.pads:
            return
        if self.current is self.pads[path]:
            return
        if self.current and self._calib_listener in self.current.listeners:
            self.current.listeners.remove(self._calib_listener)
        self.current = self.pads[path]
        self.calib_state = None
        self._load_style()
        self._load_names()
        self._update_layout_note()
        self._fill_test_tab()
        self._fill_info_tab()
        self._fill_calib_tab()
        self._fill_virtual_tab()
        self._refresh_profile_ui()
        self._update_batt_label()
        self._update_tray()

    def _update_layout_note(self):
        pad = self.current
        if pad and pad.layout == "bt-hid" and not pad.custom_map:
            self.layout_note_lbl.setText(T(
                "ℹ Este mando envía los botones en un orden distinto al habitual (pasa con algunos mandos por "
                "Bluetooth). LoroPad aplicó la distribución conocida; si algún botón no coincide en la prueba o "
                "en el mando virtual, usa <b>Asignar botones</b>."))
            self.layout_note.show()
        else:
            self.layout_note.hide()
        self.face_note.setVisible(bool(pad) and is_gulikit_pad(pad) and self.cb_family.currentData() == "auto")

    def _load_style(self):
        """Al elegir un mando, poner el selector en el estilo que se guardó para él."""
        pad = self.current
        key = str(self.settings.value(pad.style_key, "auto")) if pad else "auto"
        self.cb_family.blockSignals(True)
        self.cb_family.setCurrentIndex(max(0, self.cb_family.findData(key)))
        self.cb_family.blockSignals(False)

    def _set_style(self, key):
        self.cb_family.setCurrentIndex(self.cb_family.findData(key))

    def family(self):
        sel = self.cb_family.currentData()
        if sel == "auto" and self.current:
            return auto_draw_family(self.current.name, self.current.auto_family)
        return sel if sel != "auto" else "generic"

    def _finish_changed(self):
        key = self.cb_finish.currentData()
        self.settings.setValue("finish", key)
        self.view.set_finish(key)

    def _color_changed(self):
        key = self.cb_color.currentData()
        self.settings.setValue("color", key)
        self.view.set_colors(key)

    def _family_changed(self):
        if self.current:
            key = self.cb_family.currentData()
            if key == "auto":
                self.settings.remove(self.current.style_key)
            else:
                self.settings.setValue(self.current.style_key, key)
            self._update_layout_note()
            self._fill_test_tab()
            self._fill_info_tab()
            self._fill_virtual_tab()

    def names(self):
        """Juego de nombres de botones para el mando actual (elegido por el usuario o automático)."""
        sel = self.cb_names.currentData() if hasattr(self, "cb_names") else "auto"
        if sel and sel != "auto" and sel in LABELS:
            return sel
        pad = self.current
        return auto_names(pad.name if pad else "", self.family(), pad.driver if pad else "",
                          pad.layout if pad else None)

    def _names_changed(self):
        pad = self.current
        if not pad or getattr(self, "_loading_names", False):
            return
        self.settings.setValue(f"names/{pad.key_id}", self.cb_names.currentData())
        self._fill_test_tab()
        self._fill_virtual_tab()

    def _fit_popup(self, cb):
        cb.view().setMinimumWidth(max(cb.width(), cb.view().sizeHintForColumn(0) + 32))

    def _load_names(self):
        """Al elegir un mando, poner el selector en lo que se guardó para ese modelo."""
        pad = self.current
        key = self.settings.value(f"names/{pad.key_id}", "auto") if pad else "auto"
        self._loading_names = True
        self.cb_names.setCurrentIndex(max(0, self.cb_names.findData(key)))
        self._loading_names = False

    # ---------------------------------------------------------- pestaña Prueba
    def _build_test_tab(self):
        self.test_stack = QStackedWidget()
        self.empty = QLabel("🎮\n\n" + T("Conecta un mando (cable, Bluetooth o dongle).\n"
                                         "Aparecerá aquí automáticamente."))
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet("font-size:18px;color:#9aa3ad;")
        self.test_stack.addWidget(self.empty)
        w = QWidget()
        self.test_stack.addWidget(w)
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        self.view = PadView()
        self.view.set_colors(self.cb_color.currentData())
        self.view.set_finish(self.cb_finish.currentData())
        left.addWidget(self.view, 1)
        self.lbl_generic = QLabel(T("⚠ Este mando usa botones genéricos (modo D-input), sin un orden estándar: "
                                    "mira cuál se ilumina en la lista de botones. Si tu mando tiene modo X-input "
                                    "(por ejemplo, manteniendo X al conectarlo), los botones se verán en el dibujo."))
        self.lbl_generic.setWordWrap(True)
        self.lbl_generic.setStyleSheet("color:#f67400;")
        self.lbl_generic.hide()
        left.addWidget(self.lbl_generic)
        row = QHBoxLayout()
        self.lbl_rate = QLabel()
        self.lbl_rate.setWordWrap(True)                  # en ventanas angostas pasa a dos líneas
        self.lbl_rate.setMinimumWidth(120)
        self.lbl_rate.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.lbl_rate, 1)
        self.btn_rum = []
        for text, s, wk in (("Vibrar: motor fuerte", 1.0, 0.0), ("Motor débil", 0.0, 1.0), ("Ambos", 1.0, 1.0)):
            b = QPushButton(T(text))
            b.clicked.connect(lambda _=False, s=s, wk=wk: self._rumble(s, wk))
            row.addWidget(b)
            self.btn_rum.append(b)
        left.addLayout(row)
        h.addLayout(left, 3)

        right_w = QWidget()
        right_w.setFixedWidth(440)          # ancho fijo: así el dibujo no cambia de tamaño al presionar
        right = QVBoxLayout(right_w)
        right.setContentsMargins(0, 0, 0, 0)
        g1 = QGroupBox(T("Ejes"))
        v1 = QVBoxLayout(g1)
        self.tbl_axes = QTableWidget(0, 4)
        self.tbl_axes.setHorizontalHeaderLabels([T(x) for x in ("Eje", "Función", "Valor", "Rango")])
        self.tbl_axes.verticalHeader().hide()
        self.tbl_axes.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hdr = self.tbl_axes.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Fixed)
        for col, width in enumerate((92, 128, 58)):
            hdr.resizeSection(col, width)
        hdr.setStretchLastSection(True)
        self.tbl_axes.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v1.addWidget(self.tbl_axes)
        right.addWidget(g1, 1)
        g2 = QGroupBox(T("Botones (se iluminan al presionarlos)"))
        v2 = QVBoxLayout(g2)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.btn_holder = QWidget()
        self.btn_grid = QGridLayout(self.btn_holder)
        self.btn_grid.setSpacing(4)
        sc.setWidget(self.btn_holder)
        v2.addWidget(sc)
        right.addWidget(g2, 1)
        h.addWidget(right_w)
        self.tabs.addTab(self.test_stack, T("Prueba"))

    def _fill_test_tab(self):
        pad, fam = self.current, self.family()
        self.view.set_pad(pad, fam, self.names())
        self.lbl_generic.setVisible(not pad.standard_buttons)
        for b in self.btn_rum:
            b.setEnabled(pad.can_rumble)
            b.setToolTip("" if pad.can_rumble else T("Este mando (o su driver) no informa soporte de vibración."))
        self.tbl_axes.setRowCount(len(pad.absinfo))
        self.axis_rows = {}
        for i, code in enumerate(sorted(pad.absinfo)):
            ai = pad.absinfo[code]
            self.tbl_axes.setItem(i, 0, QTableWidgetItem(code_name(e.EV_ABS, code)))
            self.tbl_axes.setItem(i, 1, QTableWidgetItem(T(pad.axis_role.get(code, AXIS_DESC.get(code, "")))))
            self.tbl_axes.setItem(i, 2, QTableWidgetItem(str(pad.abs.get(code, 0))))
            self.tbl_axes.setItem(i, 3, QTableWidgetItem(f"{ai.min} … {ai.max}"))
            self.axis_rows[code] = i
        while self.btn_grid.count():
            item = self.btn_grid.takeAt(0)
            if item.widget():
                item.widget().hide()            # que no quede dibujada hasta que Qt la borre
                item.widget().deleteLater()
        self.btn_labels = {}
        self._chips_painted = {}
        lab = labels(self.names())
        for i, code in enumerate(pad.keys):
            role = pad.code_role.get(code)
            text = f"{lab[role]}  ·  {code_name(e.EV_KEY, code, pad.letter_names)}" if role else code_name(e.EV_KEY, code, pad.letter_names)
            if code == e.BTN_Z and fam == "nintendo" and not role:
                text = T("Captura") + f"  ·  {code_name(e.EV_KEY, code)}"
            if code in GRIP_BTNS:
                text = T("Paleta") + f" {REAR_LABELS[fam][code]}  ·  {code_name(e.EV_KEY, code)}"
            if code in EXTRA_BTN_RANGE:
                text = f"Extra X{code - 0x2C0 + 1}"
            if code in GAMEPAD_BTN_RANGE and not pad.standard_buttons:
                text = T("Botón") + f" {code - 0x120 + 1}  ·  {code_name(e.EV_KEY, code)}"
            w = QLabel(text)
            w.setAlignment(Qt.AlignCenter)
            w.setMinimumHeight(26)
            w.setToolTip(f"{text}  ({code_name(e.EV_KEY, code, pad.letter_names)})" if code_name(e.EV_KEY, code, pad.letter_names) not in text else text)
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            self.btn_labels[code] = w
            self.btn_grid.addWidget(w, i // 2, i % 2)
        self._paint_buttons()

    def _paint_buttons(self):
        dark = self.palette().color(QPalette.Window).lightness() < 128
        painted = self._chips_painted
        for code, w in self.btn_labels.items():
            state = (code in self.current.pressed, dark)
            if painted.get(w) != state:             # también si cambió el tema (claro u oscuro)
                painted[w] = state
                w.setStyleSheet(self._chip_css(state[0]))

    def _rumble(self, strong, weak):
        try:
            self.current.rumble(strong, weak)
        except OSError as ex:
            QMessageBox.warning(self, APP_NAME, T("No se pudo vibrar el mando:") + f"\n{ex}")

    def _tick(self):
        pad = self.current
        if not pad or not pad.dirty:
            if pad and self.lbl_rate.text() and pad.report_rate() is None:
                self.lbl_rate.setText(T("Frecuencia de reporte: mueve un stick sin parar para medirla"))
            return
        pad.dirty = False
        self.view.update()
        for code, row in self.axis_rows.items():
            item = self.tbl_axes.item(row, 2)
            val = str(pad.abs.get(code, 0))
            if item.text() != val:
                item.setText(val)
        self._paint_buttons()
        rate = pad.report_rate()
        self.lbl_rate.setText(T("Frecuencia de reporte: ~{n} Hz", n=f"{rate:.0f}") if rate else
                              T("Frecuencia de reporte: mueve un stick sin parar para medirla"))
        if self.calib_state:
            self._calib_progress()

    # ------------------------------------------------- segundo plano (bandeja)
    def _setup_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(tray_icon(self.settings.value("tray_icon", "mono")), self)
        hints = QApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):          # el escritorio pasó a claro u oscuro
            hints.colorSchemeChanged.connect(
                lambda *_: QTimer.singleShot(500, lambda: self._set_tray_icon(force=True)) if self.tray else None)
        menu = QMenu()
        self.act_show = menu.addAction(T("Abrir LoroPad"))
        self.act_show.triggered.connect(self.show_window)
        self.batt_actions = []
        self.sep_batt = menu.addSeparator()       # aquí van las líneas de batería de cada mando
        self.act_virtual = menu.addAction("")
        self.act_virtual.triggered.connect(self._tray_virtual)
        self.act_waiting = menu.addAction(T("Apagar mando Xbox virtual en espera"))
        self.act_waiting.triggered.connect(self._close_waiting)
        self.act_waiting.setVisible(False)
        menu.addSeparator()
        act_quit = menu.addAction(T("Salir de LoroPad"))
        act_quit.triggered.connect(self.quit_app)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_clicked)
        self.tray.show()
        self._update_tray()

    def _tray_clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self._on_screen():
                self.hide()
            else:
                self.show_window()

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_virtual(self):
        pad = self.current
        if not pad:
            self.show_window()
            return
        if pad.path in self.virtuals:
            self._deactivate_virtual(pad, notify=False)
        else:
            self._activate_virtual(pad)

    def _update_tray(self):
        if not getattr(self, "tray", None):
            return
        pad = self.current
        if not pad:
            self.act_virtual.setText(T("Mando Xbox virtual: conecta un mando"))
            self.act_virtual.setEnabled(False)
        else:
            on = pad.path in self.virtuals
            self.act_virtual.setEnabled(True)
            self.act_virtual.setText((T("Desactivar mando Xbox virtual") if on else T("Activar mando Xbox virtual"))
                                     + f"  ({pad.label})")
        self.act_waiting.setVisible(bool(self.waiting))
        n = len(self.pads)
        tip = APP_NAME + " — " + (T("{n} mando(s) conectado(s)", n=n) if n else T("sin mandos conectados"))
        if self.virtuals:
            tip += " · " + T("Xbox virtual activo")
        elif self.waiting:
            tip += " · " + T("Xbox virtual esperando al mando")
        lines = [tip]
        batt_lines, batt_pads = [], []
        for path, pad in sorted(self.pads.items()):
            info = self.battery.get(path)              # si no la informa, también se dice
            batt_lines.append(f"{battery_icon(info)}{'' if info else ' ?'} {pad.label}: {battery_text(info)}")
            batt_pads.append(path)
        lines += batt_lines
        if self.active_profile:
            lines.append(T("🎯 Perfil: {x}", x=self.active_profile["name"]))
        if self.steam_clash:
            lines.append(T("⚠ Steam Input choca con el mando virtual"))
        self.tray.setToolTip("\n".join(lines))
        if [a.text() for a in self.batt_actions] != batt_lines:     # solo si cambió (el menú puede estar abierto)
            menu = self.tray_menu
            for act in self.batt_actions:
                menu.removeAction(act)
                act.deleteLater()
            self.batt_actions = []
            for text, path in zip(batt_lines, batt_pads):
                act = QAction(text, menu)
                act.triggered.connect(lambda _on=False, x=path: self._show_battery(x))
                menu.insertAction(self.sep_batt, act)
                self.batt_actions.append(act)
        self._set_tray_icon()

    def _show_battery(self, path):
        """Del menú junto al reloj a la pestaña Información de ese mando."""
        self.show_window()
        idx = self.cb_pad.findData(path)
        if idx >= 0:
            self.cb_pad.setCurrentIndex(idx)
            self.tabs.setCurrentWidget(self.info_tab)

    def _update_title(self):
        """La batería va primero en el título: así se ve en la barra de tareas con la ventana minimizada."""
        known = [self.battery.get(path) for path in sorted(self.pads)]
        known = [battery_text({**b, "status": b["status"] if b["status"] == "Charging" else ""}) for b in known
                 if b and b["percent"] is not None]
        title = APP_NAME + " — " + T("prueba y calibración de mandos")
        if known:
            title = T("Batería") + " " + " · ".join(known + [title])
        if title != self.windowTitle():
            self.setWindowTitle(title)

    def _set_tray_icon(self, force=False):
        """Ícono junto al reloj, con la batería del mando más descargado: el porcentaje en número o una barrita."""
        if not getattr(self, "tray", None):
            return
        kind = self.settings.value("tray_icon", "mono")
        style = self.settings.value("tray_battery_style", "number")
        level = low = None
        if self.settings.value("tray_battery", "true") == "true":
            known = [b for p, b in self.battery.items() if p in self.pads and b and b["percent"] is not None]
            if known:
                low = min(known, key=lambda b: b["percent"])
                level = (low["percent"], low["status"] == "Charging")
        key = (kind, level, battery_short(low) if level and style == "number" else None)
        if key == self._tray_icon_key and not force:
            return
        self._tray_icon_key = key
        icon = tray_icon(kind)
        if key[2]:
            icon = battery_number(icon, kind, low)
        elif level:
            icon = battery_overlay(icon, *level)
        self.tray.setIcon(icon)

    def _close_waiting(self):
        """Apaga los mandos virtuales cuyo mando real se desconectó y no volvió."""
        for queue in self.waiting.values():
            for vx in queue:
                vx.close()
        self.waiting.clear()
        self._update_tray()

    def notify(self, title, text):
        if getattr(self, "tray", None) and self.settings.value("notify", "true") == "true":
            self.tray.showMessage(title, text, app_icon(), 4000)

    # ------------------------------------------- vigilancia: juegos, Steam y batería
    def _watch(self):
        """Cada 3 s: perfil del juego abierto y Steam Input; la batería cada 30 s."""
        self._watch_n += 1
        for step in (self._check_profiles, self._check_steam):
            try:
                step()
            except Exception as ex:          # un fallo aquí no debe frenar lo demás
                print(f"LoroPad: {step.__name__}: {ex}", file=sys.stderr)
        if self._watch_n % 10 == 1 or self._battery_pending():
            self._refresh_battery()

    def _battery_pending(self):
        """¿Hay un mando recién conectado que todavía no informó su batería? Puede tardar unos segundos."""
        now = time.monotonic()
        return any(not self.battery.get(path) and now - self.pad_since.get(path, now) < 45 for path in self.pads)

    def _virtual_nodes(self):
        """Nodos /dev del mando real y del virtual de cada mando Xbox virtual activo."""
        nodes = []
        for path, vx in self.virtuals.items():
            nodes.append(path)
            pad = self.pads.get(path)
            if pad:
                nodes += hidraw_nodes(pad.event)
            vdev = getattr(getattr(vx, "ui", None), "device", None)
            if getattr(vdev, "path", None):
                nodes.append(vdev.path)
        return nodes

    def _check_steam(self):
        """¿Steam Input está manejando un mando mientras el Xbox virtual de LoroPad está activo? Entonces el
        juego puede recibir todo dos veces (el mando de Steam y el de LoroPad)."""
        clash = None
        if self.virtuals:
            steam_pads = steam_virtual_pads()
            if steam_pads:
                clash = {"pads": steam_pads, "open": steam_open_nodes(self._virtual_nodes()) or []}
        was = self.steam_clash
        self.steam_clash = clash
        if clash and not was:
            self.notify(T("Steam Input choca con el mando virtual"),
                        T("El juego puede recibir cada botón dos veces. Desactiva Steam Input para ese juego "
                          "(más detalles en la pestaña Xbox virtual)."))
        if bool(clash) != bool(was) or (clash and clash != was):
            self._show_steam_clash()
            self._update_tray()

    def _show_steam_clash(self):
        clash = self.steam_clash
        if not clash:
            self.box_steam.hide()
            self.tabs.setTabText(self.tabs.indexOf(self.virtual_tab), T("Xbox virtual"))
            return
        text = (T("⚠ <b>Steam Input está activo</b> y creó su propio mando ({x}) mientras el mando Xbox virtual de "
                  "LoroPad está encendido: el juego puede ver dos mandos o recibir cada botón dos veces.",
                  x=html.escape(", ".join(clash["pads"])))
                + "<br>" + T("<b>Cómo arreglarlo:</b> en Steam, clic derecho en el juego → <i>Propiedades</i> → "
                             "<i>Mando</i> → <i>Desactivar Steam Input</i>. O apaga el mando virtual de LoroPad "
                             "si prefieres que lo maneje Steam."))
        real_hid = [n for n in clash["open"] if n.startswith("/dev/hidraw")]
        if real_hid and not self.chk_hide.isChecked():
            text += "<br>" + T("Steam también lee tu mando real directamente ({x}): marca «Ocultar el mando real "
                               "a los juegos» para que no lo vea.", x=", ".join(real_hid))
        self.box_steam.setText(text)
        self.box_steam.show()
        self.tabs.setTabText(self.tabs.indexOf(self.virtual_tab), T("Xbox virtual") + " ⚠")

    def _refresh_battery(self, notify=True, ask=True):
        for path, pad in list(self.pads.items()):
            self.pad_since.setdefault(path, time.monotonic())
            info = battery_level(pad.event)
            if info:
                self.bt_battery.pop(path, None)
            else:
                info = self.bt_battery.get(path)
                if ask:
                    self._ask_bluez(path, pad)
            self.battery[path] = info
            if battery_is_low(info):
                if path not in self.battery_low:
                    self.battery_low.add(path)
                    if notify:
                        self.notify(T("Batería baja"), f"{pad.label}: {battery_text(info)}")
            elif info and (info["status"] in ("Charging", "Full")
                           or (info["percent"] is not None and info["percent"] > BATTERY_LOW + 5)):
                self.battery_low.discard(path)
        for path in list(self.battery):
            if path not in self.pads:
                del self.battery[path]
        self._update_batt_label()
        self._update_title()
        if self.current and hasattr(self, "info_labels"):       # pestaña Información al día
            self.info_labels["Batería"].setText(self._battery_info_text(self.current))
        self._update_tray()

    def _ask_bluez(self, path, pad):
        """Sin esperar la respuesta: el mando virtual no puede frenarse por esto."""
        if pad.bus != e.BUS_BLUETOOTH or not is_bt_address(pad.uniq) or path in self._bt_asking \
                or not shutil.which(BLUEZ_COMMAND[0]):
            return
        proc = QProcess(self)
        proc.setStandardErrorFile(QProcess.nullDevice())
        self._bt_asking[path] = proc

        def done(*_args):
            if self._bt_asking.get(path) is not proc:
                return
            del self._bt_asking[path]
            out = bytes(proc.readAllStandardOutput()).decode(errors="replace")
            proc.deleteLater()
            if self.quitting or self.pads.get(path) is not pad:      # se desconectó mientras tanto
                return
            info = parse_bluez_battery(out, pad.uniq)
            if info != self.bt_battery.get(path):
                if info:
                    self.bt_battery[path] = info
                else:
                    self.bt_battery.pop(path, None)
                self._refresh_battery(ask=False)
        proc.finished.connect(done)
        proc.errorOccurred.connect(done)
        proc.start(BLUEZ_COMMAND[0], BLUEZ_COMMAND[1:])

    def _stop_asking(self):
        """Al salir con una consulta a medias: se corta, sin esperar la respuesta."""
        asking, self._bt_asking = self._bt_asking, {}
        for proc in asking.values():
            proc.blockSignals(True)
            proc.kill()
            proc.waitForFinished(500)

    def _battery_info_text(self, pad):
        """Pestaña Información: la batería o, si no se sabe, por qué y qué se puede hacer."""
        info = self.battery.get(pad.path)
        return battery_text(info) if info else \
            battery_text(None) + ".\n" + battery_why_missing(pad.name, pad.driver, pad.bus)

    def _update_batt_label(self):
        pad = self.current if self.current and self.current.path in self.pads else None    # al desconectarlo
        info = self.battery.get(pad.path) if pad else None
        if not pad:
            self.lbl_batt.hide()
            return
        if not info or info["percent"] is None:
            # Que no quede la duda de si LoroPad falla: se dice que no hay dato, y por qué
            why = battery_text(info) if info else battery_why_missing(pad.name, pad.driver, pad.bus)
            self.lbl_batt.setText(battery_icon(None) + " ?")
            self.lbl_batt.setToolTip(T("Batería del mando: {x}", x=battery_text(info)) + ("\n" + why if not info else ""))
            self.lbl_batt.setAccessibleName(T("Batería del mando: {x}", x=battery_text(info)))
            self.lbl_batt.setStyleSheet("")
            self.lbl_batt.show()
            return
        self.lbl_batt.setText(f"{battery_icon(info)} " + ("≈" if info["approx"] else "") + f"{info['percent']} %")
        self.lbl_batt.setToolTip(T("Batería del mando: {x}", x=battery_text(info)))
        self.lbl_batt.setAccessibleName(T("Batería del mando: {x}", x=battery_text(info)))
        self.lbl_batt.setStyleSheet("color:#da4453;font-weight:bold;" if battery_is_low(info) else "")
        self.lbl_batt.show()

    def _stop_watch(self):
        """Al salir: sin vigilancia, y los mandos vuelven a lo que tenían antes del perfil del juego."""
        for name in ("watch_timer", "update_timer"):
            if getattr(self, name, None):
                getattr(self, name).stop()
        self._stop_asking()
        try:
            self._end_profile()
        except Exception as ex:
            print(f"LoroPad: al quitar el perfil: {ex}", file=sys.stderr)

    def quit_app(self, relaunch=False):
        self.quitting = True
        self._stop_watch()
        for vx in list(self.virtuals.values()) + [v for q in self.waiting.values() for v in q]:
            vx.close()
        self.virtuals.clear()
        self.waiting.clear()
        if self.hidden:
            self._restore_real([pd for pd in self.pads.values() if pd.path in self.hidden], warn=False)
        for pd in list(self.pads.values()):
            pd.close()                                 # soltar los mandos antes de abrir otra ventana
        if getattr(self, "server", None):
            self.server.close()                        # la nueva instancia no debe encontrar a esta
        if getattr(self, "tray", None):
            self.tray.hide()
        if relaunch:
            QProcess.startDetached(*relaunch_command())
        QApplication.quit()

    # ------------------------------------------------------------ de PadLab a LoroPad
    def _offer_legacy_migration(self):
        old = legacy_system_files()
        if not old or self.settings.value("legacy_skip", "false") == "true":
            return
        box = QMessageBox(QMessageBox.Question, APP_NAME, T(
            "PadLab ahora se llama <b>LoroPad</b> 🦜<br><br>Quedaron ajustes del sistema con el nombre viejo: "
            "tus calibraciones guardadas, los dispositivos ocultados, el permiso para el mando virtual o la opción "
            "sin contraseña.<br><br>¿Pasarlos a LoroPad? Se mantienen igual y se borran los de PadLab. "
            "Pide tu contraseña una vez."), parent=self)
        box.setDetailedText("\n".join(old))
        yes = box.addButton(T("Pasar a LoroPad"), QMessageBox.AcceptRole)
        box.addButton(T("Ahora no"), QMessageBox.RejectRole)
        never = QCheckBox(T("No volver a preguntar"))
        box.setCheckBox(never)
        box.exec()
        if never.isChecked():
            self.settings.setValue("legacy_skip", "true")
        if box.clickedButton() is not yes:
            return
        files, after = legacy_migration_plan()
        ok, msg = run_as_root(files, after) if files else (True, "")
        if ok:
            self.notify(APP_NAME, T("Listo: los ajustes de PadLab ahora son de LoroPad."))
        else:
            QMessageBox.warning(self, APP_NAME, T("No se pudieron pasar:") + f"\n{msg}")
        self.chk_nopass.blockSignals(True)
        self.chk_nopass.setChecked(helper_ready())
        self.chk_nopass.blockSignals(False)
        self.btn_helper_update.setVisible(helper_ready() and helper_outdated())
        self.box_uinput.setVisible(not uinput_ready())

    # ------------------------------------------------------------ versiones nuevas y reportes
    def check_updates(self, manual=False):
        """Busca en otro hilo si hay un release nuevo. Sola: una vez al día y solo si está activado."""
        if not manual:
            if self.settings.value("check_updates", "true") != "true":
                return
            try:
                last = float(self.settings.value("update_checked", 0) or 0)
            except (TypeError, ValueError):
                last = 0.0
            if 0 <= time.time() - last < 86400:       # si el reloj se atrasó, se vuelve a consultar
                return
        import threading
        self.btn_check.setEnabled(False)
        if manual:
            self.lbl_update.setText(T("Buscando…"))

        def work():
            try:
                latest, url = fetch_latest_release()
                status = "new" if is_newer(latest) else "same"
            except Exception:
                latest, url, status = "", RELEASES_URL, "error"
            self.update_result.emit(status, latest, url)
        self._update_manual = manual
        threading.Thread(target=work, daemon=True).start()

    def _on_update_result(self, status, latest, url):
        self.btn_check.setEnabled(True)
        if status != "error":
            self.settings.setValue("update_checked", time.time())
        if status == "new":
            self.lbl_update.setText(T("Hay una versión nueva: <b>{v}</b> · <a href='{url}'>ver novedades y descargar</a>",
                                      v=latest, url=url))
            if self.settings.value("update_notified", "") != latest or self._update_manual:
                self.settings.setValue("update_notified", latest)
                self.notify(T("LoroPad {v} disponible", v=latest), T("Mira las novedades en Ajustes."))
        elif status == "same":
            self.lbl_update.setText(T("Tienes la última versión ({v}).", v=APP_VERSION) if self._update_manual else "")
        elif self._update_manual:
            self.lbl_update.setText(T("No pude consultar GitHub (¿sin internet?)."))

    def _report_problem(self):
        QDesktopServices.openUrl(QUrl(report_url(self.current)))

    # ------------------------------------------------------------ Zeus
    def _in_front(self):
        """La ventana de LoroPad es la que el usuario tiene adelante (no cerrada, minimizada ni tapada)."""
        return self.isVisible() and not self.isMinimized() and self.isActiveWindow()

    def _konami_feed(self, pad):
        if not self._in_front():
            self.konami.pop(pad.path, None)     # jugando con LoroPad atrás: nada de Zeus ni código a medias
            return
        tracker = self.konami.setdefault(pad.path, KonamiTracker())
        if tracker.feed(pad_tokens(pad)):
            QTimer.singleShot(0, lambda: self._show_zeus(pad))

    def _show_zeus(self, pad=None):
        if getattr(self, "_zeus_open", False):
            return
        self._zeus_open = True
        try:
            if pad is not None and pad.can_rumble and not pad.disconnected:
                try:
                    pad.rumble(0.5, 1.0, 350)          # un saludo con el mando
                except OSError:
                    pass
            dlg = QDialog(self)
            dlg.setObjectName("zeus")
            dlg.setWindowTitle(T("¡Encontraste a Zeus!"))
            v = QVBoxLayout(dlg)
            pic = QLabel()
            pm = QPixmap(ZEUS_IMAGE)
            if not pm.isNull():
                pic.setPixmap(pm.scaledToWidth(280, Qt.SmoothTransformation))
            pic.setAlignment(Qt.AlignCenter)
            v.addWidget(pic)
            txt = QLabel(T("¡Hola, hola! Soy <b>Zeus</b> 🦜, el loro de la casa y el que le da nombre a LoroPad."
                           "<br><br>↑ ↑ ↓ ↓ ← → ← → B A… ¡yo también me lo sé!"))
            txt.setWordWrap(True)
            txt.setAlignment(Qt.AlignCenter)
            txt.setMinimumWidth(300)
            v.addWidget(txt)
            ok = QPushButton(T("¡Hola, Zeus!"))
            ok.clicked.connect(dlg.accept)
            v.addWidget(ok, 0, Qt.AlignCenter)
            self.zeus_dialog = dlg
            dlg.exec()
        finally:
            self._zeus_open = False

    # ------------------------------------------------------------ pestaña Ajustes
    def _build_settings_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.cb_lang = QComboBox()
        for key, text in (("auto", T("Automático (idioma del sistema)")), ("es", "Español"), ("en", "English")):
            self.cb_lang.addItem(text, key)
        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(self.settings.value("lang", "auto"))))
        self.cb_lang.currentIndexChanged.connect(self._lang_changed)
        form.addRow(f"<b>{T('Idioma')}:</b>", self.cb_lang)
        self.cb_theme = QComboBox()
        for key, text in (("system", T("Sistema (como el escritorio)")), ("light", T("Claro")), ("dark", T("Oscuro"))):
            self.cb_theme.addItem(text, key)
        self.cb_theme.setCurrentIndex(max(0, self.cb_theme.findData(self.settings.value("theme", "system"))))
        self.cb_theme.currentIndexChanged.connect(self._theme_changed)
        form.addRow(f"<b>{T('Tema')}:</b>", self.cb_theme)
        v.addLayout(form)

        g = QGroupBox(T("Segundo plano"))
        gv = QVBoxLayout(g)
        self.chk_bg = QCheckBox(T("Al cerrar la ventana, seguir funcionando en segundo plano (ícono junto al reloj)"))
        self.chk_bg.setChecked(self.settings.value("background", "true") == "true")
        self.chk_bg.toggled.connect(lambda on: self.settings.setValue("background", "true" if on else "false"))
        self.chk_autostart = QCheckBox(T("Iniciar LoroPad al encender la PC (directo en segundo plano)"))
        self.chk_autostart.setChecked(os.path.exists(AUTOSTART_FILE))
        self.chk_autostart.toggled.connect(self._autostart_changed)
        self.chk_notify = QCheckBox(T("Mostrar avisos (mando virtual, perfiles de juego, batería baja, Steam Input)"))
        self.chk_notify.setChecked(self.settings.value("notify", "true") == "true")
        self.chk_notify.toggled.connect(lambda on: self.settings.setValue("notify", "true" if on else "false"))
        self.chk_traybatt = QCheckBox(T("Mostrar la batería del mando en el ícono junto al reloj"))
        self.chk_traybatt.setToolTip(T("Se ve también con la ventana minimizada o cerrada. "
                                       "Solo aparece si el mando informa su batería."))
        self.chk_traybatt.setChecked(self.settings.value("tray_battery", "true") == "true")
        self.chk_traybatt.toggled.connect(self._tray_battery_changed)
        for c in (self.chk_bg, self.chk_autostart, self.chk_notify, self.chk_traybatt):
            gv.addWidget(c)
        self.cb_traybatt = QComboBox()
        self.cb_traybatt.addItem(T("El porcentaje en número (rojo con poca carga, azul cargando)"), "number")
        self.cb_traybatt.addItem(T("Una barrita (verde, amarilla o roja; azul cargando)"), "bar")
        self.cb_traybatt.setCurrentIndex(
            max(0, self.cb_traybatt.findData(self.settings.value("tray_battery_style", "number"))))
        self.cb_traybatt.currentIndexChanged.connect(self._tray_battery_style_changed)
        self.cb_traybatt.setEnabled(self.chk_traybatt.isChecked())
        tb = QHBoxLayout()
        tb.setContentsMargins(24, 0, 0, 0)
        tb.addWidget(self.cb_traybatt)
        tb.addStretch(1)
        gv.addLayout(tb)
        self.cb_trayicon = QComboBox()
        self.cb_trayicon.addItem(T("Monocromo (como los demás íconos de la bandeja)"), "mono")
        self.cb_trayicon.addItem(T("Monocromo claro (para panel oscuro)"), "mono-light")
        self.cb_trayicon.addItem(T("Monocromo oscuro (para panel claro)"), "mono-dark")
        self.cb_trayicon.addItem(T("A color"), "color")
        self.cb_trayicon.setCurrentIndex(max(0, self.cb_trayicon.findData(self.settings.value("tray_icon", "mono"))))
        self.cb_trayicon.currentIndexChanged.connect(self._tray_icon_changed)
        ti = QHBoxLayout()
        ti.addWidget(QLabel(T("Ícono junto al reloj:")))
        ti.addWidget(self.cb_trayicon)
        ti.addStretch(1)
        gv.addLayout(ti)
        if not getattr(self, "tray", None):
            warn = QLabel(T("⚠ Tu escritorio no tiene bandeja del sistema: al cerrar la ventana, LoroPad se cerrará."))
            warn.setStyleSheet("color:#f67400;")
            gv.addWidget(warn)
        v.addWidget(g)

        gp = QGroupBox(T("Contraseña"))
        gpv = QVBoxLayout(gp)
        self.chk_nopass = QCheckBox(T("Ocultar y volver a mostrar el mando sin pedir la contraseña"))
        self.chk_nopass.setChecked(helper_ready())
        self.chk_nopass.toggled.connect(self._nopass_changed)
        gpv.addWidget(self.chk_nopass)
        self.lbl_nopass = QLabel(T(
            "Instala un ayudante que <b>solo</b> puede ocultar o volver a mostrar <b>mandos de juego</b> (nunca "
            "teclados, ratones ni otros archivos) y deja usarlo sin contraseña a quien está frente a la PC. "
            "Pide tu contraseña una vez para instalarlo; al desmarcar se quita."))
        self.lbl_nopass.setWordWrap(True)
        self.lbl_nopass.setStyleSheet("color:#9aa3ad;font-size:12px;")
        gpv.addWidget(self.lbl_nopass)
        self.btn_helper_update = QPushButton(T("Actualizar el ayudante a esta versión de LoroPad"))
        self.btn_helper_update.clicked.connect(lambda: self._install_helper(True))
        self.btn_helper_update.setVisible(helper_ready() and helper_outdated())
        gpv.addWidget(self.btn_helper_update)
        if bundled("loropad-helper") is None or bundled("io.github.mbejutactico.loropad.policy") is None:
            self.chk_nopass.setEnabled(False)
            self.chk_nopass.setToolTip(T("Falta loropad-helper junto a LoroPad: reinstala con install.sh."))
        v.addWidget(gp)

        gu = QGroupBox(T("Actualizaciones y ayuda"))
        guv = QVBoxLayout(gu)
        self.chk_updates = QCheckBox(T("Avisarme cuando haya una versión nueva (consulta GitHub una vez al día)"))
        self.chk_updates.setChecked(self.settings.value("check_updates", "true") == "true")
        self.chk_updates.toggled.connect(
            lambda on: self.settings.setValue("check_updates", "true" if on else "false"))
        guv.addWidget(self.chk_updates)
        ur = QHBoxLayout()
        self.btn_check = QPushButton(T("Buscar ahora"))
        self.btn_check.clicked.connect(lambda: self.check_updates(manual=True))
        ur.addWidget(self.btn_check)
        self.lbl_update = QLabel()
        self.lbl_update.setOpenExternalLinks(True)
        self.lbl_update.setWordWrap(True)
        ur.addWidget(self.lbl_update, 1)
        guv.addLayout(ur)
        self.btn_report = QPushButton(T("Reportar un problema…"))
        self.btn_report.setToolTip(T("Abre GitHub con tu versión de LoroPad, tu sistema y el mando elegido ya completados."))
        self.btn_report.clicked.connect(self._report_problem)
        rr = QHBoxLayout()
        rr.addWidget(self.btn_report)
        rr.addStretch(1)
        guv.addLayout(rr)
        v.addWidget(gu)

        about = QLabel(f"<b>{APP_NAME} {APP_VERSION}</b> · " + T("antes PadLab") + "<br>"
                       + T("Probar, calibrar y diagnosticar mandos de juego en Linux.") + "<br>"
                       + f"<a href='{APP_URL}'>{APP_URL}</a><br><br>"
                       + "<span style='color:#9aa3ad;'>"
                       + T("Proyecto no oficial: no está afiliado a Sony, Microsoft ni Nintendo.") + "</span>")
        about.setOpenExternalLinks(True)
        about.setWordWrap(True)
        v.addWidget(about)
        v.addStretch(1)
        self.tabs.addTab(w, T("Ajustes"))

    def _lang_changed(self):
        self.settings.setValue("lang", self.cb_lang.currentData())
        if QMessageBox.question(self, APP_NAME, T("El idioma cambia al reiniciar LoroPad. ¿Reiniciar ahora?")
                                ) == QMessageBox.Yes:
            self.restart_app()

    def restart_app(self):
        if self.virtuals:
            QMessageBox.information(self, APP_NAME, T("Se desactivará el mando Xbox virtual durante el reinicio."))
        # Primero se cierra esta ventana y se devuelve el mando real (puede pedir la contraseña); recién
        # después se abre la nueva, así no la encuentra oculta ni compiten por el mando.
        self.quit_app(relaunch=True)

    def _nopass_changed(self, on):
        if on == helper_ready():
            return
        ok = self._install_helper(on)
        self.chk_nopass.blockSignals(True)
        self.chk_nopass.setChecked(helper_ready())
        self.chk_nopass.blockSignals(False)
        if on and ok:
            self.notify(APP_NAME, T("Listo: el mando se ocultará y se mostrará sin pedir la contraseña."))

    def _install_helper(self, on):
        """Instala (o quita) el ayudante y la regla de polkit. Pide la contraseña una vez."""
        if on:
            files = {HELPER_PATH: bundled("loropad-helper"),
                     POLICY_PATH: bundled("io.github.mbejutactico.loropad.policy")}
            if None in files.values():
                QMessageBox.warning(self, APP_NAME, T("Falta loropad-helper junto a LoroPad: reinstala con install.sh."))
                return False
            ok, msg = run_as_root(files, f"chown root:root {HELPER_PATH} && chmod 755 {HELPER_PATH}")
        else:
            ok, msg = run_as_root({HELPER_PATH: None, POLICY_PATH: None}, "true")
        if not ok:
            QMessageBox.warning(self, APP_NAME, T("No se pudo cambiar la opción:") + f"\n{msg}")
        self.btn_helper_update.setVisible(helper_ready() and helper_outdated())
        return ok

    def _tray_icon_changed(self):
        self.settings.setValue("tray_icon", self.cb_trayicon.currentData())
        self._set_tray_icon(force=True)

    def _tray_battery_changed(self, on):
        self.settings.setValue("tray_battery", "true" if on else "false")
        self.cb_traybatt.setEnabled(on)
        self._set_tray_icon(force=True)

    def _tray_battery_style_changed(self):
        self.settings.setValue("tray_battery_style", self.cb_traybatt.currentData())
        self._set_tray_icon(force=True)

    def _theme_changed(self):
        key = self.cb_theme.currentData()
        self.settings.setValue("theme", key)
        apply_theme(key)
        if self.current:
            self._fill_test_tab()

    def _autostart_changed(self, on):
        if on:
            write_autostart()
        elif os.path.exists(AUTOSTART_FILE):
            os.remove(AUTOSTART_FILE)

    def _chip_css(self, on):
        dark = self.palette().color(QPalette.Window).lightness() < 128
        base = "border-radius:5px;padding:2px 6px;"
        if on:
            return base + "background:#3daee9;color:white;"
        return base + ("background:#3a3f47;color:#cfd6de;" if dark else "background:#dde1e6;color:#2b2f36;")

    # ------------------------------------------------------------ instancia única
    def _start_server(self):
        self.server = QLocalServer(self)
        QLocalServer.removeServer(SERVER_NAME)
        self.server.newConnection.connect(self._on_second_instance)
        self.server.listen(SERVER_NAME)

    def _on_second_instance(self):
        conn = self.server.nextPendingConnection()
        if conn:
            conn.disconnectFromServer()
        self.show_window()

    # ---------------------------------------------------- pestaña Xbox virtual
    def _build_virtual_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        intro = QLabel(T(
            "Convierte tu mando en un <b>mando de Xbox 360 virtual</b>, igual que hace Steam Input pero sin Steam. "
            "Los juegos fuera de Steam, <b>Wine/Proton, Lutris, Heroic, Bottles y emuladores</b> lo ven como un "
            "mando de Xbox estándar. La calibración y la zona muerta de LoroPad se aplican, y la vibración de los "
            "juegos se reenvía a tu mando."))
        intro.setWordWrap(True)
        v.addWidget(intro)

        self.box_uinput = QFrame()
        self.box_uinput.setStyleSheet("background:#5c3b00;color:#ffd9a0;border-radius:6px;")
        bu = QHBoxLayout(self.box_uinput)
        lu = QLabel(T("⚠ Tu sistema todavía no permite crear mandos virtuales (falta acceso a <i>/dev/uinput</i>)."))
        lu.setWordWrap(True)
        bu.addWidget(lu, 1)
        b = QPushButton(T("Permitir (pide tu contraseña)…"))
        b.clicked.connect(self._enable_uinput)
        bu.addWidget(b)
        v.addWidget(self.box_uinput)

        self.box_steam = QLabel()
        self.box_steam.setWordWrap(True)
        self.box_steam.setTextFormat(Qt.RichText)
        self.box_steam.setStyleSheet("background:#5c3b00;color:#ffd9a0;padding:8px;border-radius:6px;")
        self.box_steam.hide()
        v.addWidget(self.box_steam)

        self.lbl_vstate = QLabel()
        self.lbl_vstate.setStyleSheet("font-size:16px;padding:6px;")
        v.addWidget(self.lbl_vstate)
        self.chk_hide = QCheckBox(T("Ocultar el mando real a los juegos mientras está activo "
                                    "(recomendado: evita que vean dos mandos; pide tu contraseña)"))
        self.chk_hide.setChecked(self.settings.value("hide_real", "true") == "true")
        self.chk_hide.toggled.connect(lambda on: self.settings.setValue("hide_real", "true" if on else "false"))
        v.addWidget(self.chk_hide)
        self.chk_auto = QCheckBox(T("Activar automáticamente cada vez que se conecte este mando"))
        self.chk_auto.toggled.connect(self._auto_virtual_changed)
        v.addWidget(self.chk_auto)
        row = QHBoxLayout()
        self.btn_vtoggle = QPushButton()
        self.btn_vtoggle.setMinimumHeight(34)
        self.btn_vtoggle.clicked.connect(self._virtual_toggle)
        self.btn_vmap = QPushButton(T("Asignar botones…"))
        self.btn_vmap.clicked.connect(self._virtual_wizard)
        self.btn_vreset = QPushButton(T("Restablecer asignación"))
        self.btn_vreset.clicked.connect(self._virtual_reset_map)
        self.btn_vshow = QPushButton(T("Volver a mostrar el mando real…"))
        self.btn_vshow.clicked.connect(self._show_real)
        for bb in (self.btn_vtoggle, self.btn_vmap, self.btn_vreset, self.btn_vshow):
            row.addWidget(bb)
        row.addStretch(1)
        v.addLayout(row)
        self.lbl_vgeneric = QLabel(T("⚠ Tu mando es genérico (modo D-input): usa <b>Asignar botones…</b> antes de "
                                     "activar, para decirle a LoroPad qué botón es cada uno."))
        self.lbl_vgeneric.setWordWrap(True)
        self.lbl_vgeneric.setStyleSheet("color:#f67400;")
        v.addWidget(self.lbl_vgeneric)
        self.tbl_map = QTableWidget(len(VIRTUAL_ROLES), 2)
        self.tbl_map.setHorizontalHeaderLabels([T("Botón del mando Xbox virtual"), T("Botón de tu mando")])
        self.tbl_map.verticalHeader().hide()
        self.tbl_map.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_map.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        v.addWidget(self.tbl_map, 1)
        note = QLabel(T("LoroPad sigue funcionando en segundo plano aunque cierres la ventana (ícono junto al reloj). "
                        "Si usas Steam al mismo tiempo, desactiva Steam Input para este mando para no tener controles "
                        "duplicados. Los sensores de movimiento (giroscopio) no se copian al mando virtual."))
        note.setWordWrap(True)
        note.setStyleSheet("color:#9aa3ad;")
        v.addWidget(note)
        self.virtual_tab = w
        self.tabs.addTab(w, T("Xbox virtual"))

    def _auto_virtual_changed(self, on):
        if not self.current:
            return
        ids = set(self._auto_virtual_ids())
        (ids.add if on else ids.discard)(self.current.key_id)
        self.settings.setValue("auto_virtual", sorted(ids))

    def _mapping_for(self, pad):
        saved = self.mappings.get(pad.key_id)
        if saved:
            return {r: int(c) for r, c in saved.items()}
        return default_mapping(pad)

    def _fill_virtual_tab(self):
        pad = self.current
        if not pad:
            return
        self.box_uinput.setVisible(not uinput_ready())
        active = pad.path in self.virtuals
        if active:
            self.lbl_vstate.setText(T("🟢 <b>Mando Xbox virtual activo</b> — los juegos ven un mando de Xbox 360")
                                    + (T(" · mando real oculto") if pad.path in self.hidden else ""))
            self.btn_vtoggle.setText(T("Desactivar mando Xbox virtual"))
        else:
            self.lbl_vstate.setText(T("⚪ Mando Xbox virtual desactivado")
                                    + (T(" · ⚠ el mando real sigue oculto") if pad.path in self.hidden else ""))
            self.btn_vtoggle.setText(T("Activar mando Xbox virtual"))
        self.btn_vshow.setVisible(pad.path in self.hidden)
        self.chk_auto.blockSignals(True)
        self.chk_auto.setChecked(pad.key_id in self._auto_virtual_ids())
        self.chk_auto.blockSignals(False)
        if pad.driver == "xpad" and not active:
            self.lbl_vstate.setText(self.lbl_vstate.text() + "<br><span style='font-size:12px;color:#9aa3ad;'>"
                                    + T("Tu mando ya funciona en modo Xbox (X-input); el virtual solo hace falta si "
                                        "quieres usar la calibración de LoroPad o algún juego no lo detecta.")
                                    + "</span>")
        self.lbl_vgeneric.setVisible(not pad.standard_buttons and pad.key_id not in self.mappings)
        mapping = self._mapping_for(pad)
        lab = labels(self.names())
        for i, role in enumerate(VIRTUAL_ROLES):
            self.tbl_map.setItem(i, 0, QTableWidgetItem(T(ROLE_TEXT[role])))
            code = mapping.get(role)
            if role in ("tl2", "tr2") and pad.triggers[0 if role == "tl2" else 1] is not None:
                src = T("Gatillo analógico") + " (" + code_name(e.EV_ABS, pad.triggers[0 if role == "tl2" else 1]) + ")"
            elif code is None:
                src = T("— sin asignar —")
            else:
                r = pad.code_role.get(code)
                src = (f"{lab[r]}  ·  " if r and pad.standard_buttons else "") + code_name(e.EV_KEY, code, pad.letter_names)
            self.tbl_map.setItem(i, 1, QTableWidgetItem(src))

    def _virtual_toggle(self):
        pad = self.current
        if not pad:
            return
        if pad.path in self.virtuals:
            self._deactivate_virtual(pad)
        else:
            self._activate_virtual(pad)

    def _deactivate_virtual(self, pad, notify=True):
        self.virtuals.pop(pad.path).close()
        if pad.path in self.hidden and not self._restore_real([pad], warn=False) and notify:
            QMessageBox.information(
                self, APP_NAME, T("Mando virtual desactivado.\n\nEl mando real sigue oculto a los juegos: "
                                  "usa «Volver a mostrar el mando real» o desconéctalo y vuelve a conectarlo."))
        self._after_virtual_change()

    def _after_virtual_change(self):
        if self.current:
            self._fill_virtual_tab()
        if not self.virtuals and self.steam_clash:
            self.steam_clash = None
            self._show_steam_clash()
        self._update_tray()
        QTimer.singleShot(800, self._refresh_diag)

    def _activate_virtual(self, pad, auto=False):
        if pad.path in self.virtuals:
            return
        if not uinput_ready():
            if auto:
                return
            if QMessageBox.question(self, APP_NAME, T("Para crear mandos virtuales hay que habilitar /dev/uinput "
                                                      "una sola vez (pide tu contraseña). ¿Hacerlo ahora?")
                                    ) != QMessageBox.Yes:
                return
            if not self._enable_uinput():
                return
        try:
            self.virtuals[pad.path] = VirtualXbox(pad, self._mapping_for(pad), grab=True)
        except (OSError, evdev.UInputError) as ex:
            if not auto:
                QMessageBox.warning(self, APP_NAME, T("No se pudo crear el mando virtual:") + f"\n{ex}")
            return
        if self.chk_hide.isChecked() and pad.path not in self.hidden:
            self._hide_real(pad)
        if auto:
            self.notify(T("Mando Xbox virtual activado"), pad.label)
        self._after_virtual_change()

    def _real_nodes(self, pad):
        """[(nodo /dev, ruta /sys)] del mando real: evento, joystick y hidraw."""
        info = describe_node(pad.path)
        pairs = [(pad.path, f"/sys/class/input/{pad.event}")]
        pairs += [(f"/dev/input/{j}", f"/sys/class/input/{j}") for j in info["js_visible"]]
        pairs += [(h, f"/sys/class/hidraw/{os.path.basename(h)}") for h in hidraw_nodes(pad.event)]
        return pairs

    def _hide_real(self, pad):
        # Se guardan los permisos originales de cada nodo para devolverlos tal cual: udev no siempre
        # los restaura solo (en CachyOS/Arch un "change" no reaplica el modo y el acceso queda en ---).
        entries = []
        for dev, sysp in self._real_nodes(pad):
            try:
                entries.append((dev, stat.S_IMODE(os.stat(dev).st_mode), sysp))
            except OSError:
                pass
        if not entries:
            return
        # LoroPad ya tiene el mando abierto, así que lo sigue leyendo; los juegos ya no pueden abrirlo.
        ok, msg = hide_nodes([d for d, _, _ in entries])
        if ok:
            self.hidden[pad.path] = entries
            self._persist_hidden()
        else:
            QMessageBox.warning(self, APP_NAME, T("El mando virtual está activo, pero no se pudo ocultar el mando "
                                                  "real (los juegos podrían ver dos mandos):") + f"\n{msg}")

    def _show_real(self):
        if self.current:
            self._restore_real([self.current])

    def _restore_real(self, pads, warn=True):
        """Devuelve a los juegos los mandos reales que LoroPad ocultó: permisos originales y aviso de
        "conectado" para que Steam, SDL y Wine lo vuelvan a abrir."""
        pads = [pd for pd in pads if pd.path in self.hidden]
        if not pads:
            return True
        entries = [en for pd in pads for en in self.hidden[pd.path]]
        ok, msg = restore_nodes(entries)
        if ok:
            for pd in pads:
                self.hidden.pop(pd.path, None)
            self._persist_hidden()
        elif warn:
            QMessageBox.warning(self, APP_NAME, T("No se pudo volver a mostrar el mando real:") + f"\n{msg}\n\n"
                                + T("También puedes desconectarlo y volver a conectarlo."))
        if not self.quitting:
            self._fill_virtual_tab()
            QTimer.singleShot(800, self._refresh_diag)
        return ok

    def _persist_hidden(self):
        """Anota en disco qué mandos están ocultos, para volver a mostrarlos aunque LoroPad se cierre de
        golpe (cerrar sesión, apagar, pkill): lo hace la próxima vez que se abre, o el desinstalador."""
        entries = [en for path in self.hidden for en in self.hidden[path]]
        try:
            if entries:
                os.makedirs(CONF_DIR, exist_ok=True)
                with open(HIDDEN_FILE + ".tmp", "w", encoding="utf-8") as fh:
                    fh.write("".join(f"{d}\t{m:o}\t{sp}\n" for d, m, sp in entries))
                os.replace(HIDDEN_FILE + ".tmp", HIDDEN_FILE)
            elif os.path.exists(HIDDEN_FILE):
                os.remove(HIDDEN_FILE)
        except OSError:
            pass

    def _restore_leftovers(self):
        """Al abrir: si la vez anterior LoroPad se cerró con un mando oculto, lo vuelve a mostrar."""
        entries = []
        try:
            with open(HIDDEN_FILE, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.rstrip("\n").split("\t")
                    try:
                        en = (parts[0], int(parts[1], 8), parts[2])
                    except (IndexError, ValueError):
                        continue
                    if safe_hidden_entry(*en):
                        entries.append(en)
        except OSError:
            return
        # solo los nodos que siguen ocultos (si se reconectó o reinició, ya tienen permisos nuevos)
        entries = [en for en in entries if os.path.exists(en[0]) and stat.S_IMODE(os.stat(en[0]).st_mode) == 0o600]
        if entries:
            ok, _ = restore_nodes(entries)
            if not ok:
                return                          # se intenta de nuevo la próxima vez
            time.sleep(0.3)                     # que udev termine de aplicar los permisos
        try:
            os.remove(HIDDEN_FILE)
        except OSError:
            pass

    def quit_on_signal(self):
        """Cierre pedido por el sistema (cerrar sesión, apagar, pkill): sin ventanas ni contraseñas.
        Los mandos ocultos quedan anotados y se vuelven a mostrar la próxima vez."""
        if self.quitting:
            return
        self.quitting = True
        self._stop_watch()
        for vx in list(self.virtuals.values()) + [v for q in self.waiting.values() for v in q]:
            vx.close()
        self.virtuals.clear()
        self.waiting.clear()
        if getattr(self, "server", None):
            self.server.close()
        if getattr(self, "tray", None):
            self.tray.hide()
        QApplication.quit()

    def _enable_uinput(self):
        ok, msg = run_as_root(
            {UINPUT_RULE: UINPUT_RULE_TEXT, UINPUT_MODULE: "uinput\n"},
            "modprobe uinput && udevadm control --reload-rules && "
            "udevadm trigger --action=change /sys/devices/virtual/misc/uinput")
        if not ok:
            QMessageBox.warning(self, APP_NAME, T("No se pudo habilitar uinput:") + f"\n{msg}")
            return False
        for _ in range(20):                    # esperar a que udev aplique el permiso
            if uinput_ready():
                break
            time.sleep(0.1)
        self.box_uinput.setVisible(not uinput_ready())
        if not uinput_ready():
            QMessageBox.information(self, APP_NAME, T("Listo. Si sigue sin funcionar, cierra sesión y vuelve a entrar."))
        return uinput_ready()

    def _save_mappings(self):
        os.makedirs(CONF_DIR, exist_ok=True)
        save_json(MAPPINGS_FILE, self.mappings)

    def _virtual_wizard(self):
        pad = self.current
        if not pad:
            return
        dlg = MapWizard(self, pad, self.family())
        if dlg.exec() == QDialog.Accepted:
            self.mappings[pad.key_id] = {r: c for r, c in dlg.mapping.items()}
            self._save_mappings()
            for pd in self.pads.values():          # todos los mandos de ese modelo
                if pd.key_id == pad.key_id:
                    pd.apply_mapping(dlg.mapping)
            if pad.path in self.virtuals:
                self.virtuals[pad.path].map = dict(dlg.mapping)
            self._update_layout_note()
            self._fill_test_tab()
            self._fill_virtual_tab()

    def _virtual_reset_map(self):
        pad = self.current
        if pad and pad.key_id in self.mappings:
            del self.mappings[pad.key_id]
            self._save_mappings()
            for pd in self.pads.values():
                if pd.key_id == pad.key_id:
                    pd.apply_mapping(None)
            if pad.path in self.virtuals:
                self.virtuals[pad.path].map = default_mapping(pad)
        self._update_layout_note()
        self._fill_test_tab()
        self._fill_virtual_tab()

    def _ui_wanted(self):
        """¿Alguien está mirando lo que dibuja _tick? (la pestaña Prueba, o el conteo de la calibración)"""
        if not self._on_screen():
            return False
        current = self.tabs.currentWidget()
        calib_tab = self.need_pad[1]                     # Calibración
        return current is self.test_stack or (current is calib_tab and self.calib_state is not None)

    def _sync_ui_timer(self, *_):
        if self._ui_wanted():
            if not self.ui_timer.isActive():
                if self.current:
                    self.current.dirty = True       # lo que cambió mientras no se dibujaba se muestra enseguida
                self.ui_timer.start()
                self._tick()
        elif self.ui_timer.isActive():
            self.ui_timer.stop()

    def _on_screen(self):
        """¿Se ve la ventana? En Wayland nadie avisa que está minimizada (isMinimized() dice que no), pero sí que
        dejó de verse."""
        return self.isVisible() and not self.isMinimized() and not self._unseen

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Expose and obj is self.windowHandle():      # dejó de verse, o volvió
            self._unseen = not obj.isExposed()
            self._sync_ui_timer()
        return super().eventFilter(obj, ev)

    def showEvent(self, ev):
        self._unseen = False
        if self.windowHandle():
            self.windowHandle().installEventFilter(self)
        super().showEvent(ev)
        self._sync_ui_timer()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._sync_ui_timer()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.WindowStateChange:        # minimizada o de vuelta
            self._sync_ui_timer()

    def closeEvent(self, ev):
        if not self.quitting and self.tray and self.settings.value("background", "true") == "true":
            ev.ignore()
            self.hide()
            if self.settings.value("tray_hint_shown", "false") != "true":
                self.notify(T("LoroPad sigue en segundo plano"),
                            T("Haz clic en el ícono junto al reloj para abrirlo, o clic derecho → Salir."))
                self.settings.setValue("tray_hint_shown", "true")
            return
        self.quit_app()
        super().closeEvent(ev)

    # ------------------------------------------------------ pestaña Calibración
    def _build_calib_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        intro = QLabel(T(
            "<b>1.</b> Suelta los sticks y mide el reposo: así se detecta la <i>deriva</i> (drift).<br>"
            "<b>2.</b> Gira los dos sticks en círculos completos, llegando a los bordes, para medir el recorrido.<br>"
            "<b>3.</b> Ajusta la zona muerta y aplica. <i>Aplicar</i> dura hasta que desconectes el mando; "
            "<i>Guardar permanente</i> lo deja para siempre (pide tu contraseña)."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        row = QHBoxLayout()
        self.btn_rest = QPushButton(T("1. Medir reposo (3 s)"))
        self.btn_rest.clicked.connect(lambda: self._calib_start("rest", 3.0))
        self.btn_range = QPushButton(T("2. Medir recorrido (6 s)"))
        self.btn_range.clicked.connect(lambda: self._calib_start("range", 6.0))
        row.addWidget(self.btn_rest)
        row.addWidget(self.btn_range)
        self.lbl_calib = QLabel()
        row.addWidget(self.lbl_calib, 1)
        v.addLayout(row)
        self.lbl_brand_calib = QLabel()
        self.lbl_brand_calib.setWordWrap(True)
        self.lbl_brand_calib.setStyleSheet("background:#123a5c;color:#d6ecff;padding:8px;border-radius:6px;")
        self.lbl_brand_calib.hide()
        v.addWidget(self.lbl_brand_calib)
        self.lbl_calib_profile = QLabel()
        self.lbl_calib_profile.setWordWrap(True)
        self.lbl_calib_profile.setStyleSheet("background:#123a5c;color:#d6ecff;padding:8px;border-radius:6px;")
        self.lbl_calib_profile.hide()
        v.addWidget(self.lbl_calib_profile)
        self.tbl_cal = QTableWidget(0, 7)
        self.tbl_cal.setHorizontalHeaderLabels(
            [T(x) for x in ("Eje", "Mín. medido", "Máx. medido", "Reposo", "Ruido", "Deriva", "Zona muerta actual")])
        self.tbl_cal.verticalHeader().hide()
        self.tbl_cal.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_cal.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        # el nombre del eje («ABS_X (Stick izquierdo X)») entero aunque la ventana sea angosta
        self.tbl_cal.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        v.addWidget(self.tbl_cal, 1)
        dz = QHBoxLayout()
        dz.addWidget(QLabel(T("Zona muerta stick izquierdo:")))
        self.sp_dz_l = QSpinBox(suffix=" %", minimum=0, maximum=40)
        dz.addWidget(self.sp_dz_l)
        dz.addSpacing(20)
        dz.addWidget(QLabel(T("Stick derecho:")))
        self.sp_dz_r = QSpinBox(suffix=" %", minimum=0, maximum=40)
        dz.addWidget(self.sp_dz_r)
        dz.addStretch(1)
        v.addLayout(dz)
        acts = QHBoxLayout()
        b1 = QPushButton(T("Aplicar ahora"))
        b1.clicked.connect(self._calib_apply)
        b2 = QPushButton(T("Guardar permanente…"))
        b2.clicked.connect(self._calib_save)
        b3 = QPushButton(T("Restaurar valores originales…"))
        b3.clicked.connect(self._calib_restore)
        b4 = QPushButton(T("Guardar para un juego…"))
        b4.setToolTip(T("Crea un perfil: estos valores se usan solo mientras ese juego está abierto."))
        b4.clicked.connect(self._profile_new)
        for b in (b1, b2, b3, b4):
            acts.addWidget(b)
        acts.addStretch(1)
        v.addLayout(acts)
        note = QLabel(T("La calibración la aplica el sistema (kernel/udev), así que la respetan los juegos nativos, "
                        "Wine/Proton y los emuladores. Steam Input usa su propia configuración."))
        note.setWordWrap(True)
        note.setStyleSheet("color:#9aa3ad;")
        v.addWidget(note)
        self.tabs.addTab(w, T("Calibración"))

    def _stick_axes(self):
        pad = self.current
        axes = []
        if pad.left:
            axes += list(pad.left)
        if pad.right:
            axes += list(pad.right)
        return axes

    def _fill_calib_tab(self):
        pad = self.current
        if "gulikit" in pad.name.lower():
            self.lbl_brand_calib.setText(T(
                "ℹ Los mandos GuliKit tienen su propia calibración interna: con el mando encendido, mantén "
                "<b>L + R + A + ← (izquierda de la cruceta)</b> durante 2 segundos, hasta que vibre una vez. "
                "Conviene hacerla antes de calibrar aquí, y el fabricante la pide siempre después de "
                "actualizar el firmware."))
            self.lbl_brand_calib.show()
        else:
            self.lbl_brand_calib.hide()
        self.cal = {code: {} for code in self._stick_axes()}
        if pad.left:
            self.sp_dz_l.setValue(round(pad.deadzone(pad.left[0]) * 100))
        self.sp_dz_l.setEnabled(bool(pad.left))
        if pad.right:
            self.sp_dz_r.setValue(round(pad.deadzone(pad.right[0]) * 100))
        self.sp_dz_r.setEnabled(bool(pad.right))
        self.lbl_calib.setText("")
        self._calib_table()

    def _calib_table(self):
        pad = self.current
        axes = self._stick_axes()
        self.tbl_cal.setRowCount(len(axes))
        for i, code in enumerate(axes):
            ai = pad.absinfo[code]
            c = self.cal.get(code, {})
            half = (ai.max - ai.min) / 2 or 1
            orig = pad.original_absinfo[code]       # la deriva se mide contra los valores de fábrica
            mid = (orig.max + orig.min) / 2
            ohalf = (orig.max - orig.min) / 2 or 1
            vals = [
                f"{code_name(e.EV_ABS, code)} ({T(pad.axis_role.get(code, ''))})",
                str(c.get("lo", "—")), str(c.get("hi", "—")),
                f"{c['center']:.0f}" if "center" in c else "—",
                f"±{c['noise']:.0f}" if "noise" in c else "—",
                f"{(c['center'] - mid) / ohalf * 100:+.1f} %" if "center" in c else "—",
                f"{ai.flat / half * 100:.1f} %",
            ]
            for j, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if j == 5 and "center" in c and abs((c["center"] - mid) / ohalf) > 0.05:
                    item.setForeground(QBrush(COL_WARN))
                self.tbl_cal.setItem(i, j, item)

    def _calib_listener(self, pad):
        st = self.calib_state
        if not st:
            return
        for code in st["axes"]:
            val = pad.abs.get(code)
            if val is None:
                continue
            if st["mode"] == "rest":
                st["samples"][code].append(val)
            else:
                st["lo"][code] = min(st["lo"][code], val)
                st["hi"][code] = max(st["hi"][code], val)

    def _calib_start(self, mode, secs):
        pad = self.current
        axes = self._stick_axes()
        if not axes:
            return
        self.calib_state = dict(mode=mode, end=time.time() + secs, secs=secs, axes=axes,
                                samples={c: [pad.abs.get(c, 0)] for c in axes},
                                lo={c: pad.abs.get(c, 0) for c in axes},
                                hi={c: pad.abs.get(c, 0) for c in axes})
        if self._calib_listener not in pad.listeners:
            pad.listeners.append(self._calib_listener)
        self.btn_rest.setEnabled(False)
        self.btn_range.setEnabled(False)
        self._calib_progress()
        self._sync_ui_timer()                   # el conteo regresivo se dibuja en cada vuelta
        QTimer.singleShot(int(secs * 1000) + 50, self._calib_end)

    def _calib_progress(self):
        st = self.calib_state
        left = max(0.0, st["end"] - time.time())
        msg = T("No toques los sticks…") if st["mode"] == "rest" else T("Gira los sticks en círculos completos…")
        self.lbl_calib.setText(f"<b>{msg}</b>  {left:.1f} s")

    def _calib_end(self):
        st, pad = self.calib_state, self.current
        self.calib_state = None
        self._sync_ui_timer()
        if pad and self._calib_listener in pad.listeners:
            pad.listeners.remove(self._calib_listener)
        self.btn_rest.setEnabled(True)
        self.btn_range.setEnabled(True)
        if not st or not pad:
            return
        if st["mode"] == "rest":
            for code in st["axes"]:
                s = st["samples"][code]
                center = sum(s) / len(s)
                self.cal[code].update(center=center, noise=max(abs(x - center) for x in s))
            # zona muerta recomendada = deriva + ruido, con margen
            for stick, spin in ((pad.left, self.sp_dz_l), (pad.right, self.sp_dz_r)):
                if not stick:
                    continue
                rec = 0.0
                for code in stick:
                    ai = pad.absinfo[code]
                    half = (ai.max - ai.min) / 2 or 1
                    c = self.cal[code]
                    rec = max(rec, (abs(c["center"] - (ai.max + ai.min) / 2) + c["noise"]) / half)
                spin.setValue(int(min(25, max(3, round(rec * 125)))))
            self.lbl_calib.setText(T("✔ Reposo medido. Zona muerta recomendada ajustada abajo."))
        else:
            for code in st["axes"]:
                self.cal[code].update(lo=st["lo"][code], hi=st["hi"][code])
            self.lbl_calib.setText(T("✔ Recorrido medido."))
        self._calib_table()

    def _calib_values(self):
        """Calcula {code: (min, max, flat)} a partir de las mediciones y la zona muerta elegida."""
        pad = self.current
        out = {}
        for stick, pct in ((pad.left, self.sp_dz_l.value()), (pad.right, self.sp_dz_r.value())):
            if not stick:
                continue
            for code in stick:
                ai = pad.original_absinfo[code]
                c = self.cal.get(code, {})
                lo, hi = c.get("lo", ai.min), c.get("hi", ai.max)
                if "lo" in c and hi - lo < (ai.max - ai.min) * 0.3:
                    lo, hi = ai.min, ai.max          # medición incompleta: se ignora
                center = c.get("center", (lo + hi) / 2)
                # el lado más corto define el 100 %: así el stick llega al tope en las dos direcciones
                half = min(center - lo, hi - center)
                if half <= 0:
                    half = (hi - lo) / 2 or 1
                out[code] = (round(center - half), round(center + half), round(half * pct / 100))
        return out

    def _calib_apply(self, silent=False):
        pad = self.current
        self._drop_profile_for(pad)
        try:
            for code, (mn, mx, flat) in self._calib_values().items():
                pad.dev.set_absinfo(code, min=mn, max=mx, flat=flat)
        except OSError as ex:
            QMessageBox.warning(self, APP_NAME, T("No se pudo aplicar la calibración:") + f"\n{ex}")
            return False
        pad.refresh_absinfo()
        self._fill_test_tab()
        self._calib_table()
        self._refresh_profile_ui()
        if not silent:
            self.lbl_calib.setText(T("✔ Calibración aplicada (hasta desconectar el mando)."))
        return True

    def _load_calib(self):
        return self._load_json(CALIB_FILE)

    @staticmethod
    def _load_json(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    @staticmethod
    def hwdb_text(calib):
        lines = ["# Generado por LoroPad: calibración de mandos. No editar a mano.", ""]
        for key, entry in sorted(calib.items()):
            vid, pid = key.split(":")
            lines.append(f"# {entry.get('name', '')}")
            key = entry.get("key")
            # Con un botón propio del mando en el patrón, la regla no alcanza a los dispositivos
            # hermanos con el mismo VID:PID (sensores de movimiento y touchpad de PlayStation/Nintendo).
            lines.append(f"evdev:input:b*v{vid.upper()}p{pid.upper()}*k*{key.upper()},*" if key
                         else f"evdev:input:b*v{vid.upper()}p{pid.upper()}*")
            for code, (mn, mx, flat) in sorted(entry["axes"].items(), key=lambda kv: int(kv[0])):
                lines.append(f" EVDEV_ABS_{int(code):02X}={mn}:{mx}:::{flat}")
            lines.append("")
        return "\n".join(lines)

    def _write_hwdb(self, calib):
        content = self.hwdb_text(calib) if calib else None
        return run_as_root({HWDB_FILE: content},
                           "systemd-hwdb update && udevadm trigger --subsystem-match=input --action=change")

    def _calib_save(self):
        pad = self.current
        if not self._calib_apply(silent=True):
            return
        calib = dict(self.calib)
        calib[pad.key_id] = {"name": pad.name, "key": pad.match_key,
                             "axes": {str(c): list(v) for c, v in self._calib_values().items()}}
        ok, msg = self._write_hwdb(calib)
        if not ok:
            QMessageBox.warning(self, APP_NAME, T("No se guardó de forma permanente:") + f"\n{msg}")
            return
        self.calib = calib
        save_json(CALIB_FILE, calib)
        self.lbl_calib.setText(T("✔ Calibración guardada de forma permanente para este modelo de mando."))
        QTimer.singleShot(2000, self._reapply_profile)

    def _calib_restore(self):
        pad = self.current
        self._drop_profile_for(pad)
        try:
            for code, ai in pad.original_absinfo.items():
                pad.dev.set_absinfo(code, min=ai.min, max=ai.max, flat=ai.flat, fuzz=ai.fuzz)
        except OSError:
            pass
        pad.refresh_absinfo()
        if pad.key_id in self.calib:
            calib = {k: v for k, v in self.calib.items() if k != pad.key_id}
            ok, msg = self._write_hwdb(calib)
            if not ok:
                QMessageBox.warning(self, APP_NAME, T("No se pudo quitar la calibración guardada:") + f"\n{msg}")
                return
            self.calib = calib
            save_json(CALIB_FILE, calib)
            QTimer.singleShot(2000, self._reapply_profile)
            QMessageBox.information(self, APP_NAME, T("Se quitó la calibración guardada.\n"
                                                      "Desconecta y vuelve a conectar el mando para volver a los "
                                                      "valores de fábrica."))
        self._fill_calib_tab()
        self._fill_test_tab()
        self._refresh_profile_ui()

    # ------------------------------------------------------ perfiles por juego
    def _build_profiles_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        intro = QLabel(T(
            "Guarda una <b>calibración y zona muerta distinta para cada juego</b>. LoroPad la aplica sola cuando "
            "abres el juego y vuelve a la tuya cuando lo cierras. Detecta los juegos de <b>Steam</b> (por su "
            "AppId), <b>Wine/Proton, Lutris, Heroic, Bottles</b> y juegos nativos (por el nombre del ejecutable)."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.chk_profiles = QCheckBox(T("Aplicar los perfiles automáticamente al abrir un juego"))
        self.chk_profiles.setChecked(self.settings.value("profiles_auto", "true") == "true")
        self.chk_profiles.toggled.connect(self._profiles_auto_changed)
        v.addWidget(self.chk_profiles)
        self.lbl_profile_now = QLabel()
        self.lbl_profile_now.setStyleSheet("font-size:15px;padding:4px;")
        self.lbl_profile_now.setWordWrap(True)
        v.addWidget(self.lbl_profile_now)
        self.tbl_prof = QTableWidget(0, 3)
        self.tbl_prof.setHorizontalHeaderLabels([T("Juego"), T("Se detecta por"), T("Mandos y zona muerta")])
        self.tbl_prof.verticalHeader().hide()
        self.tbl_prof.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_prof.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_prof.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_prof.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_prof.itemSelectionChanged.connect(self._profile_buttons)
        self.tbl_prof.itemDoubleClicked.connect(lambda *_: self._profile_edit())
        v.addWidget(self.tbl_prof, 1)
        row = QHBoxLayout()
        self.btn_pnew = QPushButton(T("Nuevo con la calibración actual…"))
        self.btn_pnew.setToolTip(T("Usa el recorrido y la zona muerta de la pestaña Calibración para el mando elegido."))
        self.btn_pnew.clicked.connect(self._profile_new)
        self.btn_pupdate = QPushButton(T("Poner la calibración actual de este mando"))
        self.btn_pupdate.clicked.connect(self._profile_update)
        self.btn_pedit = QPushButton(T("Cambiar nombre o juego…"))
        self.btn_pedit.clicked.connect(self._profile_edit)
        self.btn_pdel = QPushButton(T("Quitar"))
        self.btn_pdel.clicked.connect(self._profile_delete)
        for b in (self.btn_pnew, self.btn_pupdate, self.btn_pedit, self.btn_pdel):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        note = QLabel(T("Ajusta el recorrido y la zona muerta en la pestaña <b>Calibración</b> (no hace falta guardarla "
                        "permanente) y pulsa <b>Guardar para un juego…</b> allí. Un perfil puede tener un ajuste distinto "
                        "para cada mando. Con el mando Xbox virtual activo, el perfil también se aplica a lo que "
                        "ven los juegos."))
        note.setWordWrap(True)
        note.setStyleSheet("color:#9aa3ad;")
        v.addWidget(note)
        self.profiles_tab = w
        self.tabs.addTab(w, T("Perfiles"))
        self._refresh_profile_ui()

    def _refresh_profile_ui(self):
        if not hasattr(self, "tbl_prof"):
            return
        prof = self.active_profile
        if prof:
            pads = [p.label for path, p in self.pads.items() if path in self.profile_base]
            self.lbl_profile_now.setText(
                T("🎯 <b>Perfil activo: {x}</b>", x=html.escape(prof["name"]))
                + (" — " + html.escape(", ".join(pads)) if pads else
                   " — " + T("ningún mando conectado tiene ajuste en este perfil")))
        elif not self.chk_profiles.isChecked():
            self.lbl_profile_now.setText(T("⏸ Perfiles en pausa: no se aplican al abrir juegos."))
        else:
            self.lbl_profile_now.setText(T("⚪ Ningún perfil activo (no hay un juego con perfil abierto)."))
        sel = self._selected_profile()
        self.tbl_prof.blockSignals(True)
        self.tbl_prof.setRowCount(len(self.profiles))
        for i, p in enumerate(self.profiles):
            pads = "; ".join(f"{entry.get('name') or key}" + (f" ({profile_deadzones(entry)})"
                                                              if profile_deadzones(entry) else "")
                             for key, entry in sorted(p["pads"].items())) or T("— sin mandos —")
            vals = (("🎯 " if prof and prof["id"] == p["id"] else "") + p["name"],
                    ", ".join(match_label(m) for m in p["match"]), pads)
            for j, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setToolTip(val)                  # el texto entero si la columna lo corta
                self.tbl_prof.setItem(i, j, item)
        self.tbl_prof.blockSignals(False)
        if sel:
            idx = next((i for i, p in enumerate(self.profiles) if p["id"] == sel["id"]), -1)
            if idx >= 0:
                self.tbl_prof.selectRow(idx)
        self._profile_buttons()
        if hasattr(self, "lbl_calib_profile"):
            self.lbl_calib_profile.setVisible(bool(self.current and self.current.path in self.profile_base))
            if prof:
                self.lbl_calib_profile.setText(
                    T("🎯 Ahora se está usando el perfil «{x}» del juego abierto. «Aplicar ahora» lo reemplaza "
                      "por los valores de abajo hasta que cierres el juego.", x=html.escape(prof["name"])))

    def _selected_profile(self):
        rows = self.tbl_prof.selectionModel().selectedRows() if hasattr(self, "tbl_prof") else []
        if rows and rows[0].row() < len(self.profiles):
            return self.profiles[rows[0].row()]
        return None

    def _profile_buttons(self):
        sel = self._selected_profile()
        has_sticks = bool(self.current and (self.current.left or self.current.right))
        self.btn_pnew.setEnabled(has_sticks)
        self.btn_pupdate.setEnabled(bool(sel) and has_sticks)
        self.btn_pedit.setEnabled(bool(sel))
        self.btn_pdel.setEnabled(bool(sel))

    def _profiles_auto_changed(self, on):
        self.settings.setValue("profiles_auto", "true" if on else "false")
        self._check_profiles(force=True)

    def _save_profiles(self):
        try:
            save_profiles(self.profiles)
        except OSError as ex:
            QMessageBox.warning(self, APP_NAME, T("No se pudieron guardar los perfiles:") + f"\n{ex}")
            return False
        return True

    def _game_choices(self):
        """Juegos abiertos ahora que se pueden elegir: los de Steam y los .exe (Wine/Proton)."""
        try:
            keys = game_keys(running_processes())
        except OSError:
            keys = []
        return [k for k in keys if k.startswith("steam:") or k.endswith(".exe")]

    def _profile_dialog(self, title, name="", match=""):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setMinimumWidth(460)
        form = QFormLayout(dlg)
        cb_game = QComboBox()
        cb_game.setEditable(True)
        cb_game.setInsertPolicy(QComboBox.NoInsert)
        choices = self._game_choices()
        if match and match not in choices:
            choices.insert(0, match)
        for key in choices:
            cb_game.addItem(match_label(key), key)
        if match:
            cb_game.setCurrentIndex(choices.index(match))
        else:
            cb_game.setCurrentIndex(-1)
            cb_game.setEditText("")
        cb_game.lineEdit().setPlaceholderText(T("eldenring.exe, hl2_linux o el AppId de Steam"))
        ed_name = QLineEdit(name)
        ed_name.setPlaceholderText(T("Por ejemplo: Elden Ring"))

        def game_key():
            i = cb_game.currentIndex()
            if i >= 0 and cb_game.itemText(i) == cb_game.currentText():
                return cb_game.itemData(i)
            return normalize_match(cb_game.currentText())

        def game_picked(i):
            if i >= 0 and not ed_name.text().strip():
                label = match_label(cb_game.itemData(i))
                ed_name.setText(label.split(" · ")[0] if " · " in label else label)
        cb_game.currentIndexChanged.connect(game_picked)
        form.addRow(f"<b>{T('Juego')}:</b>", cb_game)
        hint = QLabel(T("Elige un juego abierto o escribe el nombre del ejecutable. Para un juego de Steam también "
                        "sirve su AppId (el número que aparece en la dirección de su página en la tienda)."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#9aa3ad;font-size:12px;")
        form.addRow(hint)
        form.addRow(f"<b>{T('Nombre')}:</b>", ed_name)
        btns = QHBoxLayout()
        btns.addStretch(1)
        ok = QPushButton(T("Guardar"))
        ok.setDefault(True)
        cancel = QPushButton(T("Cancelar"))
        btns.addWidget(ok)
        btns.addWidget(cancel)
        form.addRow(btns)
        cancel.clicked.connect(dlg.reject)

        def accept():
            if not game_key():
                QMessageBox.information(dlg, APP_NAME, T("Elige o escribe el juego."))
                return
            dlg.accept()
        ok.clicked.connect(accept)
        self.profile_dlg = dlg                # para las pruebas
        if dlg.exec() != QDialog.Accepted:
            return None
        key = game_key()
        return (ed_name.text().strip() or match_label(key), key)

    def _pad_profile_entry(self, pad):
        axes = {str(c): list(v) for c, v in self._calib_values().items()}
        return {"name": pad.label, "axes": axes} if axes else None

    def _profile_new(self):
        pad = self.current
        if not pad or not (pad.left or pad.right):
            return
        res = self._profile_dialog(T("Guardar calibración para un juego"))
        if not res:
            return
        name, key = res
        entry = self._pad_profile_entry(pad)
        if not entry:
            return
        prof = next((p for p in self.profiles if key in p["match"]), None)
        if prof is None:
            prof = {"id": new_profile_id(self.profiles), "name": name, "match": [key], "enabled": True, "pads": {}}
            self.profiles.append(prof)
        else:
            prof["name"] = name
        prof["pads"][pad.key_id] = entry
        if self._save_profiles():
            self._restart_profile()
            self.lbl_calib.setText(T("✔ Guardado en el perfil «{x}».", x=html.escape(name)))
        self._select_profile_row(prof)

    def _profile_update(self):
        pad, prof = self.current, self._selected_profile()
        if not pad or not prof:
            return
        entry = self._pad_profile_entry(pad)
        if not entry:
            return
        prof["pads"][pad.key_id] = entry
        if self._save_profiles():
            self._restart_profile()
        self._select_profile_row(prof)

    def _profile_edit(self):
        prof = self._selected_profile()
        if not prof:
            return
        res = self._profile_dialog(T("Cambiar perfil"), prof["name"], prof["match"][0])
        if not res:
            return
        name, key = res
        other = next((p for p in self.profiles if key in p["match"] and p is not prof), None)
        if other:
            QMessageBox.information(self, APP_NAME, T("Ese juego ya tiene el perfil «{x}».", x=other["name"]))
            return
        prof["name"] = name
        prof["match"] = [key] + [m for m in prof["match"][1:] if m != key]
        if self._save_profiles():
            self._restart_profile()
        self._select_profile_row(prof)

    def _profile_delete(self):
        prof = self._selected_profile()
        if not prof:
            return
        if QMessageBox.question(self, APP_NAME, T("¿Quitar el perfil «{x}»?", x=prof["name"])) != QMessageBox.Yes:
            return
        self.profiles = [p for p in self.profiles if p is not prof]
        if self._save_profiles():
            self._restart_profile()
        self._refresh_profile_ui()

    def _select_profile_row(self, prof):
        self._refresh_profile_ui()
        idx = next((i for i, p in enumerate(self.profiles) if p is prof), -1)
        if idx >= 0:
            self.tbl_prof.selectRow(idx)

    def _restart_profile(self):
        """Vuelve a mirar qué juego está abierto después de cambiar los perfiles."""
        self._end_profile()
        self._check_profiles(force=True)

    def _check_profiles(self, force=False, keys=None):
        prof = None
        if self.profiles and self.settings.value("profiles_auto", "true") == "true":
            if keys is None:
                keys = game_keys(running_processes())
            prof = match_profile(self.profiles, keys)
        new_id = prof["id"] if prof else None
        cur_id = self.active_profile["id"] if self.active_profile else None
        if new_id == cur_id and not force:
            return
        if self.active_profile:
            self._end_profile()
        if prof:
            self.active_profile = prof
            applied = [pad.label for pad in list(self.pads.values()) if self._apply_profile_to(pad)]
            if applied:
                self.notify(T("Perfil «{x}» aplicado", x=prof["name"]), ", ".join(applied))
        self._refresh_profile_ui()
        self._update_tray()

    def _apply_profile_to(self, pad):
        prof = self.active_profile
        entry = prof["pads"].get(pad.key_id) if prof else None
        if not entry or pad.disconnected:
            return False
        base = self.profile_base.get(pad.path, {})
        try:
            for code_s, (mn, mx, flat) in entry["axes"].items():
                code = int(code_s)
                if code not in pad.absinfo:
                    continue
                if code not in base:
                    base[code] = pad.dev.absinfo(code)
                pad.dev.set_absinfo(code, min=mn, max=mx, flat=flat)
        except OSError as ex:
            print(f"LoroPad: no se pudo aplicar el perfil a {pad.label}: {ex}", file=sys.stderr)
            self._restore_base(pad, base)
            return False
        self.profile_base[pad.path] = base
        self._after_absinfo_change(pad)
        return True

    def _restore_base(self, pad, base):
        for code, ai in base.items():
            try:
                pad.dev.set_absinfo(code, min=ai.min, max=ai.max, flat=ai.flat, fuzz=ai.fuzz)
            except OSError:
                pass
        self._after_absinfo_change(pad)

    def _end_profile(self):
        """El juego se cerró (o cambió el perfil): cada mando vuelve a lo que tenía antes."""
        for path, base in list(self.profile_base.items()):
            pad = self.pads.get(path)
            if pad and not pad.disconnected:
                self._restore_base(pad, base)
        self.profile_base.clear()
        self.active_profile = None

    def _drop_profile_for(self, pad):
        """El usuario aplicó o restauró la calibración a mano: eso manda y no se deshace al cerrar el juego."""
        self.profile_base.pop(pad.path, None)

    def _reapply_profile(self):
        """Tras escribir el hwdb, udev vuelve a poner los valores guardados en todos los mandos."""
        for pad in self.pads.values():
            if not pad.disconnected:
                pad.refresh_absinfo()
        prof = self.active_profile
        if not prof:
            return
        for path in list(self.profile_base):
            pad = self.pads.get(path)
            entry = prof["pads"].get(pad.key_id) if pad else None
            if not entry:
                continue
            try:
                for code_s, (mn, mx, flat) in entry["axes"].items():
                    if int(code_s) in pad.absinfo:
                        pad.dev.set_absinfo(int(code_s), min=mn, max=mx, flat=flat)
            except OSError:
                pass
            self._after_absinfo_change(pad)

    def _after_absinfo_change(self, pad):
        pad.refresh_absinfo()
        if pad is self.current and hasattr(self, "tbl_cal"):
            self._fill_test_tab()
            self._calib_table()

    # -------------------------------------------------------- pestaña Información
    def _build_info_tab(self):
        w = QWidget()
        self.info_form = QFormLayout(w)
        self.info_form.setLabelAlignment(Qt.AlignRight)
        # Con el estilo de KDE, si no, la columna queda angosta y los textos largos se cortan
        self.info_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.info_labels = {}
        for key in ("Nombre", "Tipo detectado", "Fabricante", "VID:PID", "Conexión", "Driver",
                    "Nodo evdev", "Nodo joystick", "Botones", T("Ejes"), "Vibración", "Batería",
                    "Calibración guardada"):
            lbl = QLabel()
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl.setWordWrap(key == "Batería")
            self.info_labels[key] = lbl
            if key == "Nombre":
                row = QHBoxLayout()
                row.addWidget(lbl, 1)
                self.btn_rename = QPushButton(T("Cambiar nombre…"))
                self.btn_rename.setToolTip(T("Algunos mandos se anuncian con un nombre genérico (por ejemplo, un GuliKit "
                                             "KingKong 2 Pro aparece como «GuliKit Controller XW»). Ponle el nombre que quieras."))
                self.btn_rename.clicked.connect(self._rename_pad)
                row.addWidget(self.btn_rename)
                self.info_form.addRow(f"<b>{T(key)}:</b>", row)
                continue
            self.info_form.addRow(f"<b>{T(key)}:</b>", lbl)
        self.info_tab = w
        self.tabs.addTab(w, T("Información"))

    def _fill_info_tab(self):
        pad = self.current
        conn = {e.BUS_USB: T("USB (cable o dongle)"), e.BUS_BLUETOOTH: "Bluetooth"}.get(pad.bus, f"bus {pad.bus}")
        info = describe_node(pad.path)
        vals = {
            "Nombre": pad.label if pad.label == pad.name else
                      pad.label + "  " + T("(el mando se anuncia como «{x}»)", x=pad.name),
            "Tipo detectado": T(FAMILIES[pad.auto_family]) + (
                "" if self.cb_family.currentData() == "auto"
                else "  " + T("(mostrando estilo {x})", x=T(FAMILIES[self.family()]))),
            "Fabricante": T(VENDORS.get(pad.vid, "Desconocido")),
            "VID:PID": pad.key_id,
            "Conexión": conn,
            "Driver": pad.driver + ("  " + T("(modo X-input)") if pad.driver == "xpad" else
                                    "  " + T("(modo D-input / HID genérico)") if pad.driver == "hid-generic" else ""),
            "Nodo evdev": pad.path,
            "Nodo joystick": ", ".join(f"/dev/input/{j}" for j in info["js_visible"]) or "—",
            "Botones": str(len(pad.keys)),
            T("Ejes"): str(len(pad.absinfo)),
            "Vibración": T("Sí") if pad.can_rumble else T("No"),
            "Batería": self._battery_info_text(pad),
            "Calibración guardada": T("Sí") if pad.key_id in self.calib else T("No"),
        }
        for k, v in vals.items():
            self.info_labels[k].setText(v)

    def _rename_pad(self):
        pad = self.current
        if not pad:
            return
        scope = (T("Se recuerda para este mando (lo reconoce por su dirección Bluetooth o número de serie).")
                 if pad.uniq else T("Se recuerda para todos los mandos de este modelo ({id}).", id=pad.key_id))
        text, ok = QInputDialog.getText(self, T("Cambiar nombre"),
                                        T("Nombre para «{x}»:", x=pad.name) + "\n" + scope + "\n"
                                        + T("Déjalo vacío para volver al nombre original."),
                                        text=pad.label if pad.label != pad.name else "")
        if not ok:
            return
        text = " ".join(text.split())[:60]
        if text and text != pad.name:
            self.settings.setValue(pad.alias_key, text)
        else:
            self.settings.remove(pad.alias_key)
        for other in self.pads.values():          # mandos con la misma clave (mismo modelo sin serie)
            if other.alias_key == pad.alias_key:
                other.label = text if text and text != other.name else other.name
                other.dirty = True
        self._rebuild_combo(select=pad.path)
        self._fill_info_tab()

    # -------------------------------------------------------- pestaña Diagnóstico
    def _build_diag_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        txt = QLabel(T(
            "Dispositivos que el sistema trata como <b>mando de juegos</b>. A veces aparatos que no lo son "
            "(luces RGB de la placa, teclados, ratones) se registran como joystick, y los juegos los toman "
            "como “mando 1” en lugar del tuyo."))
        txt.setWordWrap(True)
        v.addWidget(txt)
        self.tbl_diag = QTableWidget(0, 4)
        self.tbl_diag.setHorizontalHeaderLabels([T(x) for x in ("Dispositivo", "Nodo", "Estado", "Lectura")])
        self.tbl_diag.verticalHeader().hide()
        self.tbl_diag.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_diag.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_diag.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_diag.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.tbl_diag, 1)
        row = QHBoxLayout()
        b1 = QPushButton(T("Actualizar"))
        b1.clicked.connect(self._refresh_diag)
        self.btn_hide = QPushButton(T("Ocultar a los juegos el dispositivo seleccionado…"))
        self.btn_hide.clicked.connect(self._hide_device)
        row.addWidget(b1)
        row.addWidget(self.btn_hide)
        row.addStretch(1)
        v.addLayout(row)
        self.tabs.addTab(w, T("Diagnóstico"))
        return w

    def _refresh_diag(self):
        rows = []
        for path in sorted(glob.glob("/dev/input/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
            d = describe_node(path)
            if not (d["is_gamepad"] or d["is_joystick"] or d["js"]):
                continue
            if d.get("is_virtual"):
                st = T("🎮 Mando Xbox virtual de LoroPad (lo que ven los juegos)")
            elif is_steam_virtual(d):
                st = T("🎮 Mando virtual de Steam Input")
            elif any(d["path"] == p for p in self.hidden):
                st = T("🔒 Mando real oculto a los juegos (se usa el virtual)")
            elif d["suspicious"]:
                st = T("⚠ Se hace pasar por mando (los juegos pueden confundirse)")
            elif d["hidden"]:
                st = T("✔ Oculto a los juegos (por una regla del sistema)")
            elif d["is_gamepad"]:
                st = T("🎮 Mando")
            else:
                st = T("Joystick / otro control")
            js = ", ".join(d["js_visible"])
            rows.append((d, st, f"{d['event']}" + (f" · {js}" if js else "")))
        self.diag_rows = [r[0] for r in rows]
        self.tbl_diag.setRowCount(len(rows))
        for i, (d, st, node) in enumerate(rows):
            for j, val in enumerate((d["name"], node, st, T("Sí") if d["readable"] else T("Sin permiso"))):
                item = QTableWidgetItem(val)
                if j == 2 and d["suspicious"]:
                    item.setForeground(QBrush(COL_WARN))
                self.tbl_diag.setItem(i, j, item)
        sus =[r for r in self.diag_rows if r["suspicious"]]
        self.tabs.setTabText(self.tabs.indexOf(self.diag_tab), T("Diagnóstico") + (" ⚠" if sus else ""))

    def _hide_device(self):
        row = self.tbl_diag.currentRow()
        if row < 0 or row >= len(getattr(self, "diag_rows", [])):
            QMessageBox.information(self, APP_NAME, T("Selecciona primero un dispositivo de la lista."))
            return
        d = self.diag_rows[row]
        if d["is_gamepad"] and not d["suspicious"]:
            if QMessageBox.question(self, APP_NAME, T("“{name}” parece un mando real. "
                                                      "¿Seguro que quieres ocultarlo a los juegos?", name=d["name"])
                                    ) != QMessageBox.Yes:
                return
        name = d["name"].replace("\\", "\\\\").replace('"', '\\"')
        rule = (f'# Creado por LoroPad: "{d["name"]}" se registraba como mando de juegos\n'
                f'SUBSYSTEM=="input", ATTRS{{name}}=="{name}", ENV{{ID_INPUT_JOYSTICK}}=""\n'
                f'SUBSYSTEM=="input", KERNEL=="js[0-9]*", ATTRS{{name}}=="{name}", MODE="0000", '
                f'RUN+="/bin/rm -f /dev/input/%k"\n'
                f'SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{{name}}=="{name}", MODE="0000"\n')
        slug = "".join(ch if ch.isalnum() else "-" for ch in d["name"].lower()).strip("-")[:40] or "device"
        dest = HIDE_RULE_FMT.format(slug)
        if QMessageBox.question(
                self, APP_NAME,
                T("Se creará la regla <code>{dest}</code> para que “{name}” deje de verse como mando.<br><br>"
                  "No afecta a su función normal (por ejemplo, las luces RGB siguen funcionando).<br>"
                  "Para deshacerlo, borra ese archivo. ¿Continuar?", dest=dest, name=d["name"])) != QMessageBox.Yes:
            return
        ok, msg = run_as_root({dest: rule},
                              "udevadm control --reload-rules && udevadm trigger --subsystem-match=input --action=change")
        if ok:
            QMessageBox.information(self, APP_NAME, T("Listo. Si algún juego ya estaba abierto, reinícialo."))
        else:
            QMessageBox.warning(self, APP_NAME, T("No se pudo crear la regla:") + f"\n{msg}")
        QTimer.singleShot(800, self._refresh_diag)


def panel_is_dark():
    """¿El panel/bandeja del escritorio es oscuro? Qt no recolorea los íconos de la bandeja y Plasma muestra
    la imagen tal cual, así que el color del ícono monocromo hay que elegirlo según el panel."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "gnome" in desktop or "unity" in desktop:
        return True                                   # la barra superior de GNOME es siempre oscura
    if "kde" in desktop:
        cfg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        plasma = ini_value(os.path.join(cfg, "plasmarc"), "Theme", "name").lower()
        if "dark" in plasma:
            return True
        if "light" in plasma:
            return False
        bg = ini_value(os.path.join(cfg, "kdeglobals"), "Colors:Window", "BackgroundNormal")
        try:
            r, g, b = (int(x) for x in bg.split(",")[:3])
            return (0.299 * r + 0.587 * g + 0.114 * b) < 128
        except ValueError:
            pass
    pal = _SYSTEM_STYLE.get("palette") or QApplication.palette()
    return pal.color(QPalette.Window).lightness() < 128


def ini_value(path, section, key):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            current = None
            for line in f:
                line = line.strip()
                if line.startswith("[") and line.endswith("]"):
                    current = line[1:-1]
                elif current == section and "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() == key:
                        return v.strip()
    except OSError:
        pass
    return ""


def tray_icon(kind="mono"):
    """Ícono de la bandeja. 'mono' = silueta de un color según el panel (claro sobre panel oscuro y al revés);
    'mono-light' / 'mono-dark' fuerzan el color; 'color' = ícono de la app."""
    if kind not in ("mono", "mono-light", "mono-dark"):
        return app_icon()
    light = kind == "mono-light" or (kind == "mono" and panel_is_dark())
    color = QColor("#f2f2f2") if light else QColor("#232629")
    icon = QIcon()
    for size in (16, 22, 24, 32, 48, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        k = size / 24.0
        body = QPainterPath()
        body.addRoundedRect(QRectF(2 * k, 7 * k, 20 * k, 11 * k), 5 * k, 5 * k)
        holes = QPainterPath()
        holes.addRect(QRectF(5.5 * k, 11.5 * k, 5 * k, 1.6 * k))          # cruceta
        holes.addRect(QRectF(7.2 * k, 9.8 * k, 1.6 * k, 5 * k))
        holes.addEllipse(QPointF(16 * k, 11 * k), 1.2 * k, 1.2 * k)        # botones
        holes.addEllipse(QPointF(18.4 * k, 13.4 * k), 1.2 * k, 1.2 * k)
        p.fillPath(body.subtracted(holes), color)
        p.end()
        icon.addPixmap(pm)
    return icon


_HAS_EMOJI = []


def has_emoji():
    """¿Hay alguna tipografía con el dibujo de la batería? Si no, saldría un cuadradito vacío."""
    if not _HAS_EMOJI:
        layout = QTextLayout("🔋", QApplication.font())
        layout.beginLayout()
        layout.createLine()
        layout.endLayout()
        glyphs = [g for run in layout.glyphRuns() for g in run.glyphIndexes()]
        _HAS_EMOJI.append(bool(glyphs) and 0 not in glyphs)
    return _HAS_EMOJI[0]


def battery_icon(info):
    if not has_emoji():
        return T("Batería")
    if info and battery_is_low(info):
        return "🪫"
    return "🔌" if info and info["status"] == "Charging" else "🔋"


def battery_color(percent):
    return QColor("#da4453") if percent <= BATTERY_LOW else QColor("#f6b400") if percent <= 40 else QColor("#27ae60")


def battery_overlay(icon, percent, charging=False):
    """Ícono con una barrita de batería abajo (verde / amarilla / roja)."""
    out = QIcon()
    for size in (16, 22, 24, 32, 48, 64):
        pm = icon.pixmap(size, size)
        if pm.isNull():
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
        if pm.width() != size:
            pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        h = max(4.0, size * 0.22)
        frame = QRectF(0.5, size - h - 0.5, size - 1.0, h)
        # Marco gris intermedio: se ve igual sobre paneles claros y oscuros
        p.setPen(QPen(QColor(128, 128, 128, 230), max(1.0, size / 22)))
        p.setBrush(QColor(128, 128, 128, 80))
        p.drawRoundedRect(frame, h / 3, h / 3)
        inner = frame.adjusted(1.5, 1.5, -1.5, -1.5)
        pct = max(0, min(100, percent))
        inner.setWidth(max(2.0, inner.width() * max(pct, 12) / 100))   # con poca carga, igual se ve el rojo
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#3daee9") if charging else battery_color(pct))
        p.drawRoundedRect(inner, h / 4, h / 4)
        p.end()
        out.addPixmap(pm)
    return out


def battery_number(icon, kind, info):
    """Ícono con el porcentaje escrito debajo: rojo con poca carga, azul cargando."""
    dark_panel = kind == "mono-light" or (kind != "mono-dark" and panel_is_dark())
    if battery_is_low(info):
        color = QColor("#ff6b78" if dark_panel else "#c0293a")
    elif info["status"] == "Charging":
        color = QColor("#5cc4f5" if dark_panel else "#1a6fa8")
    else:
        color = QColor("#f2f2f2" if dark_panel else "#232629")
    font = QFont(QApplication.font())
    font.setBold(True)
    font.setPixelSize(100)
    text, digit = QPainterPath(), QPainterPath()
    text.addText(0, 0, font, battery_short(info))
    digit.addText(0, 0, font, "0")
    box, ref = text.boundingRect(), digit.boundingRect()
    out = QIcon()
    if box.isEmpty() or ref.isEmpty():                 # sin tipografías: al menos, la barrita
        return battery_overlay(icon, info["percent"], info["status"] == "Charging")
    src = icon.pixmap(64, 64)
    side = src.width()
    # La silueta del mando ocupa la mitad del medio; el ícono a color, todo el cuadrado
    mono = kind in ("mono", "mono-light", "mono-dark")
    crop = QRectF(0, side * 6.5 / 24, side, side / 2) if mono else QRectF(0, 0, side, src.height())
    for size in (16, 22, 24, 32, 48, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        top = size * 0.5 - 1
        if side:
            k = min(size / crop.width(), top / crop.height())
            w, h = crop.width() * k, crop.height() * k
            p.drawPixmap(QRectF((size - w) / 2, (top - h) / 2, w, h), src, crop)
        k = min(size * 0.5 / ref.height(), (size - 0.5) / box.width())
        p.translate(size / 2, size - 0.5)
        p.scale(k, k)
        p.translate(-box.center().x(), -ref.bottom())
        p.fillPath(text, color)
        p.end()
        out.addPixmap(pm)
    return out


def app_icon():
    icon = QIcon.fromTheme("loropad")
    if icon.isNull():
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "loropad.svg")
        icon = QIcon(local) if os.path.exists(local) else QIcon.fromTheme("input-gaming")
    if icon.pixmap(64, 64).isNull():          # Qt sin el lector de SVG (en Arch viene aparte: qt6-svg)
        return tray_icon("mono")
    return icon


_SYSTEM_STYLE = {}


def apply_theme(key):
    """'system' = como el escritorio; 'light' / 'dark' = paleta propia sobre el estilo Fusion."""
    app = QApplication.instance()
    if not _SYSTEM_STYLE:
        _SYSTEM_STYLE.update(style=app.style().name(), palette=QPalette(app.palette()))
    if key not in ("light", "dark"):
        app.setStyle(_SYSTEM_STYLE["style"])
        app.setPalette(_SYSTEM_STYLE["palette"])
        return
    app.setStyle("Fusion")
    c = THEMES[key]
    pal = QPalette()
    for role, color in ((QPalette.Window, c["window"]), (QPalette.WindowText, c["text"]),
                        (QPalette.Base, c["base"]), (QPalette.AlternateBase, c["alt"]),
                        (QPalette.Text, c["text"]), (QPalette.Button, c["button"]),
                        (QPalette.ButtonText, c["text"]), (QPalette.ToolTipBase, c["base"]),
                        (QPalette.ToolTipText, c["text"]), (QPalette.Highlight, c["highlight"]),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.Link, c["highlight"]),
                        (QPalette.PlaceholderText, c["dim"])):
        pal.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["dim"]))
    app.setPalette(pal)


THEMES = {
    "light": dict(window="#f3f4f6", base="#ffffff", alt="#eef0f3", text="#1f2328", button="#e6e9ed",
                  highlight="#2f8fd0", dim="#8a929c"),
    "dark": dict(window="#2a2d32", base="#202327", alt="#272a2f", text="#eceff4", button="#353940",
                 highlight="#3daee9", dim="#7f8892"),
}


def main():
    global LANG
    if "--version" in sys.argv:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    if "--migrar-padlab" in sys.argv:
        return migrate_from_padlab_cli()
    if migrate_user_config():                   # PadLab se iniciaba al encender la PC: ahora LoroPad
        try:
            write_autostart()
        except OSError:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName("loropad")
    app.setWindowIcon(app_icon())

    # instancia única: si LoroPad ya está abierto (por ejemplo en la bandeja), se muestra ese y se sale
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(300):
        probe.disconnectFromServer()
        return

    settings = QSettings("loropad", "loropad")
    lang = settings.value("lang", "auto")
    LANG = lang if lang in ("es", "en") else ("es" if QLocale.system().name().startswith("es") else "en")
    tr = QTranslator(app)                       # botones estándar de Qt (Sí/No, Cancelar…)
    if tr.load(f"qtbase_{LANG}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    apply_theme(settings.value("theme", "system"))

    win = Main()
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda *_: QTimer.singleShot(0, win.quit_on_signal))
    start_hidden = "--tray" in sys.argv and win.tray is not None
    app.setQuitOnLastWindowClosed(win.tray is None)
    if not start_hidden:
        win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    sys.exit(main())
