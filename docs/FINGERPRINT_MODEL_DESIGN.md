# TRACEWISE 3.0 – Fingerprint Model Design

## 1. Feature Selection & Warmup-Bias Removal

During initial Phase 3 experiments, 30-second sliding-window `throughput_rps` metrics exhibited strong startup warmup drift (`0.65 -> 1.12 rps` in early `train` vs `3.60 -> 3.70 rps` in `evaluation`) and cross-experiment bleed. We addressed this in two ways:
1. **Window Alignment:** Live collection uses `TW_METRICS_WINDOW_SEC=3.0` with `recovery_settle_sec=1.0`.
2. **Curated 10-Feature Set (`MODEL_FEATURES`):**
   - `producer_gen_rate` (counter-derived)
   - `validator_invalid_rate` (counter-derived)
   - `broker_dead_letter_rate` (counter-derived)
   - `broker_pending_count__mean` & `broker_pending_count__slope`
   - `consumer_latency_p99_ms__max`
   - `validator_error_rate__mean`
   - `processor_latency_p99_ms__max`
   - `processor_to_consumer_latency_ratio`
   - `unhealthy_service_count__mean`

## 2. Statistical Representation

For each hypothesis $H$, the model learns from training experiments:
- Location & dispersion: `mean`, `std`, `median`, `mad`, `q25`, `q75`.
- Standardized shrinkage-regularized covariance $\Sigma_H = (1 - \lambda) S_H + \lambda \text{diag}(S_H) + 0.50 I$ ($\lambda = 0.70$) and $\Sigma_H^{-1}$.
- Laplace-smoothed categorical distributions $P(\text{label} \mid H)$ over `{Stopped, Down, Flat, Up, Missing}`.
- Inference marginalizes over observed features only, computing Mahalanobis distance $D_M$, Gaussian log-likelihood, and normalized fit score $\exp(-D_M^2 / (2 d_{\text{obs}}))$.
