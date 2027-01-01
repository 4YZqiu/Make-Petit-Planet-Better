"""Create a local Windows folder. Only copy referenced icons and catalog metadata."""
import argparse
import filecmp
import json
import os
from importlib.metadata import distribution
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def copy_changed(src, dst):
    # Windows locks loaded DLLs, even if their contents have not changed.
    if Path(dst).is_file() and filecmp.cmp(src, dst, shallow=False):
        return dst
    return shutil.copy2(src, dst)


def copy_licenses(project, staged):
    folder = staged / "licenses"
    folder.mkdir()
    for name in ("Tcl.txt", "OpenSSL.txt"):
        shutil.copyfile(project / "docs/licenses" / name, folder / name)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    shutil.copyfile(staged / "_internal/_tk_data/license.terms", folder / "Tk.txt")
    for package in ("Pillow", "numpy", "PyInstaller"):
        dist = distribution(package)
        files = [f for f in dist.files or () if len(f.parts) >= 3
                 and f.parts[0].endswith(".dist-info") and f.parts[1] == "licenses"]
        if not files:
            raise RuntimeError(f"License missing for {package}")
        for file in files:
            dest = folder / package / Path(*file.parts[2:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(file), dest)


def build(clean=False):
    project = Path(__file__).resolve().parent
    icon = project / "assets/mppb.ico"
    private = project / "assets/private"
    source = private / "wiki"
    manifest = source / "catalog.json"
    if not clean:
        entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
        files = {name for item in entries.values() for name in item["templates"]}
        if not files or any(Path(n).name != n or not n.endswith(".png") for n in files):
            raise ValueError("Expected local PNG filenames")
    build_root = project / "build"
    build_root.mkdir(exist_ok=True)
    dest = project / "dist/MPPB"
    with tempfile.TemporaryDirectory(dir=build_root) as tmp:
        subprocess.run([sys.executable, "-m", "PyInstaller", "--windowed", "--onedir",
                        "--icon", str(icon), "--add-data", f"{icon}{os.pathsep}assets",
                        "--name", "MPPB", "--noupx", "--specpath", str(build_root),
                        "--workpath", str(build_root / "work"), "--distpath", tmp,
                        str(project / "launcher.py")], cwd=project, check=True)
        staged = Path(tmp) / "MPPB"
        if clean:
            copy_licenses(project, staged)
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
                shutil.copyfile(project / name, staged / name)
            subprocess.run([str(staged / "MPPB.exe"), "--setup-test"], check=True, timeout=60)
            if (staged / "assets").exists():
                raise RuntimeError("Unexpected private data in clean build")
            dest.parent.mkdir(exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix="MPPB-clean-", dir=dest.parent))
            shutil.copytree(staged, folder / "MPPB")
            print(folder / "MPPB/MPPB.exe")
            return
        try:
            shutil.copytree(staged, dest, dirs_exist_ok=True, copy_function=copy_changed)
        except shutil.Error as exc:
            if "WinError 32" not in str(exc):
                raise
            previous = dest / "assets/private"
            dest = Path(tempfile.mkdtemp(prefix="MPPB-", dir=dest.parent))
            shutil.copytree(staged, dest, dirs_exist_ok=True)
            for name in ("settings.json", "modules.json"):
                if (previous / name).exists():
                    (dest / "assets/private").mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(previous / name, dest / "assets/private" / name)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        copy_changed(project / name, dest / name)
    user = dest / "assets/private"
    wiki = user / "wiki"
    wiki.mkdir(parents=True, exist_ok=True)
    for name in sorted(files):
        shutil.copyfile(source / name, wiki / name)
    shutil.copyfile(manifest, wiki / "catalog.json")
    if (private / "settings.json").exists() and not (user / "settings.json").exists():
        shutil.copyfile(private / "settings.json", user / "settings.json")
    exe = dest / "MPPB.exe"
    subprocess.run([str(exe), "--self-test"], check=True, timeout=60)
    print(exe, len(entries), "entries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--clean", action="store_true", help="Build without local data in a fresh folder")
    build(parser.parse_args().clean)
