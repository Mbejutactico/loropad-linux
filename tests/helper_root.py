#!/usr/bin/env python3
"""Pruebas de seguridad del ayudante (loropad-helper). Necesita root: crea dispositivos de prueba con mknod.
Uso: sudo python3 tests/helper_root.py"""
import os, sys, stat, subprocess, shutil, types
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "loropad-helper")
if os.geteuid() != 0:
    sys.exit("Estas pruebas necesitan root (crean dispositivos de prueba): sudo python3 tests/helper_root.py")
H = types.ModuleType("helper"); H.__file__ = "loropad-helper"
exec(compile(open(HELPER).read(), "loropad-helper", "exec"), H.__dict__)
os.makedirs("/dev/input", exist_ok=True)
R = []
def check(name, ok, extra=""):
    R.append(ok); print(("OK   " if ok else "FALLA"), name, extra)
# Dispositivos de caracteres reales (como /dev/input/eventN)
NODES = {"/dev/input/event950": (13, 950), "/dev/input/js950": (13, 50), "/dev/hidraw950": (240, 50),
         "/dev/input/event951": (13, 951)}       # 951 = teclado
for n, (ma, mi) in NODES.items():
    if os.path.lexists(n): os.remove(n)
    os.mknod(n, 0o660 | stat.S_IFCHR, os.makedev(ma, mi)); os.chmod(n, 0o660)
os.chmod("/dev/input/js950", 0o664); os.chmod("/dev/hidraw950", 0o600)
# sysfs simulado: event950/js950 = mando; event951 = teclado; hidraw950 cuelga de un HID con entrada de mando
SYS = "/tmp/fakesys"; shutil.rmtree(SYS, ignore_errors=True)
for p in ("class/input/event950", "class/input/js950", "class/input/event951", "devices/hid1/input/input77"):
    os.makedirs(f"{SYS}/{p}")
os.makedirs(f"{SYS}/class/hidraw/hidraw950"); os.symlink(f"{SYS}/devices/hid1", f"{SYS}/class/hidraw/hidraw950/device")
PROPS = {f"{SYS}/class/input/event950": {"ID_INPUT_JOYSTICK": "1"}, f"{SYS}/class/input/js950": {"ID_INPUT_JOYSTICK": "1"},
         f"{SYS}/class/input/event951": {"ID_INPUT_KEYBOARD": "1"}, f"{SYS}/devices/hid1/input/input77": {"ID_INPUT_JOYSTICK": "1"}}
H.udev_props = lambda p: PROPS.get(os.path.realpath(p) if "devices" in os.path.realpath(p) else p, {})
real_sys = H.sys_path
H.sys_path = lambda node: real_sys(node).replace("/sys/", SYS + "/")
triggered = []
real_run = subprocess.run
H.subprocess.run = lambda cmd, **k: triggered.append(cmd) if "trigger" in cmd else real_run(cmd, **k)
mode = lambda n: oct(stat.S_IMODE(os.lstat(n).st_mode))
def run(*args):
    try:
        return H.main(["loropad-helper", *args])
    except SystemExit as ex:
        return ex.code
# --- ocultar mando (evento, joystick, hidraw)
check("ocultar un mando: evento, joystick y hidraw quedan en 600",
      run("hide", "/dev/input/event950", "/dev/input/js950", "/dev/hidraw950") == 0
      and {mode(n) for n in ("/dev/input/event950", "/dev/input/js950", "/dev/hidraw950")} == {"0o600"})
# --- volver a mostrar con sus permisos originales
check("volver a mostrar: cada uno con su permiso original y aviso 'conectado'",
      run("restore", "/dev/input/event950:660", "/dev/input/js950:664") == 0
      and mode("/dev/input/event950") == "0o660" and mode("/dev/input/js950") == "0o664"
      and triggered and triggered[-1][-2:] == [f"{SYS}/class/input/event950", f"{SYS}/class/input/js950"])
# --- abusos
os.chmod("/dev/input/event951", 0o660)
for name, args in [
    ("teclado (no es un mando)", ("hide", "/dev/input/event951")),
    ("archivo del sistema", ("hide", "/etc/shadow")),
    ("ruta con ..", ("hide", "/dev/input/../../etc/passwd")),
    ("disco", ("hide", "/dev/sda")),
    ("inyección en la ruta", ("hide", "/dev/input/event950;rm -rf /")),
    ("permiso con ejecución (777)", ("restore", "/dev/input/event950:777")),
    ("permiso con setuid (4660)", ("restore", "/dev/input/event950:4660")),
    ("permiso sin lectura para el dueño (060)", ("restore", "/dev/input/event950:060")),
    ("permiso mal escrito", ("restore", "/dev/input/event950:66")),
    ("acción desconocida", ("chmod", "/dev/input/event950")),
    ("demasiados argumentos", ("hide",) + ("/dev/input/event950",) * 60),
]:
    before = {n: mode(n) for n in NODES}
    code = run(*args)
    check(f"rechaza {name}", code == 2 and before == {n: mode(n) for n in NODES})
# enlace simbólico con nombre de nodo apuntando a otro archivo
os.remove("/dev/input/event951"); open("/tmp/victima", "w").close(); os.chmod("/tmp/victima", 0o644)
os.symlink("/tmp/victima", "/dev/input/event951")
check("rechaza un enlace disfrazado de nodo y no toca el archivo", run("hide", "/dev/input/event951") == 2 and mode("/tmp/victima") == "0o644")
os.remove("/dev/input/event951")
# archivo común con nombre de nodo
open("/dev/input/event951", "w").close(); os.chmod("/dev/input/event951", 0o644)
check("rechaza un archivo común con nombre de nodo", run("hide", "/dev/input/event951") == 2 and mode("/dev/input/event951") == "0o644")
os.remove("/dev/input/event951"); os.mknod("/dev/input/event951", 0o660 | stat.S_IFCHR, os.makedev(13, 951)); os.chmod("/dev/input/event951", 0o660)
# lista mezclada: un mando + un teclado -> no toca NINGUNO
os.chmod("/dev/input/event950", 0o660)
c_ = run("hide", "/dev/input/event950", "/dev/input/event951")
check("lista mezclada (mando + teclado): no cambia nada", c_ == 2
      and mode("/dev/input/event950") == "0o660" and mode("/dev/input/event951") == "0o660")
# restore sobre un nodo que no está oculto: lo deja como está
os.chmod("/dev/input/event950", 0o664)
check("no 'restaura' un mando que no estaba oculto", run("restore", "/dev/input/event950:660") == 0 and mode("/dev/input/event950") == "0o664")
# mando ya desconectado: no falla
check("mando ya desconectado: no da error", run("restore", "/dev/input/event999:660") == 0)
for n in NODES: os.remove(n)
os.remove("/tmp/victima")
print("\nRESULTADO:", sum(R), "de", len(R))
sys.exit(0 if all(R) else 1)
