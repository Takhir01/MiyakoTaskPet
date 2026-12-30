# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

SPEC_DIR = Path(SPECPATH).resolve()
ROOT_DIR = SPEC_DIR.parent

datas = [
    (str(ROOT_DIR / "assets" / "sprites_video"), "assets/sprites_video"),
    (str(ROOT_DIR / "assets" / "sprites"), "assets/sprites"),
    (str(ROOT_DIR / "assets" / "ui"), "assets/ui"),
]
if (ROOT_DIR / "assets" / "characters").exists():
    datas.append((str(ROOT_DIR / "assets" / "characters"), "assets/characters"))
if (ROOT_DIR / "assets" / "skins").exists():
    datas.append((str(ROOT_DIR / "assets" / "skins"), "assets/skins"))

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQml",
    "PySide6.QtCharts",
    "PySide6.QtGraphs",
    "PySide6.QtDataVisualization",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "torch",
    "torchvision",
    "cv2",
    "scipy",
    "numpy",
    "PIL",
    "playwright",
    "onnxruntime",
    "tkinter",
    "matplotlib",
    "unittest",
    "pytest",
]

a = Analysis(
    [str(ROOT_DIR / "main.py")],
    pathex=[str(ROOT_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=["paths", "version", "characters", "updater", "storage", "stats", "theme", "reminders", "task_widget", "pet_engine"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MiyakoTaskPet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT_DIR / "assets" / "ui" / "miyako.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MiyakoTaskPet",
)
