# Phase 8 — Research Validity Review

## 1. Simulation Model vs. Operational Digital Twin

`CounterfactualTwinRuntime` operates in the 10-feature standardized $z$-space of the frozen Phase 3 v2 `TwinFingerprintModel`:
- **Strengths**: Preserves empirically learned cross-metric correlations ($\Sigma_H$) across all 16 hypotheses, models partial pair-fault recovery (transitioning to the remaining single fault rather than `NORMAL`), and supports deterministic matched-seed CRN comparisons.
- **Limitations**: Does not simulate discrete events, message queues, or transient drain bursts dynamically. Side effects beyond the learned steady-state covariance (such as `INT_AGGRESSIVE_BROKER_FLUSH`) must be explicitly parameterized.

## 2. Raw Evaluation Artifact Analysis (`artifacts/counterfactual/phase8_evaluation_report.json`)

- **Scenario Count vs. Case Count**: The 31 evaluation cases cover **16 distinct underlying scenarios** (5 single faults, 10 pair faults, and `UNKNOWN::triple_fault`) tested across 8 structured categories (correct single, correct multi-fix pair, negative control no-op, wrong-target, unsafe side-effect, unsupported diagnosis, out-of-bounds parameters, tampered manifest).
- **Simulated Repetitions**: 27 cases enter the simulator ($27 \times 10 = 270$ matched-seed baseline/counterfactual pairs); 4 cases are rejected pre-simulation by gate/bounds validation.
- **Observed Rates in Controlled Evaluation**:
  - False approval rate (among no-op, wrong-target, unsafe, unsupported, invalid, tampered): **0 / 16 (0.0%)**
  - Unsafe intervention rejection rate: **2 / 2 (100.0%)**
  - Inconclusive decision rate in `evaluation.py`: **0 / 31** (tested separately via `n_repetitions=2` in `test_insufficient_repetitions_inconclusive`, yielding `REHEARSAL_INCONCLUSIVE`)
- **Honest Interpretation**: A 31/31 pass rate validates internal policy, CRN math, and safety-gate consistency under the twin model. It is **not** proof of 100% real-world production remediation safety.

## 3. Confidence Intervals & Effect Sizes

`outcome_evaluator.py` computes paired $t$-intervals using `scipy.stats.t.ppf(0.975, df=n-1)` and paired Cohen's $d = \bar{d} / s_d$. Under CRN, $s_d$ reflects only the difference between covariance square-roots $L_{\text{target}} - L_{\text{scen}}$, producing very large $|d|$ values when distributions are well-separated.
