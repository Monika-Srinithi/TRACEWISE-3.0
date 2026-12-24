# TRACEWISE 3.0 – Conformal Calibration Protocol

## 1. Independent Calibration Cohort (No Phase 3 Reuse)

- **Source:** Fresh live multi-process experiments collected against the frozen Phase 3 v2 model (`twin-fp-v2-calibrated`, SHA-256 `2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`).
- **Dataset:** `data/abstention/conformal_calibration_cohort.json`
- **Sample Size:** **320** runs (**20 per hypothesis** across all 16 known classes), `EXP_CCAL_0000`–`EXP_CCAL_0319`, seeds `41000–41319` (0 overlap with Phase 3 `train`, `calibration`, or `evaluation`).

## 2. Nonconformity & Finite-Sample p-Value

Primary nonconformity score (dimension-normalized Mahalanobis distance):
$$s(H, x) = \frac{D_M(x_{\text{obs}}, H)}{\sqrt{d_{\text{obs}}}}$$

Class-conditional finite-sample p-value with $n_H = 20$ calibration scores $\{s_1, \dots, s_{n_H}\}$:
$$p(H, x) = \frac{1 + |\{i : s_i \ge s(H, x)\}|}{n_H + 1}$$

## 3. Pilot Statistical Limits

With $n_H = 20$, the minimum achievable p-value is $1 / 21 \approx 0.0476$. Therefore, $\alpha = 0.05$ and $\alpha = 0.10$ can produce empty prediction sets, whereas $\alpha = 0.01$ cannot reject any hypothesis in class-conditional mode without $n_H \ge 99$. Conformal coverage assumes exchangeability within each known class and does not by itself guarantee unknown-fault detection.
