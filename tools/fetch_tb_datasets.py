"""Download the two public NLM TB chest X-ray datasets (Montgomery, Shenzhen).

    python tools/fetch_tb_datasets.py [--dest .cache/datasets] [--keep-trying HOURS]

Resumable, and careful about what it accepts. The NLM server sometimes
answers with an HTML error page and status 200, so a response is only
written to disk when it is the archive itself:

- the content type must be a zip or binary stream, never HTML;
- a resume must be honoured (status 206), or the partial file is left alone;
- the finished file must have the announced size and start with the zip
  signature before it is renamed from ``.part`` to ``.zip``.

With --keep-trying it waits and retries when the server is down, for up to
that many hours. Both datasets are from the U.S. National Library of
Medicine (Jaeger et al., Quant Imaging Med Surg 2014); cite them if you use
them. They are downloaded for research and are not redistributed here.
"""

from __future__ import annotations

import argparse
import socket
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://openi.nlm.nih.gov/imgs/collections/"
DATASETS = (("montgomery", "NLM-MontgomeryCXRSet.zip"), ("shenzhen", "ChinaSet_AllFiles.zip"))
MIN_BYTES = 100_000_000  # both archives are hundreds of megabytes; anything smaller is an error page
STALL_SECONDS = 90


class NotTheArchive(RuntimeError):
    """The server answered, but not with the file."""


def fetch(url: str, dest: Path) -> None:
    """One attempt: resume ``dest``'s .part file, or raise without damaging it."""
    part = dest.with_suffix(".part")
    have = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(
        url, headers={"Range": f"bytes={have}-", "User-Agent": "followthrough-dataset-fetch"}
    )
    with urllib.request.urlopen(request, timeout=STALL_SECONDS) as response:
        kind = response.headers.get("Content-Type", "")
        length = int(response.headers.get("Content-Length") or 0)
        if "zip" not in kind and "octet-stream" not in kind:
            raise NotTheArchive(f"the server sent {kind or 'an unknown type'} ({length} bytes), not the archive")
        if have and response.status != 206:
            raise NotTheArchive(f"the server ignored the resume request (status {response.status})")
        total = have + length if response.status == 206 else length
        if total < MIN_BYTES:
            raise NotTheArchive(f"the archive would be only {total} bytes")
        last = time.time()
        with part.open("ab" if response.status == 206 else "wb") as f:
            while chunk := response.read(1 << 20):
                f.write(chunk)
                if time.time() - last > 60:
                    last = time.time()
                    print(f"  {dest.name}: {f.tell() / 1e6:,.0f} of {total / 1e6:,.0f} MB", flush=True)
    size = part.stat().st_size
    if size != total:
        raise ConnectionError(f"the connection dropped at {size:,} of {total:,} bytes")
    with part.open("rb") as f:
        if f.read(2) != b"PK":
            raise NotTheArchive("the downloaded file is not a zip archive")
    part.rename(dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dest", type=Path, default=ROOT / ".cache" / "datasets")
    parser.add_argument(
        "--keep-trying", type=float, default=0, metavar="HOURS", help="retry for this long when the server is down"
    )
    args = parser.parse_args()
    socket.setdefaulttimeout(STALL_SECONDS)
    deadline = time.time() + args.keep_trying * 3600
    for folder, name in DATASETS:
        dest = args.dest / folder / f"{folder}.zip"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            print(f"already have {dest.name} ({dest.stat().st_size / 1e6:,.0f} MB)", flush=True)
            continue
        wait = 60.0
        while True:
            try:
                fetch(BASE + name, dest)
                print(f"done {dest.name} ({dest.stat().st_size / 1e6:,.0f} MB)", flush=True)
                break
            except Exception as exc:  # any failure leaves the .part file for the next attempt
                stamp = time.strftime("%H:%M")
                if time.time() + wait > deadline:
                    print(f"{stamp} {dest.name}: {exc}. Giving up; run again to resume.", flush=True)
                    return 1
                print(f"{stamp} {dest.name}: {exc}. Trying again in {wait / 60:.0f} min.", flush=True)
                time.sleep(wait)
                # A dropped connection is retried quickly; a server that is down is checked every ten minutes.
                wait = 60.0 if isinstance(exc, ConnectionError) else min(wait * 2, 600.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
