"""Capture genuine 1920x1080 interactive screen recordings from the live
running TRACEWISE 3.0 web app (http://127.0.0.1:5173/) using installed Chrome."""

from __future__ import annotations

import pathlib
import time

from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
APP_URL = "http://127.0.0.1:5173/"
OUT_DIR = pathlib.Path(r"d:\Projects\TRACEWISE-3.0-main\submission_video\recordings")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def smooth_scroll(page, target_y: int, steps: int = 16, pause: float = 0.055) -> None:
    cur = page.evaluate("window.scrollY")
    for i in range(1, steps + 1):
        y = cur + (target_y - cur) * (i / steps)
        page.evaluate(f"window.scrollTo(0, {int(y)})")
        time.sleep(pause)


def wait_stable(page, sec: float = 1.2) -> None:
    time.sleep(sec)


def record_scene_4_live_demo(browser) -> pathlib.Path:
    """Scene 4 — Real LIVE_OPERATIONAL broker_backlog run (WF_E3AF8542A4 / PKG_6920F3B2A1)."""
    ctx = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(OUT_DIR),
        record_video_size={"width": 1920, "height": 1080},
        device_scale_factor=1,
    )
    page = ctx.new_page()
    page.goto(APP_URL, wait_until="networkidle", timeout=30000)
    wait_stable(page, 1.5)

    # 1. Start on Operations Overview (live polling metrics + SparkCharts)
    page.get_by_role("button", name="Operations Overview").click()
    wait_stable(page, 3.0)
    page.screenshot(path=str(OUT_DIR / "s4_overview.png"))
    smooth_scroll(page, 520, steps=18, pause=0.05)
    wait_stable(page, 2.5)
    smooth_scroll(page, 0, steps=12, pause=0.04)

    # 2. Switch to Live Agentic Workflow and load REAL LIVE_OPERATIONAL WF_E3AF8542A4 (EXP_E1CF4EEB22)
    page.get_by_role("button", name="Live Agentic Workflow").click()
    wait_stable(page, 1.8)
    # Select WF_E3AF8542A4 from the history dropdown
    history_sel = page.locator("select").filter(has_text="Select past workflow")
    if history_sel.count() > 0:
        history_sel.select_option(value="WF_E3AF8542A4")
    wait_stable(page, 2.2)
    page.screenshot(path=str(OUT_DIR / "s4_workflow_live.png"))

    # Click through Investigation Agent to show real Phase 6 queries
    inv_btn = page.locator("button").filter(has_text="5. Investigation Agent")
    if inv_btn.count() > 0:
        inv_btn.first.click()
    wait_stable(page, 2.4)
    smooth_scroll(page, 420, steps=16, pause=0.05)
    wait_stable(page, 2.4)

    # Click Decision Coordinator to show real ABSTAIN verdict
    dec_btn = page.locator("button").filter(has_text="8. Decision Coordinator")
    if dec_btn.count() > 0:
        smooth_scroll(page, 0, steps=10, pause=0.04)
        dec_btn.first.click()
    wait_stable(page, 1.4)
    smooth_scroll(page, 760, steps=18, pause=0.05)
    wait_stable(page, 3.5)
    page.screenshot(path=str(OUT_DIR / "s4_abstain_decision.png"))

    # 3. Switch to Remediation & Approval and open PKG_6920F3B2A1 (BLOCKED_INELIGIBLE / NOT_EXECUTED)
    page.get_by_role("button", name="Remediation & Approval").click()
    wait_stable(page, 2.0)
    pkg_row = page.locator("tr").filter(has_text="PKG_6920F3B2A1")
    if pkg_row.count() > 0:
        pkg_row.first.click()
    wait_stable(page, 2.2)
    smooth_scroll(page, 260, steps=14, pause=0.05)
    wait_stable(page, 3.2)
    page.screenshot(path=str(OUT_DIR / "s4_blocked_package.png"))

    vid_path = pathlib.Path(page.video.path())
    ctx.close()
    target = OUT_DIR / "scene4_live_demo.webm"
    if target.exists():
        target.unlink()
    vid_path.replace(target)
    print(f"Saved Scene 4 recording: {target} ({target.stat().st_size / 1e6:.2f} MB)")
    return target


def record_scene_5_arena(browser) -> pathlib.Path:
    """Scene 5 — Clearly labeled EVALUATION_FIXTURE: Hypothesis Duel, Blast Radius, Arena & PKG_5E18D5C12B."""
    ctx = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(OUT_DIR),
        record_video_size={"width": 1920, "height": 1080},
        device_scale_factor=1,
    )
    page = ctx.new_page()
    page.goto(APP_URL, wait_until="networkidle", timeout=30000)
    wait_stable(page, 1.0)

    # 1. Load Known Evaluation Fixture in Diagnostic Intelligence to populate Hypothesis Duel
    page.get_by_role("button", name="Diagnostic Intelligence").click()
    wait_stable(page, 1.0)
    fix_btn = page.get_by_role("button", name="Load Known Fixture")
    if fix_btn.count() > 0:
        fix_btn.click()
    wait_stable(page, 2.4)

    # 2. Hypothesis Duel (real Bayesian + Conformal + Phase 6 EIG planner)
    page.get_by_role("button", name="Hypothesis Duel").click()
    wait_stable(page, 1.6)
    plan_btn = page.get_by_role("button", name="Compute Next-Best Read-Only Query")
    if plan_btn.count() > 0:
        plan_btn.click()
    wait_stable(page, 2.4)
    page.screenshot(path=str(OUT_DIR / "s5_hypothesis_duel.png"))
    smooth_scroll(page, 380, steps=14, pause=0.04)
    wait_stable(page, 1.8)
    smooth_scroll(page, 0, steps=8, pause=0.03)

    # 3. Blast Radius topology graph
    page.get_by_role("button", name="Blast Radius").click()
    wait_stable(page, 3.0)
    page.screenshot(path=str(OUT_DIR / "s5_blast_radius.png"))

    # 4. Assurance Arena — run REAL matched-seed CRN Tournament + Rollback via :8020
    page.get_by_role("button", name="Assurance Arena").click()
    wait_stable(page, 1.2)
    run_btn = page.get_by_role("button", name="Run Tournament + Rollback")
    if run_btn.count() > 0:
        run_btn.click()
    wait_stable(page, 3.2)
    page.screenshot(path=str(OUT_DIR / "s5_arena_pareto.png"))
    smooth_scroll(page, 460, steps=16, pause=0.05)
    wait_stable(page, 3.0)
    smooth_scroll(page, 940, steps=16, pause=0.05)
    wait_stable(page, 2.8)
    page.screenshot(path=str(OUT_DIR / "s5_arena_rollback.png"))

    # 5. Remediation & Approval — open REAL PKG_5E18D5C12B (APPROVED_NOT_EXECUTED / NOT_EXECUTED)
    smooth_scroll(page, 0, steps=8, pause=0.03)
    page.get_by_role("button", name="Remediation & Approval").click()
    wait_stable(page, 1.8)
    pkg_row = page.locator("tr").filter(has_text="PKG_5E18D5C12B")
    if pkg_row.count() > 0:
        pkg_row.first.click()
    wait_stable(page, 1.8)
    smooth_scroll(page, 1180, steps=20, pause=0.045)
    wait_stable(page, 1.2)
    ver_btn = page.get_by_role("button", name="Verify Passport Hash")
    if ver_btn.count() > 0:
        ver_btn.click()
    wait_stable(page, 2.8)
    page.screenshot(path=str(OUT_DIR / "s5_passport_approved.png"))
    smooth_scroll(page, 1520, steps=14, pause=0.04)
    wait_stable(page, 2.6)

    vid_path = pathlib.Path(page.video.path())
    ctx.close()
    target = OUT_DIR / "scene5_arena.webm"
    if target.exists():
        target.unlink()
    vid_path.replace(target)
    print(f"Saved Scene 5 recording: {target} ({target.stat().st_size / 1e6:.2f} MB)")
    return target


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_PATH,
            headless=True,
            args=["--window-size=1920,1080", "--disable-gpu-sandbox"],
        )
        try:
            record_scene_4_live_demo(browser)
            record_scene_5_arena(browser)
        finally:
            browser.close()
    print("ALL RECORDINGS COMPLETE.")


if __name__ == "__main__":
    main()
