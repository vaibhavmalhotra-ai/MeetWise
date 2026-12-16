"""Download QMSum into data/raw/qmsum (git-ignored). Data is not redistributed in this repo.

Usage:
    python scripts/download_qmsum.py            # skip if already downloaded
    python scripts/download_qmsum.py --force    # download again

Tries the GitHub zip archive first and falls back to a shallow `git clone` if the zip
endpoint is blocked (some networks only allow git traffic). Only the `data/` folder is kept.
Licence: QMSum is MIT; the underlying AMI/ICSI/parliamentary transcripts keep their own terms.
"""

from __future__ import annotations

import argparse
import io
import pathlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

REPO_URL = "https://github.com/Yale-LILY/QMSum"
REPO_ZIP = "https://codeload.github.com/Yale-LILY/QMSum/zip/refs/heads/main"
DEST = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw" / "qmsum"
SPLITS = ("train", "val", "test")


def is_complete(dest: pathlib.Path) -> bool:
    return all(any((dest / "ALL" / s).glob("*.json")) for s in SPLITS)


def _from_zip(dest: pathlib.Path) -> int:
    with urllib.request.urlopen(REPO_ZIP, timeout=120) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    members = [m for m in archive.namelist() if "/data/" in m and not m.endswith("/")]
    for m in members:
        rel = pathlib.PurePosixPath(m.split("/data/", 1)[1])
        if ".." in rel.parts:  # never write outside dest
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archive.read(m))
    return len(members)


def _from_git(dest: pathlib.Path) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        clone = pathlib.Path(tmp) / "qmsum"
        subprocess.run(
            ["git", "clone", "--depth", "1", "--quiet", REPO_URL, str(clone)], check=True
        )
        shutil.copytree(clone / "data", dest, dirs_exist_ok=True)
    return sum(1 for p in dest.rglob("*") if p.is_file())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="download even if data exists")
    ap.add_argument("--dest", type=pathlib.Path, default=DEST)
    args = ap.parse_args(argv)

    if is_complete(args.dest) and not args.force:
        print(f"QMSum already present in {args.dest} (use --force to download again).")
        return 0
    args.dest.mkdir(parents=True, exist_ok=True)
    try:
        print(f"Downloading {REPO_ZIP} ...")
        n = _from_zip(args.dest)
    except Exception as e:  # noqa: BLE001 - any network/zip failure -> try git
        print(f"Zip download failed ({e}); trying git clone of {REPO_URL} ...")
        n = _from_git(args.dest)
    if not is_complete(args.dest):
        print("Download finished but train/val/test folders are missing.", file=sys.stderr)
        return 1
    counts = {s: len(list((args.dest / "ALL" / s).glob("*.json"))) for s in SPLITS}
    print(f"Wrote {n} files to {args.dest}; meetings per split: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
