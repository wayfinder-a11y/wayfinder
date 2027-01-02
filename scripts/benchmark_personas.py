#!/usr/bin/env python3
"""Live Gemini E2E benchmark across all Wayfinder accessibility personas + external URL smoke check."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import websockets

ROOT = Path(__file__).resolve().parents[1]
PORT = 18095
BASE = f"http://127.0.0.1:{PORT}"
WS_BASE = f"ws://127.0.0.1:{PORT}/ws/session"

CASES = [
    ("screen_reader", "/demo/checkout", "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order."),
    ("low_vision", "/demo/checkout", "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order."),
    ("color_blind", "/demo/civic-portal", "Pick an open January date, enter Alex Rivera and alex@example.com, and confirm booking."),
    ("tunnel_vision", "/demo/checkout", "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order."),
    ("tunnel_vision:central", "/demo/checkout", "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order."),
    ("motor_tremor", "/demo/civic-portal", "Pick an open January date, enter Alex Rivera and alex@example.com, and confirm booking."),
    ("switch_access", "/demo/saas-billing", "Dismiss cookies, open Workspace -> Billing & Plans, enable Auto-Renew, and save changes."),
    ("voice_control", "/demo/saas-billing", "Dismiss cookies, open Workspace -> Billing & Plans, enable Auto-Renew, and save changes."),
    ("cognitive_dyslexia", "/demo/checkout", "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order."),
    ("deaf_hard_of_hearing", "/demo/media-hub", "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar."),
    ("photosensitive_epilepsy", "/demo/media-hub", "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar."),
    ("vestibular_motion", "/demo/media-hub", "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar."),
    ("magnifier_reflow", "/demo/media-hub", "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar."),
]


def wait_up() -> dict:
    deadline = time.time() + 25
    while time.time() < deadline:
        try:
            r = httpx.get(f"{BASE}/api/health", timeout=2.0)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError("Local Uvicorn failed to start")


async def run_one(persona: str, url: str, goal: str, severity: float = 0.85, timeout_s: float = 180.0) -> dict:
    t0 = time.time()
    d2_latencies: list[int] = []
    heal_ms: int | None = None
    heal_started = 0.0
    expert_repairs = 0
    step_frames = 0
    tts_count = 0
    error_msg: str | None = None
    summary: dict | None = None
    patch_self_check = None
    barriers_count = 0
    primary_barriers: list[str] = []
    trace: list[str] = []
    patch_css = ""
    patch_js = ""  # the repair code of a failed run shows the cause

    async with websockets.connect(f"{WS_BASE}/bench-{persona}-{time.time_ns()}", open_timeout=15) as ws:
        deadline = time.time() + timeout_s
        sent = False
        while time.time() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=20.0)
            except asyncio.TimeoutError:
                continue
            msg = json.loads(raw)
            t = msg.get("type")
            if t == "connected" and not sent:
                sent = True
                await ws.send(json.dumps({
                    "type": "start_run",
                    "payload": {
                        "target_url": url,
                        "goal": goal,
                        "persona": persona.partition(":")[0],
                        "vision_field": persona.partition(":")[2] or "tunnel",
                        "severity": severity,
                        "enable_tts": False,  # keep benchmark fast & focused on navigation/decision/heal accuracy
                        "max_steps": 6,  # both passes get max(max_steps + 5, 11)
                        "auto_heal": True,
                    },
                }))
            elif t == "ping":
                await ws.send(json.dumps({"type": "pong"}))
            elif t == "step_decision":
                dec = msg.get("decision", {})
                if dec.get("latency_ms"):
                    d2_latencies.append(int(dec["latency_ms"]))
                bt = dec.get("primary_barrier_type")
                if bt and bt != "none" and bt not in primary_barriers:
                    primary_barriers.append(bt)
            elif t == "caption":
                trace.append(f"{time.time() - t0:.0f}s {msg.get('phase')}: {msg.get('action_summary')} | {msg.get('text')}"[:200])
            elif t == "step_frame":
                step_frames += 1
            elif t == "step_audio":
                tts_count += 1
            elif t == "phase_changed" and msg.get("phase") == "heal":
                heal_started = heal_started or time.time()
                expert_repairs += "4 Neon repairs" in msg.get("message", "")
            elif t == "patch_applied_live":
                heal_ms = heal_ms or int((time.time() - (heal_started or t0)) * 1000)
                p = msg.get("patch", {})
                patch_self_check = p.get("self_check_passed")
                barriers_count = len(p.get("barriers", []))
                patch_css = p.get("css_patch", "")
                patch_js = p.get("js_patch", "")
            elif t == "error":
                error_msg = msg.get("message")
                break
            elif t == "run_complete":
                summary = msg.get("summary")
                break

    dt = time.time() - t0
    return {
        "persona": persona,
        "url": url,
        "elapsed_s": round(dt, 1),
        "before_status": summary.get("before_status") if summary else "error",
        "before_steps": summary.get("before_steps") if summary else 0,
        "before_note": summary.get("before_note") if summary else "",
        "after_note": summary.get("after_note") if summary else "",
        "after_status": summary.get("after_status") if summary else "error",
        "after_steps": summary.get("after_steps") if summary else 0,
        "before_conf": round((summary.get("before_goal_confidence", 0) or 0) * 100, 1) if summary else 0,
        "after_conf": round((summary.get("after_goal_confidence", 0) or 0) * 100, 1) if summary else 0,
        "before_issues": summary.get("before_issues_count", 0) if summary else 0,
        "after_issues": summary.get("after_issues_count", 0) if summary else 0,
        "resolved_issues": summary.get("resolved_issues_count", 0) if summary else 0,
        "axe": [summary.get("before_axe_count"), summary.get("after_axe_count")] if summary else None,
        "before_by_kind": summary.get("before_issues_by_kind", {}) if summary else {},
        "after_by_kind": summary.get("after_issues_by_kind", {}) if summary else {},
        "remaining": summary.get("remaining_findings", []) if summary else [],
        "repair_attempts": summary.get("repair_attempts", 0) if summary else 0,
        "expert_repairs": expert_repairs,
        "barriers_fixed": barriers_count,
        "primary_barriers": primary_barriers,
        "self_check_ok": patch_self_check,
        "heal_ms": heal_ms,
        "d2_min_ms": min(d2_latencies) if d2_latencies else None,
        "step_frames": step_frames,
        "patch_js": patch_js,
        "patch_css": patch_css,
        "error": error_msg,
        "trace": trace,
    }


async def check_external_preview(ext_url: str = "example.com") -> dict:
    async with websockets.connect(f"{WS_BASE}/bench-ext-{int(time.time())}", open_timeout=15) as ws:
        suggestion = None
        issues_count = None
        err = None
        sent = False
        deadline = time.time() + 25
        while time.time() < deadline:
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            msg = json.loads(raw)
            t = msg.get("type")
            if t == "connected" and not sent:
                sent = True
                await ws.send(json.dumps({
                    "type": "preview_url",
                    "payload": {"target_url": ext_url, "persona": "low_vision", "severity": 0.7},
                }))
            elif t == "preview_ready":
                issues_count = msg.get("issues_count")
            elif t == "goal_suggestion":
                suggestion = msg.get("suggested_goal")
                break
            elif t == "error":
                err = msg.get("message")
                break
        return {"url": ext_url, "issues_count": issues_count, "goal_suggestion": suggestion, "error": err}


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="Comma-separated personas to run")
    parser.add_argument("--skip-ext", action="store_true")
    parser.add_argument("--out", default="")
    parser.add_argument("--repeat", type=int, default=1, help="Run every selected persona this many times")
    parser.add_argument("--concurrency", type=int, default=1, help="Parallel runs (the server allows 3 sessions)")
    parser.add_argument("--server-log", default=os.devnull, help="File that receives the Uvicorn output")
    args = parser.parse_args()

    selected = set(x.strip() for x in args.only.split(",") if x.strip())
    cases = [c for c in CASES if not selected or c[0] in selected]

    # A pipe that nobody reads fills up on long runs and blocks the server, so log to a file instead.
    server_log = open(args.server_log, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        env={**os.environ, "PORT": str(PORT)},
        stdout=server_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        health = wait_up()
        print("HEALTH:", health["chromium_ready"], "gemini:", health["gemini_configured"])
        if not health["gemini_configured"]:
            print("ERROR: GEMINI_API_KEY not configured!")
            return 2

        if not args.skip_ext:
            ext = await check_external_preview("example.com")
            print("EXTERNAL PREVIEW:", json.dumps(ext))

        results = []
        gate = asyncio.Semaphore(max(1, args.concurrency))

        async def run_case(persona: str, url: str, goal: str) -> None:
            async with gate:
                print(f">>> Running {persona} on {url} ...", flush=True)
                try:
                    res = await run_one(persona, url, goal)
                except Exception as exc:
                    res = {"persona": persona, "url": url, "after_status": "error", "self_check_ok": None, "error": f"{type(exc).__name__}: {exc}"}
                results.append(res)
                print("RESULT:", json.dumps(res), flush=True)
                if args.out:
                    Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")

        await asyncio.gather(*(run_case(*case) for case in cases * max(1, args.repeat)))

        all_ok = all(
            r["after_status"] == "completed" and (r["self_check_ok"] is not False) and not r["error"]
            for r in results
        )
        print(f"\nSUMMARY: {sum(1 for r in results if r['after_status'] == 'completed')}/{len(results)} completed after heal | all_ok={all_ok}")
        return 0 if all_ok else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        server_log.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
