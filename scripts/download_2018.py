"""Resume the official AWS CSV without credentials; verify before final rename."""

import argparse
import hashlib
import json
from pathlib import Path
import httpx

URL = "https://cse-cic-ids2018.s3.amazonaws.com/Processed%20Traffic%20Data%20for%20ML%20Algorithms/Wednesday-14-02-2018_TrafficForML_CICFlowMeter.csv"
p = argparse.ArgumentParser()
p.add_argument("--output", default="data/raw/Wednesday-14-02-2018.csv")
args = p.parse_args()
target = Path(args.output)
target.parent.mkdir(parents=True, exist_ok=True)
partial = target.with_suffix(target.suffix + ".part")
with httpx.Client(timeout=60, follow_redirects=True) as client:
    head = client.head(URL)
    head.raise_for_status()
    expected = int(head.headers["content-length"])
    offset = partial.stat().st_size if partial.exists() else 0
    if target.exists():
        raise SystemExit("Target already exists; preserve it and choose another output")
    headers = {"Range": f"bytes={offset}-", "If-Range": head.headers["etag"]} if offset else {}
    if offset < expected:
        with client.stream("GET", URL, headers=headers) as response:
            response.raise_for_status()
            if offset and (
                response.status_code != 206
                or not response.headers.get("content-range", "").startswith(f"bytes {offset}-")
            ):
                raise SystemExit("Server did not honor resume. Partial file preserved.")
            if "text/csv" not in response.headers.get("content-type", ""):
                raise SystemExit("Unexpected content type")
            with partial.open("ab" if offset else "wb") as f:
                for chunk in response.iter_bytes(1024 * 1024):
                    f.write(chunk)
    if partial.stat().st_size != expected:
        raise SystemExit("Length mismatch; partial file preserved")
    digest = hashlib.file_digest(partial.open("rb"), "sha256").hexdigest()
    partial.rename(target)
    target.with_suffix(".provenance.json").write_text(
        json.dumps(
            {
                "url": URL,
                "etag": head.headers["etag"],
                "bytes": expected,
                "sha256": digest,
                "scope": "complete Wednesday 14 February CSV; not the full dataset",
                "citation": "https://www.unb.ca/cic/datasets/ids-2018.html",
            },
            indent=2,
        )
    )
    print(f"Verified {expected} bytes: {target}")
