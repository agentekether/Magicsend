"""Abre Magicsend en su propia ventana. Si el programa está apagado, primero lo prende.

--silencio: solo lo prende, sin ventana (al iniciar Windows).
--cerrar: lo apaga (al actualizar o desinstalar).
"""
import http.client
import os
import subprocess
import sys
import time
import webbrowser
import winreg
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PUERTO = int(os.environ.get("PASA_PUERTO", "8765"))
DIRECCION = f"http://localhost:{PUERTO}/"


def pedir(metodo, ruta, cabeceras={}):
    c = http.client.HTTPConnection("127.0.0.1", PUERTO, timeout=3)
    try:
        c.request(metodo, ruta, headers={"Host": f"localhost:{PUERTO}", **cabeceras})
        r = c.getresponse()
        r.read()
        return r.status == 200 and r.getheader("Server", "").startswith("Magicsend")
    except OSError:
        return False
    finally:
        c.close()


def prender():
    if pedir("GET", "/pc/lista"):
        return True
    subprocess.Popen([sys.executable, str(AQUI / "servidor.py")], cwd=AQUI, close_fds=True)
    for _ in range(60):
        time.sleep(0.25)
        if pedir("GET", "/pc/lista"):
            return True
    return False


def navegador():
    """El navegador de siempre si sabe abrir ventanas de app; si no, Edge, que viene con Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\http\UserChoice") as k:
            elegido = winreg.QueryValueEx(k, "ProgId")[0].lower()
    except OSError:
        elegido = ""
    orden = [exe for marca, exe in (("brave", "brave.exe"), ("chrome", "chrome.exe")) if marca in elegido] + ["msedge.exe"]
    for exe in orden:
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                ruta = winreg.QueryValue(raiz, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
            except OSError:
                continue
            if os.path.isfile(ruta):
                return ruta
    return None


def avisar(texto):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, texto, "Magicsend", 0x30)


if __name__ == "__main__":
    if "--cerrar" in sys.argv:
        pedir("POST", "/pc/cerrar", {"X-Magicsend": "1", "Content-Length": "0"})
        time.sleep(1)
    elif not prender():
        if "--silencio" not in sys.argv:
            avisar(f"Magicsend no pudo abrir. Puede que otro programa esté usando el puerto {PUERTO}. "
                   "Reinicia el PC y prueba otra vez.")
    elif "--silencio" not in sys.argv:
        ruta = navegador()
        if ruta:
            subprocess.Popen([ruta, "--app=" + DIRECCION], close_fds=True)
        else:
            webbrowser.open(DIRECCION)
