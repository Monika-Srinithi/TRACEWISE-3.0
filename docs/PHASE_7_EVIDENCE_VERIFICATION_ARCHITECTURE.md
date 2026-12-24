# TRACEWISE 3.0 – Phase 7 Evidence Verification Architecture

## 1. Module Layout (`tracewise/evidence_verification/`)

- `config.py`: `VerificationConfig` (SHA-256, `canon-v1.0`, `commit-v1.0`, necessity tolerances, isolated `evidence_registry.db`).
- `schemas.py`: Typed Pydantic models (`EvidenceRecord`, `EvidenceManifest`, `EvidenceCommitment`, `EvidenceGateDecision`, `VerificationReport`).
- `canonical_serializer.py`: Deterministic UTF-8 JSON canonicalization with sorted keys, UTC `Z` timestamp normalization, 8-decimal float normalization, and NaN/Inf rejection.
- `evidence_id_validator.py`: Validates `^EVD_[A-Z0-9_]{4,32}$` format, uniqueness, investigation binding, query catalogue membership, and timestamp windows.
- `provenance_verifier.py`: Classifies provenance into `VERIFIED_PROVENANCE`, `INVALID_PROVENANCE`, `INCOMPLETE_PROVENANCE`, or `UNVERIFIABLE_SOURCE`.
- `hash_commitment.py` & `integrity_verifier.py`: Chained SHA-256 commitments + manifest verification detecting content tampering, missing/extra/reordered commitments, and broken hash chains.
- `necessity_analyzer.py`: Leave-one-out diagnostic sensitivity analysis (`NECESSARY`, `CONTRIBUTING`, `REDUNDANT`, `IRRELEVANT`, `CONTRADICTORY`, `INCONCLUSIVE`).
- `evidence_gate.py`: Ordered deterministic gate (`VERIFIED_DIAGNOSIS` requires valid IDs, provenance, integrity, accepted diagnosis, AND $\ge 1$ necessary/contributing record).
- `evidence_registry.py`: Isolated SQLite WAL registry enforcing immutable commitments (`DuplicateCommitmentError`).
- `verification_controller.py` & `inference_service.py`: Orchestrator + FastAPI endpoints (`/evidence/verify`, `/verify/batch`, `/commit`, `/verify-commitment`, `/necessity`, `/manifest/{investigation_id}`, `/status`, `/model-info`, `/evidence/health`).
