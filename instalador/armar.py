"""Arma la carpeta que lleva el instalador: Magicsend más un Python recortado y firmado.

Uso: python armar.py <carpeta de salida>. Necesita Pillow instalado en este Python.
"""
import shutil
import sys
from pathlib import Path

import PIL

RAIZ = Path(__file__).resolve().parent.parent
base, destino = Path(sys.base_prefix), Path(sys.argv[1])
if destino.exists():
    sys.exit("La carpeta de salida ya existe")
motor = destino / "motor"
motor.mkdir(parents=True)
version = f"python{sys.version_info.major}{sys.version_info.minor}"
for n in ("pythonw.exe", "python3.dll", f"{version}.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
    shutil.copy2(base / n, motor)
(motor / "DLLs").mkdir()
for n in ("_ctypes.pyd", "libffi-8.dll", "_socket.pyd", "select.pyd", "pyexpat.pyd", "unicodedata.pyd",
          "_bz2.pyd", "_lzma.pyd", "_zstd.pyd", "_queue.pyd"):
    if (base / "DLLs" / n).exists():
        shutil.copy2(base / "DLLs" / n, motor / "DLLs")
shutil.copytree(base / "Lib", motor / "Lib", ignore=shutil.ignore_patterns(
    "__pycache__", "site-packages", "test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "venv",
    "lib2to3", "pydoc_data", "sqlite3", "asyncio", "multiprocessing", "unittest", "_pyrepl", "turtle.py"))
shutil.copytree(Path(PIL.__file__).parent, motor / "Lib" / "PIL", ignore=shutil.ignore_patterns(
    "__pycache__", "_avif*", "_imagingft*", "_imagingcms*", "_imagingtk*", "*.pyi"))
for lic in (base / "Lib" / "site-packages").glob("[Pp]illow-*/licenses/LICENSE"):
    shutil.copy2(lic, motor / "Lib" / "PIL" / "LICENSE")
# Con este archivo, el Python incluido ignora cualquier otro Python del PC.
(motor / f"{version}._pth").write_text("Lib\nDLLs\n", "ascii")
shutil.copytree(RAIZ / "app", destino / "app", ignore=shutil.ignore_patterns("__pycache__", "clave.txt", "historial"))
shutil.copy2(RAIZ / "LICENSE", destino)
# La página de descarga dice cuál es la última versión; las copias instaladas la comparan con la suya.
numero = (RAIZ / "app" / "version.txt").read_text("ascii").strip()
(RAIZ / "web" / "publico" / "version.json").write_text(f'{{"version":"{numero}"}}\n', "ascii")
print(sum(f.stat().st_size for f in destino.rglob("*") if f.is_file()) // 1000, "KB")
