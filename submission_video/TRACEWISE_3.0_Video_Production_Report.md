# TRACEWISE 3.0 — Submission Video Production & QA Report

**Event:** IITM FedEx SMART Center Hackathon 2027 (Level 02 — Complete Solution)  
**Production Date:** 2026-12-29  
**Output Directory:** `d:\Projects\TRACEWISE-3.0-main\submission_video\`  
**Visual Identity:** Deep Navy (`#16284C`), Warm Amber (`#FFB547`), Cream White (`#F7F2E8`) and tonal variations only  
**Project Integrity:** Zero modifications made to backend services, Phase 1–9 algorithms, trained models, datasets, calibration files, or safety gates. Video tooling was installed inside an isolated environment (`submission_video\.venv_video\`).

---

## 1. Deliverables Produced

| # | File | Size | Purpose |
| :--- | :--- | ---: | :--- |
| 1 | `TRACEWISE_3.0_Final_Submission_Video.mp4` | **31.28 MB** | Primary upload-ready Full HD MP4 (H.264 / AAC) |
| 2 | `TRACEWISE_3.0_Voiceover.wav` | **33.71 MB** | Mastered stereo narration track (48 kHz, PCM 16-bit) |
| 3 | `TRACEWISE_3.0_Narration_Script.md` | **5.4 KB** | Scene-wise narration script + audit fact-check mapping |
| 4 | `TRACEWISE_3.0_Storyboard.md` | **3.4 KB** | Complete visual & audio storyboard |
| 5 | `TRACEWISE_3.0_Subtitles.srt` | **5.1 KB** | Synchronized SRT caption file matched to final TTS timing |
| 6 | `TRACEWISE_3.0_Video_Production_Report.md` | — | This QA and production summary |

### Supporting Reproducibility Assets (Inside `submission_video/`)
- `generate_audio.py` — Neural TTS synthesis (`edge-tts`), NaN-safe ambient music synthesis (`numpy` DSP), pacing (`atempo=1.18`), timing manifest (`audio/timing.json`), and SRT generation.
- `capture_app.py` — Playwright/Chrome 1920×1080 real app screen recording script.
- `build_video.py` — Motion-graphics renderer, frame compositor, top presentation bar, subtitles, crossfades, and final FFmpeg mux.
- `recordings/scene4_live_demo.webm` (**18.35 MB**) & `recordings/scene5_arena.webm` (**20.83 MB**) — Raw genuine 1920×1080 Chrome captures from `http://127.0.0.1:5173/`.

---

## 2. Technical Specifications (Verified via FFmpeg Probe)

- **Duration:** **`00:03:04.04`** (`184.04s`, 5,522 frames — inside the 2:30–3:15 target window)
- **Video Stream:** `h264 (High)`, `avc1`, `1920×1080` progressive, `30 fps`, `yuv420p`, `1221 kb/s`, `+faststart`
- **Audio Stream:** `aac (LC)`, `mp4a`, `48000 Hz`, stereo, `192 kb/s`
- **Voice-Over Engine:** Microsoft Edge Neural TTS — **`en-US-AndrewNeural`** (pitch-preserved `atempo=1.18` pacing for crisp keynote cadence; no API key required)
- **Background Music:** Original royalty-free ambient pad score generated in pure Python (`numpy` DSP), softly ducked beneath narration (`volume=0.16`, `loudnorm=I=-16`, `alimiter=0.95`)
- **Audio Integrity (`volumedetect`):** `mean_volume: -24.8 dB`, `max_volume: -7.3 dB`, `17,668,096` samples, **0 NaN / 0 clipping / 0 decode errors**.

---

## 3. Scene Timing Breakdown

| Scene | Title | Start | End | Duration | Source Type |
| :--- | :--- | ---: | ---: | ---: | :--- |
| 1 | Cinematic Opening | `0:00.0` | `0:11.0` | `11.04s` | Custom 1080p motion graphics |
| 2 | The Problem | `0:11.0` | `0:31.0` | `19.98s` | Custom 1080p motion graphics |
| 3 | Core Innovation (8-Stage Architecture) | `0:31.0` | `0:57.4` | `26.34s` | Custom 1080p motion graphics |
| 4 | Live System Demonstration | `0:57.4` | `1:33.3` | `35.93s` | **Genuine Chrome capture (`LIVE_OPERATIONAL`)** |
| 5 | Remediation Assurance Arena | `1:33.3` | `2:06.1` | `32.76s` | **Genuine Chrome capture (`EVALUATION_FIXTURE`)** |
| 6 | Research Validation & Safety | `2:06.1` | `2:41.5` | `35.46s` | Custom 1080p animated data viz |
| 7 | Closing & Brand Outro | `2:41.5` | `3:04.1` | `22.58s` | Custom 1080p brand outro |

---

## 4. Factual & Source Accuracy Verification

Every technical metric and scenario ID shown in the narration, motion graphics, and screen recordings matches `docs/TRACEWISE_3_FINAL_MASTER_REPORT.md` and `docs/TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md`:

- **Scene 4 (`LIVE_OPERATIONAL`):** Real persisted `broker_backlog` run `EXP_E1CF4EEB22` / `WF_E3AF8542A4` (`8/8` `qwen2.5:3b` agents, `3` live Phase 6 queries `Q_BROKER_QUEUE`, `Q_CONSUMER_LAT`, `Q_TELEMETRY_HEALTH`, Phase 5 `AMBIGUOUS_DIAGNOSIS`, Phase 7 `INCONCLUSIVE_VERIFICATION`, Phase 8 `UNSUPPORTED_DIAGNOSIS`, Coordinator `ABSTAIN`, Phase 9 `PKG_6920F3B2A1` `BLOCKED_INELIGIBLE`, `execution_status=NOT_EXECUTED`).
- **Scene 5 (`EVALUATION_FIXTURE`):** Clearly labeled simulated evaluation fixture showing Hypothesis Duel, Blast Radius SVG topology, live matched-seed CRN Tournament & Rollback simulation (`:8020`), and real `PKG_5E18D5C12B` (`PAIR::consumer_slowdown+schema_corruption`, `APPROVED_NOT_EXECUTED`, canonical SHA-256 Assurance Passport verified live, `NOT_EXECUTED`).
- **Scene 6 (Verified Metrics):** `16` learned classes, `400` live Phase 3 experiments, `0.7937` expanded twin match (`n=160`), `0.7937` Bayesian Top-1 (`n=160`), `0.9313` Top-3 (`n=160`), `0` false accepts across `20` evaluated unknown cases (explicitly noting small sample / Wilson 95% CI `[0, 0.161]` is not a universal zero-risk guarantee), `1.81` vs `3.85` Phase 6 queries, `31/31` Phase 8 controlled eval, **`87/87` automated tests passed (`0` failed)**.

---

## 5. Quality Assurance Findings & Fixes Applied

### Issues Caught During QA & Resolved Before Final Export
1. **Ambient Music `NaN` Power Warning (Pass 1):** `np.sin(np.pi * 1.0) ** 1.4` triggered floating-point `NaN` at chord boundaries. Fixed with `np.maximum(0.0, np.sin(...)) ** 1.4` and verified `np.isfinite(stereo).all()`.
2. **Duration Adjustment (Pass 1):** Initial narration paced at `-2%` ran `3:40`, exceeding the `2:30–3:15` target. Pitch-preserved FFmpeg `atempo=1.18` brought the final video to **`3:04.04`**, centered inside the requested window.
3. **Missing Unicode Glyph in Scene 2 (Visual Frame QA):** Bahnschrift rendered `≠` as a missing-glyph box `□` in `"Highest Probability ≠ Correct Cause"`. Replaced with **`"Highest Probability Is Not Enough"`** and verified visually in `qa_s2_problem_v2.png`.
4. **Top-Right Overlay Overlap in Scenes 4 & 5 (Visual Frame QA):** Floating source pills slightly overlapped the app's `Pause Polling` / `Refresh` buttons. Moved both source badges and key-fact chips into a dedicated solid **`52px` Deep Navy presentation header bar** above the scaled live recording; verified unobstructed in `qa_s4_live_v2.png`, `qa_s4_abstain_v2.png`, and `qa_s5_arena_v2.png`.
5. **Arena Chip Label Precision (Visual Frame QA):** Updated Scene 5's chip during the `broker_backlog` Arena clip from `"3 Pareto-Optimal Options"` (which refers to `PKG_5E18D5C12B`'s pair fault) to **`"Matched-Seed CRN · Pareto Trade-Offs & Veto"`** so on-screen text matches the exact displayed scenario (`2` Pareto options for `broker_backlog`).

### Minor Documented Notes
- **Brief Dropdown Transition Frame in Scene 4:** At `01:09` right before the automated Playwright dropdown selection fires, `Live Agentic Workflow` briefly shows the most recent persisted workflow (`WF_EA7854C3D7`) before switching to `WF_E3AF8542A4` and displaying `PKG_6920F3B2A1` (`EXP_E1CF4EEB22`, `BLOCKED_INELIGIBLE`).
- **Live App Pareto Scatter Plot Left Label:** On `broker_backlog`, the `x=0` rejected candidate label `NEGATIVE_CONTROL_NOOP@0.0` trims slightly on the left edge inside the live app's SVG plot (`ArenaView.tsx`). Left untouched during video production to keep the frozen frontend unmodified.
- **Automated Human Listening Note:** Audio integrity (`volumedetect`, zero clipping, exact duration/sample lock) and frame-by-frame visual QA were verified programmatically and via extracted PNG inspection. A quick manual playback pass before portal upload is recommended to confirm subjective voice-over/music preference.
