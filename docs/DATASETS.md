# Sources, licenses and ingestion contract

Reviewed from official sources on 2027-01-01:

| Dataset | Official source | Intended use | Current acquisition status |
| --- | --- | --- | --- |
| CICIDS2017 | https://www.unb.ca/cic/datasets/ids-2017.html | Initial training, validation and chronological internal test | Download leads to https://cicresearch.ca/CICDataset/CIC-IDS-2017/ registration; no form submitted and no unverified mirror substituted |
| CSE-CIC-IDS2018 | https://www.unb.ca/cic/datasets/ids-2018.html and https://registry.opendata.aws/cse-cic-ids2018/ | Independent evaluation with a frozen 2017 model | Official S3 endpoint verified; non-random prefix ingested for adapter validation only; complete Wednesday download remains resumable locally |

CICIDS2017 was captured over July 3–7, 2017; Monday contains benign traffic and attacks occur on later days. Its official page makes the research data available and asks users to cite the associated paper. It is **not** licensed under this repository's MIT license. The 2018 page permits redistribution and mirroring with attribution and a link to the dataset; the AWS registry lists the `cse-cic-ids2018` bucket in `ca-central-1`. No Kaggle or UNSW-NB15 mirror is included because third-party provenance/licensing was not independently established.

Required dataset citation: Iman Sharafaldin, Arash Habibi Lashkari and Ali A. Ghorbani, “Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization,” ICISSP, 2018. For 2018 also cite https://registry.opendata.aws/cse-cic-ids2018/ and the UNB dataset page.

## Units and schema

| Canonical field | CIC 2017 / 2018 aliases | Zeek | Suricata EVE flow |
| --- | --- | --- | --- |
| `duration` (seconds) | `Flow Duration` in microseconds, divided by 1e6 | `duration` seconds | `flow.end - flow.start` |
| `fwd_packets` | `Total Fwd Packets` / `Tot Fwd Pkts` | `orig_pkts` | `pkts_toserver` |
| `bwd_packets` | `Total Backward Packets` / `Tot Bwd Pkts` | `resp_pkts` | `pkts_toclient` |
| `fwd_bytes` | `Total Length of Fwd Packets` / `TotLen Fwd Pkts` | `orig_bytes` | `bytes_toserver` |
| `bwd_bytes` | `Total Length of Bwd Packets` / `TotLen Bwd Pkts` | `resp_bytes` | `bytes_toclient` |
| `packet_rate` | Recomputed total packets / max(duration, 1e-6) | Same | Same |

Rates are recomputed consistently rather than trusting stored infinity values. Negative/non-finite/out-of-range canonical values are rejected. Source schemas and feature extraction semantics differ: Zeek byte counts and CICFlowMeter lengths are not guaranteed physically identical. Treat cross-sensor scores as experimental until separately calibrated.

Identifiers, destination port and timestamps are retained for investigation but excluded from learning. Missing CIC identifiers use reserved documentation addresses (`192.0.2.1`, `198.51.100.1`) and are **not recovered host identities**. Source timestamps without timezone offsets are interpreted as UTC for a consistent ordering convention; the original capture timezone is not established, so cross-source wall-clock correlations require operator verification.

The timestamp-free CIC MachineLearningCSV files cannot support a credible chronological split. Use the official GeneratedLabelledFlows with timestamps. Timestamp formats are day-first; ambiguous month/day files must be normalized explicitly before ingestion. Label aliases map to a shared taxonomy; unknown labels are excluded from training/evaluation.

## Storage and resumption

Each source receives a SHA-256 identifier. SQLite stores parser/chunk configuration, committed chunks, rejection counts and source-row fingerprints. The fingerprint covers the complete source record, preserving distinctions outside the six modeled features. Parquet contains normalized fields plus `source_row_hash`; dataset identity comes from Hive-style partition directories. Do not glob orphan Parquet files after a crash: consume `dataset_paths()` or the CLI, which reads the manifest.

Rerunning the same command skips committed chunks. Input still must be hashed and scanned to reach outstanding chunks; resumable does not mean constant-time restart. Retain source files unchanged. For huge files, storage requires the input plus compressed lake, SQLite ledger and DuckDB spill space.

Zeek TSV `conn.log` and JSON are supported by the CLI. The small web upload accepts Zeek JSON, CIC CSV, canonical CSV/JSONL and EVE flow JSON. EVE alert-only records do not contain a complete flow feature vector and are rejected. PCAP-to-Zeek requires a separately installed Zeek extractor and was not exercised against a real PCAP in this build.
