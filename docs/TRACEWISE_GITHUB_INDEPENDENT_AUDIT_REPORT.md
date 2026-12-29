# TRACEWISE 3.0 — Independent GitHub Repository Audit Report

**Audit Date:** 2026-12-29  
**Audited Repository:** `https://github.com/Monika-Srinithi/TRACEWISE-3.0`  
**Branch:** `main`  
**Fresh Temporary Clone:** `D:\Projects\_tracewise_independent_audit` (read-only audit; zero edits, commits, or pushes made)  
**Verified Remote & Local HEAD:** `1686ae50d4d789db2c61c9670bb190fb042bd366`  
**Final Verdict:** **`READY AFTER MINOR FIXES`**

---

## 1. Executive Summary

A completely fresh, independent clone of `https://github.com/Monika-Srinithi/TRACEWISE-3.0` (`main`) was audited across Git integrity, Phase 1–9 + Remediation Assurance Arena source code, full test execution, frontend clean install & build, security/leakage/non-execution guarantees, UI colour palette compliance, submission video validity, and external judge onboarding documentation.

### Bottom-Line Strengths (`VERIFIED`)
- **Complete, runnable codebase on GitHub:** Fresh `pytest tests/phase1..phase9 -v` passed **`87 passed, 0 failed, 1 warning in 124.59s (0:02:04)`**.
- **Clean frontend install & build:** Fresh `npm ci` (`72` packages in `5s`) + `tsc -b && vite build` (`1591` modules, `0` errors in `2.97s`).
- **Byte-exact calibration artifact preserved:** `artifacts/twin_v2/twin_fingerprint_model_v2.json` SHA-256 = **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`** directly in the fresh clone (protected by `.gitattributes`).
- **Clean Git hygiene:** `283` tracked files, `4` intact commits (`6fb03b8` → `5841639` → `47d28d1` → `1686ae5`), `0` accidental venv/DB/cache/`node_modules`/env files, `0` broken README links.
- **Safety & isolation verified:** `0` forbidden imports in `tracewise/remediation` and `tracewise/counterfactual`, `execution_enabled=False`, SQLite `CHECK` enforcing `NOT_EXECUTED`, immutable audit triggers, AST isolation tests present & passing.
- **Valid Full HD submission video on GitHub:** `TRACEWISE_3.0_Final_Submission_Video.mp4` (`31.28 MB`, `00:03:04.07`, `1920×1080`, `30 fps`, H.264/AAC, **`0` decode errors**), plus WAV voice-over, narration script, storyboard, SRT subtitles, and production report.

### Why Verdict Is `READY AFTER MINOR FIXES` (Not Unconditionally Ready Yet)
1. **Missing Python dependency declarations (`HIGH`):** `pyproject.toml` has **zero `[project.dependencies]`**, and there is **no `requirements.txt`**. An external judge cloning the repo cannot run `pip install -e .` or `pip install -r requirements.txt` to install `fastapi`, `uvicorn`, `pydantic`, `numpy`, `scipy`, `sqlalchemy`, `httpx`, `requests`, `opentelemetry-api`, `opentelemetry-sdk`, `pytest`, `pytest-asyncio`.
2. **Stale root `README.md` (`HIGH`):** `README.md` still reflects **Level 01 (Phases 1–8)** — it omits Phase 9 (`tracewise/remediation/`, port `:8020`), `scripts/run_full_stack.py`, Remediation Assurance Arena, Hypothesis Duel, Blast Radius, Assurance Passport, `tests/phase9/` (`87` tests; still states `62 passed`), and `submission_video/`, and still lists "Phase 9" under *Future Work*.
3. **UI palette mismatch against the audit's strict 3-colour rule (`MEDIUM`):** The audit specifies `#16284C`, `#FFB547`, `#F7F2E8` strictly. In the pushed repo, `#F7F2E8` has **`0` occurrences**, while **`#2C2830` appears `16` times across `5` files** and **`#FFFFFF` appears `18` times across `3` files** (`34` unique hexes total) — reflecting the later user instruction to restore `#16284C / #FFB547 / #2C2830`.
4. **No server-side auth on Phase 9 approval endpoints (`MEDIUM` for production, `LOW` for localhost demo):** `tracewise/remediation/inference_service.py` accepts self-declared `approver_id` with no authentication/RBAC middleware.

---

## 2. Repository & Git Verification

| Check | Status | Evidence |
| :--- | :--- | :--- |
| Repository accessible & correct ownership | **VERIFIED** | Cloned `https://github.com/Monika-Srinithi/TRACEWISE-3.0.git` cleanly in `15s` |
| Default branch & HEAD match remote | **VERIFIED** | `main` = `1686ae50d4d789db2c61c9670bb190fb042bd366` (`git rev-parse HEAD` == `git ls-remote origin refs/heads/main`) |
| Full prior Git history preserved | **VERIFIED** | `6fb03b8` → `5841639` → `47d28d1` → `1686ae5` |
| Clean working tree | **VERIFIED** | `nothing to commit, working tree clean` |
| Expected directories present (`283` files) | **VERIFIED** | `tracewise` (98), `docs` (82), `frontend` (23), `tests` (16), `artifacts` (15), `logistics_platform` (14), `submission_video` (9), `scripts` (9), `data` (8), `fault_injector` (5) |
| Zero accidental cache/venv/DB/temp files | **VERIFIED** | `ACCIDENTAL_FILES=0` |
| `.gitignore` covers `.venv/`, `node_modules/`, DBs, env, scratch media | **VERIFIED** | `.gitignore` checked directly |
| `.gitattributes` protects calibration-hashed twin model | **VERIFIED** | `artifacts/twin_v2/twin_fingerprint_model_v2.json -text`; clone SHA-256 = `2309a28c...` (`CLONE_SHA256_MATCH=True`) |
| README local markdown links valid | **VERIFIED** | `6` checked, `0` broken |

---

## 3. Phase-by-Phase Implementation Audit

| Component | Status | Actual Files Verified | Notes |
| :--- | :--- | :--- | :--- |
| **Phase 1 — Live Operational Platform** | **VERIFIED** | `logistics_platform/` (`12` `.py` files) | 6 FastAPI services (`:8001–8006`), SQLite persistence, `traceparent`; tests pass live multiprocess flow |
| **Phase 2 — Fault Injection & Ground Truth** | **VERIFIED** | `fault_injector/` (`5` `.py` files) | 5 single + 10 pair faults, crash/restart recovery, isolated `ground_truth.db` |
| **Phase 3 — Learned Twin Fingerprints** | **VERIFIED** | `tracewise/twin/` (`10` `.py` files) | Frozen `twin_fingerprint_model_v2.json` SHA-256 matches exact expected hash; split isolation verified |
| **Phase 4 — Bayesian Differential Diagnosis** | **VERIFIED** | `tracewise/diagnosis/` (`10` `.py` files) | 16 hypotheses, covariance-aware Gaussian, marginalization for missing features |
| **Phase 5 — Conformal-Style Abstention** | **VERIFIED** | `tracewise/abstention/` (`12` `.py` files) | Finite-sample class-conditional conformal gate, calibration leakage checks |
| **Phase 6 — EIG Investigation Planner** | **VERIFIED** | `tracewise/investigation/` (`16` `.py` files) | 15-bin Gaussian CDF EIG, read-only connectors, `conformal_guarantee_preserved` flag |
| **Phase 7 — Evidence Verification & Commitments** | **VERIFIED** | `tracewise/evidence_verification/` (`14` `.py` files) | `canon-v1.0` SHA-256 chains, provenance validation, leave-one-out necessity |
| **Phase 8 — Counterfactual Fix Rehearsal** | **VERIFIED** | `tracewise/counterfactual/` (`15` `.py` files) | Isolated CRN twin, normal-envelope safety bounds, AST isolation test present |
| **8-Agent Orchestrator (`:8019`)** | **VERIFIED** | `tracewise/agents/` (`9` `.py` files, incl. `evidence_selector.py`) | Dynamic catalogue-driven Phase 6→7 selection; live Ollama test not re-run from clone (requires local Ollama) |
| **Phase 9 — Remediation & Approval Gate (`:8020`)** | **VERIFIED** | `tracewise/remediation/` (`11` `.py` files) | Fail-closed eligibility, 21-field package, `NOT_EXECUTED` SQLite `CHECK` + immutable triggers, AST isolation |
| **Remediation Assurance Arena** | **VERIFIED** | `tournament.py`, `rollback_simulator.py`, `assurance_passport.py` | Matched-seed CRN Pareto comparison, hard safety veto, simulated rollback, `canon-v1.0` SHA-256 passport & `HTTP 409` stale-hash protection |
| **Multi-Service Launcher** | **VERIFIED** | `scripts/run_full_stack.py` | Starts all 14 services (`8001–8007`, `8014–8020`); not yet documented in root `README.md` |
| **Full Live 14-Service Stack Restart from Clone** | **NOT VERIFIED** | — | Not re-launched from audit clone because host ports `8001–8007`, `8014–8020`, `5173` were already serving the active local instance |

---

## 4. Fresh Test & Build Results (Directly From GitHub Clone)

| Check | Exact Command | Result | Duration |
| :--- | :--- | :--- | ---: |
| **Full Backend Suite (Phases 1–9)** | `pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 tests/phase7 tests/phase8 tests/phase9 -v` (with `PYTHONPATH=D:\Projects\_tracewise_independent_audit`) | **`87 passed, 0 failed, 1 warning`** *(exit `0`)* | `124.59s` (`2:04`) |
| **Frontend Clean Install** | `cd frontend; npm ci --no-audit --no-fund` | **`added 72 packages`, `0` errors** *(exit `0`)* | `5s` |
| **Frontend TypeScript & Production Build** | `cd frontend; npm run build` (`tsc -b && vite build`) | **`1591 modules transformed`, `0` errors** (`dist/assets/index-Bvy-lAH_.css 14.20 kB`, `dist/assets/index-C1dc-uZ_.js 277.33 kB`) | `2.97s` |

*Single warning observed:* `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` (plus `pytest-asyncio` unset `asyncio_default_fixture_loop_scope` notice).

*Note:* The test runner used the host Python 3.11.5 venv interpreter (`D:\Projects\TRACEWISE-3.0-main\.venv\Scripts\pytest.exe`) strictly because the repository itself does not yet ship `requirements.txt` / `[project.dependencies]`.

---

## 5. Security & Reliability Findings

| Check | Status | Evidence |
| :--- | :--- | :--- |
| Cloud keys / tokens / private keys (`AWS`, `GH`, `sk-*`, PEM) | **VERIFIED CLEAN** | `0` hits across all staged non-binary files |
| Hardcoded local fault-controller default token | **PARTIALLY VERIFIED** | Present in `logistics_platform/common/fault_hooks.py:19`, mirrored in `frontend/src/App.tsx:203`, and referenced in `tests/phase2/test_unit_fault_injector.py:112` *(value intentionally redacted)* |
| Phase 9 endpoint authentication / RBAC | **PARTIALLY VERIFIED** | `tracewise/remediation/inference_service.py` has **no** auth middleware/Depends (`False`); acceptable on localhost-only demo, unsafe if exposed on a network |
| Ground-truth isolation & forbidden imports | **VERIFIED** | `0` forbidden imports in `tracewise/remediation` and `tracewise/counterfactual`; AST isolation tests pass in both `tests/phase8` and `tests/phase9` |
| Permanent non-execution (`NOT_EXECUTED`) | **VERIFIED** | `execution_enabled=False`, zero live operational write routes in Phase 9, SQLite `CHECK` constraint + immutable audit triggers (`RAISE(ABORT)`) |
| Hardcoded local Windows paths in code | **PARTIALLY VERIFIED** | `0` in core backend/frontend/`scripts/`; `3` hits in `submission_video/{build_video,capture_app,generate_audio}.py`; `20` total hits including historical `docs/` |

---

## 6. UI & Palette Verification

### Automated Colour Scan (`frontend/src/**/*.{ts,tsx,css}` in Fresh Clone)
- **Total unique hex codes:** **`34`**
- **`#16284C` (Deep Navy):** `21` occurrences
- **`#FFB547` (Warm Amber):** `21` occurrences
- **`#F7F2E8` (Cream White):** **`0` occurrences**
- **`#2C2830` (Charcoal Plum):** **`16` occurrences across `5` files**
  - `frontend/src/styles.css`: `6` occurrences (lines `6, 33, 35, 42, 52, 567`)
  - `frontend/src/components/BlastRadiusView.tsx`: `5` occurrences (lines `71, 83, 108, 109, 114`)
  - `frontend/src/components/ArenaView.tsx`: `2` occurrences (lines `170, 214`)
  - `frontend/src/components/OverviewView.tsx`: `2` occurrences (lines `295, 313`)
  - `frontend/src/components/AgenticWorkflowView.tsx`: `1` occurrence (line `27`)
- **`#FFFFFF` (Pure White):** **`18` occurrences across `3` files** (plus neutral grays `#F4F3F6`, `#ECEAF0`, `#DDDCE3`, `#554F5C`, `#665F6D`, `#CFCBD4`, `#E9E7EC`)

### Visual Rendering Verification Status
- **Fresh browser screenshot capture from audit clone:** **NOT VERIFIED** (not re-captured during this read-only audit; earlier genuine 1080p Chrome captures from the identical frontend source exist and were inspected in `submission_video/recordings/` and `submission_video/assets/qa_frames/`).
- **Known minor visual issue noted:** Inside `frontend/src/components/ArenaView.tsx`, the `x=0` rejected candidate label `NEGATIVE_CONTROL_NOOP@0.0` clips slightly at the left Y-axis edge in the Pareto SVG plot.

---

## 7. Submission Video Verification (Directly From Fresh Clone)

| File | Exists in Clone? | Size | Validity |
| :--- | :--- | ---: | :--- |
| `submission_video/TRACEWISE_3.0_Final_Submission_Video.mp4` | **VERIFIED** | `31.28 MB` | `00:03:04.07`, `1920×1080`, `30 fps`, `h264 (High)`, `yuv420p`, `aac 48000 Hz stereo 196 kb/s`, **`0` decode errors (`exit=0`)** |
| `submission_video/TRACEWISE_3.0_Voiceover.wav` | **VERIFIED** | `33.71 MB` | Present & intact |
| `submission_video/TRACEWISE_3.0_Narration_Script.md` | **VERIFIED** | `5.4 KB` | Matches audit docs & distinguishes live vs. fixture |
| `submission_video/TRACEWISE_3.0_Storyboard.md` | **VERIFIED** | `3.4 KB` | Present & intact |
| `submission_video/TRACEWISE_3.0_Subtitles.srt` | **VERIFIED** | `5.1 KB` | Present & intact |
| `submission_video/TRACEWISE_3.0_Video_Production_Report.md` | **VERIFIED** | `7.7 KB` | Present & intact |

- **Factual accuracy:** Video narration and badges honestly separate `LIVE_OPERATIONAL` (`EXP_E1CF4EEB22` / `WF_E3AF8542A4` / `PKG_6920F3B2A1`) from `EVALUATION_FIXTURE` (`EXP_R2B_89447C` / `PKG_5E18D5C12B`), state the small unknown-cohort limitation (`0/20`, not a universal guarantee), and accurately state `NOT_EXECUTED`.
- **Minor documented timing note:** At `01:09` in Scene 4, right before the automated Playwright dropdown selection fires, `Live Agentic Workflow` briefly shows `WF_EA7854C3D7` before switching to `WF_E3AF8542A4` / `PKG_6920F3B2A1`.
- **Manual audio listening:** Full decode integrity verified programmatically (`0` errors); human speaker playback check recommended prior to portal upload.

---

## 8. Issues Register

### HIGH Severity
1. **Missing Python Dependency Specification**
   - **File:** `pyproject.toml` (missing `[project.dependencies]`; no `requirements.txt`)
   - **Evidence:** `pyproject.toml` has only metadata and `[tool.pytest.ini_options]`; `requirements.txt` does not exist.
   - **Why it matters:** External judges cloning the repo cannot reproducibly install dependencies (`fastapi`, `uvicorn`, `pydantic`, `numpy`, `scipy`, `sqlalchemy`, `httpx`, `requests`, `opentelemetry-api`, `opentelemetry-sdk`, `pytest`, `pytest-asyncio`).
   - **Recommended fix:** Add `[project.dependencies]` and `[project.optional-dependencies].dev` in `pyproject.toml` (or add a pinned `requirements.txt`).

2. **Outdated Root `README.md` (Level 01 Only)**
   - **File:** `README.md` (lines 44–55, 83–91, 105–150, 161, 196, 205)
   - **Evidence:** Does not mention Phase 9 (`:8020`), `scripts/run_full_stack.py`, Remediation Assurance Arena, Hypothesis Duel, Blast Radius, Assurance Passport, `tests/phase9/` (`87` tests — still lists `62`), or `submission_video/`; still lists Phase 9 as *Future Work*.
   - **Why it matters:** First thing judges read on GitHub — currently undersells Level 02 & Round 2 and omits the `:8020` startup command and video link.
   - **Recommended fix:** Update `README.md` with the 14-service `scripts/run_full_stack` quick start, Phase 9 / Arena overview, `87` passing tests, link to `submission_video/TRACEWISE_3.0_Final_Submission_Video.mp4`, and updated `vite` proxy range (`:8001–8007`, `:8014–8020`).

### MEDIUM Severity
3. **Palette Divergence From Strict `#16284C / #FFB547 / #F7F2E8` Requirement**
   - **Files:** `frontend/src/styles.css` (6 hits `#2C2830`), `BlastRadiusView.tsx` (5), `ArenaView.tsx` (2), `OverviewView.tsx` (2), `AgenticWorkflowView.tsx` (1)
   - **Evidence:** `#F7F2E8` appears `0` times, `#2C2830` appears `16` times, `#FFFFFF` appears `18` times (`34` total hexes).
   - **Why it matters:** Violates the audit's strict `#16284C / #FFB547 / #F7F2E8` constraint if enforced strictly by branding rules (note: reflects the team's subsequent request to restore `#2C2830`).
   - **Recommended fix:** Confirm which final palette is desired (`#2C2830` vs `#F7F2E8`) and align either the UI or the design requirement document.

4. **Missing Server-Side Auth on Phase 9 Endpoints**
   - **File:** `tracewise/remediation/inference_service.py`
   - **Evidence:** No auth middleware / `Depends` / `Header` checks; approval decisions accept self-declared `approver_id`.
   - **Why it matters:** Safe only on trusted localhost demos; would allow unauthorized review spoofing if exposed on a shared network.
   - **Recommended fix:** Document localhost-only scope clearly or add token/OIDC auth before any non-local deployment.

5. **Hardcoded Local Fault-Controller Default Token**
   - **Files:** `logistics_platform/common/fault_hooks.py:19`, `frontend/src/App.tsx:203`, `tests/phase2/test_unit_fault_injector.py:112`
   - **Evidence:** Default literal fallback string present in repo *(redacted here)*.
   - **Why it matters:** Predictable local token if someone exposes port `8007` outside `127.0.0.1`.
   - **Recommended fix:** Require env var configuration outside tests and avoid baking default tokens into frontend state.

### LOW Severity
6. **Hardcoded Windows Paths in Video Reproduction Scripts**
   - **Files:** `submission_video/build_video.py:21`, `capture_app.py:13`, `generate_audio.py:17`
   - **Evidence:** References `d:\Projects\TRACEWISE-3.0-main\submission_video`.
   - **Why it matters:** Only affects re-rendering the video on another machine, not running TRACEWISE itself.
   - **Recommended fix:** Replace with `pathlib.Path(__file__).resolve().parent`.

7. **Pareto Scatter Plot Left Label Clipping**
   - **File:** `frontend/src/components/ArenaView.tsx`
   - **Evidence:** `NEGATIVE_CONTROL_NOOP@0.0` clips slightly past the left Y-axis edge at `x=0`.
   - **Why it matters:** Minor cosmetic polish only.
   - **Recommended fix:** Set SVG `textAnchor={cx < PL + 60 ? "start" : "middle"}`.

8. **Pre-existing Pytest/Starlette Deprecation Warnings**
   - **Files:** Test suite (`StarletteDeprecationWarning` on `TestClient` + unset `asyncio_default_fixture_loop_scope`).
   - **Recommended fix:** Set `asyncio_default_fixture_loop_scope = "function"` in `pyproject.toml`.

9. **Docker Compose Not Runtime-Verified on This Host**
   - **File:** `logistics_platform/docker-compose.yml`
   - **Evidence:** File exists in repo, not tested because Docker is absent on this Windows machine.

---

## 9. Missing Submission Requirements Summary
- Python dependency lock / `requirements.txt` or `[project.dependencies]` in `pyproject.toml`.
- Up-to-date root `README.md` covering Level 02 (Phase 9), Remediation Assurance Arena, `scripts/run_full_stack.py`, `87` tests, and link to the submission video.
- Optional: screenshots/GIFs linked directly in `README.md` for instant judge scanning.

---

## 10. Honest Answer to the Final Question

> **"If the judges clone this exact GitHub repository today, can they understand, install, run, test and evaluate TRACEWISE 3.0 without depending on our local machine or undocumented setup?"**

**Not smoothly yet — they can *test and build* the code once dependencies are manually installed, and *watch* the valid 1080p video immediately, but they would hit two avoidable friction points:**
1. **`pip install` gap:** Because `pyproject.toml` lacks `[project.dependencies]` and there is no `requirements.txt`, judges must manually read `README.md` (and even then discover `opentelemetry-api`, `opentelemetry-sdk`, and `requests` aren't listed there!).
2. **Stale `README.md`:** A judge reading only the GitHub landing page will think Phase 9 (`:8020`), Remediation Assurance Arena, Hypothesis Duel, Blast Radius, Assurance Passport, and the submission video are still *Future Work* or missing — even though they are all actually built, tested, and pushed!

### Final Verdict: **`READY AFTER MINOR FIXES`**

Adding `[project.dependencies]` / `requirements.txt` and updating `README.md` (~15 minutes of work, zero algorithm changes!) will immediately elevate this repository to **`READY FOR SUBMISSION`**.
