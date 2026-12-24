# TRACEWISE 3.0 – Phase 4 Evaluation & Ablation Results

**Evaluation Dataset:** `data/twin/datasets_expanded/evaluation.json` ($N = 160$)  
**Model Artifact:** `artifacts/twin_v2/twin_fingerprint_model_v2.json`  
**Output Artifact:** `artifacts/diagnosis/phase4_evaluation_report.json`  

## 1. Ablation Comparison

| Method | Prior | Top-1 Acc | Top-3 Acc | Log Loss | Brier Score | ECE |
|---|---|---|---|---|---|---|
| Phase 3 Nearest-Fingerprint | — | `0.7937` | — | — | — | — |
| Marginal-Independent Bayes | Uniform | `0.7875` | `0.9313` | `1.0761` | `0.2763` | `0.1119` |
| **Covariance-Gaussian Bayes** | **Uniform** | **`0.7937`** (`[0.7245, 0.8492]`) | **`0.9313`** | **`1.0192`** | **`0.2660`** | **`0.0969`** |
| Covariance-Gaussian Bayes | Operational | **`0.8187`** | `0.9250` | `1.0911` | `0.2711` | `0.1000` |

## 2. Discrimination & Robustness (Covariance-Gaussian Uniform)

- **Normal vs. Fault:** `normal_specificity = 0.7000`, `fault_sensitivity = 1.0000`.
- **Single vs. Pair Mode Accuracy:** `0.8933`.
- **Missing Telemetry Robustness:**
  - 10% dropped signals: Top-1 `0.7812`, Top-3 `0.9125`, Log Loss `1.2103`.
  - 25% dropped signals: Top-1 `0.7875`, Top-3 `0.9437`, Log Loss `1.0935`.

## 3. Calibration Diagnostics

- In the `[0.9, 1.0]` confidence bin ($n = 117$), mean confidence is `0.9965` and empirical accuracy is `0.9487` (~5.1% error rate).
- In the `[0.4, 0.5]` bin ($n = 18$), mean confidence is `0.4497` and empirical accuracy is `0.2222`, indicating moderate overconfidence (`ECE = 0.0969`) that motivates Phase 5 conformal abstention.
