"""Run controlled Phase 6 evaluation comparing Passive, Random, Fixed, IG, and Cost-Aware IG."""

from __future__ import annotations

import json
from pathlib import Path

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.evaluation import evaluate_investigation_policies
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def main() -> int:
    cfg = InvestigationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)

    known_eval = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    unknown_eval = load_dataset_split(Path("data/abstention/unknown_fault_cohort.json"))

    report = evaluate_investigation_policies(
        model=model,
        gate=gate,
        known_eval=known_eval,
        unknown_eval=unknown_eval,
        config=cfg,
    )

    out_dir = Path("artifacts/investigation")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "phase6_evaluation_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
