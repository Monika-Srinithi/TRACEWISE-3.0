# TRACEWISE 3.0 – Cryptographic Commitment Design

1. **Canonical Serialization (`canon-v1.0`):** Sorted keys, UTF-8, no whitespace, `allow_nan=False`, UTC `Z` timestamps, 8-decimal float normalization, explicit `null`.
2. **Chained SHA-256 Commitments (`commit-v1.0`):**
   - `evidence_hash = SHA256(canonicalize_evidence(record))`
   - `commitment_hash = SHA256(canonicalize({canonical_version, evidence_hash, evidence_id, investigation_id, previous_commitment_hash, sequence_number}))` starting from `GENESIS_HASH = "0" * 64`.
   - `manifest_hash = SHA256(canonicalize({canonical_version, commitment_hashes, commitment_version, investigation_id, record_count}))`.
3. **Trust Anchor & Honest Limitation:** Commitments are stored in an isolated local SQLite WAL registry (`evidence_registry.db`). This detects partial record tampering, missing/extra/reordered commitments, and broken chains, but is **not** tamper-proof against an adversary with full root write access to rewrite the entire database.
