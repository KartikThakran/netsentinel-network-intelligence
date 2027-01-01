# Detection and evaluation methodology

## Leakage controls

The research loader scans only the requested dataset's committed Parquet paths. It removes repeated feature vectors before splitting (retaining the earliest observation), then selects a deterministic hash-based bounded sample and sorts by event time. Training uses the first 60%, validation the next 20%, and internal testing the final 20%. Observations within 60 seconds before the next partition are embargoed. This is chronological evaluation, not random stratification. Attacks absent from the earliest period cannot be learned by the classifier; the anomaly detector is intended to help surface them, without any guarantee of detection.

No IP address, label, timestamp, port, source-file identifier or dataset name enters the feature matrix. Features are transformed with `log1p`, which has no learned state. XGBoost and the multiclass model fit only the training partition. Isolation Forest fits only benign training flows; its empirical anomaly reference also comes only from those flows. Candidate supervised thresholds are evaluated on validation data, targeting an empirical false-positive rate of at most 1%; metadata records whether that target was achieved. Test observations never determine the threshold.

For independent evaluation, train on CICIDS2017 and ingest CSE-CIC-IDS2018 separately. The CLI checks model provenance, freezes thresholds, excludes exact feature-vector overlap with all 2017 development partitions, and reports the number excluded. It never trains or recalibrates on 2018. Deterministic bounded sampling and overlap removal alter the population; reports must describe the retained subset, not imply a score over the full benchmark.

## Model and metrics

- Binary XGBoost: 100 estimators, depth 4, learning rate 0.08, histogram trees, fixed random seed 42, two CPU threads.
- Multiclass XGBoost: 80 estimators, depth 4. The learned taxonomy contains only classes observed in training. A binary-positive/multiclass-benign disagreement is labeled “Suspicious activity.”
- Isolation Forest: 80 trees, at most 2,048 benign samples per tree. The 99th percentile of the training benign anomaly score flags an unusual flow. “Unseen anomaly” means a score outside that reference; it is not proof of a novel attack.
- Supervised reports include precision, recall, F1, ROC-AUC, PR-AUC, false-positive rate, binary confusion matrix, per-class performance and batch inference latency. AUC is null when the evaluated target has only one class.
- `test_hybrid` separately reports combined supervised-or-anomaly flags. The dashboard's main scorecards show the supervised `test` report, so these values must not be described as hybrid detection accuracy.
- Native XGBoost TreeSHAP is computed with `pred_contribs=True`. Contributions add to the binary raw margin (log-odds), including the hidden bias term; a unit test checks additivity. The UI displays feature terms, not the bias. They explain the supervised component, not Isolation Forest or the temporal adjustment, and do not establish causality.
- The registry supports side-by-side version comparison. “Adaptive risk” here is a documented bounded ranking formula that incorporates current source activity; it is not an online-learned or probability-calibrated risk model.

## Drift

Training feature quantiles define fixed histogram bins in log space. Population Stability Index compares the latest 1,000 observed flows against training frequencies with pseudocount smoothing. PSI > 0.20 flags a distribution shift; fewer than 50 flows reports insufficient data. This is a **covariate shift monitor**, not proof of a change in the conditional label distribution. Confirm concept drift with fresh trustworthy labels and reevaluation. No automatic retraining or promotion occurs.

## Validity limits

Synthetic labels were generated from deliberate parameter patterns and are easy to learn. Strong synthetic scores are expected and provide **no evidence** of real-world intrusion-detection effectiveness. Six shared features favor reproducibility over benchmark leaderboard performance. CIC datasets are historical lab captures with labeling artifacts, class imbalance, repeated flows and shifting schemas; use them as research benchmarks, not proof of current attack coverage. Host grouping, additional temporal holdouts, calibration curves, uncertainty intervals and independently labeled live validation are future research requirements.

MLflow integration is opt-in via `pip install '.[tracking]'` and `MLFLOW_TRACKING_URI`. It logs parameters, measured metrics and trusted model artifacts. The local filesystem registry is the default and does not require an always-on MLflow service. MLflow remote tracking is not part of the tested Docker demonstration.
