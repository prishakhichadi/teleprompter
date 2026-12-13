# PyInstaller spec for Throughline. Build with:
#   uv run --group package pyinstaller packaging/throughline.spec --noconfirm
# Models are NOT bundled: they download on first run (see onboarding).
# ruff: noqa
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

ROOT = Path(SPECPATH).parent
APP_NAME = "Throughline"
VERSION = "0.2.0"

datas = (
    collect_data_files(
        "throughline",
        includes=["resources/*.pptx", "resources/fonts/*", "resources/icons/*"],
    )
    + collect_data_files("faster_whisper", includes=["assets/*.onnx"])
    + copy_metadata("throughline")
    # huggingface_hub looks for hf_xet's install record, not just its code; without
    # it, model downloads fall back to plain HTTP.
    + copy_metadata("hf_xet")
)
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("onnxruntime")
hiddenimports = [
    "pynput.keyboard._darwin",
    "pynput.keyboard._win32",
    "pynput.keyboard._xorg",
    "pynput.mouse._darwin",
    "pynput.mouse._win32",
    "pynput.mouse._xorg",
]
if sys.platform == "win32":
    hiddenimports += ["comtypes.client"]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    # stubs/ first: its tiny "av" stands in for PyAV (see stubs/av/__init__.py).
    pathex=[str(ROOT / "packaging" / "stubs"), str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=[
        "tkinter",
        "torch",
        "matplotlib",
        "IPython",
        "PySide6.QtWebEngineCore",
        # Development tools that optional imports would otherwise drag in.
        "mypy",
        "pytest",
        "_pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,
    # Rendered by scripts/build_icons.py; Windows reads the .ico from the exe.
    icon=str(ROOT / "packaging" / "icons" / "Throughline.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=str(ROOT / "packaging" / "icons" / "Throughline.icns"),
        bundle_identifier="io.github.prishakhichadi.throughline",
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            # Qt 6.12's libraries are built for macOS 14.4 and later; on anything
            # older the app would install and then fail to launch.
            "LSMinimumSystemVersion": "14.4",
            "NSMicrophoneUsageDescription": (
                "Throughline listens while you present to keep your place in your script. "
                "Audio is processed on this Mac and never uploaded."
            ),
            "NSAppleEventsUsageDescription": (
                "Throughline reads the current slide number from Keynote or PowerPoint "
                "so it stays in step with your slideshow."
            ),
        },
    )
