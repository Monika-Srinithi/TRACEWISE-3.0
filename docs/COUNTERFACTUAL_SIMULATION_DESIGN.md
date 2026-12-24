# Counterfactual Simulation Design

## 1. Twin Distribution Sampling

`CounterfactualTwinRuntime` loads the frozen Phase 3 v2 model (`artifacts/twin_v2/twin_fingerprint_model_v2.json`). For each hypothesis $H$, it precomputes the mean vector $\mu_H$ and symmetric positive-semidefinite covariance square-root $L_H = U \operatorname{diag}(\sqrt{\max(\lambda_i, 10^{-9})})$ in standardized $z$-space.

## 2. Common Random Numbers (CRN)

For repetition $i$ with seed $s_i = s_0 + i$:
1. A standard normal vector $\varepsilon_i \sim \mathcal{N}(0, I)$ is drawn via `np.random.default_rng(s_i)`.
2. Baseline state samples $z_{\text{base}, i} = \mu_{\text{scen}} + L_{\text{scen}} \varepsilon_i$.
3. Counterfactual state samples $z_{\text{target}, i} = \mu_{\text{target}} + L_{\text{target}} \varepsilon_i$ and blends $z_{\text{cf}, i} = (1 - r) z_{\text{scen}, i} + r z_{\text{target}, i}$ according to `restore_fraction` $r \in [0, 1]$.
4. Physical metrics are reconstructed as $x = \text{median}_{\text{normal}} + z \cdot \text{scale}_{\text{normal}}$, clamped to valid physical domains (`[0, 1]` for rates, `>= 0` for latencies/counts/throughput).

Using matched $\varepsilon_i$ eliminates Monte Carlo noise between baseline and counterfactual runs, isolating the causal effect of the simulated intervention.

## 3. Partial Fixes and Side Effects

- **Single-fault full fix ($r = 1.0$)**: Target distribution is `NORMAL`.
- **Pair-fault multi-component fix**: Target distribution is `NORMAL`.
- **Pair-fault single-component fix**: Target distribution transitions toward the remaining unaddressed single fault rather than `NORMAL`.
- **Aggressive broker flush (`INT_AGGRESSIVE_BROKER_FLUSH`)**: Explicitly models downstream `processor_latency_p99_ms__max` spike (`downstream_latency_spike_ms`) to validate safety rejection.
