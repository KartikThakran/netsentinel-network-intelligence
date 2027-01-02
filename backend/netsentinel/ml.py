"""Time-ordered, bounded training; independent evaluation; native TreeSHAP."""

import json
import os
from pathlib import Path
import time
from datetime import datetime, timezone
import hashlib
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    confusion_matrix,
    classification_report,
)
from xgboost import XGBClassifier, DMatrix
from .schema import FEATURES


def matrix(rows):
    return np.log1p(np.array([[r[f] for f in FEATURES] for r in rows], dtype=np.float64))


def feature_hash(row):
    return hashlib.sha256(np.array([row[f] for f in FEATURES], dtype="<f8").tobytes()).hexdigest()


def metrics(y, p, threshold):
    pred = p >= threshold
    cm = confusion_matrix(y, pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    both = len(np.unique(y)) == 2
    return dict(
        precision=float(precision_score(y, pred, zero_division=0)),
        recall=float(recall_score(y, pred, zero_division=0)),
        f1=float(f1_score(y, pred, zero_division=0)),
        roc_auc=float(roc_auc_score(y, p)) if both else None,
        pr_auc=float(average_precision_score(y, p)) if both else None,
        false_positive_rate=float(fp / max(tn + fp, 1)),
        confusion_matrix=cm.tolist(),
        rows=len(y),
    )


def load_rows(root, dataset, limit=100000):
    import duckdb
    from .ingest import dataset_paths

    paths = dataset_paths(root, dataset)
    if not paths:
        raise ValueError("No ingested records")
    con = duckdb.connect()
    con.execute("SET memory_limit='512MB'")
    con.execute("SET threads=2")
    # Deterministic hash sample keeps coverage across the whole dataset; final order is chronological.
    # Dedup feature vectors before splitting prevents identical vectors spanning partitions.
    cols = ",".join(FEATURES)
    query = f"""SELECT * FROM (SELECT * FROM read_parquet(?) QUALIFY row_number() OVER (PARTITION BY {cols} ORDER BY timestamp)=1) ORDER BY hash({cols}) LIMIT ?"""
    reader = con.execute(query, [paths, limit]).to_arrow_reader(10000)
    rows = []
    for batch in reader:
        rows.extend(batch.to_pylist())
    con.close()
    return sorted(rows, key=lambda x: x["timestamp"])


def train(rows, out, provenance="synthetic-demo"):
    unique = {}
    for row in sorted(rows, key=lambda r: r["timestamp"]):
        if row["label"] != "Unknown":
            unique.setdefault(feature_hash(row), row)
    rows = list(unique.values())
    if len(rows) < 200:
        raise ValueError("At least 200 unique flows required")
    rows = sorted(rows, key=lambda x: x["timestamp"])
    a, b = int(len(rows) * 0.6), int(len(rows) * 0.8)
    # A 60-second embargo reduces correlation at time boundaries.
    t1, t2 = rows[a]["timestamp"], rows[b]["timestamp"]

    def dt(x):
        return datetime.fromisoformat(x).timestamp()

    tr = [r for r in rows[:a] if dt(r["timestamp"]) < dt(t1) - 60]
    va = [r for r in rows[a:b] if dt(r["timestamp"]) < dt(t2) - 60]
    te = rows[b:]
    x, y = matrix(tr), np.array([r["label"] != "Benign" for r in tr], dtype=int)
    if len(np.unique(y)) < 2:
        raise ValueError("Time-aware training partition needs benign and attack examples; ingest more days")
    if len(va) < 20 or len(te) < 20:
        raise ValueError("Insufficient validation/test records after embargo")
    model = XGBClassifier(
        n_estimators=100,
        max_depth=4,
        learning_rate=0.08,
        n_jobs=2,
        random_state=42,
        tree_method="hist",
        eval_metric="logloss",
    )
    model.fit(x, y)
    iso = IsolationForest(n_estimators=80, max_samples=min(2048, int(sum(y == 0))), random_state=42, n_jobs=2).fit(
        x[y == 0]
    )
    ref = np.sort(-iso.score_samples(x[y == 0]))
    classes = sorted({r["label"] for r in tr})
    multi = XGBClassifier(n_estimators=80, max_depth=4, n_jobs=2, random_state=42, tree_method="hist")
    multi.fit(x, np.array([classes.index(r["label"]) for r in tr]))
    vp = model.predict_proba(matrix(va))[:, 1]
    vy = np.array([r["label"] != "Benign" for r in va])
    candidates = np.unique(np.concatenate(([0.5], np.quantile(vp, np.linspace(0, 1, 101)))))
    eligible = [(metrics(vy, vp, float(t)), float(t)) for t in candidates]
    compliant = [item for item in eligible if item[0]["false_positive_rate"] <= 0.01]
    best, threshold = max(compliant or eligible, key=lambda item: item[0]["f1"])
    start = time.perf_counter()
    tp = model.predict_proba(matrix(te))[:, 1]
    latency = (time.perf_counter() - start) * 1000 / len(te)
    report = metrics(np.array([r["label"] != "Benign" for r in te]), tp, threshold)
    report["batch_inference_ms_per_flow"] = latency
    report["classification"] = classification_report(
        [r["label"] for r in te], [classes[i] for i in multi.predict(matrix(te))], output_dict=True, zero_division=0
    )
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    edges = [np.unique(np.quantile(x[:, i], np.linspace(0, 1, 11))).tolist() for i in range(x.shape[1])]
    baseline = [np.histogram(x[:, i], bins=[-np.inf] + e[1:-1] + [np.inf])[0].tolist() for i, e in enumerate(edges)]
    bundle = dict(
        model=model,
        iso=iso,
        ref=ref,
        multi=multi,
        classes=classes,
        threshold=threshold,
        edges=edges,
        baseline=baseline,
        development_hashes=set(unique),
    )
    anomaly_percentile = np.searchsorted(ref, -iso.score_samples(matrix(te))) / len(ref)
    hybrid_flags = (tp >= threshold) | (anomaly_percentile >= 0.99)
    hybrid_report = metrics(np.array([r["label"] != "Benign" for r in te]), hybrid_flags.astype(float), 0.5)
    hybrid_report.pop("roc_auc")
    hybrid_report.pop("pr_auc")
    hybrid_report["note"] = (
        "Binary OR fusion at frozen supervised threshold and 99th anomaly percentile; temporal adjustment affects ranking only."
    )
    metadata = dict(
        version=version,
        provenance=provenance,
        features=FEATURES,
        threshold=threshold,
        validation=best,
        test=report,
        test_hybrid=hybrid_report,
        metric_scope="test reports supervised classifier; test_hybrid reports combined detection flags",
        validation_fpr_target=0.01,
        validation_fpr_target_met=best["false_positive_rate"] <= 0.01,
        training_data_sha256=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        split={
            "train": len(tr),
            "validation": len(va),
            "test": len(te),
            "embargo_seconds": 60,
            "train_end": tr[-1]["timestamp"],
            "validation_start": va[0]["timestamp"],
            "test_start": te[0]["timestamp"],
        },
        feature_importance=dict(zip(FEATURES, map(float, model.feature_importances_))),
        independent_evaluation=None,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    target = Path(out) / version
    target.mkdir(parents=True)
    joblib.dump(bundle, target / "bundle.joblib")
    metadata["artifact_sha256"] = hashlib.sha256((target / "bundle.joblib").read_bytes()).hexdigest()
    (target / "metadata.json").write_text(json.dumps(metadata, indent=2))
    pointer = Path(out) / "current.json.tmp"
    pointer.write_text(json.dumps({"version": version}))
    os.replace(pointer, Path(out) / "current.json")
    if os.getenv("MLFLOW_TRACKING_URI"):
        import mlflow

        mlflow.set_experiment("NetSentinel")
        with mlflow.start_run(run_name=version):
            mlflow.log_params({"provenance": provenance, "threshold": threshold, "embargo_seconds": 60})
            mlflow.log_metrics({k: v for k, v in report.items() if isinstance(v, (int, float))})
            mlflow.log_artifacts(str(target), artifact_path="model")
    return metadata


class Detector:
    def __init__(self, root, version=None):
        root = Path(root)
        version = version or json.loads((root / "current.json").read_text())["version"]
        import re

        if not re.fullmatch(r"[0-9]{8}T[0-9]+Z", version):
            raise ValueError("Invalid registry version")
        target = root / version
        self.metadata = json.loads((target / "metadata.json").read_text())
        if hashlib.sha256((target / "bundle.joblib").read_bytes()).hexdigest() != self.metadata["artifact_sha256"]:
            raise ValueError("Model integrity check failed")
        self.bundle = joblib.load(target / "bundle.joblib")  # Trusted local artifacts only, never uploaded pickle.

    def predict(self, rows, explain=False):
        start = time.perf_counter()
        x = matrix(rows)
        b = self.bundle
        p = b["model"].predict_proba(x)[:, 1]
        raw = -b["iso"].score_samples(x)
        anomaly = np.searchsorted(b["ref"], raw) / len(b["ref"])
        labels = b["multi"].predict(x)
        contributions = b["model"].get_booster().predict(DMatrix(x), pred_contribs=True) if explain else None
        result = []
        for i, row in enumerate(rows):
            supervised = p[i] >= b["threshold"]
            unusual = anomaly[i] >= 0.99
            risk = float(np.clip(75 * p[i] + 25 * max(0, (anomaly[i] - 0.9) / 0.1), 0, 100))
            label = b["classes"][labels[i]] if supervised else ("Unseen anomaly" if unusual else "Benign")
            if supervised and label == "Benign":
                label = "Suspicious activity"
            result.append(
                dict(
                    probability=float(p[i]),
                    anomaly_percentile=float(anomaly[i]),
                    risk=round(risk, 1),
                    category=label,
                    flagged=bool(supervised or unusual),
                    severity="critical" if risk >= 85 else "high" if risk >= 65 else "medium" if risk >= 35 else "low",
                    model_version=self.metadata["version"],
                    explanation=[
                        {"feature": f, "contribution": float(contributions[i, j]), "value": row[f]}
                        for j, f in enumerate(FEATURES)
                    ]
                    if explain
                    else [],
                )
            )
        elapsed = (time.perf_counter() - start) * 1000
        for item in result:
            item["batch_ms_per_flow"] = elapsed / len(rows)
        return result

    def drift(self, rows):
        if len(rows) < 50:
            return {"status": "insufficient_data", "rows": len(rows), "features": []}
        x = matrix(rows)
        details = []
        for i, f in enumerate(FEATURES):
            bins = [-np.inf] + self.bundle["edges"][i][1:-1] + [np.inf]
            actual = np.histogram(x[:, i], bins=bins)[0] + 0.5
            expected = np.array(self.bundle["baseline"][i]) + 0.5
            a, e = actual / actual.sum(), expected / expected.sum()
            psi = float(np.sum((a - e) * np.log(a / e)))
            details.append({"feature": f, "psi": psi})
        return {
            "status": "shift_detected" if max(d["psi"] for d in details) > 0.2 else "stable",
            "rows": len(rows),
            "features": details,
            "note": "PSI measures feature shift, not confirmed performance degradation.",
        }
