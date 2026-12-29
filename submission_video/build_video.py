"""Render the complete 1920x1080 @ 30fps TRACEWISE 3.0 submission video MP4
combining animated motion-graphics scenes, genuine Chrome screen recordings,
neural English voice-over, subtle ambient background music, overlays, and subtitles.

STRICT VISUAL IDENTITY: Deep Navy #16284C, Warm Amber #FFB547, Cream White #F7F2E8.
"""

from __future__ import annotations

import json
import math
import pathlib
import subprocess
import sys
from typing import Callable

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = pathlib.Path(r"d:\Projects\TRACEWISE-3.0-main\submission_video")
AUDIO_DIR = OUT_DIR / "audio"
REC_DIR = OUT_DIR / "recordings"
WORK_DIR = OUT_DIR / "assets"
WORK_DIR.mkdir(parents=True, exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H = 1920, 1080
FPS = 30

# STRICT 3-FAMILY PALETTE (Deep Navy, Warm Amber, Cream White + tonal variations)
NAVY_950 = (12, 24, 48)
NAVY_900 = (17, 32, 61)
NAVY_800 = (22, 40, 76)       # #16284C
NAVY_700 = (30, 52, 97)
NAVY_600 = (41, 68, 122)
NAVY_400 = (99, 120, 159)
NAVY_300 = (142, 158, 185)
NAVY_200 = (186, 196, 214)

AMBER_600 = (196, 127, 15)
AMBER_500 = (255, 181, 71)    # #FFB547
AMBER_400 = (255, 196, 107)
AMBER_200 = (255, 228, 189)

CREAM_50 = (251, 248, 242)
CREAM_100 = (247, 242, 232)   # #F7F2E8
CREAM_200 = (237, 230, 215)
CREAM_300 = (225, 216, 197)


def load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    fonts_dir = pathlib.Path(r"C:\Windows\Fonts")
    for name in candidates:
        p = fonts_dir / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


F_DISPLAY = lambda s: load_font(["bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf"], s)
F_BOLD = lambda s: load_font(["segoeuib.ttf", "calibrib.ttf", "arialbd.ttf"], s)
F_REG = lambda s: load_font(["segoeui.ttf", "calibri.ttf", "arial.ttf"], s)
F_MONO = lambda s: load_font(["consolab.ttf", "consola.ttf"], s)


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 3 * t * t - 2 * t * t * t


def make_bg_base() -> Image.Image:
    """Pre-render crisp atmospheric Deep Navy gradient backdrop with subtle grid & amber halo."""
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    # Radial center lift + top-right warm amber tint
    r_center = np.sqrt(((x - 0.5) * 1.35) ** 2 + ((y - 0.45) * 1.1) ** 2)
    t_bg = np.clip(r_center * 0.9, 0, 1)
    r = NAVY_800[0] * (1 - t_bg) + NAVY_950[0] * t_bg
    g = NAVY_800[1] * (1 - t_bg) + NAVY_950[1] * t_bg
    b = NAVY_800[2] * (1 - t_bg) + NAVY_950[2] * t_bg

    # Soft amber halo top-right
    halo = np.exp(-(((x - 0.86) * 2.4) ** 2 + ((y - 0.14) * 2.8) ** 2)) * 0.13
    r = np.clip(r + (AMBER_500[0] - r) * halo, 0, 255)
    g = np.clip(g + (AMBER_500[1] - g) * halo, 0, 255)
    b = np.clip(b + (AMBER_500[2] - b) * halo, 0, 255)

    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for gx in range(0, W, 80):
        d.line([(gx, 0), (gx, H)], fill=(*CREAM_100, 9), width=1)
    for gy in range(0, H, 80):
        d.line([(0, gy), (W, gy)], fill=(*CREAM_100, 9), width=1)
    return Image.alpha_composite(img, ov)


BG_BASE = make_bg_base()


def draw_brand_mark(d: ImageDraw.ImageDraw, cx: int, cy: int, size: int = 86, alpha: int = 255) -> None:
    half = size // 2
    d.rounded_rectangle(
        [cx - half, cy - half, cx + half, cy + half],
        radius=int(size * 0.24),
        fill=(*AMBER_500, alpha),
        outline=(*CREAM_100, int(alpha * 0.45)),
        width=2,
    )
    font = F_DISPLAY(int(size * 0.44))
    bbox = d.textbbox((0, 0), "TW", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text((cx - tw / 2, cy - th / 2 - bbox[1] * 0.45), "TW", font=font, fill=(*NAVY_950, alpha))


def draw_text_centered(d: ImageDraw.ImageDraw, text: str, cx: int, y: int, font, fill) -> None:
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    d.text((cx - tw / 2, y), text, font=font, fill=fill)


def draw_scene_header(d: ImageDraw.ImageDraw, eyebrow: str, title: str, alpha: int = 255) -> None:
    # Amber accent bar + eyebrow + title
    d.rounded_rectangle([96, 56, 102, 128], radius=3, fill=(*AMBER_500, alpha))
    d.text((120, 52), eyebrow.upper(), font=F_BOLD(18), fill=(*AMBER_500, alpha))
    d.text((120, 76), title, font=F_DISPLAY(48), fill=(*CREAM_100, alpha))


def draw_subtitle_pill(img: Image.Image, text: str) -> Image.Image:
    if not text:
        return img
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = F_BOLD(26)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # Wrap to 2 lines if needed
    lines = [text]
    if tw > 1520:
        words = text.split()
        mid = len(words) // 2
        lines = [" ".join(words[:mid]), " ".join(words[mid:])]
        tw = max(d.textbbox((0, 0), ln, font=font)[2] for ln in lines)
        th = len(lines) * 34
    pad_x, pad_y = 32, 16
    box_w = min(1680, tw + pad_x * 2)
    box_h = th + pad_y * 2 + (8 if len(lines) == 2 else 0)
    x0 = (W - box_w) // 2
    y0 = H - box_h - 42
    d.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=14,
        fill=(*NAVY_950, 224),
        outline=(*AMBER_500, 140),
        width=2,
    )
    yy = y0 + pad_y - 2
    for ln in lines:
        draw_text_centered(d, ln, W // 2, yy, font, (*CREAM_100, 255))
        yy += 36
    return Image.alpha_composite(img, ov)


def draw_progress_bar(d: ImageDraw.ImageDraw, global_frac: float) -> None:
    d.rectangle([0, H - 6, W, H], fill=(*NAVY_950, 220))
    d.rectangle([0, H - 6, int(W * max(0.0, min(1.0, global_frac))), H], fill=(*AMBER_500, 255))


# ==========================================================================
# SCENE RENDERERS (Scenes 1, 2, 3, 6, 7 — Custom Motion Graphics)
# ==========================================================================

def render_scene_1(t: float, dur: float) -> Image.Image:
    """Scene 1 — Cinematic Opening with animated logistics mesh & fault ripple."""
    img = BG_BASE.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # Subtle animated operational mesh in the upper background
    nodes = [
        ("Producer", 310, 280),
        ("Broker", 640, 230),
        ("Consumer", 980, 290),
        ("Validator", 1320, 220),
        ("Processor", 1600, 310),
        ("Telemetry", 960, 420),
    ]
    edges = [(0, 1), (1, 2), (2, 3), (2, 4), (5, 1), (5, 2), (5, 4)]

    mesh_a = int(190 * ease_out(t / 1.4))
    for i, j in edges:
        x1, y1 = nodes[i][1], nodes[i][2]
        x2, y2 = nodes[j][1], nodes[j][2]
        d.line([(x1, y1), (x2, y2)], fill=(*NAVY_300, int(mesh_a * 0.45)), width=2)
        # Moving amber data packet along each link
        frac = (t * 0.42 + (i * 0.19 + j * 0.11)) % 1.0
        px = x1 + (x2 - x1) * frac
        py = y1 + (y2 - y1) * frac
        d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(*AMBER_500, mesh_a))

    # Subtle fault ripple emerging on Broker node after t = 2.8s
    if t > 2.2:
        for k in range(3):
            phase = ((t - 2.2) * 0.55 + k * 0.33) % 1.0
            rad = 26 + phase * 110
            ra = int((1.0 - phase) * 185)
            d.ellipse([640 - rad, 230 - rad, 640 + rad, 230 + rad], outline=(*AMBER_500, ra), width=2)

    for idx, (label, nx, ny) in enumerate(nodes):
        hot = idx == 1 and t > 2.2
        fill_c = (*AMBER_500, mesh_a) if hot else (*NAVY_700, mesh_a)
        stroke_c = (*CREAM_100, mesh_a) if hot else (*AMBER_500, int(mesh_a * 0.65))
        d.rounded_rectangle([nx - 78, ny - 24, nx + 78, ny + 24], radius=9, fill=fill_c, outline=stroke_c, width=2)
        txt_c = (*NAVY_950, mesh_a) if hot else (*CREAM_100, mesh_a)
        draw_text_centered(d, label, nx, ny - 12, F_BOLD(18), txt_c)

    # Central brand reveal
    p_emblem = ease_out((t - 0.35) / 0.9)
    cy = int(555 + (1 - p_emblem) * 28)
    alpha_e = int(255 * p_emblem)
    # Soft ring behind mark
    ring_r = 66 + int(math.sin(t * 2.0) * 4)
    d.ellipse([W // 2 - ring_r, cy - ring_r, W // 2 + ring_r, cy + ring_r], outline=(*AMBER_500, int(alpha_e * 0.35)), width=2)
    draw_brand_mark(d, W // 2, cy, size=92, alpha=alpha_e)

    p_title = ease_out((t - 0.7) / 0.9)
    alpha_t = int(255 * p_title)
    draw_text_centered(d, "TRACEWISE 3.0", W // 2, int(642 + (1 - p_title) * 22), F_DISPLAY(86), (*CREAM_100, alpha_t))

    p_sub = ease_out((t - 1.2) / 0.9)
    alpha_s = int(255 * p_sub)
    draw_text_centered(
        d,
        "Calibrated Differential Reenactment for Root-Cause Diagnosis",
        W // 2,
        int(744 + (1 - p_sub) * 16),
        F_BOLD(29),
        (*AMBER_500, alpha_s),
    )

    p_ev = ease_out((t - 1.7) / 0.9)
    alpha_v = int(255 * p_ev)
    d.rounded_rectangle([W // 2 - 270, 812, W // 2 + 270, 858], radius=23, fill=(*NAVY_700, int(alpha_v * 0.85)), outline=(*AMBER_500, int(alpha_v * 0.5)), width=1)
    draw_text_centered(d, "IITM FedEx SMART Center Hackathon 2027", W // 2, 822, F_REG(21), (*CREAM_200, alpha_v))

    return Image.alpha_composite(img, ov)


def render_scene_2(t: float, dur: float) -> Image.Image:
    """Scene 2 — The Problem: cascading faults, ambiguous telemetry, closed-world risk."""
    img = BG_BASE.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    draw_scene_header(d, "02 · The Operational Problem", "Symptoms Do Not Reveal the Root Cause", int(255 * ease_out(t / 0.5)))

    # Top panel: Cascading fault chain
    d.rounded_rectangle([96, 178, 1824, 412], radius=16, fill=(*NAVY_900, 220), outline=(*NAVY_400, 110), width=1)
    d.text((132, 198), "CASCADING SYMPTOM PROPAGATION", font=F_BOLD(16), fill=(*AMBER_500, 255))

    chain = [
        ("Producer", "normal"),
        ("Event Broker", "fault"),
        ("Consumer", "symptom"),
        ("Validator", "symptom"),
        ("Processor", "symptom"),
    ]
    start_x = 240
    step_x = 360
    cy = 308
    wave_pos = (t * 0.55) % 1.4
    for i, (label, kind) in enumerate(chain):
        cx = start_x + i * step_x
        active_wave = wave_pos > (i * 0.22)
        if i < len(chain) - 1:
            line_c = (*AMBER_500, 220) if active_wave else (*NAVY_400, 140)
            d.line([(cx + 115, cy), (cx + step_x - 115, cy)], fill=line_c, width=4)
            # arrowhead
            ax = cx + step_x - 115
            d.polygon([(ax, cy), (ax - 12, cy - 8), (ax - 12, cy + 8)], fill=line_c)

        if kind == "fault":
            bg_c = (*AMBER_500, 240) if active_wave else (*NAVY_700, 240)
            tc = (*NAVY_950, 255) if active_wave else (*CREAM_100, 255)
            sub = "POSSIBLE ORIGIN?"
        elif kind == "symptom":
            bg_c = (*NAVY_700, 255)
            tc = (*CREAM_100, 255)
            sub = "ELEVATED LATENCY / ERR" if active_wave else "NOMINAL"
        else:
            bg_c = (*NAVY_700, 255)
            tc = (*CREAM_100, 255)
            sub = "UPSTREAM"

        border_c = (*AMBER_500, 230) if active_wave and i >= 1 else (*NAVY_300, 130)
        d.rounded_rectangle([cx - 115, cy - 48, cx + 115, cy + 48], radius=12, fill=bg_c, outline=border_c, width=2)
        draw_text_centered(d, label, cx, cy - 26, F_BOLD(22), tc)
        draw_text_centered(d, sub, cx, cy + 8, F_MONO(12), (*NAVY_950, 220) if (kind == "fault" and active_wave) else (*AMBER_200, 220))

    # Bottom Left: Animated overlapping symptom bars
    p_left = ease_out((t - 0.6) / 0.8)
    d.rounded_rectangle([96, 448, 938, 868], radius=16, fill=(*NAVY_900, int(230 * p_left)), outline=(*NAVY_400, int(110 * p_left)), width=1)
    d.text((132, 474), "OVERLAPPING TELEMETRY SIGNATURES", font=F_BOLD(16), fill=(*AMBER_500, int(255 * p_left)))
    d.text((132, 502), "Multiple distinct faults elevate the same surface metrics", font=F_REG(20), fill=(*CREAM_200, int(255 * p_left)))

    metrics = [
        ("Broker Queue Backlog", 0.78, 0.42),
        ("Consumer p99 Latency", 0.66, 0.84),
        ("Validator Error Rate", 0.25, 0.74),
        ("Processor p99 Latency", 0.58, 0.63),
    ]
    yy = 562
    for label, v1, v2 in metrics:
        d.text((132, yy), label, font=F_BOLD(18), fill=(*CREAM_100, int(255 * p_left)))
        # Two competing fault signature bars
        w1 = int(680 * v1 * p_left * (0.94 + 0.06 * math.sin(t * 2 + yy)))
        w2 = int(680 * v2 * p_left * (0.94 + 0.06 * math.cos(t * 1.7 + yy)))
        d.rounded_rectangle([132, yy + 28, 812, yy + 42], radius=7, fill=(*NAVY_700, 220))
        d.rounded_rectangle([132, yy + 28, 132 + w1, yy + 42], radius=7, fill=(*AMBER_500, 235))
        d.rounded_rectangle([132, yy + 46, 812, yy + 58], radius=6, fill=(*NAVY_700, 220))
        d.rounded_rectangle([132, yy + 46, 132 + w2, yy + 58], radius=6, fill=(*CREAM_200, 210))
        yy += 74

    # Bottom Right: Two risk cards
    cards = [
        (
            "01 · CLOSED-WORLD OVERCONFIDENCE",
            "Highest Probability Is Not Enough",
            "Standard classifiers and ungrounded LLMs force a pick\neven when telemetry is ambiguous or out-of-model.",
            448,
            1.2,
        ),
        (
            "02 · UNSAFE REMEDIATION RISK",
            "Wrong Fix Compounds the Outage",
            "Acting on an unverified diagnosis—such as aggressive\nflushing—can overload downstream services.",
            670,
            2.4,
        ),
    ]
    for kicker, heading, body, y0, delay in cards:
        p = ease_out((t - delay) / 0.8)
        a = int(255 * p)
        yy0 = int(y0 + (1 - p) * 24)
        d.rounded_rectangle([974, yy0, 1824, yy0 + 196], radius=16, fill=(*CREAM_100, a), outline=(*AMBER_500, a), width=2)
        d.rounded_rectangle([974, yy0, 984, yy0 + 196], radius=4, fill=(*AMBER_500, a))
        d.text((1012, yy0 + 26), kicker, font=F_BOLD(15), fill=(*AMBER_600, a))
        d.text((1012, yy0 + 54), heading, font=F_DISPLAY(30), fill=(*NAVY_800, a))
        d.text((1012, yy0 + 104), body, font=F_REG(21), fill=(*NAVY_700, a))

    return Image.alpha_composite(img, ov)


def render_scene_3(t: float, dur: float) -> Image.Image:
    """Scene 3 — Core Innovation & 8-stage TRACEWISE architecture reveal."""
    img = BG_BASE.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    draw_scene_header(d, "03 · Core Innovation", "Calibrated Differential Reenactment", int(255 * ease_out(t / 0.5)))

    # Central principle ribbon
    p_ban = ease_out((t - 0.5) / 0.7)
    d.rounded_rectangle([96, 174, 1824, 294], radius=14, fill=(*CREAM_100, int(255 * p_ban)), outline=(*AMBER_500, int(255 * p_ban)), width=2)
    d.rounded_rectangle([96, 174, 108, 294], radius=4, fill=(*AMBER_500, int(255 * p_ban)))
    d.text((140, 198), "CORE RESEARCH PRINCIPLE", font=F_BOLD(15), fill=(*AMBER_600, int(255 * p_ban)))
    d.text(
        (140, 226),
        "A diagnosis is never accepted merely for having the highest probability — it must be statistically consistent with the twin.",
        font=F_BOLD(25),
        fill=(*NAVY_800, int(255 * p_ban)),
    )

    stages = [
        ("1", "Live Telemetry", "6 FastAPI logistics\nservices · real traces"),
        ("2", "Learned Twin", "16 classes · covariance\nfingerprint model v2"),
        ("3", "Bayesian Diagnosis", "Multivariate Gaussian\nposterior ranking"),
        ("4", "Conformal Gate", "Abstains on ambiguous\nor unknown faults"),
        ("5", "EIG Investigation", "Read-only adaptive\nqueries reduce entropy"),
        ("6", "Evidence Audit", "SHA-256 hash chain &\nnecessity checks"),
        ("7", "Counterfactual", "Matched-seed CRN\ntwin safety rehearsal"),
        ("8", "Human Approval", "Approval package only\nNOT_EXECUTED"),
    ]

    # Clean 4x2 grid
    cols, rows = 4, 2
    cw, ch = 396, 206
    gap_x, gap_y = 46, 76
    x_start, y_start = 100, 356

    for idx, (num, title, desc) in enumerate(stages):
        r = idx // cols
        c = idx % cols
        x0 = x_start + c * (cw + gap_x)
        y0 = y_start + r * (ch + gap_y)
        delay = 1.4 + idx * 1.15
        p = ease_out((t - delay) / 0.65)
        a = int(255 * max(0.18, p))
        is_gate = idx in (3, 5, 7)

        # Connector arrow from previous stage
        if c > 0:
            lx1, lx2, ly = x0 - gap_x + 4, x0 - 4, y0 + ch // 2
            ac = (*AMBER_500, int(255 * p)) if p > 0.2 else (*NAVY_400, 90)
            d.line([(lx1, ly), (lx2, ly)], fill=ac, width=3)
            d.polygon([(lx2, ly), (lx2 - 11, ly - 7), (lx2 - 11, ly + 7)], fill=ac)
        elif r == 1:
            # clean bend from card 4 down to card 5
            ac = (*AMBER_500, int(255 * p)) if p > 0.2 else (*NAVY_400, 90)
            d.line([(x_start + 3 * (cw + gap_x) + cw // 2, y_start + ch), (x_start + 3 * (cw + gap_x) + cw // 2, y_start + ch + 38)], fill=ac, width=3)
            d.line([(x_start + 3 * (cw + gap_x) + cw // 2, y_start + ch + 38), (x_start + cw // 2, y_start + ch + 38)], fill=ac, width=3)
            d.line([(x_start + cw // 2, y_start + ch + 38), (x_start + cw // 2, y_start + ch + gap_y - 4)], fill=ac, width=3)
            d.polygon([(x_start + cw // 2, y_start + ch + gap_y - 4), (x_start + cw // 2 - 7, y_start + ch + gap_y - 15), (x_start + cw // 2 + 7, y_start + ch + gap_y - 15)], fill=ac)

        bg = (*NAVY_700, a) if not is_gate else (*CREAM_100, a)
        bd = (*AMBER_500, a) if p > 0.2 else (*NAVY_400, 120)
        d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=14, fill=bg, outline=bd, width=2 if is_gate else 1)

        # Phase pill
        pill_bg = (*AMBER_500, a)
        d.rounded_rectangle([x0 + 22, y0 + 20, x0 + 116, y0 + 48], radius=14, fill=pill_bg)
        d.text((x0 + 36, y0 + 24), f"PHASE {num}", font=F_BOLD(14), fill=(*NAVY_950, a))

        t_col = (*NAVY_800, a) if is_gate else (*CREAM_100, a)
        s_col = (*NAVY_600, a) if is_gate else (*CREAM_200, a)
        d.text((x0 + 24, y0 + 66), title, font=F_DISPLAY(30), fill=t_col)
        d.text((x0 + 24, y0 + 116), desc, font=F_REG(20), fill=s_col)

        if is_gate:
            tag = "AUTHORITATIVE GATE" if idx < 7 else "STOP · NOT_EXECUTED"
            d.text((x0 + 24, y0 + 174), tag, font=F_MONO(12), fill=(*AMBER_600, a))

    # Footer badge row
    d.text(
        (96, 902),
        "8 Specialist Ollama Agents (qwen2.5:3b) orchestrate the workflow — deterministic backend gates stay authoritative.",
        font=F_REG(21),
        fill=(*CREAM_200, int(230 * ease_out((t - 3.0) / 1.0))),
    )
    return Image.alpha_composite(img, ov)


def render_scene_6(t: float, dur: float) -> Image.Image:
    """Scene 6 — Verified Research Validation & Safety Guarantees."""
    img = BG_BASE.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    draw_scene_header(d, "06 · Research Validation & Safety", "Verified Results & Fail-Closed Architecture", int(255 * ease_out(t / 0.5)))

    # Left Card: Animated accuracy & test metrics bars
    d.rounded_rectangle([96, 174, 1140, 886], radius=16, fill=(*NAVY_900, 232), outline=(*AMBER_500, 120), width=1)
    d.text((132, 200), "AUTHORITATIVE EVALUATION RESULTS (HELD-OUT & AUTOMATED)", font=F_BOLD(15), fill=(*AMBER_500, 255))

    bars = [
        ("Phase 3 Expanded Twin Match (n = 160)", 0.7937, "0.7937", 0.5),
        ("Phase 4 Bayesian Top-1 Accuracy (n = 160)", 0.7937, "0.7937", 1.0),
        ("Phase 4 Bayesian Top-3 Accuracy (n = 160)", 0.9313, "0.9313", 1.5),
        ("Phase 6 Query Reduction vs. Random", 1.0 - 1.8125 / 3.85, "1.81 vs 3.85 q", 2.0),
        ("Phase 8 Counterfactual Controlled Eval", 1.0, "31 / 31 PASS", 2.5),
        ("Full Regression Suite (Phases 1–9)", 1.0, "87 / 87 PASS", 3.0),
    ]
    yy = 258
    for label, frac, val_txt, delay in bars:
        p = ease_out((t - delay) / 0.85)
        d.text((132, yy), label, font=F_BOLD(20), fill=(*CREAM_100, 255))
        d.text((1098 - d.textbbox((0, 0), val_txt, font=F_MONO(20))[2], yy), val_txt, font=F_MONO(20), fill=(*AMBER_500, 255))
        track_w = 966
        d.rounded_rectangle([132, yy + 34, 132 + track_w, yy + 58], radius=10, fill=(*NAVY_700, 230))
        fill_w = max(14, int(track_w * frac * p))
        bar_c = (*AMBER_500, 250) if frac >= 0.9 else (*CREAM_100, 235)
        d.rounded_rectangle([132, yy + 34, 132 + fill_w, yy + 58], radius=10, fill=bar_c)
        yy += 98

    d.text(
        (132, 850),
        "Source: TRACEWISE_3_FINAL_MASTER_REPORT.md & TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md",
        font=F_MONO(12.5),
        fill=(*NAVY_300, 230),
    )

    # Right Column: 3 KPI / Safety Cards
    rcards = [
        (
            174,
            200,
            "DATASET SCALE",
            "16 Classes · 400 Runs",
            "Phase 3 v2 live experiments (160 train,\n80 calibration, 160 untouched evaluation).",
            0.8,
            False,
        ),
        (
            396,
            218,
            "CONFORMAL UNKNOWN DETECTION",
            "0 / 20 False Accepts",
            "15 strict unknown + 5 ambiguous on triple fault.\nSmall sample (Wilson 95% CI [0, 0.161]) —\nnot a universal zero-risk guarantee.",
            1.8,
            True,
        ),
        (
            636,
            250,
            "SAFETY & INTEGRITY GUARANTEES",
            "Fail-Closed · NOT_EXECUTED",
            "•  Canonical SHA-256 Assurance Passport\n•  Stale-hash edits trigger HTTP 409 & re-review\n•  AST-verified isolation on Phase 8 & Phase 9\n•  Zero automatic production remediation",
            2.6,
            False,
        ),
    ]
    for y0, ch, kick, big, desc, delay, highlight in rcards:
        p = ease_out((t - delay) / 0.75)
        a = int(255 * p)
        yy0 = int(y0 + (1 - p) * 20)
        bg = (*CREAM_100, a) if highlight else (*NAVY_900, int(235 * p))
        bd = (*AMBER_500, a) if highlight else (*NAVY_400, int(130 * p))
        d.rounded_rectangle([1178, yy0, 1824, yy0 + ch], radius=16, fill=bg, outline=bd, width=2 if highlight else 1)
        d.text((1210, yy0 + 22), kick, font=F_BOLD(14), fill=(*AMBER_600, a) if highlight else (*AMBER_500, a))
        d.text((1210, yy0 + 48), big, font=F_DISPLAY(34), fill=(*NAVY_800, a) if highlight else (*CREAM_100, a))
        d.text((1210, yy0 + 98), desc, font=F_REG(19), fill=(*NAVY_700, a) if highlight else (*CREAM_200, a))

    return Image.alpha_composite(img, ov)


def render_scene_7(t: float, dur: float) -> Image.Image:
    """Scene 7 — Closing brand outro."""
    img = BG_BASE.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    p = ease_out(t / 1.0)
    a = int(255 * p)

    # Expanding calm ambient rings
    for k in range(2):
        rad = 110 + k * 65 + int(math.sin(t * 1.4 + k) * 6)
        d.ellipse([W // 2 - rad, 290 - rad, W // 2 + rad, 290 + rad], outline=(*AMBER_500, int((75 - k * 28) * p)), width=2)

    draw_brand_mark(d, W // 2, 290, size=112, alpha=a)
    draw_text_centered(d, "TRACEWISE 3.0", W // 2, 390, F_DISPLAY(92), (*CREAM_100, a))
    draw_text_centered(d, "Evidence-Driven.   Uncertainty-Aware.   Human-Controlled.", W // 2, 512, F_BOLD(32), (*AMBER_500, a))

    # 4-pillar horizontal summary bar
    pillars = ["Verify Evidence", "Quantify Uncertainty", "Rehearse Safely", "Human Control"]
    pw = 278
    gap = 26
    total_w = 4 * pw + 3 * gap
    px0 = (W - total_w) // 2
    for i, pl in enumerate(pillars):
        pp = ease_out((t - (0.6 + i * 0.25)) / 0.6)
        pa = int(255 * pp)
        xx = px0 + i * (pw + gap)
        d.rounded_rectangle([xx, 608, xx + pw, 672], radius=12, fill=(*NAVY_700, int(230 * pp)), outline=(*AMBER_500, int(170 * pp)), width=1)
        draw_text_centered(d, pl, xx + pw // 2, 626, F_BOLD(21), (*CREAM_100, pa))

    # Event & team note
    p_ev = ease_out((t - 1.5) / 0.8)
    d.rounded_rectangle([W // 2 - 310, 742, W // 2 + 310, 796], radius=27, fill=(*CREAM_100, int(245 * p_ev)), outline=(*AMBER_500, int(255 * p_ev)), width=2)
    draw_text_centered(d, "IITM FedEx SMART Center Hackathon 2027", W // 2, 755, F_BOLD(22), (*NAVY_800, int(255 * p_ev)))
    draw_text_centered(
        d,
        "Level 02 — Complete Solution  ·  Permanent Policy: execution_status = NOT_EXECUTED",
        W // 2,
        826,
        F_MONO(16),
        (*CREAM_200, int(220 * p_ev)),
    )

    out = Image.alpha_composite(img, ov)
    # Gentle fade-to-deep-navy in final 1.4 seconds
    if t > dur - 1.4:
        f = max(0.0, min(1.0, (t - (dur - 1.4)) / 1.4))
        veil = Image.new("RGBA", (W, H), (*NAVY_950, int(255 * f)))
        out = Image.alpha_composite(out, veil)
    return out


# ==========================================================================
# VIDEO ENCODING HELPERS
# ==========================================================================

def encode_graphics_scene(
    renderer: Callable[[float, float], Image.Image],
    scene: dict,
    total_dur: float,
    out_mp4: pathlib.Path,
) -> None:
    dur = scene["duration"]
    n_frames = max(1, int(round(dur * FPS)))
    s_start = scene["start"]
    captions = scene["captions"]

    cmd = [
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-an",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    try:
        for i in range(n_frames):
            lt = i / FPS
            gt = s_start + lt
            frame = renderer(lt, dur)
            # Active subtitle lookup
            sub_txt = ""
            for cap in captions:
                if cap["start"] <= gt <= cap["end"]:
                    sub_txt = cap["text"]
                    break
            if sub_txt:
                frame = draw_subtitle_pill(frame, sub_txt)
            # Subtle global progress line at bottom edge
            d = ImageDraw.Draw(frame)
            draw_progress_bar(d, gt / total_dur)
            # Short clean fade in/out for scene transitions (except scene 7 which fades out inside renderer)
            if lt < 0.35 and scene["scene_id"] > 1:
                veil = Image.new("RGBA", (W, H), (*NAVY_950, int(255 * (1.0 - lt / 0.35))))
                frame = Image.alpha_composite(frame, veil)
            elif lt > dur - 0.35 and scene["scene_id"] < 7:
                veil = Image.new("RGBA", (W, H), (*NAVY_950, int(255 * ((lt - (dur - 0.35)) / 0.35))))
                frame = Image.alpha_composite(frame, veil)
            proc.stdin.write(frame.convert("RGB").tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg failed encoding {out_mp4}")
    print(f"Encoded graphics scene {scene['scene_id']} ({dur:.2f}s, {n_frames} frames) -> {out_mp4.name}")


def build_recording_overlay_frames(
    scene: dict,
    badge_text: str,
    badge_is_live: bool,
    chips: list[tuple[float, float, str]],
    total_dur: float,
    out_mp4: pathlib.Path,
    src_webm: pathlib.Path,
) -> None:
    """Re-time real Chrome recording to match scene narration duration & composite
    crisp branded source pill, key-result callout chip, and synchronized subtitles."""
    dur = scene["duration"]
    s_start = scene["start"]
    captions = scene["captions"]

    # Probe source webm duration
    probe = subprocess.run(
        [FFMPEG, "-i", str(src_webm)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    import re
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", probe.stderr)
    src_dur = float(m.group(1)) * 3600 + float(m.group(2)) * 60 + float(m.group(3)) if m else dur
    speed_factor = dur / max(src_dur, 0.5)
    print(f"Compositing real recording {src_webm.name}: src={src_dur:.2f}s -> target={dur:.2f}s (pts factor={speed_factor:.3f})")

    # Decode retimed raw frames from FFmpeg pipe & composite crisp letterbox header bar + subtitles
    bar_h = 52
    app_h = H - bar_h
    app_w = int(round(W * (app_h / H)))
    pad_x = (W - app_w) // 2
    dec_cmd = [
        FFMPEG, "-y", "-i", str(src_webm),
        "-vf", f"setpts={speed_factor:.6f}*PTS,scale={app_w}:{app_h}:flags=lanczos,fps={FPS}",
        "-t", f"{dur:.3f}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    enc_cmd = [
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-an",
        str(out_mp4),
    ]
    dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert dec.stdout is not None and enc.stdin is not None
    frame_bytes = app_w * app_h * 3
    n_expected = max(1, int(round(dur * FPS)))
    last_raw = None

    scene_label = "04 · LIVE SYSTEM DEMONSTRATION" if badge_is_live else "05 · REMEDIATION ASSURANCE ARENA"
    try:
        for i in range(n_expected):
            raw = dec.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                raw = last_raw
            if raw is None:
                break
            last_raw = raw
            lt = i / FPS
            gt = s_start + lt

            # Clean Deep Navy frame hosting the unobstructed full app recording
            canvas = Image.new("RGBA", (W, H), (*NAVY_950, 255))
            app_img = Image.frombytes("RGB", (app_w, app_h), raw).convert("RGBA")
            canvas.paste(app_img, (pad_x, bar_h))

            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)

            # Solid top presentation bar (never overlaps app buttons!)
            d.rectangle([0, 0, W, bar_h], fill=(*NAVY_950, 255))
            d.rectangle([0, bar_h - 2, W, bar_h], fill=(*AMBER_500, 220))
            d.rounded_rectangle([24, 14, 29, 38], radius=2, fill=(*AMBER_500, 255))
            d.text((40, 15), scene_label, font=F_BOLD(18), fill=(*CREAM_100, 255))

            # Right-aligned honest source badge inside header bar
            bfont = F_BOLD(15)
            bb = d.textbbox((0, 0), badge_text, font=bfont)
            bw = bb[2] - bb[0] + 32
            bx0 = W - bw - 24
            by0 = 9
            if badge_is_live:
                d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + 34], radius=17, fill=(*AMBER_500, 255))
                d.text((bx0 + 16, by0 + 7), badge_text, font=bfont, fill=(*NAVY_950, 255))
            else:
                d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + 34], radius=17, fill=(*CREAM_100, 255), outline=(*AMBER_500, 255), width=2)
                d.text((bx0 + 16, by0 + 7), badge_text, font=bfont, fill=(*NAVY_800, 255))

            # Synchronized key-result callout chip inside header bar (center-right)
            for cf0, cf1, ctxt in chips:
                if cf0 <= lt <= cf1:
                    cfont = F_BOLD(15)
                    cb = d.textbbox((0, 0), ctxt, font=cfont)
                    cw = cb[2] - cb[0] + 30
                    cx0 = bx0 - cw - 14
                    if cx0 > 460:
                        d.rounded_rectangle([cx0, by0, cx0 + cw, by0 + 34], radius=17, fill=(*NAVY_700, 255), outline=(*AMBER_500, 180), width=1)
                        d.text((cx0 + 15, by0 + 7), ctxt, font=cfont, fill=(*CREAM_100, 255))
                    break

            frame = Image.alpha_composite(canvas, ov)

            # Burned-in cream/amber subtitle pill
            sub_txt = ""
            for cap in captions:
                if cap["start"] <= gt <= cap["end"]:
                    sub_txt = cap["text"]
                    break
            if sub_txt:
                frame = draw_subtitle_pill(frame, sub_txt)

            d2 = ImageDraw.Draw(frame)
            draw_progress_bar(d2, gt / total_dur)

            # Smooth transition fades
            if lt < 0.35:
                veil = Image.new("RGBA", (W, H), (*NAVY_950, int(255 * (1.0 - lt / 0.35))))
                frame = Image.alpha_composite(frame, veil)
            elif lt > dur - 0.35:
                veil = Image.new("RGBA", (W, H), (*NAVY_950, int(255 * ((lt - (dur - 0.35)) / 0.35))))
                frame = Image.alpha_composite(frame, veil)

            enc.stdin.write(frame.convert("RGB").tobytes())
    finally:
        dec.stdout.close()
        enc.stdin.close()
        dec.wait()
        enc.wait()
        if enc.returncode != 0:
            raise RuntimeError(f"FFmpeg failed compositing {out_mp4}")
    print(f"Encoded real recording scene {scene['scene_id']} ({dur:.2f}s) -> {out_mp4.name}")


def main() -> None:
    manifest_path = AUDIO_DIR / "timing.json"
    if not manifest_path.exists():
        sys.exit("ERROR: audio/timing.json missing — run generate_audio.py first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scenes = manifest["scenes"]
    total_dur = manifest["total_duration"]
    voice_wav = pathlib.Path(manifest["voiceover_wav"])
    music_wav = pathlib.Path(manifest["music_wav"])

    seg_files: list[pathlib.Path] = []
    renderers = {
        1: render_scene_1,
        2: render_scene_2,
        3: render_scene_3,
        6: render_scene_6,
        7: render_scene_7,
    }

    for sc in scenes:
        sid = sc["scene_id"]
        seg_mp4 = WORK_DIR / f"seg_{sid:02d}_{sc['slug']}.mp4"
        if sid in renderers:
            if not (seg_mp4.exists() and seg_mp4.stat().st_size > 100_000 and sid in (1, 3, 6, 7)):
                encode_graphics_scene(renderers[sid], sc, total_dur, seg_mp4)
            else:
                print(f"Reusing already-verified {seg_mp4.name}")
        elif sid == 4:
            dur = sc["duration"]
            chips = [
                (0.0, dur * 0.30, "14 Local Services · 8 qwen2.5:3b Agents"),
                (dur * 0.30, dur * 0.58, "WF_E3AF8542A4 · 3 Live Phase 6 Queries"),
                (dur * 0.58, dur * 0.80, "Phase 5: AMBIGUOUS_DIAGNOSIS · ABSTAIN"),
                (dur * 0.80, dur, "PKG_6920F3B2A1 · BLOCKED_INELIGIBLE"),
            ]
            build_recording_overlay_frames(
                sc,
                "LIVE_OPERATIONAL · REAL APP CAPTURE",
                True,
                chips,
                total_dur,
                seg_mp4,
                REC_DIR / "scene4_live_demo.webm",
            )
        elif sid == 5:
            dur = sc["duration"]
            chips = [
                (0.0, dur * 0.25, "Known Fixture · Diagnosis & EIG Planner"),
                (dur * 0.25, dur * 0.44, "Hypothesis Duel & Blast Radius"),
                (dur * 0.44, dur * 0.72, "Matched-Seed CRN · Pareto Trade-Offs & Veto"),
                (dur * 0.72, dur, "PKG_5E18D5C12B · APPROVED_NOT_EXECUTED"),
            ]
            build_recording_overlay_frames(
                sc,
                "EVALUATION_FIXTURE · SIMULATED REHEARSAL",
                False,
                chips,
                total_dur,
                seg_mp4,
                REC_DIR / "scene5_arena.webm",
            )
        seg_files.append(seg_mp4)

    # Concatenate all video segments losslessly into silent master video
    concat_txt = WORK_DIR / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in seg_files),
        encoding="utf-8",
    )
    video_only = WORK_DIR / "video_only.mp4"
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(video_only)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Final mux: video + normalized voice-over + gently ducked ambient music
    final_mp4 = OUT_DIR / "TRACEWISE_3.0_Final_Submission_Video.mp4"
    filter_complex = (
        "[1:a]loudnorm=I=-16:TP=-1.5:LRA=9,aresample=48000[vo];"
        "[2:a]volume=0.16,aresample=48000[bgm];"
        "[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]"
    )
    subprocess.run(
        [
            FFMPEG, "-y",
            "-i", str(video_only),
            "-i", str(voice_wav),
            "-i", str(music_wav),
            "-filter_complex", filter_complex,
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest",
            str(final_mp4),
        ],
        check=True,
    )
    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"SUCCESS: {final_mp4} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
