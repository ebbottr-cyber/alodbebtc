"""Package the checked-in V7 review candidate and pinned Windows runtime wheel."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from v7_deploy import RUNTIME, digest, write_package_sums
from quant_vendor import ASSETS, VENDOR

ROOT = Path(__file__).resolve().parents[1]
BASE = "f767bf387abfa77efa6902b1cdb2e7e1b662f342"
PREVIOUS_V7 = "e2d13a66aee1f96b62690399512c3fe99eb4802c"
PREVIOUS_NAVY = "f35080cbb7bda243fb1346492833d6bbe1f0afd6"
WHEEL = "psutil-7.2.2-cp37-abi3-win_amd64.whl"
REQUIREMENTS = ROOT / "deploy/v7/requirements-windows.txt"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def files(revision):
    return [name.decode() for name in git("ls-tree", "-r", "--name-only", "-z", revision).split(b"\0") if name]


def source(revision, name):
    return git("show", f"{revision}:{name}")


def fingerprint(revision):
    return {name: digest(source(revision, name), name) for name in files(revision)
            if name.split("/")[0] in RUNTIME}


def package(path, wheelhouse, quant=False, quant_wheels=None):
    revision = git("rev-parse", "HEAD").decode().strip()
    if git("status", "--porcelain"):
        raise SystemExit("Commit the deliverables before packaging.")
    wheel = wheelhouse / WHEEL
    wheel_digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    requirements = source(revision, REQUIREMENTS.relative_to(ROOT).as_posix()).decode()
    if requirements.strip() != f"psutil==7.2.2 --hash=sha256:{wheel_digest}":
        raise SystemExit("Windows runtime wheel hash mismatch.")
    index = {"series": "ALODBEBTC-V7-NAVY", "status": "VPS_ACCEPTANCE_PENDING",
             "commit": revision, "baseline_commit": BASE, "base": fingerprint(BASE),
             "previous_v7_commit": PREVIOUS_V7, "previous_v7": fingerprint(PREVIOUS_V7),
             "v7": fingerprint(revision)}
    vendor = {}
    ccxt = {}
    if quant:
        if quant_wheels is None:
            raise ValueError("Quant requires the verified Windows CCXT wheelhouse")
        lock = json.loads(source(revision, "deploy/quant-ccxt-wheel-lock.json"))
        for name, expected in lock.items():
            wheel_path = quant_wheels / name
            if hashlib.sha256(wheel_path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"CCXT wheel integrity mismatch: {name}")
            ccxt[name] = wheel_path
        assets = json.loads(source(revision,"deploy/quant-vendor-lock.json"))
        if assets.keys() != ASSETS:
            raise ValueError("Unexpected Quant vendor file list")
        for name, expected in assets.items():
            vendor_path = VENDOR / name
            data = vendor_path.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Quant browser asset integrity mismatch: {name}")
            vendor[vendor_path.relative_to(ROOT).as_posix()] = data
        index.update(series="ALODBEBTC-QUANT-V1", previous_navy=fingerprint(PREVIOUS_NAVY),
                     previous_navy_commit=PREVIOUS_NAVY)
        index["v7"].update({name:digest(data,name) for name,data in vendor.items()})
    with ZipFile(path, "x", ZIP_DEFLATED) as archive:
        for name in files(revision):
            archive.writestr("ALODBEBTC/" + name, source(revision, name))
        archive.writestr("ALODBEBTC/v7-manifest.json", json.dumps(index, indent=2, sort_keys=True))
        archive.write(wheel, "ALODBEBTC/wheelhouse/" + WHEEL)
        for name, wheel_path in ccxt.items():
            archive.write(wheel_path, "ALODBEBTC/wheelhouse/quant/" + name)
        for name, data in vendor.items():
            archive.writestr("ALODBEBTC/" + name, data)
        write_package_sums(archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--wheelhouse", type=Path)
    parser.add_argument("--quant", action="store_true", help="Include locked Quant browser assets")
    parser.add_argument("--quant-wheelhouse",type=Path)
    args = parser.parse_args()
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    if args.wheelhouse:
        package(args.destination, args.wheelhouse, args.quant, args.quant_wheelhouse)
        return
    with TemporaryDirectory() as directory:
        subprocess.run([sys.executable, "-m", "pip", "download", "--platform", "win_amd64",
                        "--python-version", "312", "--implementation", "cp", "--only-binary=:all:",
                        "--no-deps", "--require-hashes", "-r", str(REQUIREMENTS), "-d", directory], check=True)
        package(args.destination, Path(directory), args.quant, args.quant_wheelhouse)


if __name__ == "__main__":
    main()
