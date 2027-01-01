import argparse
import json
from pathlib import Path
import resource
import time
import numpy as np
from .demo import flows
from .ingest import ingest
from .ml import train, load_rows, Detector, metrics, matrix, feature_hash


def main():
    p = argparse.ArgumentParser(description="NetSentinel bounded research pipeline")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--output", default="artifacts/models")
    d.add_argument("--rows", type=int, default=5000)
    i = sub.add_parser("ingest")
    i.add_argument("path")
    i.add_argument("--lake", default="data/lake")
    i.add_argument("--dataset", required=True, choices=["cicids2017", "cicids2018", "sensor", "demo"])
    i.add_argument("--source", default="cic", choices=["cic", "canonical", "zeek", "eve"])
    i.add_argument("--chunk-size", type=int, default=10000)
    t = sub.add_parser("train")
    t.add_argument("--lake", default="data/lake")
    t.add_argument("--output", default="artifacts/models")
    t.add_argument("--max-rows", type=int, default=100000)
    e = sub.add_parser("evaluate")
    e.add_argument("--lake", default="data/lake")
    e.add_argument("--models", default="artifacts/models")
    e.add_argument("--max-rows", type=int, default=100000)
    e.add_argument("--output", default="artifacts/evaluation.json")
    b = sub.add_parser("benchmark")
    b.add_argument("--models", default="artifacts/models")
    b.add_argument("--rows", type=int, default=5000)
    b.add_argument("--output", default="artifacts/benchmark.json")
    args = p.parse_args()
    if hasattr(args, "max_rows") and not 200 <= args.max_rows <= 500000:
        p.error("--max-rows must be between 200 and 500000")
    if hasattr(args, "rows") and not 200 <= args.rows <= 100000:
        p.error("--rows must be between 200 and 100000")
    if args.command == "demo":
        result = train(list(flows(args.rows)), args.output)
    elif args.command == "ingest":
        result = ingest(args.path, args.lake, args.dataset, args.source, args.chunk_size)
    elif args.command == "train":
        result = train(load_rows(args.lake, "cicids2017", min(args.max_rows, 500000)), args.output, "CICIDS2017")
    elif args.command == "evaluate":
        detector = Detector(args.models)
        if detector.metadata["provenance"] != "CICIDS2017":
            raise SystemExit(
                "Independent evaluation requires a CICIDS2017-trained model. A synthetic model is not a substitute."
            )
        rows = load_rows(args.lake, "cicids2018", min(args.max_rows, 500000))
        loaded = len(rows)
        rows = [
            r for r in rows if r["label"] != "Unknown" and feature_hash(r) not in detector.bundle["development_hashes"]
        ]
        if not rows:
            raise SystemExit("No labeled independent rows after overlap exclusion")
        y = np.array([r["label"] != "Benign" for r in rows])
        started = time.perf_counter()
        p = detector.bundle["model"].predict_proba(matrix(rows))[:, 1]
        latency = (time.perf_counter() - started) * 1000 / len(rows)
        predictions = detector.predict(rows)
        from sklearn.metrics import classification_report

        result = {
            "dataset": "CSE-CIC-IDS2018",
            "model_version": detector.metadata["version"],
            "threshold_frozen": detector.bundle["threshold"],
            "metrics": metrics(y, p, detector.bundle["threshold"]),
            "classification": classification_report(
                [r["label"] for r in rows], [r["category"] for r in predictions], output_dict=True, zero_division=0
            ),
            "excluded_overlap_or_unknown": loaded - len(rows),
            "sampling": "deterministic feature-hash sample capped before overlap exclusion",
            "batch_inference_ms_per_flow": latency,
        }
        Path(args.output).write_text(json.dumps(result, indent=2))
    else:
        detector = Detector(args.models)
        rows = list(flows(min(args.rows, 100000)))
        detector.predict(rows[:100])
        latencies = []
        start = time.perf_counter()
        for offset in range(0, len(rows), 100):
            tick = time.perf_counter()
            detector.predict(rows[offset : offset + 100])
            latencies.append((time.perf_counter() - tick) * 1000)
        elapsed = time.perf_counter() - start
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        import sys

        result = {
            "provenance": "synthetic benchmark, not captured traffic",
            "rows": len(rows),
            "seconds": elapsed,
            "flows_per_second": len(rows) / elapsed,
            "batch_size": 100,
            "batch_p50_ms": float(np.percentile(latencies, 50)),
            "batch_p95_ms": float(np.percentile(latencies, 95)),
            "peak_rss_mb": rss / (1024**2 if sys.platform == "darwin" else 1024),
            "platform": sys.platform,
        }
        Path(args.output).write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
