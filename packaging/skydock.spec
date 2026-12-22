# PyInstaller. Dossier (installeur) :  pyinstaller packaging/skydock.spec
# Fichier unique (portable)        :  SKYDOCK_ONEFILE=1 pyinstaller packaging/skydock.spec
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
ONEFILE = bool(os.environ.get("SKYDOCK_ONEFILE"))
EXCLUDES = ["tkinter", "unittest", "pytest", "PyQt6.QtWebEngineCore", "PyQt6.QtWebEngineWidgets", "PyQt6.QtQml",
            "PyQt6.QtQuick", "PyQt6.QtMultimedia", "PyQt6.QtBluetooth", "PyQt6.QtSql", "PyQt6.QtTest", "PyQt6.Qt3DCore",
            "PyQt6.QtDesigner", "PyQt6.QtPdf"]

datas, binaries, hidden = [(str(ROOT / "assets"), "assets")], [], []
# Composants vocaux : inclus seulement s'ils sont installés dans l'environnement de build.
for pkg in ("mss", "sounddevice", "_sounddevice_data", "faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers",
            "huggingface_hub"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass

a = Analysis([str(ROOT / "main.py")], pathex=[str(ROOT)], datas=datas, binaries=binaries, hiddenimports=hidden,
             excludes=EXCLUDES, noarchive=False)
pyz = PYZ(a.pure)
icon = str(ROOT / "assets" / "skydock.ico")
if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="Skydock Portable", console=False, icon=icon, upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Skydock", console=False, icon=icon, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="Skydock", upx=False)
