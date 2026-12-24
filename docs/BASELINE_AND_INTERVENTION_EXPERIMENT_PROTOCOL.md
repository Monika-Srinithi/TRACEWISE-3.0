# Baseline and Intervention Experiment Protocol

## 1. Matched-Seed Paired Design

Every rehearsal experiment executes $N$ paired repetitions (default $N = 10$, minimum $N = 3$) using deterministic seeds $s_i = s_0 + i$ for $i = 0, \dots, N - 1$:

1. **Baseline Run (`baseline_runner.py`)**: Instantiates an immutable `SimulationState(is_baseline=True)` for the diagnosed hypothesis and runs $N$ repetitions.
2. **State Cloning (`simulation_state.py`)**: Deep-copies `baseline_state` via `clone_state_for_intervention()` so the baseline state is never mutated.
3. **Counterfactual Run (`intervention_executor.py`)**: Runs the cloned state with the exact same seed sequence $[s_0, \dots, s_{N-1}]$.

## 2. Statistical Comparison (`outcome_evaluator.py`)

For each metric $m$, paired differences $d_i = x_{\text{cf}, i} - x_{\text{base}, i}$ are computed across the $N$ repetitions:
- Mean change: $\bar{d} = \frac{1}{N} \sum_{i=1}^N d_i$
- Paired standard deviation: $s_d$ (with `ddof=1`)
- 95% confidence interval: $\bar{d} \pm t_{0.975, N-1} \frac{s_d}{\sqrt{N}}$
- Paired effect size: Cohen's $d = \bar{d} / s_d$

A metric is marked `improved` only if its 95% CI excludes zero in the beneficial direction and $|d| \ge 0.25$.
