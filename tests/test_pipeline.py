import json
import pytest
import pyarrow as pa
import pyarrow.parquet as pq
from netsentinel.ingest import ingest, dataset_paths, records
from netsentinel.schema import normalize, Flow
from netsentinel.demo import flows


def test_resume_and_disk_dedup(tmp_path):
    rows = list(flows(35))
    path = tmp_path / "flows.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows + rows[:4] + [{"invalid": True}]))
    lake = tmp_path / "lake"
    a = ingest(path, lake, "demo", "canonical", 10)
    b = ingest(path, lake, "demo", "canonical", 10)
    assert a["accepted"] == b["accepted"] == 35
    assert a["duplicates"] == 4 and a["rejected"] == 1
    assert sum(pq.read_table(p).num_rows for p in dataset_paths(lake, "demo")) == 35
    clone = tmp_path / "copy.jsonl"
    clone.write_text(path.read_text() + "\n")
    assert ingest(clone, lake, "demo", "canonical", 10)["accepted"] == 0


def test_resume_after_write_failure(tmp_path, monkeypatch):
    rows = list(flows(35))
    path = tmp_path / "flows.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    import netsentinel.ingest as mod

    original = mod.os.replace
    calls = 0

    def failure(src, dst):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated crash before commit")
        return original(src, dst)

    monkeypatch.setattr(mod.os, "replace", failure)
    with pytest.raises(OSError):
        ingest(path, tmp_path / "lake", "demo", "canonical", 10)
    monkeypatch.setattr(mod.os, "replace", original)
    assert ingest(path, tmp_path / "lake", "demo", "canonical", 10)["accepted"] == 35


def test_cic_aliases_and_units():
    row = {
        "Timestamp": "14/02/2018 08:31:01",
        "Flow Duration": "1000000",
        "Tot Fwd Pkts": "5",
        "Tot Bwd Pkts": "3",
        "TotLen Fwd Pkts": "500",
        "TotLen Bwd Pkts": "300",
        "Dst Port": "22",
        "Label": "SSH-Bruteforce",
    }
    result = normalize(row, "cic")
    assert result["duration"] == 1 and result["packet_rate"] == 8 and result["label"] == "Brute force"
    assert result["timestamp"].startswith("2018-02-14")
    del row["Timestamp"]
    with pytest.raises(ValueError, match="Timestamp"):
        normalize(row, "cic")


def test_zeek_and_eve():
    zeek = {
        "ts": 1700000000,
        "id.orig_h": "192.0.2.1",
        "id.resp_h": "198.51.100.2",
        "id.resp_p": 80,
        "duration": 2,
        "orig_pkts": 4,
        "resp_pkts": 2,
        "orig_bytes": 400,
        "resp_bytes": 200,
    }
    z = normalize(zeek, "zeek")
    assert z["packet_rate"] == 3
    eve = {
        "event_type": "flow",
        "timestamp": "2026-01-01T00:00:02Z",
        "src_ip": "192.0.2.1",
        "dest_ip": "198.51.100.2",
        "flow": {
            "start": "2026-01-01T00:00:00Z",
            "end": "2026-01-01T00:00:02Z",
            "pkts_toserver": 4,
            "pkts_toclient": 2,
            "bytes_toserver": 400,
            "bytes_toclient": 200,
        },
    }
    assert normalize(eve, "eve")["packet_rate"] == z["packet_rate"]
    eve["event_type"] = "alert"
    with pytest.raises(ValueError):
        normalize(eve, "eve")


def test_parquet_and_zeek_tsv(tmp_path):
    path = tmp_path / "f.parquet"
    pq.write_table(pa.Table.from_pylist(list(flows(4))), path)
    assert len(list(records(path))) == 4
    log = tmp_path / "conn.log"
    log.write_text(
        "#separator \\x09\n#fields\tts\tid.orig_h\tid.resp_h\tid.resp_p\tduration\torig_pkts\tresp_pkts\torig_bytes\tresp_bytes\n1700000000\t192.0.2.1\t198.51.100.2\t80\t2\t4\t2\t400\t200\n"
    )
    assert normalize(next(records(log)), "zeek")["packet_rate"] == 3


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1])
def test_invalid_numeric_rejected(value):
    row = next(flows(1))
    row["duration"] = value
    with pytest.raises(ValueError):
        Flow.model_validate(row)


def test_resume_rejects_changed_chunk_size(tmp_path):
    path = tmp_path / "flows.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in flows(20)))
    ingest(path, tmp_path / "lake", "demo", "canonical", 10)
    with pytest.raises(ValueError, match="original source"):
        ingest(path, tmp_path / "lake", "demo", "canonical", 5)


def test_duckdb_bounded_chronological_sample(tmp_path):
    from netsentinel.ml import load_rows

    path = tmp_path / "flows.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in flows(500)))
    ingest(path, tmp_path / "lake", "demo", "canonical", 50)
    rows = load_rows(tmp_path / "lake", "demo", 200)
    assert len(rows) == 200
    assert [r["timestamp"] for r in rows] == sorted(r["timestamp"] for r in rows)


def test_csv_parquet_zeek_eve_end_to_end(tmp_path):
    import csv

    csv_path = tmp_path / "flows.csv"
    rows = list(flows(3))
    with csv_path.open("w") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    parquet = tmp_path / "next.parquet"
    pq.write_table(pa.Table.from_pylist(list(flows(2, seed=67))), parquet)
    zeek = tmp_path / "conn.log"
    zeek.write_text(
        "#fields\tts\tid.orig_h\tid.resp_h\tid.resp_p\tduration\torig_pkts\tresp_pkts\torig_bytes\tresp_bytes\n1700000000\t192.0.2.1\t198.51.100.2\t80\t2\t4\t2\t400\t200\n"
    )
    eve = tmp_path / "eve.json"
    eve.write_text(
        json.dumps(
            {
                "event_type": "flow",
                "timestamp": "2026-01-01T00:00:02Z",
                "src_ip": "192.0.2.1",
                "dest_ip": "198.51.100.2",
                "flow": {
                    "start": "2026-01-01T00:00:00Z",
                    "end": "2026-01-01T00:00:02Z",
                    "pkts_toserver": 4,
                    "pkts_toclient": 2,
                    "bytes_toserver": 400,
                    "bytes_toclient": 200,
                },
            }
        )
    )
    for path, source, count in [
        (csv_path, "canonical", 3),
        (parquet, "canonical", 2),
        (zeek, "zeek", 1),
        (eve, "eve", 1),
    ]:
        assert ingest(path, tmp_path / "lake", "sensor", source)["accepted"] == count
    saved = [row for path in dataset_paths(tmp_path / "lake", "sensor") for row in records(path)]
    assert len(saved) == 7 and sum(r["packet_rate"] == 3 for r in saved) == 2
