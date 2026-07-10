#!/usr/bin/env python3
"""
State management cho pomodoro: timer check, violation detection, break timer,
session state file I/O.

Dependencies:
  - tracker/categorizer (check_pomo_timer)
  - tracker/db (log_violation)
  - pomodoro/session (notify, stop_session, start_break)
  - config/settings (load_settings)
  - /tmp/pomo_state.json, /tmp/pomo_violation.json, /tmp/pomo_break.json
"""

import json
import time
import datetime
import os
from pathlib import Path
import sqlite3

from config.settings import load_settings
from tracker.db import get_conn

POMO_STATE_PATH = "/tmp/pomo_state.json"
BREAK_PATH = "/tmp/pomo_break.json"

_SETTINGS = load_settings()
_WARN_COOLDOWN = _SETTINGS.get("pomodoro", {}).get("warn_cooldown_seconds", 120)
_GRACE_SECONDS = _SETTINGS.get("pomodoro", {}).get("grace_seconds", 60)


def is_active_session():
    try:
        with open(POMO_STATE_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def load_violation_state():
    try:
        with open("/tmp/pomo_violation.json") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"grace_started_at": None, "violation_count": 0, "last_warn_time": 0}


def save_violation_state(v):
    Path("/tmp/pomo_violation.json").write_text(json.dumps(v))


def log_violation(session_id, app, title, action):
    conn = get_conn()
    cursor = conn.cursor()
    now = (
        datetime.datetime.now(datetime.timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )
    cursor.execute(
        "INSERT INTO violation_logs (session_id, timestamp, app, title, action) VALUES (?, ?, ?, ?, ?)",
        (session_id, now, app, title, action),
    )
    conn.commit()
    conn.close()


def check_break_timer():
    """Kiem tra break timer da het gio chua"""
    try:
        with open(BREAK_PATH) as f:
            br = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return

    start = datetime.datetime.fromisoformat(br["start_time"].replace("Z", "+00:00"))
    elapsed = (datetime.datetime.now(datetime.timezone.utc) - start).total_seconds()
    target_secs = br["break_minutes"] * 60

    if elapsed >= target_secs:
        import pomodoro.session as ps

        ps.notify(
            f"Break over - {br['break_minutes']}min completed",
            "info",
            "alarm-clock",
        )
        try:
            Path(BREAK_PATH).unlink()
        except FileNotFoundError:
            pass


def check_pomo_timer(app=None, title=None):
    """Kiem tra timer + violation detection"""
    session = is_active_session()
    if not session:
        return

    minutes = session.get("target_minutes")
    target_secs = minutes * 60 if minutes else None

    start = datetime.datetime.fromisoformat(
        session["start_time"].replace("Z", "+00:00")
    )
    elapsed = (datetime.datetime.now(datetime.timezone.utc) - start).total_seconds()

    # Timer: auto-stop neu het gio
    if target_secs and elapsed >= target_secs:
        import pomodoro.session as ps

        ps.notify(
            f"Session #{session['session_id']} ket thuc - {minutes} phut",
            "stop",
        )
        ps.stop_session(session_id=session["session_id"], auto_complete=True)
        # Auto-start break
        break_minutes = _SETTINGS.get("pomodoro", {}).get("break_minutes", 5)
        ps.start_break(session["session_id"], break_minutes)
        return

    # Warn 1 phut cuoi
    if target_secs and elapsed >= target_secs - 60:
        warn_file = "/tmp/pomo_last_warn"
        now = time.time()
        try:
            last_warn = float(Path(warn_file).read_text())
        except (FileNotFoundError, ValueError):
            last_warn = 0
        if now - last_warn > 10:
            Path(warn_file).write_text(str(now))
            import pomodoro.session as ps

            ps.notify(f"1 min left - Session #{session['session_id']}", "timer")

    # --- Violation detection ---
    if not app:
        return
    from tracker.categorizer import get_categorizer

    cat = get_categorizer().classify(app, title or "")
    # Kiem tra reload flag
    if os.path.exists("/tmp/pomo_categorizer_reload"):
        get_categorizer(force_reload=True)
    import pomodoro.session as ps

    if cat != "distracting":
        v = load_violation_state()
        if v.get("grace_started_at"):
            log_violation(session["session_id"], app, title, "grace_cancel")
            ps.notify("Back to work - Grace period cancelled", "info")
        v["grace_started_at"] = None
        v["violation_count"] = 0
        save_violation_state(v)
        return

    session_id = session["session_id"]
    v = load_violation_state()
    is_deepwork = not minutes
    now = time.time()
    cooldown = _WARN_COOLDOWN

    if is_deepwork:
        if now - v.get("last_warn_time", 0) > cooldown:
            log_violation(session_id, app, title, "warn")
            ps.notify(f"Running {app} during deepwork session", "warn")
            v["last_warn_time"] = now
        v["violation_count"] += 1
        save_violation_state(v)
        return

    if elapsed < target_secs:
        if now - v.get("last_warn_time", 0) > cooldown:
            log_violation(session_id, app, title, "warn")
            ps.notify(
                f"Running {app} with {int((target_secs - elapsed)/60)}min left in focus session",
                "warn",
            )
            v["last_warn_time"] = now
        v["violation_count"] += 1
        save_violation_state(v)
        return

    if v.get("grace_started_at") is None:
        v["grace_started_at"] = time.time()
        log_violation(session_id, app, title, "grace_start")
        ps.notify(
            "Time is up - 60s grace started. Switch back to productive app!",
            "stop",
        )
        save_violation_state(v)
        return

    grace_elapsed = now - v["grace_started_at"]
    if grace_elapsed >= _GRACE_SECONDS:
        log_violation(session_id, app, title, "auto_stop")
        ps.notify(
            f"Auto-stopped: {app} after {int(grace_elapsed)}s grace period",
            "stop",
        )
        ps.stop_session(session_id=session_id, auto_complete=False)
        v["grace_started_at"] = None
        save_violation_state(v)
