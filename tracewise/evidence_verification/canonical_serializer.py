"""Deterministic canonical serialization and SHA-256 hashing for evidence records."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any, Dict

from tracewise.evidence_verification.schemas import EvidenceRecord


def normalize_timestamp(ts: str) -> str:
    """Normalize ISO-8601 timestamp to canonical UTC Z format."""
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("Timestamp must be a non-empty ISO-8601 string")
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _normalize_float(val: float | None) -> float | None:
    if val is None:
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        raise ValueError(f"Non-finite float value not allowed in canonical serialization: {val}")
    rounded = round(f, 8)
    return 0.0 if rounded == 0.0 else rounded


def canonical_dict(record: EvidenceRecord, canonical_version: str = "canon-v1.0") -> Dict[str, Any]:
    """Build a strictly ordered, machine-independent canonical dictionary."""
    return {
        "canonical_version": canonical_version,
        "data_version": record.data_version,
        "evidence_id": record.evidence_id,
        "investigation_id": record.investigation_id,
        "is_duplicate": bool(record.is_duplicate),
        "is_overlapping": bool(record.is_overlapping),
        "metric_name": record.metric_name,
        "observation_timestamp": normalize_timestamp(record.observation_timestamp),
        "overlap_group": record.overlap_group,
        "query_id": record.query_id,
        "source_id": record.source_id,
        "source_service": record.source_service,
        "statistically_integrated": bool(record.statistically_integrated),
        "target_feature_name": record.target_feature_name,
        "value": _normalize_float(record.value),
        "window_end": normalize_timestamp(record.window_end) if record.window_end is not None else None,
        "window_start": normalize_timestamp(record.window_start) if record.window_start is not None else None,
    }


def canonicalize_evidence(record: EvidenceRecord, canonical_version: str = "canon-v1.0") -> bytes:
    """Serialize an EvidenceRecord to deterministic UTF-8 canonical JSON bytes."""
    payload = canonical_dict(record, canonical_version=canonical_version)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def canonicalize_mapping(mapping: Dict[str, Any]) -> bytes:
    """Deterministic UTF-8 JSON bytes for any strictly JSON-serializable mapping."""
    return json.dumps(mapping, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_evidence(record: EvidenceRecord, canonical_version: str = "canon-v1.0") -> str:
    return sha256_hex(canonicalize_evidence(record, canonical_version=canonical_version))
