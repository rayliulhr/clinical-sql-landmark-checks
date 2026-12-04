"""Download the MIMIC-IV demo hosp files used by this project.

The files are the open demo (PhysioNet, ODbL), not the credentialed MIMIC-IV
extract. Checksums are the SHA-256 lines from
https://physionet.org/files/mimic-iv-demo/2.2/SHA256SUMS.txt
"""

import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://physionet.org/files/mimic-iv-demo/2.2/"
USER_AGENT = "clinical-sql-landmark-checks/1.0 (educational; PhysioNet ODbL demo)"

FILES = {
    "hosp/patients.csv.gz": "59dcc6cd8450ddf03ad32cc7d76e41caa4c9633541715987f590c74835cf6fae",
    "hosp/admissions.csv.gz": "910b9f160ffdf1e08ea673585393f347c773ccc87d66875c627584a903ae8493",
    "hosp/d_labitems.csv.gz": "72ea5f020469fd24543bd98ab3bd0a4f645a5a4b7802d9d52af20d736f9d76db",
    "hosp/labevents.csv.gz": "d51a4cf1ea63245abe7d544b0d50a928e9ee2ec5eb9a5ce85500aed0bd6c6dfc",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_demo(dest_root: Path) -> None:
    """Save the four gzip files under dest_root, skipping any that already match."""
    for relative, expected in FILES.items():
        dest = dest_root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and sha256(dest) == expected:
            print(f"already present {relative}")
            continue
        url = BASE_URL + relative
        partial = dest.with_suffix(dest.suffix + ".partial")
        print(f"download {url}")
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
                while True:
                    chunk = response.read(1 << 16)
                    if not chunk:
                        break
                    out.write(chunk)
        except urllib.error.URLError as exc:
            partial.unlink(missing_ok=True)
            raise SystemExit(f"Could not download {url}: {exc}") from exc
        got = sha256(partial)
        if got != expected:
            partial.unlink(missing_ok=True)
            raise SystemExit(f"Checksum mismatch for {relative}: {got}")
        partial.replace(dest)
        print(f"saved {relative}")


def main() -> None:
    root = Path(__file__).resolve().parent
    download_demo(root / "data" / "raw")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            print(exc, file=sys.stderr)
        raise
