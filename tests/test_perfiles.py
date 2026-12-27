"""Pruebas de los perfiles por juego, la batería junto al reloj y el aviso de Steam Input.
Usan un /proc, un /sys y mandos de mentira: no hace falta pantalla, Steam ni un mando conectado.
Uso: python -m pytest tests/"""
import json
import random
import time
from collections import deque
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import loropad                                             # noqa: E402
import evdev                                               # noqa: E402
from evdev import ecodes as e                             # noqa: E402

REAL_RUNNING = loropad.running_processes


# ---------------------------------------------------------------- batería (sysfs de mentira)
def _supply(base, cap=None, status=None, level=None, name="battery"):
    ps = base / "power_supply" / name
    ps.mkdir(parents=True)
    for fname, val in (("capacity", cap), ("status", status), ("capacity_level", level)):
        if val is not None:
            (ps / fname).write_text(f"{val}\n")
    return ps


def _event(sys_root, ev, parent):
    """/sys/class/input/<ev>/device -> enlace a una carpeta de dispositivo, como en el kernel."""
    cls = sys_root / "class" / "input" / ev
    cls.mkdir(parents=True)
    os.symlink(parent, cls / "device")


@pytest.fixture
def sysfs(tmp_path):
    root = tmp_path / "sys"
    hid = root / "devices" / "usb1" / "1-1" / "0003:2DC8:3106.0001"
    inp = hid / "input" / "input7"
    inp.mkdir(parents=True)
    _event(root, "event7", inp)
    return root, hid, inp


def test_bateria_con_porcentaje(sysfs):
    root, hid, _inp = sysfs
    _supply(hid, cap=85, status="Charging")
    info = loropad.battery_level("event7", sys_root=str(root))
    assert info == {"percent": 85, "approx": False, "status": "Charging"}
    assert loropad.battery_text(info) == "85 % (cargando)"
    assert not loropad.battery_is_low(info)


def test_bateria_solo_nivel_aproximado(sysfs):
    root, hid, _inp = sysfs
    _supply(hid, level="Low", status="Discharging")
    info = loropad.battery_level("event7", sys_root=str(root))
    assert info["approx"] and info["percent"] == 15
    assert loropad.battery_text(info) == "≈ 15 % (descargando)"
    assert loropad.battery_is_low(info)


def test_bateria_baja_pero_cargando_no_avisa(sysfs):
    root, hid, _inp = sysfs
    _supply(hid, cap=5, status="Charging")
    assert not loropad.battery_is_low(loropad.battery_level("event7", sys_root=str(root)))


def test_mando_sin_bateria(sysfs):
    root, _hid, _inp = sysfs
    assert loropad.battery_level("event7", sys_root=str(root)) is None
    assert loropad.battery_text(None) == "No informada por el mando"
    assert not loropad.battery_is_low(None)


def test_bateria_en_el_propio_dispositivo_de_entrada(sysfs):
    root, _hid, inp = sysfs
    _supply(inp, cap=40, status="Discharging")
    assert loropad.battery_level("event7", sys_root=str(root))["percent"] == 40


def test_bateria_texto_igual_que_antes(sysfs, monkeypatch):
    """La pestaña Información sigue mostrando lo mismo que en la 0.2.6."""
    root, hid, _inp = sysfs
    _supply(hid, cap="", status="Full")
    real = loropad.battery_level
    monkeypatch.setattr(loropad, "battery_level", lambda ev: real(ev, sys_root=str(root)))
    assert loropad.battery_info("event7") == "? % (llena)"


def test_bateria_valor_raro_no_rompe(sysfs):
    root, hid, _inp = sysfs
    _supply(hid, cap=250, status="Unknown")
    info = loropad.battery_level("event7", sys_root=str(root))
    assert info["percent"] == 100 and loropad.battery_text(info) == "100 % (unknown)"


# ---------------------------------------------------------------- juegos abiertos (/proc de mentira)
def _proc(root, pid, comm, args, fds=None):
    d = root / str(pid)
    d.mkdir(parents=True)
    (d / "comm").write_text(comm + "\n")
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    if fds is not None:
        (d / "fd").mkdir()
        for i, target in enumerate(fds):
            os.symlink(target, d / "fd" / str(i))


@pytest.fixture
def proc(tmp_path):
    root = tmp_path / "proc"
    root.mkdir()
    (root / "self").mkdir()                 # lo que no es un número se ignora
    _proc(root, 10, "plasmashell", ["/usr/bin/plasmashell"])
    _proc(root, 20, "reaper", ["/home/yo/.steam/ubuntu12_32/reaper", "SteamLaunch", "AppId=1245620", "--",
                               "/home/yo/.steam/steamapps/common/Proton/proton", "waitforexitandrun", "x.exe"])
    _proc(root, 21, "eldenring.exe", ["Z:\\home\\yo\\Games\\ELDEN RING\\Game\\eldenring.exe"])
    _proc(root, 22, "wineserver", ["/usr/bin/wineserver"])
    _proc(root, 23, "services.exe", ["C:\\windows\\system32\\services.exe"])
    _proc(root, 30, "kthreadd", [])           # hilo del kernel: sin línea de comandos
    return root


def test_lee_los_programas(proc):
    procs = loropad.running_processes(str(proc))
    assert {p[0] for p in procs} == {10, 20, 21, 22, 23}


def test_claves_de_juego(proc):
    keys = loropad.game_keys(loropad.running_processes(str(proc)))
    assert "steam:1245620" in keys and "exe:eldenring.exe" in keys
    assert "exe:wineserver" not in keys and "exe:services.exe" not in keys and "exe:reaper" not in keys
    assert keys.index("steam:1245620") < keys.index("exe:eldenring.exe")
    assert len(keys) == len(set(keys))


def test_appid_cero_no_cuenta():
    assert loropad.game_keys([(1, "reaper", ["reaper", "SteamLaunch", "AppId=0", "--", "x"])]) == []


@pytest.mark.parametrize("text,key", [
    ("1245620", "steam:1245620"), ("steam:730", "steam:730"), ("Steam: 730", "steam:730"),
    ("EldenRing.exe", "exe:eldenring.exe"), ("C:\\Juegos\\Hades\\Hades.exe", "exe:hades.exe"),
    ("/opt/juego/bin/hl2_linux", "exe:hl2_linux"), ("exe:hl2_linux", "exe:hl2_linux"), ("   ", ""), ("", ""),
])
def test_lo_que_escribe_el_usuario(text, key):
    assert loropad.normalize_match(text) == key


def _prof(pid, match, enabled=True, pads=None):
    return {"id": pid, "name": pid, "match": match, "enabled": enabled, "pads": pads or {}}


def test_elige_el_primer_perfil_que_coincide():
    profiles = [_prof("a", ["exe:otro.exe"]), _prof("b", ["steam:1245620"]), _prof("c", ["exe:eldenring.exe"])]
    assert loropad.match_profile(profiles, ["exe:eldenring.exe", "steam:1245620"])["id"] == "b"
    assert loropad.match_profile(profiles, ["exe:nada"]) is None
    assert loropad.match_profile([], ["exe:eldenring.exe"]) is None


def test_perfil_apagado_no_se_usa():
    assert loropad.match_profile([_prof("a", ["exe:x"], enabled=False)], ["exe:x"]) is None


def test_nombre_largo_cortado_por_linux():
    """Linux corta el nombre del proceso a 15 letras: «HorizonZeroDawn.exe» aparece como «HorizonZeroDawn»."""
    profiles = [_prof("hzd", ["exe:horizonzerodawn.exe"])]
    keys = loropad.game_keys([(1, "HorizonZeroDawn", ["./HorizonZeroDawn"])])
    assert loropad.match_profile(profiles, keys)["id"] == "hzd"


def test_nombre_del_juego_de_steam(tmp_path):
    home = tmp_path / "home"
    lib1 = home / ".local/share/Steam/steamapps"
    lib1.mkdir(parents=True)
    lib2 = tmp_path / "disco2" / "SteamLibrary" / "steamapps"
    lib2.mkdir(parents=True)
    (lib1 / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0" { "path" "%s" }\n "1" { "path" "%s" }\n}\n'
        % (home / ".local/share/Steam", tmp_path / "disco2" / "SteamLibrary"))
    (lib2 / "appmanifest_1245620.acf").write_text('"AppState"\n{\n\t"appid"\t"1245620"\n\t"name"\t"ELDEN RING"\n}\n')
    assert loropad.steam_game_name("1245620", str(home)) == "ELDEN RING"
    assert loropad.steam_game_name("999", str(home)) == ""
    assert loropad.match_label("steam:1245620", str(home)) == "ELDEN RING · Steam (AppId 1245620)"
    assert loropad.match_label("steam:999", str(home)) == "Steam (AppId 999)"
    assert loropad.match_label("exe:hades.exe") == "hades.exe"


# ---------------------------------------------------------------- archivo de perfiles
def test_perfiles_guardar_y_leer(tmp_path):
    path = str(tmp_path / "p" / "profiles.json")
    profs = [_prof("p1", ["steam:730"], pads={"045E:028E": {"name": "Xbox", "axes": {"0": [-30000, 30000, 2400]}}})]
    loropad.save_profiles(profs, path)
    assert loropad.load_profiles(path) == profs


def test_perfiles_dañados_se_descartan(tmp_path):
    path = tmp_path / "profiles.json"
    assert loropad.load_profiles(str(path)) == []                 # no existe
    path.write_text("{roto")
    assert loropad.load_profiles(str(path)) == []
    path.write_text(json.dumps({"profiles": [
        {"id": "a", "name": "Bien", "match": ["Hades.exe"],
         "pads": {"045e:028e": {"axes": {"0": [-100, 100, 5], "1": [5, 1, 0], "3": [1, 2]}},
                  "054C:0CE6": None, "057E:2009": {"axes": {"x": [1, 2, 3]}}}},
        {"id": "a", "match": ["1245620"], "pads": {}},          # id repetido: se arregla
        {"id": "c", "match": [], "pads": {}},                    # sin juego: se descarta
        {"id": "d", "match": "no es lista", "pads": {"x": 1}},  # roto: se descarta
        "basura",
    ]}))
    profs = loropad.load_profiles(str(path))
    assert [p["id"] for p in profs] == ["a", "a_"]
    assert profs[0]["match"] == ["exe:hades.exe"]
    assert profs[0]["pads"] == {"045E:028E": {"name": "", "axes": {"0": [-100, 100, 5]}}}
    assert profs[1]["match"] == ["steam:1245620"] and profs[1]["name"].startswith("Steam")
    path.write_text("[1, 2]")
    assert loropad.load_profiles(str(path)) == []


def test_ids_nuevos_no_se_repiten():
    assert loropad.new_profile_id([_prof("p2", []), _prof("p3", [])]) == "p4"
    assert loropad.new_profile_id([]) == "p1"


def test_zona_muerta_para_mostrar():
    entry = {"axes": {str(e.ABS_X): [-32768, 32767, 2621], str(e.ABS_RX): [-32768, 32767, 1966]}}
    assert loropad.profile_deadzones(entry) == "izq. 8 % · der. 6 %"
    assert loropad.profile_deadzones({"axes": {}}) == ""


# ---------------------------------------------------------------- Steam Input
def test_mandos_virtuales_de_steam(tmp_path):
    root = tmp_path / "sys"
    for ev, vid, pid, name in (("event3", "045e", "028e", "Microsoft X-Box 360 pad"),
                               ("event20", "28de", "11ff", "Microsoft X-Box 360 pad 0"),
                               ("event21", "28de", "1205", "Steam Deck"),             # mando de verdad
                               ("event22", "0000", "0000", "Steam Virtual Gamepad")):
        dev = root / "devices" / "virtual" / ev
        (dev / "id").mkdir(parents=True)
        (dev / "id" / "vendor").write_text(vid + "\n")
        (dev / "id" / "product").write_text(pid + "\n")
        (dev / "name").write_text(name + "\n")
        _event(root, ev, dev)
    assert loropad.steam_virtual_pads(str(root)) == ["Microsoft X-Box 360 pad 0", "Steam Virtual Gamepad"]
    assert loropad.steam_virtual_pads(str(tmp_path / "vacio")) == []


def test_que_tiene_abierto_steam(tmp_path):
    root = tmp_path / "proc"
    root.mkdir()
    _proc(root, 5, "steam", ["/home/yo/.steam/ubuntu12_32/steam", "-silent"],
          fds=["/dev/hidraw3", "/dev/input/event20", "socket:[1]", "/dev/input/event7"])
    _proc(root, 6, "steamwebhelper", ["steamwebhelper"], fds=["/dev/hidraw9"])
    nodes = ["/dev/input/event7", "/dev/hidraw3", "/dev/input/event30"]
    assert loropad.steam_open_nodes(nodes, str(root)) == ["/dev/hidraw3", "/dev/input/event7"]


def test_steam_cerrado(tmp_path):
    root = tmp_path / "proc"
    root.mkdir()
    _proc(root, 6, "steamwebhelper", ["steamwebhelper"], fds=["/dev/hidraw3"])
    assert loropad.steam_open_nodes(["/dev/hidraw3"], str(root)) is None


# ---------------------------------------------------------------- todo traducido
def test_todos_los_textos_tienen_ingles():
    import ast
    tree = ast.parse(open(os.path.join(ROOT, "loropad.py"), encoding="utf-8").read())
    faltan = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "T" and node.args
                and isinstance(node.args[0], ast.Constant) and node.args[0].value not in loropad.EN):
            faltan.append(node.args[0].value)
    faltan += [s for s in list(loropad.BATTERY_STATUS.values()) + ["izq.", "der."] if s not in loropad.EN]
    assert faltan == []


# ---------------------------------------------------------------- la ventana con mandos de mentira
STICK = evdev.AbsInfo(0, -32768, 32767, 16, 128, 0)
TRIG = evdev.AbsInfo(0, 0, 255, 0, 0, 0)


class FakeDev:
    """Lo mínimo de evdev.InputDevice que usa LoroPad, con los ejes guardados «en el kernel»."""
    fail_set = False

    def __init__(self, path, name="8BitDo Ultimate 2C Wired Controller", vid=0x2DC8, pid=0x3106):
        self.path, self.name, self.uniq = path, name, ""
        self.info = evdev.device.DeviceInfo(bustype=e.BUS_USB, vendor=vid, product=pid, version=1)
        self.kernel = {e.ABS_X: STICK, e.ABS_Y: STICK, e.ABS_RX: STICK, e.ABS_RY: STICK,
                       e.ABS_Z: TRIG, e.ABS_RZ: TRIG}
        self._r, self._w = os.pipe()
        self.fd = self._r
        self.closed = False

    def capabilities(self, absinfo=False):
        caps = {e.EV_KEY: [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR,
                           e.BTN_SELECT, e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR]}
        if absinfo:
            caps[e.EV_ABS] = list(self.kernel.items())
        else:
            caps[e.EV_ABS] = list(self.kernel)
            caps[e.EV_FF] = [e.FF_RUMBLE]
        return caps

    def absinfo(self, code):
        return self.kernel[code]

    def set_absinfo(self, code, min=None, max=None, fuzz=None, flat=None, resolution=None):
        if self.fail_set:
            raise OSError(19, "No such device")
        old = self.kernel[code]
        self.kernel[code] = evdev.AbsInfo(old.value, old.min if min is None else min, old.max if max is None else max,
                                          old.fuzz if fuzz is None else fuzz, old.flat if flat is None else flat,
                                          old.resolution if resolution is None else resolution)

    def read(self):
        raise BlockingIOError

    def grab(self):
        pass

    def ungrab(self):
        pass

    def close(self):
        if not self.closed:
            self.closed = True
            os.close(self._r)
            os.close(self._w)


@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon
    app = QApplication.instance() or QApplication([])
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path / "settings"))
    for name in ("CALIB_FILE", "MAPPINGS_FILE", "HIDDEN_FILE", "PROFILES_FILE"):
        monkeypatch.setattr(loropad, name, str(tmp_path / os.path.basename(getattr(loropad, name))))
    monkeypatch.setattr(loropad, "SERVER_NAME", f"loropad-perfiles-{os.getpid()}")
    monkeypatch.setattr(loropad, "legacy_system_files", lambda: [])
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: pytest.fail("no debía consultar GitHub"))
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.setattr(loropad, "battery_level", lambda ev: None)
    monkeypatch.setattr(loropad, "_HAS_EMOJI", [True])                     # no depende de las tipografías de la PC
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": [])
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": [])
    monkeypatch.setattr(loropad.evdev, "InputDevice", FakeDev)
    w = loropad.Main()
    w.msgs = []
    monkeypatch.setattr(w, "notify", lambda title, text: w.msgs.append((title, text)))
    w.show()
    w.activateWindow()
    app.processEvents()
    yield w
    for t in (w.ui_timer, w.scan_timer, w.watch_timer):
        t.stop()
    w.virtuals.clear()
    for pad in list(w.pads.values()):
        pad.close()
    w.pads.clear()
    w.server.close()
    if w.tray:
        w.tray.hide()
    w.hide()
    w.deleteLater()                       # sin ventanas viejas con temporizadores vivos entre pruebas
    from PySide6.QtCore import QEvent
    app.sendPostedEvents(None, QEvent.DeferredDelete)


def conectar(w, n=7, **kw):
    path = f"/dev/input/event{n}"
    info = dict(path=path, event=f"event{n}", name="x", is_gamepad=True, is_joystick=True, js=[])
    w.pads[path] = loropad.Pad(info) if not kw else _pad_con(info, **kw)
    w.pads[path].label = w.pads[path].name
    w._rebuild_combo(select=path)
    w._on_pad_connected(w.pads[path])
    return w.pads[path]


def _pad_con(info, **kw):
    orig = loropad.evdev.InputDevice
    loropad.evdev.InputDevice = lambda path: FakeDev(path, **kw)
    try:
        return loropad.Pad(info)
    finally:
        loropad.evdev.InputDevice = orig


def desconectar(w, pad):
    pad.disconnected = True
    w.scan()


def perfil(w, game="steam:1245620", dz=10, key=None, name="Elden Ring"):
    """Crea un perfil con la pestaña Calibración: zona muerta dz % en los dos sticks."""
    w.sp_dz_l.setValue(dz)
    w.sp_dz_r.setValue(dz)
    w._profile_dialog = lambda title, name_="", match="": (name, game)
    w._profile_new()
    return next(p for p in w.profiles if game in p["match"])


def test_pestanas_y_ventana_sin_mandos(win):
    titles = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert titles == ["Prueba", "Xbox virtual", "Calibración", "Perfiles", "Información", "Diagnóstico", "Ajustes"]
    enabled = {win.tabs.tabText(i): win.tabs.isTabEnabled(i) for i in range(win.tabs.count())}
    assert enabled["Perfiles"] and not enabled["Xbox virtual"] and not enabled["Calibración"]
    assert not enabled["Información"]
    assert not win.btn_pnew.isEnabled()
    assert not win.lbl_batt.isVisible()
    win._watch()                                           # sin mandos ni perfiles: no pasa nada


def test_crear_perfil_desde_la_calibracion(win):
    pad = conectar(win)
    assert win.tabs.isTabEnabled(win.tabs.indexOf(win.need_pad[0]))
    prof = perfil(win)
    entry = prof["pads"]["2DC8:3106"]
    half = (32767 - -32768) / 2
    assert entry["axes"][str(e.ABS_X)][2] == round(half * 0.10)
    assert set(entry["axes"]) == {str(c) for c in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)}
    saved = loropad.load_profiles()
    assert saved == win.profiles and saved[0]["name"] == "Elden Ring"
    assert win.tbl_prof.rowCount() == 1 and "izq. 10 %" in win.tbl_prof.item(0, 2).text()
    assert pad.dev.kernel[e.ABS_X].flat == 128                  # crear el perfil no cambia nada todavía
    assert win.active_profile is None


def test_el_mismo_juego_actualiza_el_perfil(win):
    conectar(win)
    perfil(win, dz=10)
    perfil(win, dz=20, name="Elden Ring 2")
    assert len(win.profiles) == 1 and win.profiles[0]["name"] == "Elden Ring 2"
    assert win.profiles[0]["pads"]["2DC8:3106"]["axes"][str(e.ABS_X)][2] == round(32767.5 * 0.2)


def test_se_aplica_al_abrir_el_juego_y_vuelve_al_cerrarlo(win):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=12)
    win._check_profiles(keys=["exe:plasmashell", "steam:1245620"])
    assert win.active_profile["name"] == "Elden Ring"
    assert pad.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.12)
    assert pad.absinfo[e.ABS_X].flat == pad.dev.kernel[e.ABS_X].flat       # lo ven la pantalla y el virtual
    assert abs(pad.deadzone(e.ABS_X) - 0.12) < 0.001
    assert pad.dev.kernel[e.ABS_Z] == antes[e.ABS_Z]                          # los gatillos no se tocan
    assert win.msgs[-1] == ("Perfil «Elden Ring» aplicado", pad.label)
    assert "Perfil activo: Elden Ring" in win.lbl_profile_now.text()
    assert "🎯 Perfil: Elden Ring" in win.tray.toolTip()
    assert win.lbl_calib_profile.isVisibleTo(win) or not win.lbl_calib_profile.isHidden()
    n = len(win.msgs)
    win._check_profiles(keys=["steam:1245620"])                              # sigue abierto: nada nuevo
    assert len(win.msgs) == n
    win._check_profiles(keys=["exe:plasmashell"])                            # se cerró el juego
    assert win.active_profile is None and pad.dev.kernel == antes
    assert pad.absinfo == {c: ai for c, ai in antes.items()}
    assert "Perfil" not in win.tray.toolTip()
    assert win.lbl_calib_profile.isHidden()


def test_cambio_directo_de_un_juego_a_otro(win):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, game="steam:1", dz=5, name="Uno")
    perfil(win, game="exe:dos.exe", dz=30, name="Dos")
    win._check_profiles(keys=["steam:1"])
    win._check_profiles(keys=["exe:dos.exe"])
    assert win.active_profile["name"] == "Dos"
    assert pad.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.30)
    win._check_profiles(keys=[])
    assert pad.dev.kernel == antes                 # vuelve a lo de antes del primero, no a lo del primero


def test_mando_que_no_esta_en_el_perfil_no_se_toca(win):
    a = conectar(win, 7)
    perfil(win, dz=15)
    b = conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    antes_b = dict(b.dev.kernel)
    win._check_profiles(keys=["steam:1245620"])
    assert a.dev.kernel[e.ABS_X].flat != 128 and b.dev.kernel == antes_b
    assert set(win.profile_base) == {a.path}


def test_mando_conectado_con_el_juego_abierto(win):
    perfil_pad = conectar(win, 7)
    perfil(win, dz=15)
    desconectar(win, perfil_pad)
    win._check_profiles(keys=["steam:1245620"])
    assert win.active_profile and win.profile_base == {}
    assert "ningún mando conectado" in win.lbl_profile_now.text()
    pad = conectar(win, 9)                                    # mismo modelo, otro nodo
    assert pad.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.15)
    assert win.msgs[-1][0] == "Perfil «Elden Ring» aplicado"
    desconectar(win, pad)                                      # se desconecta en pleno juego
    assert win.profile_base == {}
    win._check_profiles(keys=[])                              # cerrar el juego después no falla
    assert win.active_profile is None


def test_aplicar_a_mano_durante_el_juego_manda(win):
    pad = conectar(win)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    win.sp_dz_l.setValue(3)
    win._calib_apply()                                       # «Aplicar ahora»
    assert pad.path not in win.profile_base
    manual = dict(pad.dev.kernel)
    win._check_profiles(keys=[])
    assert pad.dev.kernel == manual                          # cerrar el juego no deshace lo hecho a mano


def test_restaurar_durante_el_juego(win, monkeypatch):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    win._calib_restore()
    assert pad.dev.kernel == antes and pad.path not in win.profile_base
    win._check_profiles(keys=[])
    assert pad.dev.kernel == antes


def test_si_el_mando_no_deja_aplicar(win):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    FakeDev.fail_set = True
    try:
        win._check_profiles(keys=["steam:1245620"])
    finally:
        FakeDev.fail_set = False
    assert win.active_profile and win.profile_base == {} and pad.dev.kernel == antes
    assert not [m for m in win.msgs if m[0].startswith("Perfil")]


def test_falla_a_mitad_y_deshace_lo_aplicado(win):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    real = FakeDev.set_absinfo
    llamadas = []

    def falla_al_tercero(self, code, **kw):
        llamadas.append(code)
        if len(llamadas) == 3:
            raise OSError(5, "Input/output error")
        return real(self, code, **kw)
    FakeDev.set_absinfo = falla_al_tercero
    try:
        win._check_profiles(keys=["steam:1245620"])
    finally:
        FakeDev.set_absinfo = real
    assert pad.dev.kernel == antes and win.profile_base == {}


def test_despues_de_guardar_permanente_se_vuelve_a_poner(win):
    """Guardar la calibración permanente hace que udev reponga los valores en todos los mandos."""
    a = conectar(win, 7)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    a.dev.kernel = {c: STICK if c not in (e.ABS_Z, e.ABS_RZ) else TRIG for c in a.dev.kernel}  # lo que hace udev
    win._reapply_profile()
    assert a.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.15) and a.absinfo[e.ABS_X].flat == a.dev.kernel[e.ABS_X].flat


def test_pausar_los_perfiles(win):
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    win.chk_profiles.setChecked(False)
    assert win.active_profile is None and pad.dev.kernel == antes
    assert "en pausa" in win.lbl_profile_now.text()
    win._check_profiles(keys=["steam:1245620"])
    assert win.active_profile is None
    win.chk_profiles.setChecked(True)                          # vuelve a mirar los juegos (aquí: ninguno)
    assert win.active_profile is None


def test_quitar_el_perfil_del_juego_abierto(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": [(1, "reaper", ["reaper", "AppId=1245620"])])
    win._check_profiles()
    assert win.active_profile
    win.tbl_prof.selectRow(0)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    win._profile_delete()
    assert win.profiles == [] and win.active_profile is None and pad.dev.kernel == antes
    assert loropad.load_profiles() == [] and win.tbl_prof.rowCount() == 0


def test_editar_el_perfil_del_juego_abierto(win, monkeypatch):
    pad = conectar(win)
    perfil(win, dz=15)
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": [(1, "reaper", ["reaper", "AppId=1245620"])])
    win._check_profiles()
    win.tbl_prof.selectRow(0)
    win.sp_dz_l.setValue(25)
    win._profile_update()                                    # «Poner la calibración actual de este mando»
    assert pad.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.25)
    win._profile_dialog = lambda *a: ("Otro nombre", "exe:otro.exe")
    win._profile_edit()                                      # ahora es para otro juego: deja de aplicarse
    assert win.profiles[0]["match"] == ["exe:otro.exe"] and win.active_profile is None
    assert pad.dev.kernel[e.ABS_X].flat == 128


def test_editar_a_un_juego_que_ya_tiene_perfil(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    conectar(win)
    perfil(win, game="steam:1", name="Uno")
    perfil(win, game="steam:2", name="Dos")
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: avisos.append(a[2]))
    win.tbl_prof.selectRow(1)
    win._profile_dialog = lambda *a: ("Dos", "steam:1")
    win._profile_edit()
    assert avisos == ["Ese juego ya tiene el perfil «Uno»."] and win.profiles[1]["match"] == ["steam:2"]


def test_el_dialogo_de_perfil(win, monkeypatch):
    from PySide6.QtWidgets import QComboBox, QDialog, QLineEdit
    conectar(win)
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": [
        (1, "reaper", ["reaper", "SteamLaunch", "AppId=1245620", "--", "x"]),
        (2, "hades.exe", ["C:\\Juegos\\Hades.exe"]), (3, "firefox", ["/usr/lib/firefox/firefox"])])
    monkeypatch.setattr(loropad, "steam_game_name", lambda appid, home=None: "ELDEN RING")

    def elegir(texto, indice=None):
        def exec_(dlg):
            cb = dlg.findChild(QComboBox)
            items = [cb.itemData(i) for i in range(cb.count())]
            assert items == ["steam:1245620", "exe:hades.exe"]          # firefox no es un juego
            if indice is not None:
                cb.setCurrentIndex(indice)
            else:
                cb.setEditText(texto)
            return QDialog.Accepted
        monkeypatch.setattr(QDialog, "exec", exec_)
    elegir(None, 0)
    assert win._profile_dialog("t") == ("ELDEN RING", "steam:1245620")       # el nombre sale solo
    elegir("C:\\Games\\Celeste.exe")
    assert win._profile_dialog("t") == ("celeste.exe", "exe:celeste.exe")
    elegir("730")
    assert win._profile_dialog("t")[1] == "steam:730"

    def editar(dlg):
        cb = dlg.findChild(QComboBox)
        assert cb.currentData() == "exe:viejo.exe" and dlg.findChild(QLineEdit, "") is not None
        return QDialog.Accepted
    monkeypatch.setattr(QDialog, "exec", editar)
    assert win._profile_dialog("t", "Viejo", "exe:viejo.exe") == ("Viejo", "exe:viejo.exe")
    monkeypatch.setattr(QDialog, "exec", lambda dlg: QDialog.Rejected)
    assert win._profile_dialog("t") is None


def test_dialogo_vacio_no_se_acepta(win, monkeypatch):
    from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: avisos.append(a[2]))

    def exec_(dlg):
        guardar = [b for b in dlg.findChildren(QPushButton) if b.text() == "Guardar"][0]
        guardar.click()
        assert dlg.result() != QDialog.Accepted
        return QDialog.Rejected
    monkeypatch.setattr(QDialog, "exec", exec_)
    assert win._profile_dialog("t") is None and avisos == ["Elige o escribe el juego."]


def test_dos_mandos_en_el_mismo_perfil(win):
    a = conectar(win, 7)
    perfil(win, dz=10)
    b = conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    perfil(win, dz=20)
    prof = win.profiles[0]
    assert set(prof["pads"]) == {"2DC8:3106", "045E:028E"}
    win._check_profiles(keys=["steam:1245620"])
    assert a.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.10)
    assert b.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.20)
    assert set(win.profile_base) == {a.path, b.path}


def test_perfiles_al_iniciar(win, monkeypatch):
    """Un perfil guardado se lee al abrir LoroPad y se aplica en cuanto ve el juego abierto."""
    conectar(win)
    perfil(win, dz=18)
    win.profiles = []                                         # como si LoroPad se abriera de nuevo
    win.profiles = loropad.load_profiles()
    win.active_profile = None
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": [(1, "reaper", ["reaper", "AppId=1245620"])])
    win._watch()
    assert win.active_profile["name"] == "Elden Ring"


def test_vigilancia_no_se_corta_por_un_error(win, monkeypatch, capsys):
    llamadas = []
    monkeypatch.setattr(win, "_check_profiles", lambda: 1 / 0)
    monkeypatch.setattr(win, "_check_steam", lambda: llamadas.append("steam"))
    monkeypatch.setattr(win, "_refresh_battery", lambda: llamadas.append("bateria"))
    win._watch_n = 0
    win._watch()
    assert llamadas == ["steam", "bateria"] and "division by zero" in capsys.readouterr().err
    win._watch()
    assert llamadas == ["steam", "bateria", "steam"]                # la batería, cada 10 vueltas


def test_vigilancia_real_con_proc_de_mentira(win, monkeypatch, proc):
    """El camino completo: /proc -> claves -> perfil, sin atajos."""
    pad = conectar(win)
    perfil(win, dz=15, game="exe:eldenring.exe")
    monkeypatch.setattr(loropad, "running_processes", lambda proc_root="/proc": REAL_RUNNING(str(proc)))
    win._watch()
    assert win.active_profile and pad.dev.kernel[e.ABS_X].flat == round(32767.5 * 0.15)
    os.unlink(proc / "21" / "cmdline")                        # el juego se cerró a mitad de la lectura
    import shutil
    shutil.rmtree(proc / "21")
    win._watch()
    assert win.active_profile is None and pad.dev.kernel[e.ABS_X].flat == 128


# ---------------------------------------------------------------- batería en la ventana y la bandeja
def test_bateria_junto_al_reloj(win, monkeypatch):
    pad = conectar(win)
    niveles = {"event7": {"percent": 80, "approx": False, "status": "Discharging"}}
    monkeypatch.setattr(loropad, "battery_level", lambda ev: niveles.get(ev))
    win._refresh_battery()
    assert win.lbl_batt.text() == "🔋 80 %" and not win.lbl_batt.isHidden()
    assert f"🔋 {pad.label}: 80 % (descargando)" in win.tray.toolTip()
    assert [a.text() for a in win.batt_actions] == [f"🔋 {pad.label}: 80 % (descargando)"]
    assert win._tray_icon_key == ("mono", (80, False), "80")
    assert not win.msgs

    niveles["event7"] = {"percent": 12, "approx": False, "status": "Discharging"}
    win._refresh_battery()
    assert win.msgs == [("Batería baja", f"{pad.label}: 12 % (descargando)")]
    assert win.lbl_batt.text() == "🪫 12 %" and "da4453" in win.lbl_batt.styleSheet()
    niveles["event7"] = {"percent": 10, "approx": False, "status": "Discharging"}
    win._refresh_battery()
    assert len(win.msgs) == 1                                  # avisa una sola vez
    niveles["event7"] = {"percent": 10, "approx": False, "status": "Charging"}
    win._refresh_battery()
    assert win.lbl_batt.text() == "🔌 10 %" and win._tray_icon_key[1] == (10, True)
    niveles["event7"] = {"percent": 9, "approx": False, "status": "Discharging"}
    win._refresh_battery()
    assert len(win.msgs) == 2                                  # se cargó y volvió a bajar: avisa otra vez

    niveles.clear()                                            # el mando deja de informar
    win._refresh_battery()
    assert win.lbl_batt.text() == "🔋 ?" and not win.lbl_batt.isHidden()      # dice que no hay dato
    sin_dato = f"🔋 ? {pad.label}: No informada por el mando"                # y junto al reloj también
    assert [a.text() for a in win.batt_actions] == [sin_dato] and sin_dato in win.tray.toolTip()
    assert win._tray_icon_key == ("mono", None, None)


def test_bateria_del_mas_descargado_en_el_icono(win, monkeypatch):
    conectar(win, 7)
    conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    monkeypatch.setattr(loropad, "battery_level", lambda ev: {
        "event7": {"percent": 70, "approx": False, "status": "Discharging"},
        "event8": {"percent": 30, "approx": True, "status": ""}}[ev])
    win._refresh_battery()
    assert win._tray_icon_key == ("mono", (30, False), "≈30") and len(win.batt_actions) == 2
    assert "≈ 30 %" in win.tray.toolTip()
    win.chk_traybatt.setChecked(False)                          # Ajustes: sin barrita
    assert win._tray_icon_key == ("mono", None, None)
    assert win.settings.value("tray_battery") == "false"
    win.chk_traybatt.setChecked(True)
    assert win._tray_icon_key == ("mono", (30, False), "≈30")


def test_bateria_al_desconectar(win, monkeypatch):
    pad = conectar(win)
    monkeypatch.setattr(loropad, "battery_level", lambda ev: {"percent": 5, "approx": False, "status": "Discharging"})
    win._refresh_battery()
    desconectar(win, pad)
    assert win.battery == {} and win.battery_low == set() and win.batt_actions == []
    assert win.lbl_batt.isHidden()


def test_dibujo_de_la_barrita(win):
    from PySide6.QtGui import QImage
    def color(pct, x, charging=False):
        img = loropad.battery_overlay(loropad.tray_icon("mono-dark"), pct, charging).pixmap(64, 64).toImage()
        return img.convertToFormat(QImage.Format_ARGB32).pixelColor(x, 58).name()
    assert color(70, 16) == "#27ae60" and color(70, 50) not in ("#27ae60", "#f6b400")   # verde hasta el 70 %
    assert color(30, 10) == "#f6b400"                                     # amarilla
    assert color(10, 3) == "#da4453" and color(10, 16) != "#da4453"       # roja y corta, pero visible
    assert color(1, 3) == "#da4453"                                       # casi vacía: igual se ve
    assert color(100, 60, charging=True) == "#3daee9"                    # azul cargando
    assert loropad.battery_overlay(loropad.app_icon(), 0).availableSizes()


# ---------------------------------------------------------------- Steam Input en la ventana
class FakeVirtual:
    def __init__(self):
        self.ui = type("UI", (), {"device": type("D", (), {"path": "/dev/input/event30"})()})()
        self.closed = False

    def close(self):
        self.closed = True


def test_aviso_de_steam_input(win, monkeypatch):
    pad = conectar(win)
    win.virtuals[pad.path] = FakeVirtual()
    vistos = []
    monkeypatch.setattr(loropad, "hidraw_nodes", lambda ev: ["/dev/hidraw3"])
    monkeypatch.setattr(loropad, "steam_open_nodes", lambda nodes, proc_root="/proc": vistos.append(nodes) or ["/dev/hidraw3"])
    win._check_steam()
    assert win.steam_clash is None and not win.msgs              # Steam Input no creó ningún mando
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": ["Microsoft X-Box 360 pad 0"])
    win.chk_hide.setChecked(False)
    win._check_steam()
    assert vistos[-1] == [pad.path, "/dev/hidraw3", "/dev/input/event30"]
    assert win.msgs == [("Steam Input choca con el mando virtual",
                         "El juego puede recibir cada botón dos veces. Desactiva Steam Input para ese juego "
                         "(más detalles en la pestaña Xbox virtual).")]
    assert not win.box_steam.isHidden() and "Microsoft X-Box 360 pad 0" in win.box_steam.text()
    assert "/dev/hidraw3" in win.box_steam.text()
    assert win.tabs.tabText(win.tabs.indexOf(win.virtual_tab)) == "Xbox virtual ⚠"
    assert "Steam Input choca" in win.tray.toolTip()
    win._check_steam()
    assert len(win.msgs) == 1                                   # no repite el aviso cada 3 s
    win.chk_hide.setChecked(True)
    win._show_steam_clash()
    assert "/dev/hidraw3" not in win.box_steam.text()          # con el real oculto no hace falta el consejo
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": [])
    win._check_steam()
    assert win.steam_clash is None and win.box_steam.isHidden()
    assert win.tabs.tabText(win.tabs.indexOf(win.virtual_tab)) == "Xbox virtual"
    assert "Steam" not in win.tray.toolTip()


def test_steam_sin_mando_virtual_no_avisa(win, monkeypatch):
    conectar(win)
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": pytest.fail("no debía mirar"))
    win._check_steam()                                          # sin mando virtual activo no hay choque
    assert win.steam_clash is None


def test_al_apagar_el_virtual_se_quita_el_aviso(win, monkeypatch):
    pad = conectar(win)
    win.virtuals[pad.path] = FakeVirtual()
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": ["Steam Virtual Gamepad"])
    monkeypatch.setattr(loropad, "steam_open_nodes", lambda nodes, proc_root="/proc": None)
    win._check_steam()
    assert win.steam_clash == {"pads": ["Steam Virtual Gamepad"], "open": []}
    win._deactivate_virtual(pad, notify=False)
    assert win.steam_clash is None and win.box_steam.isHidden()


def test_diagnostico_marca_el_mando_de_steam(win, monkeypatch):
    nodos = {"/dev/input/event20": dict(path="/dev/input/event20", event="event20", name="Microsoft X-Box 360 pad 0",
                                        is_gamepad=True, is_joystick=True, js=["js1"], js_visible=["js1"],
                                        suspicious=False, hidden=False, readable=True, vendor="28de",
                                        product="11ff", is_virtual=False)}
    monkeypatch.setattr(loropad.glob, "glob", lambda pat: list(nodos) if pat == "/dev/input/event*" else [])
    monkeypatch.setattr(loropad, "describe_node", lambda p: nodos[p])
    win._refresh_diag()
    assert win.tbl_diag.item(0, 2).text() == "🎮 Mando virtual de Steam Input"


def test_al_salir_los_mandos_vuelven_a_lo_de_antes(win, monkeypatch):
    """Si LoroPad se cierra con el juego abierto, el mando no se queda con el perfil puesto."""
    from PySide6.QtWidgets import QApplication
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    dev = pad.dev
    monkeypatch.setattr(QApplication, "quit", lambda: None)
    win.quit_app()
    assert dev.kernel == antes and not win.watch_timer.isActive() and win.active_profile is None
    win.quitting = False


def test_al_salir_por_senal_tambien(win, monkeypatch):
    from PySide6.QtWidgets import QApplication
    pad = conectar(win)
    antes = dict(pad.dev.kernel)
    perfil(win, dz=15)
    win._check_profiles(keys=["steam:1245620"])
    monkeypatch.setattr(QApplication, "quit", lambda: None)
    win.quit_on_signal()
    assert pad.dev.kernel == antes
    win.quitting = False


class FakeUInput:
    def __init__(self, caps, **kw):
        self.kw = kw
        self._r, self._w = os.pipe()
        self.fd = self._r
        self.out = {}
        self.device = type("D", (), {"path": "/dev/input/event40"})()

    def write(self, etype, code, val):
        self.out[(etype, code)] = val

    def syn(self):
        pass

    def read(self):
        raise BlockingIOError

    def close(self):
        os.close(self._r)
        os.close(self._w)


def test_el_perfil_llega_al_mando_virtual(win, monkeypatch):
    """Con el Xbox virtual activo, la zona muerta del perfil cambia lo que ven los juegos."""
    monkeypatch.setattr(loropad.evdev, "UInput", FakeUInput)
    monkeypatch.setattr(loropad, "uinput_ready", lambda: True)
    pad = conectar(win)
    perfil(win, dz=15)
    win.chk_hide.setChecked(False)
    win._activate_virtual(pad)
    vx = win.virtuals[pad.path]
    pad.abs[e.ABS_X] = 3000                                    # stick un poco movido (≈ 9 %)
    vx.on_report(pad)
    assert vx.ui.out[(e.EV_ABS, e.ABS_X)] > 0
    win._check_profiles(keys=["steam:1245620"])                # se abre el juego: zona muerta 15 %
    vx.on_report(pad)
    assert vx.ui.out[(e.EV_ABS, e.ABS_X)] == 0
    win._check_profiles(keys=[])
    vx.on_report(pad)
    assert vx.ui.out[(e.EV_ABS, e.ABS_X)] > 0
    monkeypatch.setattr(loropad, "steam_virtual_pads", lambda sys_root="/sys": ["Microsoft X-Box 360 pad 0"])
    monkeypatch.setattr(loropad, "hidraw_nodes", lambda ev: [])
    vistos = []
    monkeypatch.setattr(loropad, "steam_open_nodes", lambda nodes, proc_root="/proc": vistos.append(nodes) or [])
    win._check_steam()
    assert vistos == [[pad.path, "/dev/input/event40"]] and win.steam_clash
    win._deactivate_virtual(pad, notify=False)
    assert win.virtuals == {} and win.steam_clash is None


def test_el_mando_virtual_de_steam_no_se_elige(win, monkeypatch):
    """El mando que crea Steam Input no aparece en la lista ni le quita el lugar al tuyo."""
    pad = conectar(win)
    nodos = {"/dev/input/event20": dict(path="/dev/input/event20", event="event20", name="Microsoft X-Box 360 pad 0",
                                        is_gamepad=True, is_joystick=True, js=[], js_visible=[], suspicious=False,
                                        hidden=False, readable=True, vendor="28de", product="11ff", is_virtual=False)}
    monkeypatch.setattr(loropad.glob, "glob", lambda pat: [pad.path] + list(nodos) if pat == "/dev/input/event*" else [])
    monkeypatch.setattr(loropad, "describe_node", lambda p: nodos[p])
    win.scan()
    assert list(win.pads) == [pad.path] and win.current is pad and "/dev/input/event20" in win.ignored
    assert loropad.is_steam_virtual({"name": "Steam Virtual Gamepad"})
    assert not loropad.is_steam_virtual({"vendor": "28de", "product": "1205", "name": "Steam Deck"})


def test_menu_de_bateria_no_parpadea(win, monkeypatch):
    conectar(win)
    monkeypatch.setattr(loropad, "battery_level", lambda ev: {"percent": 60, "approx": False, "status": "Discharging"})
    win._refresh_battery()
    primera = win.batt_actions[0]
    win._refresh_battery()
    win._update_tray()
    assert win.batt_actions[0] is primera                   # mismo texto: no se rehace el menú


def test_simulacion_larga_sin_errores(win, monkeypatch, capsys):
    """500 pasos al azar (juegos que se abren y cierran, mandos que se conectan y desconectan, «Aplicar ahora»,
    batería que cambia): nunca un error y, al final, cada mando vuelve exactamente a lo que tenía."""
    import random
    rnd = random.Random(2026)
    monkeypatch.setattr(loropad, "battery_level",
                        lambda ev: rnd.choice([None, {"percent": rnd.randint(0, 100), "approx": False,
                                                      "status": rnd.choice(["Charging", "Discharging", ""])}]))
    a = conectar(win, 7)
    perfil(win, game="steam:1", dz=10, name="Uno")
    b = conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    perfil(win, game="steam:1", dz=20, name="Uno")
    perfil(win, game="exe:dos.exe", dz=30, name="Dos")
    base = {7: dict(a.dev.kernel), 8: dict(b.dev.kernel)}
    juegos = [[], ["steam:1"], ["exe:dos.exe"], ["steam:1", "exe:dos.exe"], ["exe:otro"]]
    cuenta = {"aplicado": 0, "manual": 0}
    for _ in range(500):
        accion = rnd.randrange(6)
        if accion == 0:
            win._check_profiles(keys=rnd.choice(juegos))
        elif accion == 1:                                        # desconectar uno
            n = rnd.choice([7, 8])
            pad = win.pads.get(f"/dev/input/event{n}")
            if pad:
                desconectar(win, pad)
        elif accion == 2:                                        # reconectar
            n = rnd.choice([7, 8])
            if f"/dev/input/event{n}" not in win.pads:
                p = conectar(win, n) if n == 7 else conectar(win, n, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
                antes = win.profile_base.get(p.path, {})          # lo de antes del perfil (si se aplicó al conectar)
                base[n] = {c: antes.get(c, ai) for c, ai in p.dev.kernel.items()}
                assert base[n] == {c: (TRIG if c in (e.ABS_Z, e.ABS_RZ) else STICK) for c in base[n]}
        elif accion == 3 and win.current:                       # «Aplicar ahora» a mano
            win.sp_dz_l.setValue(rnd.randint(0, 40))
            win._calib_apply()
            cuenta["manual"] += 1
            base[int(win.current.event[5:])] = dict(win.current.dev.kernel)
        elif accion == 4:
            win._refresh_battery()
        else:
            win._watch_n = rnd.randint(0, 20)
            win._check_steam()
        cuenta["aplicado"] += bool(win.profile_base)
        for path, pad in win.pads.items():                      # la pantalla siempre ve lo mismo que el kernel
            assert pad.absinfo == pad.dev.kernel
            assert set(win.profile_base) <= set(win.pads)
    win._check_profiles(keys=[])
    for n, pad in ((int(p.event[5:]), p) for p in win.pads.values()):
        assert pad.dev.kernel == base[n]
    assert cuenta["aplicado"] > 50 and cuenta["manual"] > 30          # de verdad pasó por todos los caminos
    assert "Traceback" not in capsys.readouterr().err


# ---------------------------------------------------------------- arreglos de la revisión
def test_nombre_de_mando_con_bytes_raros(tmp_path):
    """Algunos mandos baratos traen nombres que no son UTF-8: antes cortaban el escaneo de mandos."""
    f = tmp_path / "name"
    f.write_bytes(b"USB Gamepad \xa1\xff\n")
    assert loropad.sys_read(str(f)).startswith("USB Gamepad ")
    assert loropad.sys_read(str(tmp_path / "no-existe"), "x") == "x"


def test_capacidades_rotas_no_cortan_el_escaneo(tmp_path, monkeypatch):
    real_open = open
    monkeypatch.setattr("builtins.open", lambda path, *a, **k: real_open(tmp_path / "caps", *a, **k)
                        if str(path).endswith("capabilities/key") else real_open(path, *a, **k))
    (tmp_path / "caps").write_text("zz 10\n")
    assert loropad.sys_bits("event7", "key") == 0


def test_dos_archivos_con_el_mismo_nombre_no_se_pisan(tmp_path, monkeypatch):
    hechos = {}

    class Proc:
        returncode = 0
        args = []

        def __init__(self, args, **kw):
            script = args[-1]
            for part in script.split(" && "):
                if part.startswith("install "):
                    src, dest = part.split()[-2:]
                    hechos[dest] = open(src.strip("'"), encoding="utf-8").read()

        def poll(self):
            return 0

        def communicate(self):
            return "", ""
    monkeypatch.setattr(loropad.subprocess, "Popen", Proc)
    monkeypatch.setattr(loropad.shutil, "which", lambda x: "/usr/bin/" + x)
    ok, _ = loropad.run_as_root({"/etc/a/regla.rules": "uno ñ", "/etc/b/regla.rules": "dos ü"}, "true")
    assert ok and hechos == {"/etc/a/regla.rules": "uno ñ", "/etc/b/regla.rules": "dos ü"}


def test_vuelve_a_buscar_versiones_si_queda_abierto_dias(win, monkeypatch):
    llamadas = []
    monkeypatch.setattr(win, "check_updates", lambda manual=False: llamadas.append(manual))
    assert win.update_timer.isActive() and win.update_timer.interval() == 6 * 3600 * 1000
    win.update_timer.timeout.emit()
    assert llamadas == [False]


def test_fecha_de_consulta_rota_o_en_el_futuro(win, monkeypatch):
    llamadas = []
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: llamadas.append(1) or ("0.0.1", "u"))
    for valor in ("basura", time.time() + 10 * 86400):
        win.settings.setValue("update_checked", valor)
        win.check_updates(manual=False)
        assert esperar_que(lambda: len(llamadas) and win.btn_check.isEnabled())
        llamadas.clear()


def esperar_que(cond, timeout=3.0):
    from PySide6.QtWidgets import QApplication
    fin = time.monotonic() + timeout
    while time.monotonic() < fin:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return bool(cond())


# ================================================================ rendimiento (0.3.1)
# La pestaña Prueba solo se dibuja cuando alguien la ve, los botones solo cambian de estilo cuando cambian, y la
# frecuencia de reporte se calcula con el último segundo. Todo lo demás (mando virtual, calibración, perfiles,
# Zeus) tiene que seguir recibiendo cada reporte del mando.

def procesar(ms=0):
    from PySide6.QtWidgets import QApplication
    fin = time.monotonic() + ms / 1000
    QApplication.processEvents()
    while time.monotonic() < fin:
        QApplication.processEvents()
        time.sleep(0.005)


def reporte(pad, values=None):
    """Un reporte del mando, como lo procesa Pad._read (sin pasar por el kernel)."""
    pad.abs.update(values or {})
    pad.syn_times.append(time.time())
    pad.dirty = True
    for cb in list(pad.listeners):
        cb(pad)


# ---------------------------------------------------------------- frecuencia de reporte
def report_rate_anterior(times):
    """Cómo se calculaba hasta la 0.3.0 (recorriendo todo el historial)."""
    if len(times) < 5:
        return None
    now = times[-1]
    if time.time() - now > 0.5:
        return None
    recent = [t for t in times if now - t <= 1.0]
    if len(recent) < 5:
        return None
    span = recent[-1] - recent[0]
    return (len(recent) - 1) / span if span > 0 else None


class Tiempos:
    report_rate = loropad.Pad.report_rate

    def __init__(self, times):
        self.syn_times = deque(times, maxlen=2000)


def test_frecuencia_igual_que_antes_con_miles_de_casos():
    rng = random.Random(1234)
    for caso in range(3000):
        now = time.time() - rng.choice([0, 0, 0.1, 0.49, 0.51, 2])
        hz = rng.choice([30, 60, 125, 250, 500, 1000, 8000])
        n = rng.randint(0, 2500)
        times, t = [], now
        for _ in range(n):
            times.append(t)
            t -= rng.uniform(0.2, 1.8) / hz * (50 if rng.random() < 0.01 else 1)   # a veces una pausa larga
        times.reverse()
        d = deque(times, maxlen=2000)
        esperado, nuevo = report_rate_anterior(d), Tiempos(d).report_rate()
        assert (esperado is None) == (nuevo is None), caso
        if esperado is not None:
            assert abs(esperado - nuevo) < 1e-6 * max(1.0, esperado), caso


def test_frecuencia_casos_borde():
    now = time.time()
    assert Tiempos([]).report_rate() is None
    assert Tiempos([now] * 4).report_rate() is None                     # menos de 5 reportes
    assert Tiempos([now] * 6).report_rate() is None                     # todos en el mismo instante
    assert Tiempos([now - 1 + i * 0.25 for i in range(5)]).report_rate() == pytest.approx(4.0)   # justo 1 s: cuenta
    assert Tiempos([now - 2 + i * 0.1 for i in range(10)]).report_rate() is None   # el último es de hace 1,1 s
    viejo = [now - 10 + i * 0.001 for i in range(1500)]                 # una ráfaga vieja y una nueva
    nuevo = [now - 0.5 + i * 0.004 for i in range(126)]
    assert Tiempos(viejo + nuevo).report_rate() == pytest.approx(report_rate_anterior(deque(viejo + nuevo, maxlen=2000)))


# ---------------------------------------------------------------- dibujar solo cuando alguien mira
def test_dibuja_solo_en_la_pestana_prueba(win):
    conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar()
    assert win.ui_timer.isActive()
    for i in range(1, win.tabs.count()):
        if win.tabs.isTabEnabled(i):
            win.tabs.setCurrentIndex(i)
            procesar()
            assert not win.ui_timer.isActive(), win.tabs.tabText(i)
    win.tabs.setCurrentIndex(0)
    procesar()
    assert win.ui_timer.isActive()


def test_oculta_o_minimizada_no_dibuja(win):
    from PySide6.QtCore import Qt
    conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar()
    assert win.ui_timer.isActive()
    win.hide()                                              # cerrar la ventana: queda junto al reloj
    procesar()
    assert not win.ui_timer.isActive()
    win.show()
    procesar()
    assert win.ui_timer.isActive()
    win.setWindowState(Qt.WindowMinimized)
    procesar()
    assert win.isMinimized() and not win.ui_timer.isActive()
    win.setWindowState(Qt.WindowNoState)
    procesar()
    assert not win.isMinimized() and win.ui_timer.isActive()


def test_cerrar_la_ventana_con_bandeja_deja_de_dibujar(win):
    conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar()
    win.settings.setValue("background", "true")
    win.close()                                             # con bandeja: se oculta, sigue funcionando
    procesar()
    assert not win.isVisible() and not win.ui_timer.isActive()
    assert win.scan_timer.isActive() and win.watch_timer.isActive()   # sigue viendo mandos, juegos y batería


def test_al_volver_muestra_lo_ultimo_enseguida(win):
    pad = conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar(60)
    row = win.axis_rows[e.ABS_X]
    win.tabs.setCurrentIndex(3)                             # Perfiles
    procesar()
    reporte(pad, {e.ABS_X: 12345})
    procesar(100)
    assert win.tbl_axes.item(row, 2).text() != "12345"      # nadie mira: no se dibujó
    win.tabs.setCurrentIndex(0)                             # al volver, sin esperar la próxima vuelta
    assert win.tbl_axes.item(row, 2).text() == "12345"
    win.hide()
    procesar()
    pad.abs[e.ABS_X] = -777
    pad.dirty = True
    win.show()
    assert win.tbl_axes.item(row, 2).text() == "-777"


def test_mientras_tanto_se_sigue_actualizando_cada_vuelta(win):
    pad = conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar(50)
    row = win.axis_rows[e.ABS_Y]
    for v in (100, -200, 300):
        pad.abs[e.ABS_Y] = v
        pad.dirty = True
        procesar(60)                                        # una vuelta son 16 ms
        assert win.tbl_axes.item(row, 2).text() == str(v)


def test_calibracion_funciona_aunque_cambies_de_pestana(win):
    pad = conectar(win)
    cal = win.tabs.indexOf(win.need_pad[1])                 # Calibración
    win.tabs.setCurrentIndex(cal)
    procesar()
    assert not win.ui_timer.isActive()                      # sin calibrar no hay nada que dibujar ahí
    win._calib_start("rest", 1.0)
    assert win.ui_timer.isActive()                          # el conteo regresivo se dibuja
    procesar(150)
    assert " s" in win.lbl_calib.text()
    win.tabs.setCurrentIndex(3)                             # te vas a otra pestaña en medio de la medición
    procesar()
    assert not win.ui_timer.isActive()
    for i in range(20):                                     # el mando sigue mandando: se toman las muestras
        reporte(pad, {e.ABS_X: 40 if i % 2 else -40})
    assert len(win.calib_state["samples"][e.ABS_X]) == 21  # la inicial y las 20
    procesar(1200)                                          # termina sola
    assert win.calib_state is None
    assert "Reposo medido" in win.lbl_calib.text()
    assert win.cal[e.ABS_X]["noise"] == pytest.approx(40, abs=1)
    win.tabs.setCurrentIndex(cal)
    procesar()
    assert not win.ui_timer.isActive()                      # ya terminó: no hay conteo que dibujar


def test_el_mando_virtual_recibe_todo_con_la_ventana_oculta(win):
    pad = conectar(win)
    recibidos = []
    pad.listeners.append(lambda p: recibidos.append(p.abs.get(e.ABS_X)))   # como el mando virtual (on_report)
    win.hide()
    procesar()
    assert not win.ui_timer.isActive()
    for v in range(50):
        reporte(pad, {e.ABS_X: v})
    assert recibidos == list(range(50))                     # cada reporte llega al instante, en orden    # cada reporte llega al instante


# ---------------------------------------------------------------- botones: estilo solo si cambia
def test_botones_cambian_de_estilo_solo_cuando_cambian(win, monkeypatch):
    from PySide6.QtWidgets import QLabel
    pad = conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar(50)
    chips = set(win.btn_labels.values())
    assert len(chips) >= 10
    llamadas = []
    orig = QLabel.setStyleSheet

    def contar(self, css):
        if self in chips:
            llamadas.append((self, css))
        return orig(self, css)
    monkeypatch.setattr(QLabel, "setStyleSheet", contar)
    win._paint_buttons()
    assert llamadas == []                                   # nada cambió: nada que tocar
    pad.pressed.add(e.BTN_SOUTH)
    win._paint_buttons()
    assert llamadas == [(win.btn_labels[e.BTN_SOUTH], win._chip_css(True))]
    win._paint_buttons()
    assert len(llamadas) == 1
    pad.pressed.discard(e.BTN_SOUTH)
    win._paint_buttons()
    assert llamadas[-1] == (win.btn_labels[e.BTN_SOUTH], win._chip_css(False)) and len(llamadas) == 2
    for code, w in win.btn_labels.items():                  # lo que se ve es lo correcto
        assert w.styleSheet() == win._chip_css(code in pad.pressed)


def test_botones_al_cambiar_el_tema(win):
    from PySide6.QtGui import QColor, QPalette
    pad = conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar(50)
    pad.pressed.add(e.BTN_EAST)
    win._paint_buttons()
    claro = win.palette()
    oscuro = QPalette(claro)
    dark = claro.color(QPalette.Window).lightness() >= 128
    oscuro.setColor(QPalette.Window, QColor("#202326") if dark else QColor("#eff0f1"))
    win.setPalette(oscuro)                                  # el escritorio pasó a oscuro (o a claro)
    win._paint_buttons()
    for code, w in win.btn_labels.items():
        assert w.styleSheet() == win._chip_css(code in pad.pressed)
    win.setPalette(claro)
    win._paint_buttons()
    for code, w in win.btn_labels.items():
        assert w.styleSheet() == win._chip_css(code in pad.pressed)


def test_botones_nuevos_al_cambiar_de_mando(win):
    a = conectar(win, 7)
    b = conectar(win, 8, name="DualSense Wireless Controller", vid=0x054C, pid=0x0CE6)
    win.tabs.setCurrentIndex(0)
    for pad in (a, b, a):
        win._select(win.cb_pad.findData(pad.path))
        procesar(40)
        pad.pressed = {e.BTN_SOUTH}
        pad.dirty = True
        procesar(60)
        for code, w in win.btn_labels.items():              # las etiquetas nuevas también se pintan bien
            assert w.styleSheet() == win._chip_css(code in pad.pressed)
        pad.pressed = set()


# ================================================================ batería que falta, y por BlueZ (0.3.2)
def _bluez(devices):
    """Respuesta de busctl --json=short a GetManagedObjects, con {dirección: porcentaje o None}."""
    objs = {"/org/bluez": {"org.bluez.AgentManager1": {}}, "/org/bluez/hci0": {"org.bluez.Adapter1": {}}}
    for addr, pct in devices.items():
        ifaces = {"org.bluez.Device1": {"Address": {"type": "s", "data": addr}}}
        if pct is not None:
            ifaces["org.bluez.Battery1"] = {"Percentage": {"type": "y", "data": pct},
                                            "Source": {"type": "s", "data": "HID Battery"}}
        objs["/org/bluez/hci1/dev_" + addr.replace(":", "_")] = ifaces
    return json.dumps({"type": "a{oa{sa{sv}}}", "data": [objs]})


MAC = "98:B6:EA:F9:96:46"


def test_respuesta_de_bluez():
    leer = loropad.parse_bluez_battery
    ok = _bluez({"11:22:33:44:55:66": 10, MAC: 85})
    assert leer(ok, MAC) == leer(ok, MAC.lower()) == {"percent": 85, "approx": False, "status": ""}
    assert loropad.battery_text(leer(ok, MAC)) == "85 %"
    assert leer(_bluez({MAC: None}), MAC) is None                         # conectado, pero no la informa
    assert leer(ok, "00:00:00:00:00:01") is None
    for raro in ("", "Failed to call", "[]", "{}", '{"data": []}', '{"data": [[]]}', '{"data": [{"x": 3}]}',
                 _bluez({MAC: 200}), _bluez({MAC: "85"}), _bluez({MAC: True}).replace("true", "null")):
        assert leer(raro, MAC) is None, raro


@pytest.mark.parametrize("texto,vale", [(MAC, True), (MAC.lower(), True), ("", False), (None, False),
                                        ("usb-0000:00:14.0-2/input0", False), (MAC + "\n", False), ("G8K2024", False)])
def test_direccion_bluetooth(texto, vale):
    assert loropad.is_bt_address(texto) is vale


@pytest.mark.parametrize("nombre,driver,bus,dice", [
    ("Microsoft X-Box 360 pad", "xpad", e.BUS_USB, "xpad"),
    ("GuliKit Controller XW", "xpadneo", e.BUS_BLUETOOTH, "modo Switch"),
    ("GuliKit Controller XW", "hid-generic", e.BUS_BLUETOOTH, "modo Switch"),
    ("GuliKit Pro", "nintendo", e.BUS_BLUETOOTH, "unos segundos"),
    ("Xbox Wireless Controller", "xpadneo", e.BUS_BLUETOOTH, "unos segundos"),
    ("Generic USB Joystick", "hid-generic", e.BUS_USB, "receptor USB"),
])
def test_por_que_falta_la_bateria(nombre, driver, bus, dice):
    assert dice in loropad.battery_why_missing(nombre, driver, bus)


def _esperar(cond, segundos=5):
    from PySide6.QtWidgets import QApplication
    fin = time.monotonic() + segundos
    while not cond() and time.monotonic() < fin:
        QApplication.processEvents()
        time.sleep(0.01)
    assert cond()


@pytest.fixture
def busctl(tmp_path, monkeypatch):
    """Un busctl de mentira: contesta lo que diga el archivo y anota cuántas veces lo llamaron."""
    d = tmp_path / "bin"
    d.mkdir()
    (d / "respuesta").write_text("")
    f = d / "busctl"
    f.write_text(f'#!/bin/sh\necho "$*" >> "{d}/llamadas"\n[ -e "{d}/lento" ] && sleep 1\ncat "{d}/respuesta"\n')
    f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{d}:{os.environ['PATH']}")
    return d


def _llamadas(d):
    return len((d / "llamadas").read_text().splitlines()) if (d / "llamadas").exists() else 0


def _bluetooth(win, uniq=MAC, name="Xbox Wireless Controller"):
    pad = conectar(win, 7, name=name, vid=0x045E, pid=0x02E0)
    pad.bus, pad.uniq = e.BUS_BLUETOOTH, uniq
    return pad


def test_bateria_por_bluez(win, busctl):
    pad = _bluetooth(win)
    (busctl / "respuesta").write_text(_bluez({MAC: 64}))
    win._refresh_battery()
    _esperar(lambda: win.lbl_batt.text() == "🔋 64 %")
    assert win.info_labels["Batería"].text() == "64 %"
    assert win._tray_icon_key == ("mono", (64, False), "64") and "64 %" in win.tray.toolTip()
    assert _llamadas(busctl) == 1                                          # la respuesta no vuelve a preguntar
    (busctl / "respuesta").write_text(_bluez({MAC: 9}))                    # baja: avisa como las demás
    win._refresh_battery()
    _esperar(lambda: win.msgs == [("Batería baja", f"{pad.label}: 9 %")])
    (busctl / "respuesta").write_text(_bluez({MAC: None}))                 # deja de informarla
    win._refresh_battery()
    _esperar(lambda: "🔋 ?" in win.lbl_batt.text())
    assert win.bt_battery == {}


def test_la_del_kernel_va_primero(win, busctl, monkeypatch):
    _bluetooth(win)
    (busctl / "respuesta").write_text(_bluez({MAC: 64}))
    monkeypatch.setattr(loropad, "battery_level", lambda ev: {"percent": 30, "approx": True, "status": ""})
    win._refresh_battery()
    assert win.lbl_batt.text() == "🔋 ≈30 %" and not win._bt_asking and _llamadas(busctl) == 0


def test_a_bluez_solo_por_bluetooth(win, busctl):
    pad = conectar(win, 7)                                                 # USB
    win._refresh_battery()
    pad.bus, pad.uniq = e.BUS_BLUETOOTH, "sin dirección"
    win._refresh_battery()
    assert not win._bt_asking and _llamadas(busctl) == 0


def test_bluez_lento_no_frena_ni_se_acumula(win, busctl):
    pad = _bluetooth(win)
    (busctl / "respuesta").write_text(_bluez({MAC: 64}))
    (busctl / "lento").write_text("")
    t = time.monotonic()
    for _ in range(5):
        win._refresh_battery()
    assert time.monotonic() - t < 0.5 and len(win._bt_asking) == 1         # el mando virtual sigue al instante
    desconectar(win, pad)                                                  # se va antes de la respuesta
    _esperar(lambda: not win._bt_asking)
    assert _llamadas(busctl) == 1 and win.battery == {} and win.bt_battery == {} and win.lbl_batt.isHidden()


def test_sin_busctl(win, monkeypatch, tmp_path):
    _bluetooth(win)
    monkeypatch.setenv("PATH", str(tmp_path))
    win._refresh_battery()
    assert not win._bt_asking and "🔋 ?" in win.lbl_batt.text()


def test_explica_en_la_ventana(win):
    _bluetooth(win, name="GuliKit Controller XW")
    win._refresh_battery(ask=False)
    assert "modo Switch" in win.lbl_batt.toolTip() and "No informada" in win.lbl_batt.accessibleName()
    texto = win.info_labels["Batería"].text()
    assert texto.startswith("No informada por el mando.") and "modo Switch" in texto
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent                                  # sin QtTest: hay distros que lo separan
    centro = QPointF(win.lbl_batt.rect().center())
    for tipo, botones in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
        win.lbl_batt.event(QMouseEvent(tipo, centro, win.lbl_batt.mapToGlobal(centro), Qt.LeftButton, botones,
                                       Qt.NoModifier))                     # el clic lleva a la explicación
    assert win.tabs.currentWidget() is win.info_tab
    assert "No informada por el mando" in win.batt_actions[0].text()       # y también junto al reloj


def test_recien_conectado_se_revisa_seguido(win, monkeypatch):
    """xpadneo registra la batería hasta 10 s después de conectar: sin esto se veía recién a los 30 s."""
    pad = conectar(win)
    win._watch_n = 1
    assert win._battery_pending()
    monkeypatch.setattr(loropad, "battery_level", lambda ev: {"percent": 50, "approx": True, "status": ""})
    win._watch()                                                           # no toca la revisión de cada 30 s
    assert win.lbl_batt.text() == "🔋 ≈50 %" and not win._battery_pending()
    win.battery[pad.path] = None
    win.pad_since[pad.path] -= 60                                          # nunca la informó: deja de insistir
    assert not win._battery_pending()
    desconectar(win, pad)
    assert win.pad_since == {}


def test_instalador_no_deja_el_icono_a_medias():
    """Plasma guarda «nada» si lee el ícono a medio copiar, y la barra de tareas queda con un cuadro vacío."""
    with open(os.path.join(ROOT, "install.sh"), encoding="utf-8") as f:
        texto = f.read()
    assert 'mv -f "$ICON_DIR/.loropad.svg.nuevo" "$ICON_DIR/loropad.svg"' in texto
    assert 'loropad.svg" "$ICON_DIR/loropad.svg"\n' not in texto.replace('mv -f "$ICON_DIR/.loropad.svg.nuevo" "$ICON_DIR/loropad.svg"', "")
    assert "KIconLoader.iconChanged" in texto


# ---------------------------------------------------------------- la batería con la ventana minimizada (0.3.2)
def _nivel(percent, approx=False, status="Discharging"):
    return {"percent": percent, "approx": approx, "status": status}


def _abajo(kind, info):
    """Colores bien opacos de la mitad de abajo del ícono, donde va el número."""
    from PySide6.QtGui import QImage
    img = loropad.battery_number(loropad.tray_icon(kind), kind, info).pixmap(64, 64).toImage()
    img = img.convertToFormat(QImage.Format_ARGB32)
    return {img.pixelColor(x, y).name() for x in range(64) for y in range(34, 64) if img.pixelColor(x, y).alpha() == 255}


@pytest.mark.parametrize("kind,info,color", [
    ("mono-light", _nivel(80), "#f2f2f2"), ("mono-dark", _nivel(80), "#232629"),
    ("mono-light", _nivel(12), "#ff6b78"), ("mono-dark", _nivel(12), "#c0293a"),
    ("mono-light", _nivel(12, status="Charging"), "#5cc4f5"), ("mono-dark", _nivel(50, status="Charging"), "#1a6fa8"),
])
def test_numero_se_lee_en_paneles_claros_y_oscuros(win, kind, info, color):
    assert _abajo(kind, info) == {color}


@pytest.mark.parametrize("kind", ["mono-light", "mono-dark", "mono", "color", "algo raro"])
@pytest.mark.parametrize("info", [_nivel(0), _nivel(7), _nivel(80), _nivel(100), _nivel(100, True)])
def test_numero_entra_en_el_icono(win, kind, info):
    icon = loropad.battery_number(loropad.tray_icon(kind), kind, info)
    assert sorted(s.width() for s in icon.availableSizes()) == [16, 22, 24, 32, 48, 64]
    from PySide6.QtGui import QImage
    img = icon.pixmap(64, 64).toImage().convertToFormat(QImage.Format_ARGB32)
    for y in range(34, 64):                                                # sin números cortados en los costados
        assert img.pixelColor(0, y).alpha() < 255 and img.pixelColor(63, y).alpha() < 255
    assert any(img.pixelColor(x, y).alpha() == 255 for x in range(64) for y in range(0, 30))    # el mando, arriba


def test_elegir_numero_o_barrita(win, monkeypatch):
    conectar(win)
    monkeypatch.setattr(loropad, "battery_level", lambda ev: _nivel(80))
    win._refresh_battery()
    numero = win.tray.icon().pixmap(64, 64).toImage()
    assert win._tray_icon_key == ("mono", (80, False), "80")               # de entrada, el número
    win.cb_traybatt.setCurrentIndex(win.cb_traybatt.findData("bar"))
    assert win._tray_icon_key == ("mono", (80, False), None)
    assert win.settings.value("tray_battery_style") == "bar" and win.tray.icon().pixmap(64, 64).toImage() != numero
    win.chk_traybatt.setChecked(False)
    assert not win.cb_traybatt.isEnabled() and win._tray_icon_key == ("mono", None, None)
    win.chk_traybatt.setChecked(True)
    win.cb_traybatt.setCurrentIndex(win.cb_traybatt.findData("number"))
    assert win.cb_traybatt.isEnabled() and win.tray.icon().pixmap(64, 64).toImage() == numero


def test_titulo_con_la_ventana_minimizada(win, monkeypatch):
    """La barra de tareas muestra el título: ahí tiene que estar la batería, y al día."""
    base = "LoroPad — prueba y calibración de mandos"
    assert win.windowTitle() == base
    pad = conectar(win)
    assert win.windowTitle() == base                                       # sin dato, el título de siempre
    niveles = {"event7": _nivel(80)}
    monkeypatch.setattr(loropad, "battery_level", lambda ev: niveles.get(ev))
    win.showMinimized()
    win._watch_n = 0
    win._watch()                                                           # la revisión sigue estando minimizada
    assert win.windowTitle() == "Batería 80 % · " + base and win._tray_icon_key[2] == "80"
    win.hide()                                                             # y cerrada junto al reloj
    niveles["event7"] = _nivel(9)
    win._watch_n = 0
    win._watch()
    assert win.windowTitle() == "Batería 9 % · " + base and win._tray_icon_key[2] == "9"
    conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    niveles["event8"] = _nivel(30, True, "")
    win._refresh_battery()
    assert win.windowTitle() == "Batería 9 % · ≈ 30 % · " + base
    niveles["event8"] = _nivel(None, status="Charging")                    # carga, pero no dice cuánta tiene
    win._refresh_battery()
    assert win.windowTitle() == "Batería 9 % · " + base
    niveles["event8"] = _nivel(45, status="Charging")
    win._refresh_battery()
    assert win.windowTitle() == "Batería 9 % · 45 % (cargando) · " + base
    desconectar(win, pad)
    assert win.windowTitle() == base


def test_del_menu_a_la_informacion_del_mando(win):
    conectar(win, 7)
    otro = conectar(win, 8, name="Xbox 360 Controller", vid=0x045E, pid=0x028E)
    win.cb_pad.setCurrentIndex(0)
    win.showMinimized()
    [a for a in win.batt_actions if otro.label in a.text()][0].trigger()
    assert win.isVisible() and not win.isMinimized()
    assert win.current is otro and win.tabs.currentWidget() is win.info_tab
    win._show_battery("/dev/input/event99")                                # se desconectó con el menú abierto
    assert win.current is otro


def test_salir_con_una_consulta_a_medias(win, busctl):
    _bluetooth(win)
    (busctl / "lento").write_text("")
    win._refresh_battery()
    proc = win._bt_asking[win.current.path]
    assert proc.waitForStarted(2000)
    t = time.monotonic()
    win._stop_watch()
    assert not win._bt_asking and proc.processId() == 0 and time.monotonic() - t < 0.6


def test_minimizada_en_wayland(win, monkeypatch):
    """En Wayland isMinimized() dice que no: solo llega el aviso de que la ventana dejó de verse. Antes, el primer
    clic en el ícono junto al reloj la escondía del todo, y se seguía dibujando sin que nadie la viera."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QSystemTrayIcon
    conectar(win)
    win.tabs.setCurrentIndex(0)
    procesar()
    assert win.ui_timer.isActive()

    class Escritorio:                                                      # la ventana según el compositor
        def __init__(self):
            self.se_ve = True

        def isExposed(self):
            return self.se_ve

        def installEventFilter(self, _filtro):
            pass

    esc = Escritorio()
    monkeypatch.setattr(win, "windowHandle", lambda: esc)
    monkeypatch.setattr(type(win).__mro__[1], "eventFilter", lambda *a: False)

    def avisar(se_ve):
        esc.se_ve = se_ve
        win.eventFilter(esc, QEvent(QEvent.Expose))

    avisar(False)
    assert win.isVisible() and not win.isMinimized() and not win.ui_timer.isActive()      # no dibuja
    llamadas = []
    monkeypatch.setattr(win, "show_window", lambda: llamadas.append("abrir"))
    win._tray_clicked(QSystemTrayIcon.Trigger)
    assert llamadas == ["abrir"] and win.isVisible()                       # el primer clic la abre
    avisar(True)
    assert win.ui_timer.isActive()
    win._tray_clicked(QSystemTrayIcon.Trigger)
    assert llamadas == ["abrir"] and not win.isVisible()                   # y a la vista, la esconde


def test_volver_a_mostrar_no_espera_al_escritorio(win):
    conectar(win)
    win.tabs.setCurrentIndex(0)
    win.hide()
    procesar()
    win._unseen = True
    win.show()                                                             # sin procesar eventos
    assert win._on_screen() and win.ui_timer.isActive()


def test_explicacion_larga_no_se_corta(win):
    """Con el estilo de KDE la columna quedaba angosta y la explicación de la batería salía a medias."""
    from PySide6.QtWidgets import QFormLayout
    assert win.info_form.fieldGrowthPolicy() == QFormLayout.AllNonFixedFieldsGrow
    win.resize(1000, 700)
    _bluetooth(win, name="GuliKit Controller XW")
    win._refresh_battery(ask=False)
    win.tabs.setCurrentWidget(win.info_tab)
    procesar()
    lbl = win.info_labels["Batería"]
    assert lbl.height() >= lbl.heightForWidth(lbl.width())


def test_sin_tipografia_de_emojis(win, monkeypatch):
    """Sin una tipografía con emojis (pasa en Arch recién instalado), 🔋 sale como un cuadradito vacío."""
    pad = conectar(win)
    monkeypatch.setattr(loropad, "_HAS_EMOJI", [False])
    win._refresh_battery()
    assert win.lbl_batt.text() == "Batería ?"
    assert [a.text() for a in win.batt_actions] == [f"Batería ? {pad.label}: No informada por el mando"]
    monkeypatch.setattr(loropad, "battery_level", lambda ev: _nivel(80))
    win._refresh_battery()
    assert win.lbl_batt.text() == "Batería 80 %"
    monkeypatch.setattr(loropad, "_HAS_EMOJI", [])
    assert loropad.has_emoji() in (True, False) and len(loropad._HAS_EMOJI) == 1


# ---------------------------------------------------------------- mandos con el formato de Android (0.3.2)
class GameSirDev(FakeDev):
    """Un GameSir T4n Lite con su receptor USB, tal como lo mostró LoroPad en la PC del usuario."""
    def __init__(self, path):
        super().__init__(path, name="Zikway HID gamepad", vid=0x3537, pid=0x1041)
        stick, trig = evdev.AbsInfo(128, 0, 255, 0, 15, 0), evdev.AbsInfo(0, 0, 255, 0, 15, 0)
        hat = evdev.AbsInfo(0, -1, 1, 0, 0, 0)
        self.kernel = {e.ABS_X: stick, e.ABS_Y: stick, e.ABS_Z: stick, e.ABS_RZ: stick,
                       e.ABS_GAS: trig, e.ABS_BRAKE: trig, e.ABS_HAT0X: hat, e.ABS_HAT0Y: hat}

    def capabilities(self, absinfo=False):
        caps = super().capabilities(absinfo)
        caps[e.EV_KEY] = [e.KEY_VOLUMEDOWN, e.KEY_VOLUMEUP, e.KEY_POWER] + list(range(304, 319))
        caps.pop(e.EV_FF, None)
        return caps


@pytest.fixture
def gamesir(win, monkeypatch):
    monkeypatch.setattr(loropad.evdev, "InputDevice", GameSirDev)
    monkeypatch.setattr(loropad, "sys_driver", lambda ev: "hid-generic")
    return conectar(win)


def test_gamesir_con_receptor(win, gamesir):
    assert gamesir.layout == "android" and win.family() == "xbox" and win.names() == "xbox"
    assert win.layout_note.isHidden()                                      # no hay nada que corregir a mano
    textos = {b.text() for b in win.findChildren(loropad.QLabel)}
    assert "X  ·  BTN_X" in textos and "Y  ·  BTN_Y" in textos and "A  ·  BTN_A" in textos
    for code, role in ((0x130, "south"), (0x131, "east"), (0x133, "west"), (0x134, "north")):     # A B X Y
        gamesir.pressed = {code}
        assert [r for r in ("south", "east", "west", "north") if win.view._pressed(r)] == [role]
    gamesir.pressed = set()
    assert gamesir.triggers == (e.ABS_BRAKE, e.ABS_GAS) and gamesir.right == (e.ABS_Z, e.ABS_RZ)


def test_gamesir_en_el_mando_virtual(win, gamesir):
    m = loropad.default_mapping(gamesir)
    assert (m["south"], m["east"], m["west"], m["north"]) == (0x130, 0x131, 0x133, 0x134)
    gamesir.apply_mapping({"west": 0x134, "north": 0x133})                 # lo que asignó el usuario manda
    m = loropad.default_mapping(gamesir)
    assert (m["west"], m["north"]) == (0x134, 0x133)


def test_gamesir_se_pueden_elegir_los_numeros(win, gamesir):
    win.cb_names.setCurrentIndex(win.cb_names.findData("generic"))
    assert win.names() == "generic"


def test_icono_sin_lector_de_svg(win, monkeypatch):
    """En Arch, qt6-svg viene aparte: sin él, el ícono a color y el de la ventana salían vacíos."""
    from PySide6.QtGui import QIcon

    class SinSvg(QIcon):
        def __init__(self, *_a):
            super().__init__()                                             # un SVG que Qt no sabe leer

        @staticmethod
        def fromTheme(*_a):
            return QIcon()

    dibujada = loropad.tray_icon("mono")
    monkeypatch.setattr(loropad, "QIcon", SinSvg)
    monkeypatch.setattr(loropad, "tray_icon", lambda kind="mono": dibujada)
    assert not loropad.app_icon().pixmap(64, 64).isNull()


def test_el_paquete_de_arch_pide_el_lector_de_svg():
    with open(os.path.join(ROOT, "packaging", "aur", "PKGBUILD.in"), encoding="utf-8") as f:
        assert "'qt6-svg'" in f.read()


# ---------------------------------------------------------------- posición de los botones, por mando (0.3.3)
def _gulikit(win, monkeypatch, n=7, uniq=MAC):
    monkeypatch.setattr(loropad, "sys_driver", lambda ev: "xpadneo")
    orig = FakeDev.__init__

    def con_mac(self, path, **kw):
        orig(self, path, **kw)
        self.uniq = uniq if path.endswith(f"event{n}") else ""
    monkeypatch.setattr(FakeDev, "__init__", con_mac)
    return conectar(win, n, name="GuliKit Controller XW", vid=0x045E, pid=0x028E)


def _posiciones(win):
    """{posición en el dibujo: letra} de los botones frontales."""
    lab, pos = loropad.LABELS[win.names()], loropad.face_positions(win.names(), win.family())
    return {pos[r]: lab[r] for r in ("south", "east", "west", "north")}


NINTENDO = {"north": "X", "west": "Y", "east": "A", "south": "B"}
XBOX = {"north": "Y", "west": "X", "east": "B", "south": "A"}


def test_gulikit_pregunta_donde_esta_la_a(win, monkeypatch):
    pad = _gulikit(win, monkeypatch)
    assert not win.face_note.isHidden() and _posiciones(win) == NINTENDO   # sin contestar, como viene de fábrica
    win.btn_a_down.click()
    assert win.face_note.isHidden() and _posiciones(win) == XBOX
    assert win.names() == "lr" and win.settings.value(pad.style_key) == "xbox"      # los gatillos siguen siendo ZL y ZR
    desconectar(win, pad)
    _gulikit(win, monkeypatch)                                             # al volver a conectarlo, lo recuerda
    assert win.cb_family.currentData() == "xbox" and _posiciones(win) == XBOX and win.face_note.isHidden()
    win.cb_family.setCurrentIndex(win.cb_family.findData("auto"))          # Automático: vuelve a preguntar
    assert not win.face_note.isHidden() and win.settings.value(pad.style_key) is None
    win.btn_a_right.click()
    assert _posiciones(win) == NINTENDO and win.face_note.isHidden()


def test_el_estilo_es_de_cada_mando(win, monkeypatch):
    _gulikit(win, monkeypatch)
    win.btn_a_down.click()
    otro = conectar(win, 8, name="DualSense Wireless Controller", vid=0x054C, pid=0x0CE6)
    otro_estilo = win.cb_family.currentData()
    assert win.current is otro and otro_estilo == "auto" and win.face_note.isHidden()
    win.cb_pad.setCurrentIndex(0)
    assert win.cb_family.currentData() == "xbox"


def test_solo_se_pregunta_a_los_gulikit(win, monkeypatch):
    conectar(win)
    assert win.face_note.isHidden()
    monkeypatch.setattr(loropad, "sys_driver", lambda ev: "nintendo")
    conectar(win, 8, name="Pro Controller", vid=0x057E, pid=0x2009)        # el de Nintendo: ya se sabe cómo es
    assert win.face_note.isHidden()


def test_gulikit_en_modo_switch_con_la_a_abajo(win, monkeypatch):
    """El caso real: un KingKong 2 Pro con la A abajo. En modo Switch se llama «Pro Controller», y al apretar la A
    se encendía el botón de abajo, pero con la letra B."""
    pad = _gulikit(win, monkeypatch, uniq=MAC.lower())                     # primero en modo Xbox: contesta «abajo»
    win.btn_a_down.click()
    desconectar(win, pad)
    monkeypatch.setattr(loropad, "sys_driver", lambda ev: "nintendo")      # y después en modo Switch: se acuerda
    orig = FakeDev.__init__

    def con_mac(self, path, **kw):
        orig(self, path, **kw)
        self.uniq = MAC
    monkeypatch.setattr(FakeDev, "__init__", con_mac)
    pad = conectar(win, 7, name="Pro Controller", vid=0x057E, pid=0x2009)
    assert win.face_note.isHidden() and win.names() == "lr" and _posiciones(win) == XBOX
    pad.pressed = {e.BTN_SOUTH}                                            # el botón de abajo
    encendido = [r for r in ("south", "east", "west", "north") if win.view._pressed(r)]
    assert [loropad.LABELS[win.names()][r] for r in encendido] == ["A"]
    win.cb_family.setCurrentIndex(win.cb_family.findData("auto"))
    assert not win.face_note.isHidden() and _posiciones(win) == NINTENDO   # sin contestar: como viene, y pregunta
    win.btn_a_down.click()
    assert _posiciones(win) == XBOX


def test_100_aproximado_se_lee_en_el_icono():
    assert [loropad.battery_short(_nivel(p, True)) for p in (5, 55, 100)] == ["≈5", "≈55", "100"]
    assert loropad.battery_text(_nivel(100, True, "")) == "≈ 100 %"        # en los textos se aclara igual


def test_estilo_guardado_que_ya_no_existe(win, monkeypatch):
    pad = _gulikit(win, monkeypatch)
    win.settings.setValue(pad.style_key, "cualquiera")
    win._load_style()
    assert win.cb_family.currentData() == "auto"


def test_la_posicion_no_cambia_lo_que_recibe_el_juego(win, monkeypatch):
    pad = _gulikit(win, monkeypatch)
    antes = loropad.default_mapping(pad)
    win.btn_a_down.click()
    assert loropad.default_mapping(pad) == antes and antes["south"] == e.BTN_SOUTH


# ---------------------------------------------------------------- el orden de los botones no se toca
# REGLA DEL PROYECTO: una actualización no puede cambiar la posición de los botones de un mando que ya andaba bien.
# Si una de estas pruebas falla, lo que está mal es el cambio, no la tabla. Solo se toca una fila si un mando real
# demuestra que estaba equivocada, y se cuenta en las notas de la versión.
_ORDEN = list(range(304, 319))                                             # A B C X Y Z… (formato de Android)
_XBOX = [304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318]
_BT = list(range(304, 314)) + [e.KEY_MENU]
_EJES = [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RX, e.ABS_RY, e.ABS_RZ, e.ABS_HAT0X, e.ABS_HAT0Y]
_EJES_ANDROID = [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ, e.ABS_GAS, e.ABS_BRAKE, e.ABS_HAT0X, e.ABS_HAT0Y]
_EJES_SWITCH = [e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY, e.ABS_HAT0X, e.ABS_HAT0Y]
BOTONES = [  # mando, nombre, VID, PID, driver, botones, ejes, {posición: (letra, código)} abajo, derecha, izquierda, arriba
    ("Xbox por cable", "Microsoft X-Box 360 pad", 0x045E, 0x028E, "xpad", _XBOX, _EJES,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("Xbox por Bluetooth con xpadneo", "Xbox Wireless Controller", 0x045E, 0x0B13, "xpadneo", _XBOX, _EJES,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("Xbox por Bluetooth sin xpadneo", "Xbox Wireless Controller", 0x045E, 0x0B13, "microsoft", _ORDEN, _EJES_ANDROID,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("8BitDo por cable", "8BitDo Ultimate 2C Wired Controller", 0x2DC8, 0x3106, "xpad", _XBOX, _EJES,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("8BitDo en modo D-input", "8BitDo Ultimate 2C", 0x2DC8, 0x301D, "hid-generic", _ORDEN, _EJES_ANDROID,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("GameSir con receptor", "Zikway HID gamepad", 0x3537, 0x1041, "hid-generic", _ORDEN, _EJES_ANDROID,
     ("A", 304), ("B", 305), ("X", 307), ("Y", 308)),
    ("GuliKit por Bluetooth con xpadneo", "GuliKit Controller XW", 0x045E, 0x028E, "xpadneo", _XBOX, _EJES,
     ("B", 305), ("A", 304), ("Y", 308), ("X", 307)),
    ("GuliKit por Bluetooth sin xpadneo", "GuliKit Controller XW", 0x045E, 0x02E0, "microsoft", _BT, _EJES,
     ("B", 305), ("A", 304), ("Y", 307), ("X", 306)),
    ("DualSense", "DualSense Wireless Controller", 0x054C, 0x0CE6, "playstation", _XBOX + [312, 313], _EJES,
     ("✕", 304), ("○", 305), ("□", 308), ("△", 307)),
    ("Switch Pro", "Nintendo Switch Pro Controller", 0x057E, 0x2009, "nintendo", _XBOX + [312, 313], _EJES_SWITCH,
     ("B", 304), ("A", 305), ("Y", 308), ("X", 307)),
    ("genérico", "USB Gamepad", 0x0079, 0x0011, "hid-generic", _XBOX, _EJES,
     ("1", 304), ("2", 305), ("3", 308), ("4", 307)),
]


@pytest.mark.parametrize("fila", BOTONES, ids=[f[0] for f in BOTONES])
def test_el_orden_de_los_botones_no_cambia(win, monkeypatch, fila):
    _que, nombre, vid, pid, driver, botones, ejes, *esperado = fila
    monkeypatch.setattr(loropad, "sys_driver", lambda ev: driver)
    monkeypatch.setattr(FakeDev, "capabilities", lambda self, absinfo=False: {
        e.EV_KEY: botones, e.EV_ABS: [(c, STICK) for c in ejes] if absinfo else ejes})
    monkeypatch.setattr(FakeDev, "absinfo", lambda self, code: STICK)
    pad = conectar(win, name=nombre, vid=vid, pid=pid)
    letras, donde = loropad.LABELS[win.names()], loropad.face_positions(win.names(), win.family())
    rol = {sitio: r for r, sitio in donde.items()}
    visto = [(letras[rol[s]], pad.role_codes[rol[s]]) for s in ("south", "east", "west", "north")]
    assert visto == esperado


def test_se_respeta_lo_que_eligio_el_usuario_en_versiones_anteriores(win, monkeypatch):
    """Las claves con las que se guardan el estilo, los nombres y la asignación no pueden cambiar de una versión a otra."""
    pad = _gulikit(win, monkeypatch)
    assert (pad.style_key, pad.alias_key, pad.key_id) == (f"style/{MAC}", f"alias/{MAC}", "045E:028E")
    win.settings.setValue(f"style/{MAC}", "xbox")
    win.settings.setValue("names/045E:028E", "xbox")
    win._load_style()
    win._load_names()
    assert (win.family(), win.names()) == ("xbox", "xbox")
    pad.apply_mapping({"south": 305, "east": 304})                         # Asignar botones manda siempre
    assert (pad.role_codes["south"], pad.role_codes["east"]) == (305, 304)
