"""Bounded batches, disk-backed deduplication and crash-resumable manifests."""

import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import pyarrow.parquet as pq
import polars as pl
from .schema import normalize, fingerprint


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def records(path):
    path = Path(path)
    if path.suffix == ".parquet":
        for batch in pq.ParquetFile(path).iter_batches(batch_size=10000):
            yield from batch.to_pylist()
    elif path.suffix in (".json", ".jsonl", ".ndjson"):
        with path.open() as f:
            for line in f:
                if line.strip():
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        yield {"_invalid": True}
    else:
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as f:
            first = f.readline()
            f.seek(0)
            if first.startswith("#"):
                fields = None
                for line in f:
                    if line.startswith("#fields"):
                        fields = line.rstrip().split("\t")[1:]
                    elif not line.startswith("#") and fields:
                        yield dict(zip(fields, line.rstrip().split("\t")))
            else:
                yield from csv.DictReader(f)


def ingest(path, root, dataset, source="cic", chunk_size=10000):
    if dataset not in ("cicids2017", "cicids2018", "demo", "sensor"):
        raise ValueError("Unsupported dataset")
    if not 1 <= chunk_size <= 100000:
        raise ValueError("Invalid chunk size")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    identity = file_hash(path)
    con = sqlite3.connect(root / "manifest.sqlite", timeout=60)
    con.executescript("""PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS seen (dataset TEXT, hash TEXT, PRIMARY KEY(dataset,hash));
    CREATE TABLE IF NOT EXISTS chunks (source TEXT,dataset TEXT,idx INTEGER,path TEXT,accepted INTEGER,rejected INTEGER,duplicates INTEGER, PRIMARY KEY(source,dataset,idx));
    CREATE TABLE IF NOT EXISTS sources (source TEXT,dataset TEXT,format TEXT,chunk_size INTEGER,PRIMARY KEY(source,dataset));""")
    config = con.execute(
        "SELECT format,chunk_size FROM sources WHERE source=? AND dataset=?", (identity, dataset)
    ).fetchone()
    if config and config != (source, chunk_size):
        con.close()
        raise ValueError("Resume requires the original source format and chunk size")
    con.execute("INSERT OR IGNORE INTO sources VALUES (?,?,?,?)", (identity, dataset, source, chunk_size))
    con.commit()
    start = time.perf_counter()
    buffer = []
    idx = 0

    def flush(rows, index):
        if con.execute(
            "SELECT 1 FROM chunks WHERE source=? AND dataset=? AND idx=?", (identity, dataset, index)
        ).fetchone():
            return
        clean = []
        rejected = duplicate = 0
        con.execute("BEGIN IMMEDIATE")
        try:
            if con.execute(
                "SELECT 1 FROM chunks WHERE source=? AND dataset=? AND idx=?", (identity, dataset, index)
            ).fetchone():
                con.rollback()
                return
            for row in rows:
                try:
                    normalized = normalize(row, source)
                except (ValueError, TypeError, KeyError, OverflowError, OSError):
                    rejected += 1
                    continue
                # Deduplicate complete source records, not the six-feature projection:
                # different flows can share those six values and must remain distinct.
                row_hash = fingerprint({str(k).strip(): str(v).strip() for k, v in row.items()})
                inserted = con.execute("INSERT OR IGNORE INTO seen VALUES (?,?)", (dataset, row_hash)).rowcount
                if not inserted:
                    duplicate += 1
                    continue
                normalized["source_row_hash"] = row_hash
                clean.append(normalized)
            target = root / f"dataset={dataset}" / f"{identity}-{index:06}.parquet"
            target.parent.mkdir(exist_ok=True)
            if clean:
                # Polars enforces a consistent column schema before Arrow/Parquet serialization.
                table = pl.DataFrame(clean).to_arrow()
                pq.write_table(table, str(target) + ".tmp", compression="zstd")
                os.replace(str(target) + ".tmp", target)
            con.execute(
                "INSERT INTO chunks VALUES (?,?,?,?,?,?,?)",
                (identity, dataset, index, str(target.resolve()) if clean else "", len(clean), rejected, duplicate),
            )
            con.commit()
        except BaseException:
            con.rollback()
            raise

    for row in records(path):
        buffer.append(row)
        if len(buffer) >= chunk_size:
            flush(buffer, idx)
            buffer = []
            idx += 1
    if buffer:
        flush(buffer, idx)
    totals = con.execute(
        "SELECT coalesce(sum(accepted),0),coalesce(sum(rejected),0),coalesce(sum(duplicates),0) FROM chunks WHERE source=? AND dataset=?",
        (identity, dataset),
    ).fetchone()
    con.close()
    return dict(
        source_sha256=identity,
        dataset=dataset,
        accepted=totals[0],
        rejected=totals[1],
        duplicates=totals[2],
        seconds=round(time.perf_counter() - start, 3),
    )


def dataset_paths(root, dataset):
    with sqlite3.connect(Path(root) / "manifest.sqlite") as con:
        return [
            x[0]
            for x in con.execute(
                "SELECT path FROM chunks WHERE dataset=? AND path != ? ORDER BY source,idx", (dataset, "")
            )
        ]
