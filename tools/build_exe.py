"""Build "Rust Jukebox.exe" in the project folder. Everything temporary stays in .build/."""
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / ".build"
PYTHON = BUILD / "venv/Scripts/python.exe"

if not PYTHON.is_file():
    venv.create(BUILD / "venv", with_pip=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "pyinstaller>=6,<7"], check=True)
result = subprocess.run(
    [PYTHON, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--log-level", "WARN",
     "--name", "Rust Jukebox", "--paths", ROOT, "--add-data", f"{ROOT / 'examples'}{os.pathsep}examples",
     "--distpath", ROOT, "--workpath", BUILD / "work", "--specpath", BUILD, ROOT / "Rust Jukebox.pyw"],
    env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(BUILD / "cache")})
sys.exit(result.returncode)
