"""Build the Windows Server source package without local settings or runtime data."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
INCLUDED = ("alodbebtc", "etre", "deploy/windows", "settings.toml", "README.md", "ROADMAP.md", "DEPLOYMENT.md", "ACCEPTANCE.md", "requirements.txt")


def package(destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as folder:
        wheels = Path(folder)
        subprocess.run([sys.executable, "-m", "pip", "download", "--platform", "any",
                        "--only-binary=:all:", "--no-deps", "--require-hashes",
                        "-r", str(ROOT / "requirements.txt"), "-d", str(wheels)], check=True)
        write_package(destination, wheels)


def write_package(destination: Path, wheels: Path) -> None:
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as bundle:
        for wheel in sorted(wheels.glob("*.whl")):
            bundle.write(wheel, Path("ALODBEBTC/wheelhouse") / wheel.name)
        for name in INCLUDED:
            root = ROOT / name
            paths = sorted(root.rglob("*")) if root.is_dir() else [root]
            for path in paths:
                if (path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts
                        and (path.suffix in {".py", ".html", ".css", ".js", ".mjs", ".toml", ".md", ".ps1", ".txt", ".webmanifest", ".png"}
                             or path.name == "COPYING")):
                    bundle.write(path, Path("ALODBEBTC") / path.relative_to(ROOT))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    package(args.destination)
