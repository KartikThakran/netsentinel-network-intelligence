"""Run a bounded ingestion benchmark against deterministic synthetic flows."""

import json
import resource
import sys
import tempfile
import time
from pathlib import Path
from netsentinel.demo import flows
from netsentinel.ingest import ingest

with tempfile.TemporaryDirectory(prefix="netsentinel-benchmark-") as directory:
    root = Path(directory)
    source = root / "flows.jsonl"
    rows = 100000
    with source.open("w") as f:
        for row in flows(rows):
            f.write(json.dumps(row) + "\n")
    start = time.perf_counter()
    result = ingest(source, root / "lake", "demo", "canonical", 10000)
    elapsed = time.perf_counter() - start
    result.update(
        provenance="synthetic generated flows; disk hashing + validation + deduplication + Parquet writes",
        input_rows=rows,
        flows_per_second=rows / elapsed,
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024**2 if sys.platform == "darwin" else 1024),
        chunk_size=10000,
        platform=sys.platform,
    )
    Path("artifacts/ingestion-benchmark.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
