"""Pruebas de lo nuevo de la 0.3.0: el paso de PadLab a LoroPad, Zeus (código Konami), el aviso de versiones
nuevas y el botón «Reportar un problema». Sin pantalla ni mandos de verdad.
Uso: python -m pytest tests/"""
import os
import sys
import time
import urllib.parse

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import loropad                                             # noqa: E402


# ---------------------------------------------------------------- de PadLab a LoroPad: configuración
@pytest.fixture
def cfg(tmp_path, monkeypatch):
    conf = tmp_path / "config"
    monkeypatch.setattr(loropad, "LEGACY_CONF_DIR", str(conf / "padlab"))
    monkeypatch.setattr(loropad, "CONF_DIR", str(conf / "loropad"))
    monkeypatch.setattr(loropad, "LEGACY_AUTOSTART", str(conf / "autostart" / "padlab.desktop"))
    monkeypatch.setattr(loropad, "AUTOSTART_FILE", str(conf / "autostart" / "loropad.desktop"))
    return conf


def test_pasa_la_configuracion(cfg):
    old = cfg / "padlab"
    old.mkdir(parents=True)
    (old / "padlab.conf").write_text("[General]\nlang=es\n")
    (old / "calibration.json").write_text('{"045e:028e": {}}')
    (old / "hidden.list").write_text("/dev/input/event5\t432\t/sys/class/input/event5\n")
    assert loropad.migrate_user_config() is False                # no se iniciaba al encender la PC
    new = cfg / "loropad"
    assert (new / "loropad.conf").read_text() == "[General]\nlang=es\n"
    assert (new / "calibration.json").exists() and (new / "hidden.list").exists()
    assert not old.exists() and not (new / "padlab.conf").exists()


def test_no_pisa_una_configuracion_de_loropad(cfg):
    (cfg / "padlab").mkdir(parents=True)
    (cfg / "padlab" / "padlab.conf").write_text("vieja")
    (cfg / "loropad").mkdir()
    (cfg / "loropad" / "loropad.conf").write_text("nueva")
    loropad.migrate_user_config()
    assert (cfg / "loropad" / "loropad.conf").read_text() == "nueva"
    assert (cfg / "padlab" / "padlab.conf").exists()               # no se borra nada


def test_inicio_automatico_de_padlab(cfg, monkeypatch):
    (cfg / "autostart").mkdir(parents=True)
    (cfg / "autostart" / "padlab.desktop").write_text("[Desktop Entry]\nExec=padlab --tray\n")
    assert loropad.migrate_user_config() is True
    assert not (cfg / "autostart" / "padlab.desktop").exists()
    monkeypatch.setattr(loropad, "APPIMAGE", "/home/yo/LoroPad.AppImage")
    loropad.write_autostart()
    text = (cfg / "autostart" / "loropad.desktop").read_text()
    assert 'Exec="/home/yo/LoroPad.AppImage" --tray' in text and "Name=LoroPad" in text and "Icon=loropad" in text


# ---------------------------------------------------------------- de PadLab a LoroPad: sistema
@pytest.fixture
def sistema(tmp_path, monkeypatch):
    etc = tmp_path / "etc"
    for d in ("hwdb.d", "rules.d", "modules-load.d", "libexec", "actions"):
        (etc / d).mkdir(parents=True)
    paths = dict(
        LEGACY_HELPER=etc / "libexec/padlab-helper", LEGACY_POLICY=etc / "actions/io.github.mbejutactico.padlab.policy",
        LEGACY_HWDB=etc / "hwdb.d/61-padlab-calibration.hwdb", LEGACY_UINPUT_RULE=etc / "rules.d/61-padlab-uinput.rules",
        LEGACY_UINPUT_MODULE=etc / "modules-load.d/padlab-uinput.conf",
        HELPER_PATH=etc / "libexec/loropad-helper", POLICY_PATH=etc / "actions/io.github.mbejutactico.loropad.policy",
        HWDB_FILE=etc / "hwdb.d/61-loropad-calibration.hwdb", UINPUT_RULE=etc / "rules.d/61-loropad-uinput.rules",
        UINPUT_MODULE=etc / "modules-load.d/loropad-uinput.conf")
    for k, v in paths.items():
        monkeypatch.setattr(loropad, k, str(v))
    monkeypatch.setattr(loropad, "LEGACY_HIDE_GLOB", str(etc / "rules.d/61-padlab-hide-*.rules"))
    return etc


def test_nada_que_pasar(sistema):
    assert loropad.legacy_system_files() == [] and loropad.legacy_migration_plan() == (None, None)


def test_plan_completo(sistema):
    old = {
        "libexec/padlab-helper": "viejo", "actions/io.github.mbejutactico.padlab.policy": "vieja",
        "hwdb.d/61-padlab-calibration.hwdb": "# Generado por PadLab: calibración\nevdev:input:b*v045Ep028E*\n EVDEV_ABS_00=1:2:::3\n",
        "rules.d/61-padlab-uinput.rules": "# Creado por PadLab", "modules-load.d/padlab-uinput.conf": "uinput\n",
        "rules.d/61-padlab-hide-rgb-led.rules": '# Creado por PadLab: "RGB" se registraba como mando de juegos\nX\n',
    }
    for name, text in old.items():
        (sistema / name).write_text(text)
    files, after = loropad.legacy_migration_plan()
    keys = list(files)
    new = {k: v for k, v in files.items() if v is not None}
    gone = [k for k, v in files.items() if v is None]
    # primero se instala lo nuevo y recién después se borra lo viejo
    assert max(keys.index(k) for k in new) < min(keys.index(k) for k in gone)
    assert sorted(gone) == sorted(str(sistema / n) for n in old)
    assert new[str(sistema / "libexec/loropad-helper")] == loropad.bundled("loropad-helper")
    assert "loropad-helper" in new[str(sistema / "actions/io.github.mbejutactico.loropad.policy")]
    hwdb = new[str(sistema / "hwdb.d/61-loropad-calibration.hwdb")]
    assert hwdb.startswith("# Generado por LoroPad") and "EVDEV_ABS_00=1:2:::3" in hwdb  # la calibración sigue
    assert new[str(sistema / "rules.d/61-loropad-uinput.rules")] == loropad.UINPUT_RULE_TEXT
    assert new[str(sistema / "modules-load.d/loropad-uinput.conf")] == "uinput\n"
    assert new[str(sistema / "rules.d/61-loropad-hide-rgb-led.rules")].startswith("# Creado por LoroPad")
    for cmd in ("chown root:root", "chmod 755", "systemd-hwdb update", "udevadm control --reload-rules",
                "udevadm trigger --subsystem-match=input"):
        assert cmd in after
    import subprocess                                    # si udev no responde, lo ya hecho no cuenta como fallo
    fake = after.replace("udevadm", "false").replace("systemd-hwdb update", "true").replace("chown", "true") \
        .replace("chmod", "true")
    assert subprocess.run(["/bin/sh", "-c", fake]).returncode == 0
    assert subprocess.run(["/bin/sh", "-c", "false && " + fake]).returncode != 0


def test_plan_sin_opcion_sin_contrasena(sistema):
    (sistema / "hwdb.d/61-padlab-calibration.hwdb").write_text("# PadLab\n")
    (sistema / "hwdb.d/61-loropad-calibration.hwdb").write_text("# ya de LoroPad\n")   # más nueva: no se pisa
    files, after = loropad.legacy_migration_plan()
    assert files == {str(sistema / "hwdb.d/61-padlab-calibration.hwdb"): None}
    assert after == "systemd-hwdb update && { udevadm trigger --subsystem-match=input --action=change; true; }"
    assert "loropad-helper" not in after and "reload-rules" not in after


def test_como_administrador_con_sudo_o_pkexec(monkeypatch, tmp_path):
    calls = []

    class Proc:
        returncode = 0
        args = None

        def __init__(self, args, **kw):
            calls.append(args)

        def poll(self):
            return 0

        def communicate(self):
            return "", ""
    monkeypatch.setattr(loropad.subprocess, "Popen", Proc)
    monkeypatch.setattr(loropad.shutil, "which", lambda name: "/usr/bin/" + name)
    assert loropad.run_as_root({str(tmp_path / "x"): "hola", str(tmp_path / "y"): None}, "true", ("sudo",)) == (True, "")
    assert calls[0][:3] == ["sudo", "/bin/sh", "-c"]
    assert "install -D -m 644" in calls[0][3] and f"rm -f {tmp_path / 'y'}" in calls[0][3]
    loropad.run_as_root({}, "true")
    assert calls[1][0] == "pkexec"


def test_terminal_migrar_padlab(cfg, sistema, monkeypatch, capsys):
    (cfg / "autostart").mkdir(parents=True)
    (cfg / "autostart" / "padlab.desktop").write_text("x")
    (sistema / "modules-load.d/padlab-uinput.conf").write_text("uinput\n")
    hechos = []
    monkeypatch.setattr(loropad, "run_as_root", lambda files, after, elevate=("pkexec",): (hechos.append(
        (files, after, elevate)), (True, ""))[1])
    monkeypatch.setattr(sys, "argv", ["loropad", "--migrar-padlab"])
    assert loropad.main() == 0
    out = capsys.readouterr().out
    assert "padlab-uinput.conf" in out and "Listo" in out and "Inicio automático" in out
    assert (cfg / "autostart" / "loropad.desktop").exists()
    files, after, elevate = hechos[0]
    assert files[str(sistema / "modules-load.d/padlab-uinput.conf")] is None and "reload-rules" in after
    monkeypatch.setattr(loropad, "run_as_root", lambda *a, **k: pytest.fail("no había nada"))
    (sistema / "modules-load.d/padlab-uinput.conf").unlink()
    assert loropad.main() == 0 and "No quedan" in capsys.readouterr().out


# ---------------------------------------------------------------- versiones y reportes
@pytest.mark.parametrize("latest,newer", [("0.3.1", True), ("v0.4.0", True), ("1.0", True), ("0.3.0", False),
                                          ("v0.2.6", False), ("", False), ("nightly", False)])
def test_version_nueva(latest, newer):
    assert loropad.is_newer(latest, "0.3.0") is newer


def test_consulta_github(monkeypatch):
    import io
    import json

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    pedidos = []

    def urlopen(req, timeout):
        pedidos.append(req)
        return Resp(json.dumps({"tag_name": "v0.3.1", "html_url": "https://github.com/x/releases/tag/v0.3.1"}).encode())
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    assert loropad.fetch_latest_release() == ("0.3.1", "https://github.com/x/releases/tag/v0.3.1")
    assert pedidos[0].full_url == loropad.RELEASES_API
    assert pedidos[0].get_header("User-agent") == f"LoroPad/{loropad.APP_VERSION}"


def test_reporte_con_datos(monkeypatch):
    monkeypatch.setattr(loropad, "APPIMAGE", None)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")

    class Pad:
        name, vid, pid, driver = "Xbox Wireless Controller", 0x045E, 0x0B13, "xpadneo"
    url = loropad.report_url(Pad())
    assert url.startswith("https://github.com/Mbejutactico/loropad-linux/issues/new?")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert q["template"] == ["01-fallo.yml"] and q["forma"] == ["install.sh"]
    sistema = q["sistema"][0]
    assert f"LoroPad {loropad.APP_VERSION} (install.sh)" in sistema and "wayland KDE" in sistema
    assert "Xbox Wireless Controller (045e:0b13, driver xpadneo)" in sistema
    assert "Mando:" not in urllib.parse.parse_qs(urllib.parse.urlsplit(loropad.report_url()).query)["sistema"][0]


# ---------------------------------------------------------------- Zeus: código Konami
KONAMI_XBOX = ["up", "up", "down", "down", "left", "right", "left", "right", "east", "south"]


def jugar(tracker, tokens, t0=0.0, paso=0.2):
    """Aprieta y suelta cada uno; devuelve en qué paso se completó (o None)."""
    t = t0
    for i, tok in enumerate(tokens):
        if tracker.feed({tok}, t):
            return i
        tracker.feed(set(), t + 0.05)
        t += paso
    return None


def test_konami_xbox_y_nintendo():
    assert jugar(loropad.KonamiTracker(), KONAMI_XBOX) == 9
    nintendo = KONAMI_XBOX[:8] + ["south", "east"]               # B abajo y A a la derecha
    assert jugar(loropad.KonamiTracker(), nintendo) == 9


def test_konami_con_errores_y_repeticiones():
    assert jugar(loropad.KonamiTracker(), ["up"] + KONAMI_XBOX) == 10          # un ↑ de más
    assert jugar(loropad.KonamiTracker(), ["south", "left"] + KONAMI_XBOX) == 11
    assert jugar(loropad.KonamiTracker(), KONAMI_XBOX[:6] + ["up"] + KONAMI_XBOX[6:]) is None


def test_konami_muy_lento_empieza_de_nuevo():
    tr = loropad.KonamiTracker(timeout=2.0)
    assert jugar(tr, KONAMI_XBOX[:5]) is None
    assert jugar(tr, KONAMI_XBOX[5:], t0=10.0) is None               # pausa larga: no cuenta lo anterior
    assert jugar(tr, KONAMI_XBOX, t0=20.0) == 9


def test_konami_mantener_apretado_no_repite():
    tr = loropad.KonamiTracker()
    for t in range(5):
        tr.feed({"up"}, t * 0.1)                                     # mantener ↑ cuenta una sola vez
    assert list(tr.history) == ["up"]


class FakePad:
    path = "/dev/input/event99"
    can_rumble = True
    disconnected = False

    def __init__(self):
        self.hat = (0, 0)
        self.pressed = set()
        self.role_codes = {"south": 304, "east": 305}
        self.rumbles = []

    def dpad(self):
        return self.hat

    def rumble(self, strong, weak, ms=900):
        self.rumbles.append((strong, weak, ms))


def test_lo_que_mira_del_mando():
    pad = FakePad()
    assert loropad.pad_tokens(pad) == set()
    pad.hat = (-1, -1)
    pad.pressed = {305, 999}
    assert loropad.pad_tokens(pad) == {"left", "up", "east"}


# ---------------------------------------------------------------- la ventana
@pytest.fixture
def win(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path / "settings"))
    for name in ("CALIB_FILE", "MAPPINGS_FILE", "HIDDEN_FILE", "PROFILES_FILE"):
        monkeypatch.setattr(loropad, name, str(tmp_path / os.path.basename(getattr(loropad, name))))
    monkeypatch.setattr(loropad, "SERVER_NAME", f"loropad-prueba-{os.getpid()}")
    monkeypatch.setattr(loropad, "legacy_system_files", lambda: [])
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: pytest.fail("no debía consultar GitHub"))
    w = loropad.Main()
    w.msgs = []
    monkeypatch.setattr(w, "notify", lambda title, text: w.msgs.append((title, text)))
    w.show()
    w.activateWindow()
    app.processEvents()
    yield w
    w.ui_timer.stop()
    w.scan_timer.stop()
    w.watch_timer.stop()
    w.server.close()
    w.hide()
    w.deleteLater()                       # sin ventanas viejas con temporizadores vivos entre pruebas
    from PySide6.QtCore import QEvent
    app.sendPostedEvents(None, QEvent.DeferredDelete)


def esperar(cond, timeout=3.0):
    from PySide6.QtWidgets import QApplication
    fin = time.monotonic() + timeout
    while time.monotonic() < fin:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_zeus_aparece_con_el_codigo(win, monkeypatch):
    from PySide6.QtWidgets import QDialog, QLabel
    abiertos = []
    monkeypatch.setattr(QDialog, "exec", lambda self: abiertos.append(self) or 0)
    pad = FakePad()
    dirs = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
    for tok in KONAMI_XBOX:
        pad.hat, pad.pressed = dirs.get(tok, (0, 0)), ({305} if tok == "east" else {304} if tok == "south" else set())
        win._konami_feed(pad)
        pad.hat, pad.pressed = (0, 0), set()
        win._konami_feed(pad)
    assert esperar(lambda: abiertos)
    dlg = abiertos[0]
    assert dlg.windowTitle() == "¡Encontraste a Zeus!"
    textos = [lb.text() for lb in dlg.findChildren(QLabel)]
    assert any("Soy <b>Zeus</b>" in t for t in textos)
    assert any(lb.pixmap() is not None and not lb.pixmap().isNull() for lb in dlg.findChildren(QLabel))  # su foto
    assert pad.rumbles == [(0.5, 1.0, 350)]                         # el mando saluda


def test_zeus_no_aparece_con_la_ventana_cerrada(win, monkeypatch):
    from PySide6.QtWidgets import QDialog
    monkeypatch.setattr(QDialog, "exec", lambda self: pytest.fail("no debía aparecer"))
    win.hide()
    pad = FakePad()
    for tok in KONAMI_XBOX:
        pad.hat = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(tok, (0, 0))
        pad.pressed = {305} if tok == "east" else {304} if tok == "south" else set()
        win._konami_feed(pad)
        pad.hat, pad.pressed = (0, 0), set()
        win._konami_feed(pad)
    esperar(lambda: False, 0.2)


def _hacer_codigo(win, pad, tokens):
    dirs = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
    for tok in tokens:
        pad.hat, pad.pressed = dirs.get(tok, (0, 0)), ({305} if tok == "east" else {304} if tok == "south" else set())
        win._konami_feed(pad)
        pad.hat, pad.pressed = (0, 0), set()
        win._konami_feed(pad)


def test_zeus_no_aparece_con_la_ventana_minimizada(win, monkeypatch):
    from PySide6.QtWidgets import QDialog
    monkeypatch.setattr(QDialog, "exec", lambda self: pytest.fail("no debía aparecer"))
    win.showMinimized()
    esperar(lambda: win.isMinimized())
    pad = FakePad()
    _hacer_codigo(win, pad, KONAMI_XBOX)
    esperar(lambda: False, 0.2)
    assert pad.rumbles == []


def test_zeus_no_aparece_si_el_juego_esta_adelante(win, monkeypatch):
    """Jugando con LoroPad abierto pero tapado por el juego: el código no hace nada (algunos juegos lo usan)."""
    from PySide6.QtWidgets import QDialog, QWidget
    monkeypatch.setattr(QDialog, "exec", lambda self: pytest.fail("no debía aparecer"))
    juego = QWidget()
    juego.show()
    juego.activateWindow()
    assert esperar(lambda: not win.isActiveWindow())
    pad = FakePad()
    _hacer_codigo(win, pad, KONAMI_XBOX)
    esperar(lambda: False, 0.2)
    assert pad.rumbles == [] and win.konami == {}
    juego.close()


def test_codigo_a_medias_no_sigue_al_volver(win, monkeypatch):
    """Empezar el código en el juego y terminarlo en LoroPad no cuenta: se empieza de nuevo."""
    from PySide6.QtWidgets import QDialog, QWidget
    abiertos = []
    monkeypatch.setattr(QDialog, "exec", lambda self: abiertos.append(self) or 0)
    pad = FakePad()
    _hacer_codigo(win, pad, KONAMI_XBOX[:5])                   # empieza con LoroPad adelante
    juego = QWidget()
    juego.show()
    juego.activateWindow()
    assert esperar(lambda: not win.isActiveWindow())
    win._konami_feed(pad)                                      # el mando sigue mandando datos en el juego
    juego.close()
    win.activateWindow()
    assert esperar(lambda: win.isActiveWindow())
    _hacer_codigo(win, pad, KONAMI_XBOX[5:])                   # lo termina en LoroPad
    esperar(lambda: False, 0.2)
    assert abiertos == []
    _hacer_codigo(win, pad, KONAMI_XBOX)                       # completo y adelante: sí
    assert esperar(lambda: abiertos)


def test_buscar_version_nueva(win, monkeypatch):
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: ("9.9.9", "https://github.com/x/v9.9.9"))
    win.check_updates(manual=True)
    assert esperar(lambda: "9.9.9" in win.lbl_update.text())
    assert "https://github.com/x/v9.9.9" in win.lbl_update.text()
    assert win.msgs == [("LoroPad 9.9.9 disponible", "Mira las novedades en Ajustes.")]
    win.check_updates(manual=False)                                  # ya se consultó hoy: no vuelve a preguntar
    esperar(lambda: False, 0.2)
    assert win.btn_check.isEnabled()


def test_buscar_sin_novedades_o_sin_internet(win, monkeypatch):
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: (loropad.APP_VERSION, "u"))
    win.check_updates(manual=True)
    assert esperar(lambda: "última versión" in win.lbl_update.text())

    def sin_red(timeout=8):
        raise OSError("sin red")
    monkeypatch.setattr(loropad, "fetch_latest_release", sin_red)
    win.check_updates(manual=True)
    assert esperar(lambda: "No pude consultar" in win.lbl_update.text()) and not win.msgs


def test_sin_aviso_si_esta_apagado(win, monkeypatch):
    win.chk_updates.setChecked(False)
    win.settings.setValue("update_checked", 0)
    monkeypatch.setattr(loropad, "fetch_latest_release", lambda timeout=8: pytest.fail("está apagado"))
    win.check_updates(manual=False)
    esperar(lambda: False, 0.2)


def test_reportar_un_problema(win, monkeypatch):
    abiertas = []
    monkeypatch.setattr(loropad.QDesktopServices, "openUrl", lambda url: abiertas.append(url.toString()))
    win.btn_report.click()
    assert abiertas and "issues/new?template=01-fallo.yml" in abiertas[0] and "sistema=LoroPad" in abiertas[0]


def _contestar(monkeypatch, aceptar, no_volver=False):
    from PySide6.QtWidgets import QMessageBox

    def exec_(box):
        if no_volver:
            box.checkBox().setChecked(True)
        role = QMessageBox.AcceptRole if aceptar else QMessageBox.RejectRole
        next(b for b in box.buttons() if box.buttonRole(b) == role).click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", exec_)


def test_ofrece_pasar_los_ajustes_de_padlab(win, monkeypatch):
    monkeypatch.setattr(loropad, "legacy_system_files", lambda: ["/etc/udev/hwdb.d/61-padlab-calibration.hwdb"])
    monkeypatch.setattr(loropad, "legacy_migration_plan", lambda: ({"/x": None}, "systemd-hwdb update"))
    hechos = []
    monkeypatch.setattr(loropad, "run_as_root", lambda files, after, elevate=("pkexec",): (hechos.append(
        (files, after, elevate)), (True, ""))[1])
    _contestar(monkeypatch, aceptar=True)
    win._offer_legacy_migration()
    assert hechos == [({"/x": None}, "systemd-hwdb update", ("pkexec",))]
    assert win.msgs == [("LoroPad", "Listo: los ajustes de PadLab ahora son de LoroPad.")]


def test_ahora_no_y_no_volver_a_preguntar(win, monkeypatch):
    monkeypatch.setattr(loropad, "legacy_system_files", lambda: ["/etc/modules-load.d/padlab-uinput.conf"])
    monkeypatch.setattr(loropad, "run_as_root", lambda *a, **k: pytest.fail("dijo que no"))
    _contestar(monkeypatch, aceptar=False, no_volver=True)
    win._offer_legacy_migration()
    assert win.settings.value("legacy_skip") == "true"
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "exec", lambda box: pytest.fail("no debía volver a preguntar"))
    win._offer_legacy_migration()
