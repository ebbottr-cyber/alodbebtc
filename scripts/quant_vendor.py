"""Prepare audited browser assets from pinned npm dist archives."""
import argparse
from hashlib import sha256
from pathlib import Path
from tarfile import open as tar_open

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "alodbebtc/web/quant-vendor"
ARCHIVES = {
    "lightweight-charts-5.4.0.tgz": ("ff38a8ed10ef586de90430241f94542a42896c5c24d358aa4978dfb170b4e7f3", {
        "dist/lightweight-charts.standalone.production.js": "lightweight.js", "LICENSE": "lightweight-LICENSE.txt"}),
    "echarts-6.1.0.tgz": ("681aff88cc1038c3fa941a3a53d1b177a52250b05335efc607d6105ae13be481", {
        "dist/echarts.min.js": "echarts.js", "LICENSE": "echarts-LICENSE.txt", "NOTICE": "echarts-NOTICE.txt"}),
    "3d-force-graph-1.81.5.tgz": ("0bbdd1915431bf6935aa64019bdb07e0eef7a8a46f7928f15e955e51f2e181ca", {
        "dist/3d-force-graph.min.js": "force-graph.js", "LICENSE": "force-graph-LICENSE.txt"}),
    "motion-15.0.3.tgz": ("581a7da677177045aa43ca29e7751ea16995beb57055759e4a1ced0fd0cf832e", {
        "dist/motion.js": "motion.js", "LICENSE.md": "motion-LICENSE.txt"}),
}
ASSETS = frozenset(item for _, mapping in ARCHIVES.values() for item in mapping.values())


def prepare(sources):
    VENDOR.mkdir(exist_ok=True)
    for name, (digest, mapping) in ARCHIVES.items():
        filename = sources / name
        if sha256(filename.read_bytes()).hexdigest() != digest:
            raise ValueError(f"npm archive integrity mismatch: {name}")
        with tar_open(filename) as archive:
            for member, target in mapping.items():
                record = archive.getmember("package/" + member)
                if not record.isfile() or record.size > 5 * 1024**2:
                    raise ValueError("Unexpected npm archive member")
                with archive.extractfile(record) as data:
                    (VENDOR / target).write_bytes(data.read())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    prepare(parser.parse_args().sources)
