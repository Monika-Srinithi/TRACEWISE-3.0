"""Cryptographic integrity verification against canonical records and chained manifests."""

from __future__ import annotations

from typing import List

from tracewise.evidence_verification.canonical_serializer import hash_evidence
from tracewise.evidence_verification.hash_commitment import (
    GENESIS_HASH,
    compute_commitment_hash,
    compute_manifest_hash,
)
from tracewise.evidence_verification.schemas import (
    EvidenceIntegrityResult,
    EvidenceManifest,
    EvidenceRecord,
    IntegrityFinding,
)


def verify_integrity(
    *,
    records: List[EvidenceRecord],
    manifest: EvidenceManifest,
    expected_canonical_version: str = "canon-v1.0",
) -> EvidenceIntegrityResult:
    """Verify records, hash chain, ordering, and manifest integrity without repairing."""
    findings: List[IntegrityFinding] = []

    if manifest.canonical_version != expected_canonical_version:
        findings.append(
            IntegrityFinding(
                reason_code="UNSUPPORTED_CANONICAL_VERSION",
                detail=f"Manifest canonical_version={manifest.canonical_version!r} != {expected_canonical_version!r}",
            )
        )

    expected_m_hash = compute_manifest_hash(
        investigation_id=manifest.investigation_id,
        commitment_version=manifest.commitment_version,
        canonical_version=manifest.canonical_version,
        commitments=manifest.commitments,
    )
    if expected_m_hash != manifest.manifest_hash:
        findings.append(
            IntegrityFinding(
                reason_code="MANIFEST_HASH_MISMATCH",
                detail="Manifest hash does not match committed sequence",
            )
        )

    rec_by_id = {r.evidence_id: r for r in records}
    comm_by_id = {c.evidence_id: c for c in manifest.commitments}

    for eid in sorted(set(comm_by_id.keys()) - set(rec_by_id.keys())):
        findings.append(
            IntegrityFinding(
                evidence_id=eid,
                reason_code="MISSING_EVIDENCE_RECORD",
                detail=f"Commitment exists for {eid} but evidence record is missing",
            )
        )
    for eid in sorted(set(rec_by_id.keys()) - set(comm_by_id.keys())):
        findings.append(
            IntegrityFinding(
                evidence_id=eid,
                reason_code="MISSING_COMMITMENT",
                detail=f"Evidence record {eid} has no commitment in manifest",
            )
        )

    # Check sequence ordering and hash chain
    prev_hash = GENESIS_HASH
    verified_count = 0
    for idx, comm in enumerate(manifest.commitments, start=1):
        if comm.sequence_number != idx:
            findings.append(
                IntegrityFinding(
                    evidence_id=comm.evidence_id,
                    reason_code="REORDERED_COMMITMENT",
                    detail=f"Expected sequence_number={idx}, got {comm.sequence_number}",
                )
            )
        if comm.previous_commitment_hash != prev_hash:
            findings.append(
                IntegrityFinding(
                    evidence_id=comm.evidence_id,
                    reason_code="BROKEN_HASH_CHAIN",
                    detail="previous_commitment_hash does not match prior commitment",
                )
            )
        expected_comm_hash = compute_commitment_hash(
            evidence_id=comm.evidence_id,
            investigation_id=comm.investigation_id,
            sequence_number=comm.sequence_number,
            canonical_version=comm.canonical_version,
            evidence_hash=comm.evidence_hash,
            previous_commitment_hash=comm.previous_commitment_hash,
        )
        if expected_comm_hash != comm.commitment_hash:
            findings.append(
                IntegrityFinding(
                    evidence_id=comm.evidence_id,
                    reason_code="COMMITMENT_HASH_TAMPERED",
                    detail="commitment_hash failed recomputation",
                )
            )

        rec = rec_by_id.get(comm.evidence_id)
        if rec is not None:
            actual_ev_hash = hash_evidence(rec, canonical_version=comm.canonical_version)
            if actual_ev_hash != comm.evidence_hash:
                findings.append(
                    IntegrityFinding(
                        evidence_id=comm.evidence_id,
                        reason_code="EVIDENCE_CONTENT_TAMPERED",
                        detail="Evidence canonical SHA-256 does not match committed evidence_hash",
                    )
                )
            else:
                verified_count += 1

        prev_hash = comm.commitment_hash

    return EvidenceIntegrityResult(
        valid=(len(findings) == 0),
        verified_count=verified_count,
        findings=findings,
    )
