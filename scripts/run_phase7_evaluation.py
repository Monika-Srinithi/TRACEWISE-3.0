"""Run controlled Phase 7 evaluation on held-out known, synthetic-mutation, and unknown cohorts."""

from __future__ import annotations

import json
from pathlib import Path

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.evaluation import evaluate_phase7
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def main() -> int:
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)

    known_eval = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    unknown_eval = load_dataset_split(Path("data/abstention/unknown_fault_cohort.json"))

    report = evaluate_phase7(
        model=model,
        gate=gate,
        known_eval=known_eval,
        unknown_eval=unknown_eval,
        config=cfg,
    )

    out_dir = Path("artifacts/evidence_verification")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "phase7_evaluation_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
