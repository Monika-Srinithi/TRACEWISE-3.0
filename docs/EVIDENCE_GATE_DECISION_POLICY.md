# TRACEWISE 3.0 – Evidence Gate Decision Policy

Evaluated in strict deterministic order:
1. ID validation failed -> `EVIDENCE_ID_FAILURE`
2. Provenance verification failed -> `EVIDENCE_PROVENANCE_FAILURE`
3. Cryptographic integrity / hash-chain / manifest failed -> `EVIDENCE_INTEGRITY_FAILURE`
4. Diagnosis status is `UNKNOWN_OR_OUT_OF_MODEL` -> `UNKNOWN_OR_OUT_OF_MODEL`
5. Diagnosis status is `INSUFFICIENT_EVIDENCE` or `verified_count < min_verified_records` -> `VERIFIED_BUT_INSUFFICIENT_EVIDENCE`
6. Diagnosis status is `AMBIGUOUS_DIAGNOSIS` -> `INCONCLUSIVE_VERIFICATION`
7. Diagnosis is `ACCEPTED_KNOWN_DIAGNOSIS` or `NORMAL_OPERATION`:
   - If `necessary_count + contributing_count >= 1` -> `VERIFIED_DIAGNOSIS`
   - Else -> `DIAGNOSIS_NOT_SUPPORTED` (valid hashes alone never accept a diagnosis).
