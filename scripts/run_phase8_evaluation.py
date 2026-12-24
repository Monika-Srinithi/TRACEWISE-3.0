"""Run Phase 8 controlled counterfactual rehearsal evaluation."""

from __future__ import annotations

import json
from pathlib import Path

from tracewise.counterfactual.evaluation import run_controlled_evaluation


def main() -> None:
    report = run_controlled_evaluation(
        output_path=Path("artifacts/counterfactual/phase8_evaluation_report.json")
    )
    print(
        json.dumps(
            {
                "simulation_version": report["simulation_version"],
                "total_cases": report["total_cases"],
                "passed_cases": report["passed_cases"],
                "pass_rate": report["pass_rate"],
                "by_category": report["by_category"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
