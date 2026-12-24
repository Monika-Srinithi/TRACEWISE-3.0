# TRACEWISE 3.0 – Phase 3 Statistical Validation & Covariance Audit

## 1. Audit of Original Baseline Statistical Model (`twin_fingerprint_model.json`)

- **Class Distribution Estimation:** Each hypothesis $H$ is modeled as a multivariate Gaussian in standardized 10-dimensional feature space ($z_j = (x_j - \mu_{\text{normal}, j}) / s_{\text{normal}, j}$), plus Laplace-smoothed categorical label distributions $P(\text{label} \mid H)$.
- **Covariance Estimation & Conditioning:**
  - Sample covariance $S_H$ is computed with `ddof=1` and regularized via $\Sigma_H = (1 - \lambda) S_H + \lambda \operatorname{diag}(S_H) + 0.50 I$ ($\lambda = 0.70$).
  - Minimum eigenvalue is strictly bounded below by `0.50` across all 16 classes (`per_hypothesis_min_eigenvalue = 0.5`).
  - **Low-Sample Limitation (`n = 3` per class):** With $n = 3$ and $d = 10$ ($n/d = 0.30 < 1$), $S_H$ has rank $\le 2$. Mean condition number was **729.18** (max **3889.98** for `PAIR::broker_backlog+producer_slowdown`).
- **Missing Features & Fit Normalization:**
  - Inference (`inference.py`) marginalizes over observed features only (`cov_sub = cov_full[np.ix_(obs_indices, obs_indices)]`) without fabricating missing values.
  - Fit score is normalized as $\exp(-D_M^2 / (2 d_{\text{obs}})) \in (0, 1]$.
- **Leakage Audit:** `train_fingerprint_model` rejects `split != "train"` and `evaluate_fingerprint_model` rejects `split != "evaluation"`.

## 2. Calibration-Split Shrinkage Selection (No Evaluation Leakage)

Evaluated shrinkage $\lambda \in \{0.25, 0.50, 0.70, 0.85, 0.95\}$ on the independent **80-run expanded calibration split** (trained on the 160-run expanded train split):

| Shrinkage ($\lambda$) | Calibration Match Rate | Calibration Mean True Fit |
|---|---|---|
| `0.25` | `0.6875` | `0.5981` |
| `0.50` | `0.6875` | `0.6115` |
| `0.70` | `0.6875` | **`0.6120`** (selected) |
| `0.85` | `0.6875` | `0.6069` |
| `0.95` | `0.6875` | `0.6002` |

`cov_shrinkage = 0.70` achieved the highest calibration mean true fit (`0.6120`) without touching the evaluation split.

## 3. Generalization Comparison on Untouched 160-Run Evaluation Set

| Model | Train Runs | Overall Match Rate (16 classes) | Normal Fit (Normal vs Fault) | Single vs Pair Separability |
|---|---|---|---|---|
| **Original Baseline (`twin_fingerprint_model.json`)** | 48 (3/class) | `0.5750` | `0.3316` vs `0.0009` | `0.8333` |
| **Expanded 10-Shot Model (`twin_fingerprint_model_v2.json`)** | 160 (10/class) | **`0.7937`** (95% Wilson CI: `[0.7245, 0.8492]`) | **`0.5226` vs `0.0113`** | **`0.8933`** |

**Missing Telemetry Robustness (v2 on 160-run eval):**
- 10% signal drop: `mean_coverage = 0.9978`, `match_rate = 0.8063`
- 25% signal drop: `mean_coverage = 0.9631`, `match_rate = 0.7750`

## 4. Pair-Fault Non-Additivity Validation (`n = 10` eval runs per pair)

Across all 10 pair hypotheses on independent held-out evaluation runs, `mean_dist_to_joint_mean < mean_dist_to_additive_ref` in **10 / 10** pairs:
- Strongly non-additive pairs: `PAIR::producer_slowdown+schema_corruption` (`relative_non_additivity = 0.9939`, `10/10` closer to joint), `PAIR::broker_backlog+schema_corruption` (`0.9845`, `10/10`), `PAIR::broker_backlog+processor_slowdown` (`0.9832`, `10/10`), `PAIR::broker_backlog+producer_slowdown` (`0.6205`, `10/10`).
- Nearly additive pair: `PAIR::processor_slowdown+schema_corruption` (`relative_non_additivity = 0.0405`, `6/10` closer to joint).
