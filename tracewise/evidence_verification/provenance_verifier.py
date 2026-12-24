"""Provenance verification against approved Phase 6 query catalogue and connectors."""

from __future__ import annotations

from typing import List

from tracewise.evidence_verification.schemas import (
    EvidenceProvenanceItem,
    EvidenceProvenanceResult,
    EvidenceRecord,
    ProvenanceStatus,
)
from tracewise.investigation.query_catalogue import QUERY_BY_ID


def verify_provenance(
    records: List[EvidenceRecord],
    *,
    expected_investigation_id: str,
) -> EvidenceProvenanceResult:
    """Verify traceability and consistency of evidence metadata against approved connectors."""
    items: List[EvidenceProvenanceItem] = []

    for rec in records:
        if not rec.source_id or not rec.data_version or not rec.observation_timestamp:
            items.append(
                EvidenceProvenanceItem(
                    evidence_id=rec.evidence_id,
                    status=ProvenanceStatus.INCOMPLETE_PROVENANCE,
                    reason="Missing source_id, data_version, or observation_timestamp",
                )
            )
            continue

        q_def = QUERY_BY_ID.get(rec.query_id)
        if q_def is None:
            items.append(
                EvidenceProvenanceItem(
                    evidence_id=rec.evidence_id,
                    status=ProvenanceStatus.UNVERIFIABLE_SOURCE,
                    reason=f"Query {rec.query_id!r} not in approved catalogue",
                )
            )
            continue

        if rec.investigation_id != expected_investigation_id:
            items.append(
                EvidenceProvenanceItem(
                    evidence_id=rec.evidence_id,
                    status=ProvenanceStatus.INVALID_PROVENANCE,
                    reason=f"Investigation ID mismatch ({rec.investigation_id} != {expected_investigation_id})",
                )
            )
            continue

        if (
            rec.source_service != q_def.target_service
            or rec.metric_name != q_def.metric_name
            or rec.target_feature_name != q_def.target_feature_name
            or rec.overlap_group != q_def.overlap_group
        ):
            items.append(
                EvidenceProvenanceItem(
                    evidence_id=rec.evidence_id,
                    status=ProvenanceStatus.INVALID_PROVENANCE,
                    reason=f"Metadata mismatch against catalogue definition for {rec.query_id}",
                )
            )
            continue

        valid_prefixes = (
            f"http://",
            f"https://",
            f"replay://{q_def.target_service}/",
            f"sqlite_ro://{q_def.target_service}",
        )
        if not rec.source_id.startswith(valid_prefixes):
            items.append(
                EvidenceProvenanceItem(
                    evidence_id=rec.evidence_id,
                    status=ProvenanceStatus.UNVERIFIABLE_SOURCE,
                    reason=f"Unapproved connector source_id {rec.source_id!r}",
                )
            )
            continue

        items.append(
            EvidenceProvenanceItem(
                evidence_id=rec.evidence_id,
                status=ProvenanceStatus.VERIFIED_PROVENANCE,
            )
        )

    all_ok = all(it.status == ProvenanceStatus.VERIFIED_PROVENANCE for it in items)
    return EvidenceProvenanceResult(all_verified=all_ok, items=items)
