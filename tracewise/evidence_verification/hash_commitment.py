"""SHA-256 cryptographic commitments and chained manifest generation."""

from __future__ import annotations

from typing import List

from tracewise.evidence_verification.canonical_serializer import (
    canonicalize_mapping,
    hash_evidence,
    sha256_hex,
)
from tracewise.evidence_verification.schemas import (
    EvidenceCommitment,
    EvidenceManifest,
    EvidenceRecord,
)

GENESIS_HASH = "0" * 64


def compute_commitment_hash(
    *,
    evidence_id: str,
    investigation_id: str,
    sequence_number: int,
    canonical_version: str,
    evidence_hash: str,
    previous_commitment_hash: str,
) -> str:
    payload = canonicalize_mapping(
        {
            "canonical_version": canonical_version,
            "evidence_hash": evidence_hash,
            "evidence_id": evidence_id,
            "investigation_id": investigation_id,
            "previous_commitment_hash": previous_commitment_hash,
            "sequence_number": sequence_number,
        }
    )
    return sha256_hex(payload)


def compute_manifest_hash(
    *,
    investigation_id: str,
    commitment_version: str,
    canonical_version: str,
    commitments: List[EvidenceCommitment],
) -> str:
    payload = canonicalize_mapping(
        {
            "canonical_version": canonical_version,
            "commitment_hashes": [c.commitment_hash for c in commitments],
            "commitment_version": commitment_version,
            "investigation_id": investigation_id,
            "record_count": len(commitments),
        }
    )
    return sha256_hex(payload)


def build_manifest(
    *,
    investigation_id: str,
    records: List[EvidenceRecord],
    canonical_version: str = "canon-v1.0",
    commitment_version: str = "commit-v1.0",
) -> EvidenceManifest:
    """Create a chained SHA-256 commitment manifest over ordered evidence records."""
    commitments: List[EvidenceCommitment] = []
    prev_hash = GENESIS_HASH

    for seq, rec in enumerate(records, start=1):
        ev_hash = hash_evidence(rec, canonical_version=canonical_version)
        comm_hash = compute_commitment_hash(
            evidence_id=rec.evidence_id,
            investigation_id=investigation_id,
            sequence_number=seq,
            canonical_version=canonical_version,
            evidence_hash=ev_hash,
            previous_commitment_hash=prev_hash,
        )
        commitments.append(
            EvidenceCommitment(
                evidence_id=rec.evidence_id,
                investigation_id=investigation_id,
                sequence_number=seq,
                canonical_version=canonical_version,
                evidence_hash=ev_hash,
                previous_commitment_hash=prev_hash,
                commitment_hash=comm_hash,
            )
        )
        prev_hash = comm_hash

    m_hash = compute_manifest_hash(
        investigation_id=investigation_id,
        commitment_version=commitment_version,
        canonical_version=canonical_version,
        commitments=commitments,
    )
    return EvidenceManifest(
        investigation_id=investigation_id,
        commitment_version=commitment_version,
        canonical_version=canonical_version,
        record_count=len(commitments),
        commitments=commitments,
        manifest_hash=m_hash,
    )
