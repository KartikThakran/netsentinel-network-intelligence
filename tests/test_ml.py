import numpy as np
import pytest
from netsentinel.ml import Detector, train, matrix, metrics, load_rows
from netsentinel.demo import flows
from netsentinel.schema import FEATURES


def test_model_no_identifiers_and_explanation_additivity():
    detector = Detector("artifacts/models")
    rows = list(flows(15))
    result = detector.predict(rows, explain=True)
    assert detector.metadata["features"] == FEATURES
    changed = [dict(r, src_ip="203.0.113.50", dst_port=123, label="Anything") for r in rows]
    assert [x["probability"] for x in detector.predict(changed)] == [x["probability"] for x in result]
    import xgboost as xgb

    b = detector.bundle["model"].get_booster()
    x = xgb.DMatrix(matrix(rows))
    shap = b.predict(x, pred_contribs=True)
    margin = b.predict(x, output_margin=True)
    np.testing.assert_allclose(shap.sum(axis=1), margin, atol=1e-5)
    assert all(0 <= r["risk"] <= 100 for r in result)


def test_time_split_and_unknown_detection(tmp_path):
    metadata = train(list(flows(600)), tmp_path)
    s = metadata["split"]
    assert s["train_end"] < s["validation_start"] < s["test_start"]
    assert s["embargo_seconds"] == 60
    detector = Detector(tmp_path)
    row = next(flows(1))
    row.update(duration=80000, fwd_packets=1e9, bwd_packets=1e9, fwd_bytes=1e14, bwd_bytes=1e14, packet_rate=1e10)
    assert detector.predict([row])[0]["anomaly_percentile"] >= 0.99
    assert detector.drift([row] * 100)["status"] == "shift_detected"


def test_one_class_metrics_safe():
    result = metrics(np.zeros(10), np.zeros(10), 0.5)
    assert result["roc_auc"] is None and result["pr_auc"] is None
    assert result["false_positive_rate"] == 0


def test_no_independent_evaluation_of_synthetic(monkeypatch):
    from netsentinel.cli import main

    monkeypatch.setattr("sys.argv", ["netsentinel", "evaluate"])
    with pytest.raises(SystemExit, match="CICIDS2017-trained"):
        main()


def test_research_pipeline_with_labeled_test_fixtures(tmp_path, monkeypatch):
    # Synthetic fixtures exercise the research code path; no dataset result is claimed.
    import json
    from netsentinel.ingest import ingest
    from netsentinel.cli import main
    from datetime import datetime, timezone

    lake = tmp_path / "lake"
    registry = tmp_path / "models"
    tr = list(flows(600, seed=51))
    te = list(flows(600, seed=52, start=datetime(2018, 1, 1, tzinfo=timezone.utc)))
    for name, rows in [("cicids2017", tr), ("cicids2018", te)]:
        path = tmp_path / (name + ".jsonl")
        path.write_text("\n".join(json.dumps(r) for r in rows))
        ingest(path, lake, name, "canonical", 100)
    train(load_rows(lake, "cicids2017", 600), registry, "CICIDS2017")
    result = tmp_path / "evaluation.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "netsentinel",
            "evaluate",
            "--lake",
            str(lake),
            "--models",
            str(registry),
            "--output",
            str(result),
            "--max-rows",
            "600",
        ],
    )
    main()
    report = json.loads(result.read_text())
    assert report["metrics"]["rows"] > 0 and report["dataset"] == "CSE-CIC-IDS2018"
    assert report["threshold_frozen"] == Detector(registry).bundle["threshold"]
