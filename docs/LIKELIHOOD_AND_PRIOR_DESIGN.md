# TRACEWISE 3.0 – Likelihood & Prior Design

## 1. Prior Modeling (`priors.py`)

- **Uniform Prior (Benchmark Baseline):** $P(H_i) = \frac{1}{16} = 0.0625$ for all 16 hypotheses (`NORMAL` + 5 single + 10 pair).
- **Operational Prior:** Independently specified prior reflecting single faults being more common than simultaneous pair faults: `NORMAL = 0.25`, each single fault $= 0.10$ ($0.50$ total), each pair fault $= 0.025$ ($0.25$ total).
- **Validation:** Rejects missing/extra keys, negative/NaN/Inf values, or $\left|\sum P(H_i) - 1\right| > 10^{-6}$.

## 2. Covariance-Aware Likelihood (`likelihood.py`)

Given standardized observed features $x_{\text{obs}} \in \mathbb{R}^{d_{\text{obs}}}$ and hypothesis $H_i$ with learned mean $\mu_{i,\text{obs}}$ and shrinkage-regularized covariance $\Sigma_{i,\text{obs}}$:

$$\log P(E \mid H_i) = -\frac{1}{2}\left( d_{\text{obs}} \log(2\pi) + \log|\Sigma_{i,\text{obs}}| + (x_{\text{obs}} - \mu_{i,\text{obs}})^\top \Sigma_{i,\text{obs}}^{-1} (x_{\text{obs}} - \mu_{i,\text{obs}}) \right)$$

Computed via Cholesky factorization (`np.linalg.cholesky`) with `slogdet` fallback and floor clamping at `-1e6`.

## 3. Log-Space Posterior (`posterior.py`)

$$\log \tilde{p}_i = \log P(E \mid H_i) + \log P(H_i), \quad P(H_i \mid E) = \frac{\exp(\log \tilde{p}_i - m)}{\sum_j \exp(\log \tilde{p}_j - m)}$$

where $m = \max_j \log \tilde{p}_j$.

## 4. Temporal Aggregation & Closed-World Limitation

Successive telemetry samples are partitioned into **non-overlapping** windows of size `temporal_window_size=3` to prevent double-counting correlated overlapping windows. Because Phase 4 normalizes over the closed set of 16 known hypotheses, out-of-model faults can still receive high posterior probability; Phase 5 introduces conformal abstention to address this.
