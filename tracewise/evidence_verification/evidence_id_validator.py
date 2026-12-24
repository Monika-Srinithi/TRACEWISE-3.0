"""Strict Evidence-ID format, uniqueness, and query-association validation."""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Set

from tracewise.evidence_verification.canonical_serializer import normalize_timestamp
from tracewise.evidence_verification.schemas import (
    EvidenceIdCheckItem,
    EvidenceIdValidationResult,
    EvidenceRecord,
)
from tracewise.investigation.query_catalogue import QUERY_BY_ID

EVIDENCE_ID_PATTERN = re.compile(r"^EVD_[A-Z0-9_]{4,32}$")


def validate_evidence_ids(
    records: List[EvidenceRecord],
    *,
    expected_investigation_id: str,
) -> EvidenceIdValidationResult:
    """Validate format, uniqueness, investigation binding, query ID, and timestamps."""
    seen: Set[str] = set()
    valid_ids: List[str] = []
    invalid_items: List[EvidenceIdCheckItem] = []

    for rec in records:
        eid = rec.evidence_id.strip() if rec.evidence_id else ""
        reason = None

        if not eid:
            reason = "Missing evidence_id"
        elif not EVIDENCE_ID_PATTERN.match(eid):
            reason = f"Malformed evidence_id {eid!r}; expected ^EVD_[A-Z0-9_]{{4,32}}$"
        elif eid in seen:
            reason = f"Duplicate evidence_id {eid!r} within investigation {expected_investigation_id}"
        elif rec.investigation_id != expected_investigation_id:
            reason = f"Investigation ID mismatch: record={rec.investigation_id!r} != expected={expected_investigation_id!r}"
        elif rec.query_id not in QUERY_BY_ID:
            reason = f"Unknown query_id {rec.query_id!r} not in approved Phase 6 catalogue"
        else:
            q_def = QUERY_BY_ID[rec.query_id]
            if rec.source_service != q_def.target_service:
                reason = f"Source service {rec.source_service!r} does not match query target {q_def.target_service!r}"
            else:
                try:
                    normalize_timestamp(rec.observation_timestamp)
                    if rec.window_start and rec.window_end:
                        ws = datetime.fromisoformat(normalize_timestamp(rec.window_start).replace("Z", "+00:00"))
                        we = datetime.fromisoformat(normalize_timestamp(rec.window_end).replace("Z", "+00:00"))
                        if we < ws:
                            reason = "window_end precedes window_start"
                except ValueError as exc:
                    reason = f"Invalid timestamp: {exc}"

        seen.add(eid)
        if reason is None:
            valid_ids.append(eid)
        else:
            invalid_items.append(EvidenceIdCheckItem(evidence_id=eid or "<MISSING>", valid=False, reason=reason))

    return EvidenceIdValidationResult(
        all_valid=(len(invalid_items) == 0),
        valid_ids=valid_ids,
        invalid_items=invalid_items,
    )
