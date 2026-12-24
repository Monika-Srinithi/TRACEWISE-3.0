# TRACEWISE 3.0 – Phase 7 Evaluation Results

**Report Artifact:** `artifacts/evidence_verification/phase7_evaluation_report.json`

## 1. Valid Known Investigations ($N = 140$)

- **ID Validation Accuracy:** `1.0000` (`140 / 140`)
- **Provenance Verification Accuracy:** `1.0000` (`140 / 140`)
- **Hash & Manifest Verification Accuracy:** `1.0000` (`140 / 140`)
- **False Integrity Failure Rate:** `0.0000`
- **Mean Verification Latency:** `11.577 ms`
- **Gate Decisions:** `VERIFIED_DIAGNOSIS: 8`, `DIAGNOSIS_NOT_SUPPORTED: 2` (queried evidence was `REDUNDANT`), `INCONCLUSIVE_VERIFICATION: 130` (ambiguous cases preserved).
- **Necessity Distribution:** `NECESSARY: 177`, `CONTRIBUTING: 38`, `REDUNDANT: 51`, `CONTRADICTORY: 19`, `IRRELEVANT: 5`.

## 2. Synthetic Mutation Suite ($N = 60$) & Unknown Preservation ($N = 20$)

- **Tampering Detection Rate:** `1.0000` (`20 / 20`, 95% Wilson CI `[0.8389, 1.0000]`)
- **Duplicate ID Detection Rate:** `1.0000` (`20 / 20`)
- **Invalid Provenance Detection Rate:** `1.0000` (`20 / 20`)
- **Total Rejected Mutated Records:** `60 / 60`
- **Unknown-Fault False Acceptance Rate:** `0.0000` (`0 / 20`; `15` `UNKNOWN_OR_OUT_OF_MODEL`, `5` `INCONCLUSIVE_VERIFICATION`).
