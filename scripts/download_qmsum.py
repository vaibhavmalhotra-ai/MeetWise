"""Download QMSum into data/raw/qmsum (git-ignored). Data is not redistributed in this repo.

Usage: python scripts/download_qmsum.py
"""

from __future__ import annotations

import io
import pathlib
import urllib.request
import zipfile

REPO_ZIP = "https://codeload.github.com/Yale-LILY/QMSum/zip/refs/heads/main"
DEST = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw" / "qmsum"


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {REPO_ZIP} ...")
    with urllib.request.urlopen(REPO_ZIP) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    members = [m for m in archive.namelist() if "/data/" in m and not m.endswith("/")]
    for m in members:
        rel = m.split("/data/", 1)[1]
        out = DEST / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archive.read(m))
    print(f"Wrote {len(members)} files to {DEST}")


if __name__ == "__main__":
    main()
