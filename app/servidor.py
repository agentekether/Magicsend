"""Magicsend: recibe texto, fotos y archivos del iPhone por la red WiFi.

- Texto y enlaces: quedan copiados en Windows, listos para Ctrl+V.
- Fotos y archivos: se guardan en Descargas\\Desde iPhone y quedan copiados.
- Del PC al iPhone: lo que se pone en la página del PC espera en una lista que ve el iPhone.
Solo responde a quien tenga la clave (va dentro del QR).
"""
import ctypes
import hashlib
import hmac
import io
import json
import os
import plistlib
import re
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import winreg
from ctypes import wintypes as w
from email.utils import collapse_rfc2231_value
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "vendor"))

PUERTO = int(os.environ.get("PASA_PUERTO", "8765"))
ESCUCHA = os.environ.get("PASA_ESCUCHA", "0.0.0.0")
CARPETA = Path(os.environ.get("PASA_CARPETA", Path.home() / "Downloads" / "Desde iPhone"))
SALIDA = Path(os.environ.get("PASA_SALIDA", AQUI / "historial"))
ARCHIVO_CLAVE = AQUI / "clave.txt"
MAX_TEXTO = 5 * 1024 * 1024
MAX_ARCHIVO = 8 * 1024 ** 3

EXTENSIONES = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/heic": ".heic", "image/heif": ".heic",
    "image/gif": ".gif", "image/webp": ".webp", "video/quicktime": ".mov", "video/mp4": ".mp4",
    "application/pdf": ".pdf", "audio/mpeg": ".mp3", "audio/x-m4a": ".m4a", "audio/mp4": ".m4a",
    "audio/aac": ".aac", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/vnd.wave": ".wav", "audio/ogg": ".ogg",
    "audio/opus": ".opus", "audio/x-caf": ".caf", "audio/amr": ".amr", "audio/x-aiff": ".aiff", "audio/aiff": ".aiff",
    "application/zip": ".zip", "text/csv": ".csv", "text/vcard": ".vcf",
}


def leer_clave():
    if ARCHIVO_CLAVE.exists():
        clave = ARCHIVO_CLAVE.read_text("ascii").strip()
        if len(clave) >= 20:
            return clave
    clave = secrets.token_urlsafe(18)
    ARCHIVO_CLAVE.write_text(clave, "ascii")
    return clave


# ---------------------------------------------------------------- portapapeles

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GlobalAlloc.restype = w.HGLOBAL
k32.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]
k32.GlobalLock.restype = w.LPVOID
k32.GlobalLock.argtypes = [w.HGLOBAL]
k32.GlobalUnlock.argtypes = [w.HGLOBAL]
k32.GlobalFree.argtypes = [w.HGLOBAL]
u32.OpenClipboard.argtypes = [w.HWND]
u32.SetClipboardData.restype = w.HANDLE
u32.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
u32.RegisterClipboardFormatW.argtypes = [w.LPCWSTR]
u32.CreateWindowExW.restype = w.HWND
u32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [
    w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
u32.DestroyWindow.argtypes = [w.HWND]

CF_DIB, CF_UNICODETEXT, CF_HDROP = 8, 13, 15
candado = threading.Lock()


def poner_en_portapapeles(formatos):
    """formatos: lista de (id de formato, bytes)."""
    with candado:
        # Ventana invisible: Windows exige un dueño para poder escribir.
        dueno = u32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
        try:
            for _ in range(40):
                if u32.OpenClipboard(dueno):
                    break
                time.sleep(0.05)
            else:
                raise OSError("Otro programa tiene ocupado el portapapeles")
            try:
                u32.EmptyClipboard()
                for formato, datos in formatos:
                    bloque = k32.GlobalAlloc(0x0002, len(datos))
                    if not bloque:
                        raise MemoryError
                    ctypes.memmove(k32.GlobalLock(bloque), datos, len(datos))
                    k32.GlobalUnlock(bloque)
                    if not u32.SetClipboardData(formato, bloque):
                        k32.GlobalFree(bloque)
                        raise OSError("Windows no aceptó el contenido")
            finally:
                u32.CloseClipboard()
        finally:
            u32.DestroyWindow(dueno)


def copiar_texto(texto):
    texto = texto.replace("\r\n", "\n").replace("\n", "\r\n")
    poner_en_portapapeles([(CF_UNICODETEXT, (texto + "\0").encode("utf-16-le", "replace"))])


def copiar_archivos(rutas):
    lista = "".join(str(r) + "\0" for r in rutas) + "\0"
    formatos = [(CF_HDROP, struct.pack("<IiiII", 20, 0, 0, 0, 1) + lista.encode("utf-16-le"))]
    if len(rutas) == 1:
        formatos += formatos_de_imagen(rutas[0])
    poner_en_portapapeles(formatos)


def formatos_de_imagen(ruta):
    """Una sola foto también se copia como imagen, para pegarla en chats y editores."""
    if ruta.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        return []
    try:
        from PIL import Image, ImageOps
        with Image.open(ruta) as original:
            imagen = ImageOps.exif_transpose(original)
            png, bmp = io.BytesIO(), io.BytesIO()
            imagen.convert("RGBA" if "A" in imagen.getbands() else "RGB").save(png, "PNG", compress_level=1)
            imagen.convert("RGB").save(bmp, "BMP")
        return [(u32.RegisterClipboardFormatW("PNG"), png.getvalue()), (CF_DIB, bmp.getvalue()[14:])]
    except Exception:
        return []  # La foto igual queda copiada como archivo.


# ---------------------------------------------------------------- texto

def sin_html(html):
    html = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", "", html)
    html = re.sub(r"\s+", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr)>", "\n", html)
    return unescape(re.sub(r"<[^>]+>", "", html)).strip()


def sin_rtf(rtf):
    """Saca el texto de un RTF (lo que manda iOS al copiar texto con formato)."""
    salida, pila, saltar, uc, pendientes = [], [], False, 1, 0
    ocultos = {"fonttbl", "colortbl", "expandedcolortbl", "stylesheet", "info", "pict", "listtable",
               "listoverridetable", "header", "footer", "generator"}
    patron = re.compile(r"\\([a-z]+)(-?\d+)? ?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|(.)", re.I | re.S)
    for m in patron.finditer(rtf):
        palabra, numero, hexa, simbolo, llave, letra = m.groups()
        if llave == "{":
            pila.append((saltar, uc))
        elif llave == "}":
            saltar, uc = pila.pop() if pila else (False, 1)
        elif palabra:
            if palabra in ocultos:
                saltar = True
            elif palabra == "uc":
                uc = int(numero or 1)
            elif saltar:
                continue
            elif palabra == "u" and numero:
                salida.append(chr(int(numero) % 65536))
                pendientes = uc
            elif palabra in ("par", "line"):
                salida.append("\n")
            elif palabra == "tab":
                salida.append("\t")
        elif simbolo == "*":
            saltar = True
        elif not saltar:
            if simbolo in ("\n", "\r"):
                salida.append("\n")
                continue
            texto = bytes([int(hexa, 16)]).decode("cp1252", "replace") if hexa else (
                {"~": "\u00a0", "-": "", "_": "-"}.get(simbolo, simbolo) if simbolo else letra)
            if texto and pendientes:
                pendientes -= 1
            elif texto:
                salida.append(texto)
    return "".join(salida).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace").strip()


def como_texto(datos, tipo):
    """Devuelve el texto si el envío es texto o un enlace; None si es un archivo."""
    if datos.startswith(b"bplist00") or b"<plist" in datos[:300]:
        try:
            return plistlib.loads(datos)["URL"]
        except Exception:
            return None
    if datos.startswith(b"{\\rtf"):
        return sin_rtf(datos.decode("latin-1"))
    if tipo and not tipo.startswith("text/") and tipo not in (
            "application/octet-stream", "application/x-www-form-urlencoded"):
        return None
    if tipo in ("text/csv", "text/vcard"):
        return None
    try:
        texto = datos.decode("utf-16" if datos[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        return None
    if "\0" in texto:
        return None
    return sin_html(texto) if tipo == "text/html" else texto


# ---------------------------------------------------------------- archivos

RESERVADOS = re.compile(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)")


def nombre_seguro(nombre):
    nombre = re.split(r"[\\/]", nombre)[-1]
    nombre = re.sub(r'[<>:"|?*\x00-\x1f\u202a-\u202e]', "_", nombre).strip(" .")
    base, punto, ext = nombre.rpartition(".")
    if punto and base:
        nombre = base[:120] + "." + ext[:12]
    else:
        nombre = nombre[:120]
    if not nombre or RESERVADOS.match(nombre):
        nombre = "archivo_" + nombre
    return nombre


def crear_sin_pisar(nombre, carpeta):
    """Abre un archivo nuevo; si el nombre existe, agrega (2), (3)..."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    for n in range(2, 10000):
        try:
            return ruta, open(ruta, "xb")
        except FileExistsError:
            ruta = carpeta / f"{Path(nombre).stem} ({n}){Path(nombre).suffix}"
    raise OSError("Demasiados archivos con el mismo nombre")


def extension_por_contenido(inicio, tipo):
    if inicio[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if inicio[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if inicio[:4] == b"%PDF":
        return ".pdf"
    if inicio[4:8] == b"ftyp":
        marca = inicio[8:12]
        if marca in (b"heic", b"heix", b"mif1", b"hevc", b"msf1"):
            return ".heic"
        return ".mov" if marca == b"qt  " else ".m4a" if marca == b"M4A " or tipo.startswith("audio/") else ".mp4"
    # Audios: las notas de voz de WhatsApp vienen en Ogg.
    if inicio[:4] == b"OggS":
        return ".ogg"
    if inicio[:3] == b"ID3" or inicio[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ".mp3"
    if inicio[:4] == b"RIFF" and inicio[8:12] == b"WAVE":
        return ".wav"
    if inicio[:4] == b"caff":
        return ".caf"
    if inicio[:5] == b"#!AMR":
        return ".amr"
    return EXTENSIONES.get(tipo, ".bin")


PUBLICOS = {"icono.png": "image/png", "letra.woff2": "font/woff2", "mesa.jpg": "image/jpeg",
            "papel.jpg": "image/jpeg", "pano.jpg": "image/jpeg", "dorso.webp": "image/webp", "icono-192.png": "image/png",
            "icono-512.png": "image/png", "app.webmanifest": "application/manifest+json"}
lotes = {}  # lote de la página -> rutas, para copiar juntas varias fotos


# ---------------------------------------------------------------- del PC al iPhone

# Lo único que se muestra dentro de la página. Lo demás solo se descarga: así un archivo
# con código (html, svg) nunca corre junto a la clave.
VISIBLES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
            ".webp": "image/webp", ".heic": "image/heic", ".mov": "video/quicktime", ".mp4": "video/mp4",
            ".m4v": "video/mp4", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
            ".ogg": "audio/ogg", ".opus": "audio/ogg", ".wav": "audio/wav", ".aac": "audio/aac"}
# Lo que se puede abrir con un clic en el PC. Los programas y scripts solo se muestran en su carpeta.
ABRIBLES = {*VISIBLES, ".heif", ".bmp", ".pdf", ".txt", ".csv", ".docx", ".xlsx", ".pptx", ".pages", ".caf", ".amr", ".aiff"}
# El historial: id -> {"texto"} o {"ruta", "nombre", "peso", "clase"}. Con de="iphone", llegó del iPhone y el
# archivo es el de Descargas: borrarlo del historial no lo borra de ahí.
salida = {}
candado_salida = threading.Lock()
visto = 0.0  # Última vez que un iPhone miró la lista.
llego = False  # Si algún aparato ha podido entrar desde la red.


def guardar_historial():
    """Se llama con el candado puesto. Escribe aparte y reemplaza, para no dañarlo si se va la luz."""
    SALIDA.mkdir(parents=True, exist_ok=True)
    datos = {i: {**d, "ruta": str(d["ruta"]) if d.get("de") == "iphone" else d["ruta"].name} if "ruta" in d else d
             for i, d in salida.items()}
    nuevo = SALIDA / "historial.json.nuevo"
    nuevo.write_text(json.dumps(datos, ensure_ascii=False), "utf-8")
    nuevo.replace(SALIDA / "historial.json")


def cargar_historial():
    try:
        datos = json.loads((SALIDA / "historial.json").read_text("utf-8"))
    except (OSError, ValueError):
        return
    for i, d in datos.items():
        if "ruta" in d:
            d["ruta"] = Path(d["ruta"]) if d.get("de") == "iphone" else SALIDA / "archivos" / Path(d["ruta"]).name
            if not d["ruta"].is_file():
                continue
        salida[i] = d


def poner_en_salida(dato):
    with candado_salida:
        salida[secrets.token_urlsafe(9)] = {**dato, "hora": int(time.time() * 1000)}
        guardar_historial()


def anotar_recibido(texto=None, ruta=None):
    """Deja en el historial lo que llegó del iPhone. Si falla, lo recibido ya está copiado o guardado."""
    try:
        if ruta is None:
            poner_en_salida({"de": "iphone", "clase": "texto", "texto": texto})
        else:
            clase = VISIBLES.get(ruta.suffix.lower(), "archivo/").split("/")[0]
            poner_en_salida({"de": "iphone", "clase": clase, "ruta": ruta, "nombre": ruta.name, "peso": ruta.stat().st_size})
    except OSError:
        traceback.print_exc()


def borrar_de_salida(cual):
    """Borra una cosa, o todo el historial si cual es «todo»."""
    with candado_salida:
        ids = list(salida) if cual == "todo" else [cual]
        borrados = [salida.pop(i) for i in ids if i in salida]
        guardar_historial()
    for d in borrados:
        if "ruta" in d and d.get("de") != "iphone":
            try:
                d["ruta"].unlink(missing_ok=True)
            except OSError:
                pass  # El iPhone lo está bajando en este momento.


def lista_de_salida():
    with candado_salida:
        return [{"id": i, "abrible": "ruta" in d and d["ruta"].suffix.lower() in ABRIBLES,
                 **{k: v for k, v in d.items() if k != "ruta"}} for i, d in reversed(salida.items())]


# ---------------------------------------------------------------- red

def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # No manda nada: solo pregunta qué red se usaría.
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class _Direccion(ctypes.Structure):
    _fields_ = [("sigue", ctypes.c_void_p), ("ip", ctypes.c_char * 16), ("mascara", ctypes.c_char * 16), ("contexto", w.DWORD)]


class _Tarjeta(ctypes.Structure):
    _fields_ = [("sigue", ctypes.c_void_p), ("combo", w.DWORD), ("nombre", ctypes.c_char * 260),
                ("descripcion", ctypes.c_char * 132), ("largo", w.UINT), ("fisica", ctypes.c_ubyte * 8),
                ("indice", w.DWORD), ("tipo", w.UINT), ("dhcp", w.UINT), ("actual", ctypes.c_void_p),
                ("ips", _Direccion), ("puertas", _Direccion)]


def ip_de_la_casa():
    """La dirección en el WiFi o el cable. Con una VPN o máquinas virtuales, la que Windows prefiere puede no servirle al iPhone."""
    preferida, buenas = ip_local(), []
    try:
        pedir, tamano = ctypes.WinDLL("iphlpapi").GetAdaptersInfo, w.ULONG(0)
        pedir(None, ctypes.byref(tamano))
        memoria = ctypes.create_string_buffer(tamano.value + 4096)
        tamano.value += 4096
        lugar = ctypes.addressof(memoria) if pedir(memoria, ctypes.byref(tamano)) == 0 else None
        while lugar:
            t = _Tarjeta.from_address(lugar)
            # 6 es cable y 71 es WiFi. Sin puerta de enlace no hay otros aparatos ahí.
            if (t.tipo in (6, 71) and t.puertas.ip not in (b"", b"0.0.0.0") and t.ips.ip not in (b"", b"0.0.0.0")
                    and not re.search(rb"virtual|vmware|hyper-v|vpn|\btap\b|tap-|tunnel|wireguard|wintun", t.descripcion, re.I)):
                buenas.append((t.ips.ip.decode(), t.tipo))
            lugar = t.sigue
    except (OSError, AttributeError):
        pass
    ips = [ip for ip, tipo in sorted(buenas, key=lambda b: b[1] != 71)]
    return preferida if preferida in ips or not ips else ips[0]


# ---------------------------------------------------------------- permiso de Windows

MOTOR_PROPIO = AQUI.parent / "motor" / "pythonw.exe"


def permiso_de_red():
    """«si», «falta» o «bloqueado», según las reglas de Windows para este programa."""
    try:
        yo, estado = os.path.normcase(os.path.realpath(sys.executable)), "falta"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\SharedAccess"
                            r"\Parameters\FirewallPolicy\FirewallRules") as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                regla = dict(p.split("=", 1) for p in str(winreg.EnumValue(k, i)[1]).split("|") if "=" in p)
                if (regla.get("Active") != "TRUE" or regla.get("Dir") != "In" or regla.get("Protocol", "6") != "6"
                        or os.path.normcase(os.path.expandvars(regla.get("App", ""))) != yo):
                    continue
                if regla.get("Action") == "Block":
                    return "bloqueado"  # Un bloqueo le gana a cualquier permiso.
                estado = "si"
        return estado
    except OSError:
        return "si"  # No se pudo saber: mejor no asustar.


def orden_de_permiso(programa, limpiar):
    """Si alguna vez se dijo «No», Windows guarda un bloqueo: hay que quitarlo antes de dar el permiso."""
    netsh = r"%SystemRoot%\System32\netsh.exe advfirewall firewall"
    quitar = f'{netsh} delete rule name=all program="{programa}" & ' if limpiar else ""
    return (f'/c "{quitar}{netsh} add rule name="Magicsend" dir=in action=allow protocol=TCP localport={PUERTO} '
            f'remoteip=localsubnet profile=any program="{programa}""')


def dar_permiso():
    """Windows muestra su ventana de permiso. Devuelve si la persona dijo que sí."""
    if "PASA_MUDO" in os.environ:
        return False
    abrir = ctypes.WinDLL("shell32").ShellExecuteW
    abrir.argtypes, abrir.restype = [w.HWND, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_int], ctypes.c_void_p
    programa = os.path.realpath(sys.executable)
    # Solo se borran reglas del motor propio: un Python compartido puede tener permisos de otros programas.
    propio = os.path.normcase(programa) == os.path.normcase(os.path.realpath(MOTOR_PROPIO))
    sistema = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    if (abrir(None, "runas", os.path.join(sistema, "cmd.exe"), orden_de_permiso(programa, propio), sistema, 0) or 0) <= 32:
        return False
    for _ in range(20):
        time.sleep(0.5)
        if permiso_de_red() == "si":
            return True
    return False


def puntas(cx, cy, radio):
    """Estrella de cuatro puntas, el palo de la baraja de Magicsend."""
    c = radio * 0.16
    return (f"M{cx} {cy - radio}Q{cx + c} {cy - c} {cx + radio} {cy}Q{cx + c} {cy + c} {cx} {cy + radio}"
            f"Q{cx - c} {cy + c} {cx - radio} {cy}Q{cx - c} {cy - c} {cx} {cy - radio}Z")


ESTRELLA = f'<svg viewBox="0 0 20 20" aria-hidden="true"><path fill="#b3202b" d="{puntas(10, 10, 10)}"/></svg>'


def dibujar_qr(matriz):
    """QR con la estrella en el centro. Las esquinas van cuadradas: redondeadas, algunos lectores no lo leen."""
    n, medio, margen = len(matriz), len(matriz) / 2, 2
    partes = []
    for y, fila in enumerate(matriz):
        for x, prendido in enumerate(fila):
            if prendido and not (abs(x + .5 - medio) < 4 and abs(y + .5 - medio) < 4):
                partes.append(f"M{x} {y}h1.02v1.02h-1.02z")
    return (f'<svg viewBox="{-margen} {-margen} {n + 2 * margen} {n + 2 * margen}" role="img" '
            f'aria-label="Código QR para conectar el iPhone"><path fill="#17171c" d="{"".join(partes)}"/>'
            f'<path fill="#b3202b" d="{puntas(medio, medio, 3.7)}"/></svg>')


class ErrorCliente(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Magicsend"
    sys_version = ""
    timeout = 60

    def handle(self):
        try:
            # El iPhone a veces prueba primero la conexión segura (https). Se cierra ya, para que siga con la normal.
            if self.rfile.peek(1)[:1] == b"\x16":
                return
        except OSError:
            return
        super().handle()

    def log_message(self, *args):
        pass  # Las rutas llevan la clave: no se escriben en ningún lado.

    def responder(self, codigo, cuerpo, tipo="text/plain; charset=utf-8", guardar=False, abierto=False):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "private, max-age=31536000" if guardar else "no-store")
        if abierto:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if codigo >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(cuerpo)

    def es_este_pc(self):
        anfitrion = self.headers.get("Host", "").rsplit(":", 1)[0]
        return self.client_address[0] in ("127.0.0.1", "::1") and anfitrion in ("localhost", "127.0.0.1")

    def do_GET(self):
        global visto, llego
        ruta = urlsplit(self.path).path
        partes = ruta.strip("/").split("/")
        if ruta == "/iphone":
            llego = llego or self.client_address[0] not in ("127.0.0.1", "::1")
            return self.responder(200, (AQUI / "iphone.html").read_text("utf-8").replace("{{NOMBRE}}", nombre_en_red())
                                  .replace("{{IP}}", ip_de_la_casa()).replace("{{SOY}}", quien_soy()).replace("{{VERSION}}", version("iphone.html")),
                                  "text/html; charset=utf-8", guardar=True)  # Guardada, el iPhone la muestra aunque no alcance al PC.
        if ruta[1:] in PUBLICOS:
            return self.responder(200, (AQUI / ruta[1:]).read_bytes(), PUBLICOS[ruta[1:]], guardar=True)
        if ruta == "/soy/" + quien_soy():
            return self.responder(200, "si", abierto=True)
        if ruta == "/" and self.es_este_pc():
            return self.responder(200, self.pagina_pc(urlsplit(self.path).query == "nombre"), "text/html; charset=utf-8")
        if ruta == "/pc/lista" and self.es_este_pc():
            return self.responder_lista(version=version("pc.html"), mirando=time.monotonic() - visto < 12 if visto else False,
                                        llego=llego, permiso=permiso_de_red(), ip=ip_de_la_casa())
        if len(partes) == 3 and partes[0] == "pc" and partes[1] in ("ver", "bajar") and self.es_este_pc():
            return self.entregar(partes[2], partes[1] == "ver")
        if len(partes) == 2 and partes[0] == "lista" and self.clave_buena(partes[1]):
            visto = time.monotonic()
            llego = llego or self.client_address[0] not in ("127.0.0.1", "::1")
            return self.responder_lista(version=version("iphone.html"), ip=ip_de_la_casa())
        if len(partes) == 3 and partes[0] in ("ver", "bajar") and self.clave_buena(partes[1]):
            return self.entregar(partes[2], partes[0] == "ver")
        self.responder(404, "No existe")

    @staticmethod
    def clave_buena(clave):
        return hmac.compare_digest(clave.encode(), CLAVE.encode())

    def responder_lista(self, **extra):
        self.responder(200, json.dumps({"cosas": lista_de_salida(), **extra}), "application/json")

    def entregar(self, cual, mostrar):
        with candado_salida:
            dato = salida.get(cual)
        try:
            archivo = open(dato["ruta"], "rb")
        except (TypeError, KeyError, OSError):
            return self.responder(404, "Ya no está en la lista")
        with archivo:
            peso = os.fstat(archivo.fileno()).st_size
            desde, hasta, codigo = 0, peso - 1, 200
            # Safari pide los videos por partes.
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and any(m.groups()) and peso:
                a, b = m.groups()
                desde = int(a) if a else max(0, peso - int(b))
                hasta = min(int(b), peso - 1) if a and b else peso - 1
                if desde > hasta:
                    return self.responder(416, "Parte inexistente")
                codigo = 206
            tipo = VISIBLES.get(Path(dato["nombre"]).suffix.lower())
            ver = mostrar and tipo
            self.send_response(codigo)
            self.send_header("Content-Type", tipo if ver else "application/octet-stream")
            self.send_header("Content-Length", str(hasta - desde + 1))
            self.send_header("Accept-Ranges", "bytes")
            if codigo == 206:
                self.send_header("Content-Range", f"bytes {desde}-{hasta}/{peso}")
            self.send_header("Content-Disposition", ("inline" if ver else "attachment")
                             + "; filename*=UTF-8''" + quote(dato["nombre"], safe=""))
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            archivo.seek(desde)
            falta = hasta - desde + 1
            while falta > 0:
                datos = archivo.read(min(falta, 1 << 20))
                if not datos:
                    self.close_connection = True
                    break
                self.wfile.write(datos)
                falta -= len(datos)

    def pagina_pc(self, por_nombre):
        import segno
        # El número abre en más redes. El nombre no cambia al pasar de una red a otra: la página del iPhone
        # se pasa sola al nombre cuando comprueba que ahí le sirve.
        equipo = nombre_en_red() if por_nombre else ip_de_la_casa()
        base = f"http://{equipo}:{PUERTO}"
        # Corrección Q (25 %): el código se lee aunque la estrella tape el centro.
        svg = dibujar_qr(segno.make(f"{base}/iphone#{CLAVE}", error="q", micro=False).matrix)
        return (AQUI / "pc.html").read_text("utf-8").replace("{{NUMERO}}", (AQUI / "version.txt").read_text("ascii").strip()).replace("{{VERSION}}", version("pc.html")).replace("{{IP}}", ip_de_la_casa()).replace("{{QR}}", svg).replace("{{ESTRELLA}}", ESTRELLA).replace("{{OTRO}}", (
            '<a href="/">Volver al código normal</a>' if por_nombre else
            '¿No abre en el iPhone? <a href="/?nombre">Prueba con el otro código</a>'))

    def do_POST(self):
        try:
            partes = urlsplit(self.path).path.strip("/").split("/")
            if partes[0] == "pc":
                return self.recibir_del_pc(partes[1:])
            if len(partes) == 3 and partes[0] == "borrar" and self.clave_buena(partes[1]):
                list(self.bloques(1000))
                borrar_de_salida(partes[2])
                return self.responder(200, "Borrado")
            if len(partes) != 2 or not self.clave_buena(partes[1]):
                raise ErrorCliente(403, "Clave incorrecta. Vuelve a escanear el código del PC.")
            accion = {"texto": self.recibir_texto, "archivo": self.recibir_archivo,
                      "enviar": self.recibir_atajo}.get(partes[0])
            if not accion:
                raise ErrorCliente(404, "No existe")
            mensaje = accion()
            self.avisar()
            self.responder(200, mensaje)
        except ErrorCliente as e:
            self.responder(e.codigo, str(e))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            traceback.print_exc()
            self.responder(500, f"El PC no pudo guardarlo: {e}")

    @staticmethod
    def avisar():
        if "PASA_MUDO" not in os.environ:
            u32.MessageBeep(0x40)

    def bloques(self, maximo):
        """Lee el cuerpo por partes, venga con tamaño o por trozos (chunked)."""
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            total = 0
            while True:
                try:
                    falta = int(self.rfile.readline(100).split(b";")[0], 16)
                except ValueError:
                    raise ErrorCliente(400, "Envío dañado")
                if falta <= 0:
                    while self.rfile.readline(1000) not in (b"\r\n", b"\n", b""):
                        pass
                    return
                total += falta
                if total > maximo:
                    raise ErrorCliente(413, "Es demasiado grande")
                while falta:
                    datos = self.rfile.read(min(falta, 1 << 20))
                    if not datos:
                        raise ConnectionError
                    falta -= len(datos)
                    yield datos
                self.rfile.readline(10)
        try:
            falta = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            raise ErrorCliente(411, "Llegó vacío")
        if falta < 0 or falta > maximo:
            raise ErrorCliente(413, "Es demasiado grande")
        while falta:
            datos = self.rfile.read(min(falta, 1 << 20))
            if not datos:
                raise ConnectionError
            falta -= len(datos)
            yield datos

    def recibir_del_pc(self, partes):
        # La cabecera propia impide que otra página web abierta en este PC use la bandeja.
        if not self.es_este_pc() or self.headers.get("X-Magicsend") != "1":
            raise ErrorCliente(403, "Solo desde la página de Magicsend en este PC")
        if partes == ["texto"]:
            texto = b"".join(self.bloques(MAX_TEXTO)).decode("utf-8", "replace")
            if not texto.strip():
                raise ErrorCliente(400, "Escribe o pega un texto primero")
            poner_en_salida({"clase": "texto", "texto": texto})
        elif partes == ["archivo"]:
            nombre = nombre_seguro(unquote(self.headers.get("X-Nombre", "")))
            ruta = self.guardar(nombre, self.bloques(MAX_ARCHIVO), SALIDA / "archivos")
            clase = VISIBLES.get(ruta.suffix.lower(), "archivo/").split("/")[0]
            poner_en_salida({"clase": clase, "ruta": ruta, "nombre": nombre, "peso": ruta.stat().st_size})
        elif len(partes) == 2 and partes[0] == "quitar":
            list(self.bloques(1000))
            borrar_de_salida(partes[1])
        elif len(partes) == 2 and partes[0] in ("mostrar", "abrir"):
            list(self.bloques(1000))
            with candado_salida:
                ruta = salida.get(partes[1], {}).get("ruta")
            if not ruta or not ruta.is_file():
                raise ErrorCliente(404, "El archivo ya no está en su carpeta")
            if partes[0] == "abrir" and ruta.suffix.lower() not in ABRIBLES:
                raise ErrorCliente(403, "Ese tipo de archivo se abre desde su carpeta")
            if "PASA_MUDO" not in os.environ:
                if partes[0] == "abrir":
                    os.startfile(ruta)
                else:
                    subprocess.Popen(f'explorer /select,"{ruta}"')
        elif partes == ["permiso"]:
            list(self.bloques(1000))
            if not dar_permiso():
                raise ErrorCliente(409, "Windows no dio el permiso. Toca otra vez y elige Sí")
        elif partes == ["cerrar"]:
            threading.Thread(target=servidores[0].shutdown, daemon=True).start()
        else:
            raise ErrorCliente(404, "No existe")
        self.responder(200, "Listo")

    def recibir_texto(self):
        texto = b"".join(self.bloques(MAX_TEXTO)).decode("utf-8", "replace")
        if not texto.strip():
            raise ErrorCliente(400, "No hay texto para enviar")
        copiar_texto(texto)
        anotar_recibido(texto)
        return "Texto copiado en el PC"

    def guardar(self, nombre, bloques, carpeta=CARPETA):
        ruta, archivo = crear_sin_pisar(nombre, carpeta)
        try:
            with archivo:
                for datos in bloques:
                    archivo.write(datos)
        except BaseException:
            ruta.unlink(missing_ok=True)  # Un envío cortado no deja archivos a medias.
            raise
        return ruta

    def recibir_archivo(self):
        nombre = nombre_seguro(unquote(self.headers.get("X-Nombre", "")))
        ruta = self.guardar(nombre, self.bloques(MAX_ARCHIVO))
        lote = self.headers.get("X-Lote", "")[:40]
        with candado:
            rutas = lotes.setdefault(lote, []) if lote else []
            rutas.append(ruta)
            for viejo in list(lotes)[:-5]:
                del lotes[viejo]
            rutas = list(rutas)
        copiar_archivos(rutas)
        anotar_recibido(ruta=ruta)
        return "Guardado y copiado"

    def recibir_atajo(self):
        """Atajo de iPhone: un solo envío que puede ser texto, enlace, foto o archivo."""
        tipo = self.headers.get_content_type() if self.headers.get("Content-Type") else ""
        bloques = self.bloques(MAX_ARCHIVO)
        inicio, terminado = b"", False
        while len(inicio) <= MAX_TEXTO:
            datos = next(bloques, None)
            if datos is None:
                terminado = True
                break
            inicio += datos
        if not inicio:
            raise ErrorCliente(400, "Llegó vacío: copia algo primero")
        texto = como_texto(inicio, tipo) if terminado else None
        if texto is not None:
            if not texto.strip():
                raise ErrorCliente(400, "No hay texto para enviar")
            copiar_texto(texto)
            anotar_recibido(texto)
            return "Texto copiado en el PC"

        def todo():
            yield inicio
            yield from bloques

        propuesto = self.headers.get_param("filename", header="Content-Disposition")
        if propuesto:
            nombre = nombre_seguro(collapse_rfc2231_value(propuesto))
        else:
            nombre = time.strftime("iPhone %Y-%m-%d %H.%M.%S") + extension_por_contenido(inicio[:16], tipo)
        ruta = self.guardar(nombre, todo())
        copiar_archivos([ruta])
        anotar_recibido(ruta=ruta)
        return "Guardado y copiado en el PC"


def quien_soy():
    """Con esto el iPhone reconoce a su PC cuando lo busca en la red, sin decirle la clave a nadie más."""
    return hashlib.sha256(b"magicsend " + CLAVE.encode()).hexdigest()[:24]


def nombre_en_red():
    return socket.gethostname().lower() + ".local"


def version(pagina):
    """Cambia cuando cambia la página: así las que están abiertas saben que deben recargarse."""
    return hashlib.sha256((AQUI / pagina).read_bytes()).hexdigest()[:12]


servidores = []  # El principal va primero; al cerrarse, termina el programa.


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # En Windows, True dejaría abrir dos copias a la vez.

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class ServidorIPv6(Servidor):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()


if __name__ == "__main__":
    try:
        servidor = Servidor((ESCUCHA, PUERTO), Manejador)
    except OSError:
        sys.exit("Ya está abierto (o el puerto está ocupado).")
    CLAVE = leer_clave()
    cargar_historial()
    servidores.append(servidor)
    # El nombre del PC también lleva a su dirección IPv6. Si ahí no contesta nadie, el iPhone puede quedarse en blanco.
    try:
        otro = ServidorIPv6(("::" if ESCUCHA == "0.0.0.0" else "::1", PUERTO), Manejador)
        threading.Thread(target=otro.serve_forever, daemon=True).start()
    except OSError:
        pass  # Este PC no tiene IPv6.
    servidor.serve_forever()
