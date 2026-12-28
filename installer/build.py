"""Build Allnighter-Setup-<version>.exe from the last commit.

    winget install JRSoftware.InnoSetup
    python installer/build.py

The setup contains its own Python, so nobody has to install one. It isn't signed: a
certificate costs money every year, so Windows warns people when they open it.
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD, OUTPUT = HERE / "build", HERE / "dist"
# The same relocatable Python that uv installs. After changing it, copy its new SHA-256 from the release's page.
PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
PYTHON_SHA256 = "8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932"
START = "import sys\nfrom allnighter.cli import main\nsys.exit(main())\n"


def run(*command, **options):
    return subprocess.run([str(part) for part in command], check=True, **options)


def get_python():
    archive = BUILD / "python.tar.gz"
    if not archive.exists():
        print("Downloading Python...", flush=True)
        urllib.request.urlretrieve(PYTHON, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != PYTHON_SHA256:
        archive.unlink()
        sys.exit("The downloaded Python isn't the one that we expected. Nothing was built.")
    with tarfile.open(archive) as files:
        files.extractall(BUILD / "app", filter="data")
    return BUILD / "app" / "python"


def add_allnighter(python):
    """Install the last commit, so that no half-finished or private file gets in."""
    source = BUILD / "source"
    code = run("git", "archive", "HEAD", cwd=HERE.parent, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(code)) as files:
        files.extractall(source, filter="data")
    run(python / "python.exe", "-m", "pip", "install", "--quiet", "--no-compile", "--no-warn-script-location", "--disable-pip-version-check", f"{source}[video]")
    return tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def add_command(python):
    """bin/allnighter.exe finds Python beside it. The one that pip makes only works in the folder where it was made."""
    packages = python / "Lib" / "site-packages"
    starter = (packages / "pip" / "_vendor" / "distlib" / "t64.exe").read_bytes()
    assert "<launcher_dir>".encode("utf-16-le") in starter
    program = io.BytesIO()
    with zipfile.ZipFile(program, "w") as files:
        files.writestr("__main__.py", START)
    (BUILD / "app" / "bin").mkdir()
    (BUILD / "app" / "bin" / "allnighter.exe").write_bytes(starter + b"#!<launcher_dir>\\..\\python\\python.exe -P\n" + program.getvalue())


def clean(python):
    """Leave out what nobody needs, and every trace of the laptop that built it."""
    packages = python / "Lib" / "site-packages"
    shutil.rmtree(python / "Scripts")
    for folder in packages.glob("pip*"):
        shutil.rmtree(folder)
    for path in packages.glob("*.dist-info/direct_url.json"):
        path.unlink()
    # Ready-made .pyc files make the first start quick. pip left some that name our own folder, and -s keeps it out of the new ones.
    for folder in list((python / "Lib").rglob("__pycache__")):
        shutil.rmtree(folder)
    run(python / "python.exe", "-B", "-m", "compileall", "-q", "-j", "0", "-s", BUILD / "app", "--invalidation-mode", "unchecked-hash", python / "Lib")
    home = str(Path.home()).lower()
    names = [home.encode(), home.replace("\\", "/").encode(), home.replace("\\", "\\\\").encode()]
    found = [path for path in (BUILD / "app").rglob("*") if path.is_file() and any(name in path.read_bytes().lower() for name in names)]
    if found:
        sys.exit("These files contain the name of your home folder: " + ", ".join(str(path) for path in found[:5]))


def find_compiler():
    folders = [Path(os.environ.get(name, "")) for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    places = [os.environ.get("ISCC"), shutil.which("iscc"), *(folder / extra / "Inno Setup 6" / "ISCC.exe" for folder in folders for extra in ("", "Programs"))]
    for place in places:
        if place and Path(place).is_file():
            return place
    sys.exit("Inno Setup is missing. Install it with: winget install JRSoftware.InnoSetup")


def main():
    compiler = find_compiler()
    BUILD.mkdir(exist_ok=True)
    for folder in ("app", "source"):
        shutil.rmtree(BUILD / folder, ignore_errors=True)
    python = get_python()
    print("Adding Allnighter...", flush=True)
    version = add_allnighter(python)
    add_command(python)
    clean(python)
    print("Packing...", flush=True)
    run(compiler, "/Qp", f"/DVersion={version}", f"/DSource={BUILD / 'app'}", f"/DOutput={OUTPUT}", HERE / "allnighter.iss")
    setup = OUTPUT / f"Allnighter-Setup-{version}.exe"
    print(f"{setup}\n{setup.stat().st_size / 1024 ** 2:.0f} MB, SHA-256 {hashlib.sha256(setup.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
