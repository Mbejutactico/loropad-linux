"""Pruebas de funciones que no necesitan pantalla ni un mando conectado.
Uso: python -m pytest tests/"""
import os
import sys
import importlib.machinery
import importlib.util

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import loropad                                             # noqa: E402
from evdev import ecodes as e                             # noqa: E402

_loader = importlib.machinery.SourceFileLoader("loropad_helper", os.path.join(ROOT, "loropad-helper"))
_spec = importlib.util.spec_from_loader("loropad_helper", _loader)
helper = importlib.util.module_from_spec(_spec)
_loader.exec_module(helper)

GULIKIT_XW_KEYS = [304, 305, 306, 307, 308, 309, 310, 311, 312, 313, e.KEY_MENU]
XBOX_KEYS = [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR, e.BTN_SELECT,
             e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR]


# ---------------------------------------------------------------- distribución de botones
def test_bt_hid_gulikit_xw():
    assert loropad.button_layout(0x045E, "xbox", GULIKIT_XW_KEYS) == "bt-hid"


def test_bt_hid_no_en_xbox_normal():
    assert loropad.button_layout(0x045E, "xbox", XBOX_KEYS) is None


def test_bt_hid_no_en_mando_generico():
    assert loropad.button_layout(0x0079, "generic", GULIKIT_XW_KEYS) is None


def test_bt_hid_codigos_correctos():
    c = loropad.BT_HID_ROLE_CODES
    assert (c["west"], c["north"], c["tl"], c["tr"], c["mode"]) == (e.BTN_C, e.BTN_NORTH, e.BTN_WEST, e.BTN_Z, e.KEY_MENU)


ANDROID_KEYS = [e.KEY_VOLUMEDOWN, e.KEY_VOLUMEUP, e.KEY_POWER] + list(range(304, 319))        # GameSir 3537:1041
ANDROID_EJES = [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ, e.ABS_GAS, e.ABS_BRAKE, e.ABS_HAT0X, e.ABS_HAT0Y]


@pytest.mark.parametrize("vid,family,keys,driver,esperado", [
    (0x3537, "xbox", ANDROID_KEYS, "hid-generic", "android"),               # GameSir T4n Lite con receptor
    (0x2DC8, "generic", ANDROID_KEYS, "hid-generic", "android"),            # 8BitDo en modo D-input
    (0x045E, "xbox", list(range(304, 319)), "microsoft", "android"),        # Xbox Series por Bluetooth, sin xpadneo
    (0x18D1, "generic", XBOX_KEYS, "hid-generic", "android"),               # Stadia: sin botones C ni Z
    (0x054C, "playstation", ANDROID_KEYS, "playstation", None),             # estos drivers ordenan por posición
    (0x057E, "nintendo", ANDROID_KEYS, "nintendo", None),
    (0x045E, "xbox", GULIKIT_XW_KEYS, "microsoft", "bt-hid"),               # el GuliKit sigue igual
])
def test_formato_android(vid, family, keys, driver, esperado):
    assert loropad.button_layout(vid, family, keys, ANDROID_EJES, driver) == esperado


def test_formato_android_necesita_sus_ejes():
    """Un mando genérico sin GAS y BRAKE no dice que use ese formato: queda como siempre."""
    assert loropad.button_layout(0x0079, "generic", ANDROID_KEYS, [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ]) is None
    assert loropad.button_layout(0x2DC8, "xbox", XBOX_KEYS, [e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY, e.ABS_Z, e.ABS_RZ]) is None
    assert loropad.button_layout(0x0079, "generic", list(range(0x120, 0x12C)), ANDROID_EJES) is None


def test_formato_android_usa_letras():
    assert loropad.auto_names("Zikway HID gamepad", "generic", "hid-generic", "android") == "xbox"
    assert loropad.auto_names("GuliKit Controller", "generic", "hid-generic", "android") == "lr"
    assert loropad.auto_names("Raro", "generic", "hid-generic") == "generic"


def test_xpad_ordena_por_letra():
    assert loropad.role_codes_for("xpad")["north"] == e.BTN_Y
    assert loropad.role_codes_for("hid-generic")["north"] == e.BTN_NORTH


@pytest.mark.parametrize("vid,name,driver,family", [
    (0x045E, "Xbox Wireless Controller", "xpad", "xbox"),
    (0x054C, "DualSense Wireless Controller", "playstation", "playstation"),
    (0x057E, "Pro Controller", "nintendo", "nintendo"),
    (0x2DC8, "8BitDo Ultimate 2C Wired Controller", "xpad", "xbox"),
    (0x0079, "USB Gamepad", "hid-generic", "generic"),
    (0x3537, "Zikway HID gamepad", "hid-generic", "xbox"),
    (0x057E, "Pro Controller", "nintendo", "nintendo"),
])
def test_detecta_familia(vid, name, driver, family):
    assert loropad.detect_family(vid, name, driver) == family


# ---------------------------------------------------------------- nombres y dibujo
def test_gulikit_usa_letras_l_r():
    assert loropad.auto_names("GuliKit Controller XW", "xbox", "microsoft") == "lr"


def test_gulikit_en_modo_switch_usa_nintendo():
    assert loropad.auto_names("GuliKit Controller", "nintendo", "nintendo") == "nintendo"


def test_otro_mando_usa_su_familia():
    assert loropad.auto_names("8BitDo Ultimate 2C", "xbox", "xpad") == "xbox"
    assert loropad.auto_names("Raro", "desconocido") == "generic"


def test_gulikit_dibujo_nintendo():
    assert loropad.auto_draw_family("GuliKit Controller XW", "xbox") == "nintendo"
    assert loropad.auto_draw_family("Xbox Controller", "xbox") == "xbox"


def test_posiciones_letras_en_nintendo():
    assert loropad.face_positions("lr", "nintendo") == {"south": "east", "east": "south", "west": "north", "north": "west"}
    assert loropad.face_positions("xbox", "xbox")["south"] == "south"


# ---------------------------------------------------------------- ícono de la bandeja
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _lightness(icon):
    img = icon.pixmap(24, 24).toImage()
    return max((img.pixelColor(x, y) for x in range(24) for y in range(24)), key=lambda c: c.alpha()).lightness()


@pytest.mark.parametrize("plasma,expect_light", [("breeze-dark", True), ("breeze-light", False)])
def test_icono_segun_panel_plasma(qapp, tmp_path, monkeypatch, plasma, expect_light):
    (tmp_path / "plasmarc").write_text(f"[Theme]\nname={plasma}\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    assert (_lightness(loropad.tray_icon("mono")) > 200) == expect_light


def test_icono_forzado(qapp):
    assert _lightness(loropad.tray_icon("mono-light")) > 200
    assert _lightness(loropad.tray_icon("mono-dark")) < 60


# ---------------------------------------------------------------- lista de mandos ocultos
@pytest.mark.parametrize("dev,mode,sysp,ok", [
    ("/dev/input/event5", 0o660, "/sys/class/input/event5", True),
    ("/dev/hidraw3", 0o600, "/sys/class/hidraw/hidraw3", True),
    ("/etc/shadow", 0o660, "/sys/class/input/event5", False),
    ("/dev/input/event5", 0o4777, "/sys/class/input/event5", False),
    ("/dev/input/event5", 0o660, "/sys/../etc", False),
    ("/dev/input/event5\n", 0o660, "/sys/class/input/event5", False),
])
def test_lista_oculta_segura(dev, mode, sysp, ok):
    assert loropad.safe_hidden_entry(dev, mode, sysp) is ok


# ---------------------------------------------------------------- ayudante (loropad-helper)
@pytest.mark.parametrize("node,ok", [
    ("/dev/input/event5", True), ("/dev/input/js0", True), ("/dev/hidraw12", True),
    ("/dev/input/mice", False), ("/dev/input/event5/../../sda", False), ("/dev/sda", False),
    ("/dev/input/event5\n", False), ("dev/input/event5", False), ("/dev/input/event12345", False),
])
def test_ayudante_rutas(node, ok):
    assert bool(helper.NODE_RE.fullmatch(node)) is ok


@pytest.mark.parametrize("mode,ok", [
    ("660", True), ("664", True), ("600", True), ("666", True),
    ("660\n", False), ("4755", False), ("777", False), ("700", False), ("66", False), ("", False),
])
def test_ayudante_permisos(mode, ok):
    assert bool(helper.MODE_RE.fullmatch(mode)) is ok


@pytest.mark.parametrize("argv", [
    ["loropad-helper"],
    ["loropad-helper", "hide"],
    ["loropad-helper", "borrar", "/dev/input/event5"],
    ["loropad-helper", "hide"] + ["/dev/input/event5"] * 40,
    ["loropad-helper", "hide", "/etc/passwd"],
    ["loropad-helper", "restore", "/dev/input/event5:4755"],
    ["loropad-helper", "restore", "/dev/input/event5"],
    ["loropad-helper", "restore", "/dev/input/event5:660\n"],
    ["loropad-helper", "hide", "/dev/input/event5\n"],
])
def test_ayudante_rechaza_argumentos(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        helper.main(argv)
    assert exc.value.code == 2
    assert "loropad-helper:" in capsys.readouterr().err
