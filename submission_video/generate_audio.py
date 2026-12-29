"""Generate natural neural voice-over, original ambient background music,
timing manifest, and synchronized SRT subtitles for TRACEWISE 3.0."""

from __future__ import annotations

import asyncio
import json
import math
import pathlib
import subprocess
import wave
from dataclasses import dataclass

import imageio_ffmpeg
import numpy as np

OUT_DIR = pathlib.Path(r"d:\Projects\TRACEWISE-3.0-main\submission_video")
AUDIO_DIR = OUT_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_RATE = 48000


@dataclass
class SceneScript:
    scene_id: int
    slug: str
    title: str
    narration: str
    lead_pad_sec: float = 0.45
    tail_pad_sec: float = 0.65
    captions: list[tuple[str, str]] = None  # optional manual split chunks


SCENES: list[SceneScript] = [
    SceneScript(
        1,
        "opening",
        "Cinematic Opening",
        (
            "Modern distributed systems are deeply interconnected. "
            "When a failure occurs, dashboards reveal symptoms—not causes. "
            "And acting on the wrong fix introduces even greater operational risk."
        ),
        lead_pad_sec=0.8,
        tail_pad_sec=0.9,
    ),
    SceneScript(
        2,
        "problem",
        "The Problem",
        (
            "In a live logistics pipeline, a slow consumer, a broker backlog, or corrupted schemas "
            "can all trigger cascading latency and errors. "
            "Telemetry is often correlated, incomplete, or ambiguous. "
            "Conventional classifiers—and ungrounded language models—suffer from closed-world overconfidence, "
            "choosing an incorrect root cause simply because it ranks highest."
        ),
        lead_pad_sec=0.35,
        tail_pad_sec=0.7,
    ),
    SceneScript(
        3,
        "innovation",
        "Our Core Innovation",
        (
            "Introducing TRACEWISE 3.0—Calibrated Differential Reenactment for Root-Cause Diagnosis. "
            "Our core principle is simple: a diagnosis must never be accepted just because it has the highest probability. "
            "It must also be statistically consistent with a learned operational twin. "
            "TRACEWISE combines Bayesian differential diagnosis, conformal-style abstention, "
            "information-gain investigation, cryptographic evidence verification, counterfactual rehearsal, "
            "and mandatory human approval."
        ),
        lead_pad_sec=0.35,
        tail_pad_sec=0.75,
    ),
    SceneScript(
        4,
        "live_demo",
        "Live System Demonstration",
        (
            "Here is the live TRACEWISE platform running fourteen local services and eight Ollama agents "
            "powered by Qwen 2.5 3B. "
            "During a fresh live operational broker backlog experiment—EXP E1CF4EEB22—"
            "all eight agents coordinate in real time, and Phase 6 dynamically executes three read-only investigation queries. "
            "The Bayesian model surfaces competing hypotheses, while the conformal gate detects ambiguity and abstains. "
            "Phase 7 reports inconclusive verification, Phase 8 refuses unsupported rehearsal, "
            "and Phase 9 blocks remediation. "
            "Abstention is a safety feature—preventing unsupported action."
        ),
        lead_pad_sec=0.4,
        tail_pad_sec=0.8,
    ),
    SceneScript(
        5,
        "arena",
        "Remediation Assurance Arena",
        (
            "When a diagnosis is verified—shown here using a clearly labeled evaluation fixture "
            "for a consumer slowdown and schema corruption pair—the Remediation Assurance Arena activates. "
            "Hypothesis Duel compares competing faults and next-best queries. "
            "Blast Radius maps observed and inferred service dependencies. "
            "The matched-seed tournament compares candidates, vetoing unsafe fixes "
            "and surfacing three non-dominated Pareto-optimal trade-offs for human review. "
            "Rollback is rehearsed in simulation, a canonical SHA-256 Assurance Passport binds the approval, "
            "and execution permanently stays NOT EXECUTED."
        ),
        lead_pad_sec=0.4,
        tail_pad_sec=0.8,
    ),
    SceneScript(
        6,
        "validation",
        "Research Validation & Safety",
        (
            "Evaluated across sixteen learned operational classes and four hundred live Phase 3 experiments, "
            "TRACEWISE achieves 0.7937 nearest-fingerprint match and 0.7937 Bayesian Top-1 accuracy—"
            "with 0.9313 Top-3 accuracy—on the untouched one-hundred-sixty-run evaluation set. "
            "Conformal abstention recorded zero false accepts across twenty evaluated unknown cases, "
            "though this small cohort is not a universal guarantee. "
            "All eighty-seven automated tests pass, with SHA-256 integrity, fail-closed gating, "
            "and zero automatic remediation."
        ),
        lead_pad_sec=0.4,
        tail_pad_sec=0.85,
    ),
    SceneScript(
        7,
        "closing",
        "Closing",
        (
            "TRACEWISE does not simply guess a root cause. "
            "It verifies whether the evidence supports the diagnosis, investigates when uncertainty remains, "
            "rehearses remediation safely in simulation, and stops at the human approval gate. "
            "TRACEWISE 3.0. Evidence-Driven. Uncertainty-Aware. Human-Controlled. "
            "IITM FedEx SMART Center Hackathon 2027."
        ),
        lead_pad_sec=0.45,
        tail_pad_sec=2.6,
    ),
]


def split_into_caption_chunks(text: str, max_chars: int = 86) -> list[str]:
    """Split narration cleanly at sentence/clause boundaries for readable captions."""
    import re
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    chunks: list[str] = []
    for sent in sentences:
        if len(sent) <= max_chars:
            chunks.append(sent)
            continue
        # split at em-dash / comma boundaries
        parts = [p.strip() for p in re.split(r"(?<=—)|(?<=,)\s+", sent) if p.strip()]
        buf = ""
        for p in parts:
            sep = "" if (not buf or buf.endswith("—")) else " "
            if len(buf) + len(sep) + len(p) <= max_chars:
                buf = f"{buf}{sep}{p}"
            else:
                if buf:
                    chunks.append(buf)
                # if single part is still very long, wrap by words
                if len(p) > max_chars:
                    words = p.split()
                    wbuf = ""
                    for w in words:
                        if len(wbuf) + (1 if wbuf else 0) + len(w) <= max_chars:
                            wbuf = f"{wbuf} {w}".strip()
                        else:
                            chunks.append(wbuf)
                            wbuf = w
                    buf = wbuf
                else:
                    buf = p
        if buf:
            chunks.append(buf)
    return chunks


def normalize_for_tts(text: str) -> str:
    """Improve pronunciation of technical IDs & abbreviations for natural TTS."""
    repl = {
        "TRACEWISE 3.0": "Tracewise 3.0",
        "EXP E1CF4EEB22": "experiment E 1 C F, 4 E E B, 2 2",
        "SHA-256": "S H A 256",
        "IITM FedEx": "I I T Madras FedEx",
        "0.7937": "0.7937",
        "0.9313": "0.9313",
        "NOT EXECUTED": "not executed",
        "Qwen 2.5 3B": "Qwen 2.5, 3B",
        "—": ", ",
    }
    out = text
    for k, v in repl.items():
        out = out.replace(k, v)
    return out


async def synthesize_edge_tts(text: str, mp3_path: pathlib.Path, voice: str, rate: str = "-3%") -> bool:
    import edge_tts
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch="-1Hz")
    await communicate.save(str(mp3_path))
    return mp3_path.exists() and mp3_path.stat().st_size > 1000


def mp3_to_wav(mp3_path: pathlib.Path, wav_path: pathlib.Path) -> None:
    cmd = [
        FFMPEG, "-y", "-i", str(mp3_path),
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_wav_mono(wav_path: pathlib.Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        assert wf.getnchannels() == 1 and wf.getsampwidth() == 2
        frames = wf.readframes(wf.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def write_wav_stereo(wav_path: pathlib.Path, data_stereo: np.ndarray) -> None:
    clipped = np.clip(data_stereo, -0.99, 0.99)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def synthesize_sapi_fallback(text: str, wav_path: pathlib.Path) -> None:
    ps = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = -1
try {{ $s.SelectVoice('Microsoft Zira Desktop') }} catch {{}}
$s.SetOutputToWaveFile('{wav_path}')
$s.Speak(@'
{text}
'@)
$s.Dispose()
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    tmp = wav_path.with_suffix(".norm.wav")
    mp3_to_wav(wav_path, tmp)
    tmp.replace(wav_path)


def format_srt_ts(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_ambient_music(total_sec: float, scene_starts: list[float], out_path: pathlib.Path) -> None:
    """Compose a warm, restrained, royalty-free corporate-tech ambient pad score."""
    rng = np.random.default_rng(2027)
    n = int(math.ceil(total_sec * SAMPLE_RATE))
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

    # Warm suspended chords in D minor / F major / Bb / C / A minor (executive documentary mood)
    chords = [
        [146.83, 220.00, 261.63, 329.63],  # Dm9-ish
        [174.61, 220.00, 261.63, 349.23],  # Fmaj
        [116.54, 174.61, 233.08, 293.66],  # Bbmaj
        [130.81, 196.00, 261.63, 329.63],  # Cmaj
        [146.83, 220.00, 293.66, 349.23],  # Dm
        [130.81, 196.00, 246.94, 293.66],  # C/G-ish
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7 resolution
    ]

    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    chord_len = 8.0
    num_chords = int(math.ceil(total_sec / chord_len))
    for i in range(num_chords):
        st = i * chord_len
        en = min(total_sec, (i + 1) * chord_len + 1.8)
        idx0 = int(st * SAMPLE_RATE)
        idx1 = min(n, int(en * SAMPLE_RATE))
        if idx1 <= idx0:
            continue
        seg_t = t[idx0:idx1] - st
        dur = max(float(seg_t[-1]), 1e-3)
        env = np.maximum(0.0, np.sin(np.pi * np.clip(seg_t / dur, 0.0, 1.0))) ** 1.4
        notes = chords[i % len(chords)]
        pad_l = np.zeros_like(seg_t)
        pad_r = np.zeros_like(seg_t)
        for j, freq in enumerate(notes):
            detune = 1.0 + (j - 1.5) * 0.0018
            ph_l = 2 * np.pi * freq * seg_t
            ph_r = 2 * np.pi * freq * detune * seg_t + 0.35 * j
            # gentle warm fundamental + soft 2nd harmonic
            amp = 0.22 / len(notes) if j > 0 else 0.30 / len(notes)
            pad_l += amp * (np.sin(ph_l) + 0.16 * np.sin(2 * ph_l))
            pad_r += amp * (np.sin(ph_r) + 0.16 * np.sin(2 * ph_r))
        left[idx0:idx1] += pad_l * env
        right[idx0:idx1] += pad_r * env

    # Subtle rhythmic soft pulse (very restrained marimba-like ping every 1.0s)
    pulse_times = np.arange(0.5, total_sec - 1.5, 1.0)
    for k, pt in enumerate(pulse_times):
        idx0 = int(pt * SAMPLE_RATE)
        plen = int(0.85 * SAMPLE_RATE)
        idx1 = min(n, idx0 + plen)
        if idx1 <= idx0:
            continue
        st = np.arange(idx1 - idx0, dtype=np.float32) / SAMPLE_RATE
        chord = chords[int(pt // chord_len) % len(chords)]
        f = chord[(k % len(chord))] * 2.0
        env = np.exp(-st * 4.5) * (1.0 - np.exp(-st * 90.0))
        ping = 0.022 * np.sin(2 * np.pi * f * st) * env
        pan = 0.5 + 0.32 * math.sin(k * 0.7)
        left[idx0:idx1] += ping * (1.0 - pan * 0.5)
        right[idx0:idx1] += ping * (0.5 + pan * 0.5)

    # Gentle crystalline swell on scene transitions
    for st in scene_starts[1:]:
        idx0 = int(max(0.0, st - 0.15) * SAMPLE_RATE)
        slen = int(1.4 * SAMPLE_RATE)
        idx1 = min(n, idx0 + slen)
        if idx1 <= idx0:
            continue
        tt = np.arange(idx1 - idx0, dtype=np.float32) / SAMPLE_RATE
        env = np.exp(-tt * 2.6) * (1.0 - np.exp(-tt * 35.0))
        chime = 0.032 * (np.sin(2 * np.pi * 587.33 * tt) + 0.5 * np.sin(2 * np.pi * 880.0 * tt)) * env
        left[idx0:idx1] += chime
        right[idx0:idx1] += chime * 0.9

    # Subtle noise floor warmth omitted for ultra-clean speech clarity; apply smooth fade in/out
    fade_in = np.clip(t / 1.8, 0.0, 1.0)
    fade_out = np.clip((total_sec - t) / 3.2, 0.0, 1.0)
    master = fade_in * fade_out

    # Normalize cleanly to -6 dBFS peak (mixed quieter during final FFmpeg pass)
    stereo = np.stack([left * master, right * master], axis=1)
    assert np.isfinite(stereo).all(), "Music buffer contains NaN/Inf!"
    peak = float(np.max(np.abs(stereo))) + 1e-6
    stereo = (stereo / peak) * 0.45
    write_wav_stereo(out_path, stereo)


async def main() -> None:
    voices_to_try = [
        "en-US-AndrewNeural",
        "en-IN-PrabhatNeural",
        "en-US-BrianNeural",
        "en-US-GuyNeural",
    ]
    selected_voice = None
    test_mp3 = AUDIO_DIR / "_probe.mp3"
    try:
        for v in voices_to_try:
            try:
                ok = await synthesize_edge_tts("Testing voice readiness.", test_mp3, v)
                if ok:
                    selected_voice = v
                    print(f"Selected Edge Neural TTS voice: {v}")
                    break
            except Exception as e:
                print(f"Voice {v} unavailable: {e}")
    finally:
        if test_mp3.exists():
            test_mp3.unlink()

    use_sapi = selected_voice is None
    if use_sapi:
        print("WARN: Edge TTS unavailable; falling back to Windows SAPI voice.")
        selected_voice = "Windows SAPI (Microsoft Zira Desktop)"

    timeline = []
    full_voice_parts = []
    srt_entries = []
    srt_idx = 1
    cursor = 0.0

    for sc in SCENES:
        mp3_p = AUDIO_DIR / f"scene_{sc.scene_id:02d}_{sc.slug}.mp3"
        wav_p = AUDIO_DIR / f"scene_{sc.scene_id:02d}_{sc.slug}.wav"
        spoken_text = normalize_for_tts(sc.narration)

        if not wav_p.exists() or wav_p.stat().st_size < 4000:
            if not use_sapi:
                last_err = None
                for attempt in range(1, 5):
                    try:
                        await synthesize_edge_tts(spoken_text, mp3_p, selected_voice, rate="-2%")
                        mp3_to_wav(mp3_p, wav_p)
                        last_err = None
                        break
                    except Exception as e:
                        last_err = e
                        print(f"  Retry {attempt}/4 for Scene {sc.scene_id}: {e}")
                        await asyncio.sleep(2.0 * attempt)
                if last_err is not None:
                    print(f"  Edge TTS retries exhausted for Scene {sc.scene_id}; trying fallback voice.")
                    await synthesize_edge_tts(spoken_text, mp3_p, "en-IN-PrabhatNeural", rate="-2%")
                    mp3_to_wav(mp3_p, wav_p)
            else:
                synthesize_sapi_fallback(spoken_text, wav_p)
        else:
            print(f"  Reusing cached {wav_p.name}")

        samples = read_wav_mono(wav_p)
        speech_dur = len(samples) / SAMPLE_RATE
        # slight high-clarity normalization per clip
        peak = float(np.max(np.abs(samples))) + 1e-6
        samples = (samples / peak) * 0.86

        lead = np.zeros(int(round(sc.lead_pad_sec * SAMPLE_RATE)), dtype=np.float32)
        tail = np.zeros(int(round(sc.tail_pad_sec * SAMPLE_RATE)), dtype=np.float32)
        scene_audio = np.concatenate([lead, samples, tail])
        scene_dur = len(scene_audio) / SAMPLE_RATE

        speech_start = cursor + sc.lead_pad_sec
        speech_end = speech_start + speech_dur

        # Distribute caption chunks proportionally by character count
        chunks = split_into_caption_chunks(sc.narration, max_chars=82)
        total_chars = sum(len(c) for c in chunks) or 1
        c_cursor = speech_start
        scene_captions = []
        for ch in chunks:
            cdur = speech_dur * (len(ch) / total_chars)
            c_end = min(speech_end, c_cursor + cdur)
            scene_captions.append({"start": round(c_cursor, 3), "end": round(c_end, 3), "text": ch})
            srt_entries.append(
                f"{srt_idx}\n{format_srt_ts(c_cursor)} --> {format_srt_ts(c_end)}\n{ch}\n"
            )
            srt_idx += 1
            c_cursor = c_end

        timeline.append({
            "scene_id": sc.scene_id,
            "slug": sc.slug,
            "title": sc.title,
            "start": round(cursor, 3),
            "end": round(cursor + scene_dur, 3),
            "duration": round(scene_dur, 3),
            "speech_start": round(speech_start, 3),
            "speech_end": round(speech_end, 3),
            "speech_duration": round(speech_dur, 3),
            "narration": sc.narration,
            "captions": scene_captions,
        })
        full_voice_parts.append(scene_audio)
        cursor += scene_dur
        print(f"Scene {sc.scene_id} ({sc.slug}): speech={speech_dur:.2f}s, total={scene_dur:.2f}s")

    full_voice = np.concatenate(full_voice_parts)
    voice_stereo = np.stack([full_voice, full_voice], axis=1)
    voice_wav = OUT_DIR / "TRACEWISE_3.0_Voiceover.wav"
    write_wav_stereo(voice_wav, voice_stereo)

    total_duration = len(full_voice) / SAMPLE_RATE
    music_wav = AUDIO_DIR / "background_music.wav"
    generate_ambient_music(total_duration, [s["start"] for s in timeline], music_wav)

    srt_path = OUT_DIR / "TRACEWISE_3.0_Subtitles.srt"
    srt_path.write_text("\n".join(srt_entries), encoding="utf-8")

    manifest = {
        "voice": selected_voice,
        "sample_rate": SAMPLE_RATE,
        "total_duration": round(total_duration, 3),
        "voiceover_wav": str(voice_wav),
        "music_wav": str(music_wav),
        "srt_path": str(srt_path),
        "scenes": timeline,
    }
    (AUDIO_DIR / "timing.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"DONE: total_duration={total_duration:.2f}s ({total_duration/60:.2f} min)")


if __name__ == "__main__":
    asyncio.run(main())
