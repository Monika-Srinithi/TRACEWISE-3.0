# TRACEWISE 3.0 — Final Submission Video Narration Script

**Project:** TRACEWISE 3.0 — Calibrated Differential Reenactment for Root-Cause Diagnosis  
**Event:** IITM FedEx SMART Center Hackathon 2027 (Level 02 — Complete Solution)  
**Target Duration:** ~2:55–3:05 (175–185 seconds)  
**Visual Identity:** Deep Navy (`#16284C`), Warm Amber (`#FFB547`), Cream White (`#F7F2E8`)  
**Tone:** Calm, confident, technically accurate enterprise documentary narration.  
**Note:** Exact final timestamps are regenerated automatically into `TRACEWISE_3.0_Subtitles.srt` after neural TTS synthesis to match measured audio durations.

---

## Scene 1 — Cinematic Opening (Target: 0:00–0:13)
> Modern distributed systems are deeply interconnected. When a failure occurs, dashboards reveal symptoms—not causes. And acting on the wrong fix introduces even greater operational risk.

## Scene 2 — The Problem (Target: 0:13–0:33)
> In a live logistics pipeline, a slow consumer, a broker backlog, or corrupted schemas can all trigger cascading latency and errors. Telemetry is often correlated, incomplete, or ambiguous. Conventional classifiers—and ungrounded language models—suffer from closed-world overconfidence, choosing an incorrect root cause simply because it ranks highest.

## Scene 3 — Core Innovation (Target: 0:33–0:57)
> Introducing TRACEWISE 3.0—Calibrated Differential Reenactment for Root-Cause Diagnosis. Our core principle is simple: a diagnosis must never be accepted just because it has the highest probability. It must also be statistically consistent with a learned operational twin. TRACEWISE combines Bayesian differential diagnosis, conformal-style abstention, information-gain investigation, cryptographic evidence verification, counterfactual rehearsal, and mandatory human approval.

## Scene 4 — Live System Demonstration (Target: 0:57–1:34)
> Here is the live TRACEWISE platform running fourteen local services and eight Ollama agents powered by Qwen 2.5 3B. During a fresh live operational broker backlog experiment—EXP E1CF4EEB22—all eight agents coordinate in real time, and Phase 6 dynamically executes three read-only investigation queries. The Bayesian model surfaces competing hypotheses, while the conformal gate detects ambiguity and abstains. Phase 7 reports inconclusive verification, Phase 8 refuses unsupported rehearsal, and Phase 9 blocks remediation. Abstention is a safety feature—preventing unsupported action.

## Scene 5 — Remediation Assurance Arena (Target: 1:34–2:09)
> When a diagnosis is verified—shown here using a clearly labeled evaluation fixture for a consumer slowdown and schema corruption pair—the Remediation Assurance Arena activates. Hypothesis Duel compares competing faults and next-best queries. Blast Radius maps observed and inferred service dependencies. The matched-seed tournament compares candidates, vetoing unsafe fixes and surfacing three non-dominated Pareto-optimal trade-offs for human review. Rollback is rehearsed in simulation, a canonical SHA-256 Assurance Passport binds the approval, and execution permanently stays NOT EXECUTED.

## Scene 6 — Research Validation & Safety (Target: 2:09–2:38)
> Evaluated across sixteen learned operational classes and four hundred live Phase 3 experiments, TRACEWISE achieves 0.7937 nearest-fingerprint match and 0.7937 Bayesian Top-1 accuracy—with 0.9313 Top-3 accuracy—on the untouched one-hundred-sixty-run evaluation set. Conformal abstention recorded zero false accepts across twenty evaluated unknown cases, though this small cohort is not a universal guarantee. All eighty-seven automated tests pass, with SHA-256 integrity, fail-closed gating, and zero automatic remediation.

## Scene 7 — Closing (Target: 2:38–3:00)
> TRACEWISE does not simply guess a root cause. It verifies whether the evidence supports the diagnosis, investigates when uncertainty remains, rehearses remediation safely in simulation, and stops at the human approval gate. TRACEWISE 3.0. Evidence-Driven. Uncertainty-Aware. Human-Controlled. IITM FedEx SMART Center Hackathon 2027.

---

### Fact-Check Alignment Against Authoritative Project Audits
- **Live Scenario A (`TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md`):** `EXP_E1CF4EEB22` / `WF_E3AF8542A4` / `PKG_6920F3B2A1` (`LIVE_OPERATIONAL`, `broker_backlog`, `8/8` `qwen2.5:3b` agents, `3` live queries: `Q_BROKER_QUEUE`, `Q_CONSUMER_LAT`, `Q_TELEMETRY_HEALTH`, Phase 5 `AMBIGUOUS_DIAGNOSIS`, Phase 7 `INCONCLUSIVE_VERIFICATION`, Phase 8 `UNSUPPORTED_DIAGNOSIS`, Coordinator `ABSTAIN`, Phase 9 `BLOCKED_INELIGIBLE`, `execution_status=NOT_EXECUTED`).
- **Evaluation Fixture Scenario B (`TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md`):** `EXP_R2B_89447C` / `WF_F7AF1580EE` / `PKG_5E18D5C12B` (`EVALUATION_FIXTURE`, `PAIR::consumer_slowdown+schema_corruption`, `5` replay queries, `ACCEPTED_KNOWN_DIAGNOSIS`, `VERIFIED_DIAGNOSIS`, `REHEARSAL_APPROVED`, `3` Pareto-optimal candidates, `ROLLBACK_VERIFIED_IN_SIMULATION` stateless twin only, Assurance Passport `23a0566a...`, `REQUEST_MODIFICATIONS` → `APPROVE` → `APPROVED_NOT_EXECUTED`, `NOT_EXECUTED`).
- **Metrics (`TRACEWISE_3_FINAL_MASTER_REPORT.md` & `TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md`):** `16` classes, `400` Phase 3 live experiments, `0.7937` match & Bayesian Top-1 (`n=160`), `0.9313` Top-3 (`n=160`), `0` false accepts across `20` unknown cases (Wilson 95% CI `[0.0, 0.1611]`), `87 passed, 0 failed` (`tests/phase1..phase9`).
