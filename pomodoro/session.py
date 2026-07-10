import sqlite3
import os
import json
import datetime
import subprocess
from pathlib import Path

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tracker.db")
STATE_PATH = "/tmp/pomo_state.json"
BREAK_PATH = "/tmp/pomo_break.json"
ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
DEFAULT_ICON = os.path.join(ASSETS_DIR, "icon.svg")

# Load settings
try:
    from config.settings import load_settings
    _cfg = load_settings()
    NOTIFY_CFG = _cfg.get("notifications", {})
except ImportError:
    NOTIFY_CFG = {}


def notify(msg, urgency="normal", icon=None):
    """Send desktop notification with icon"""
    c = NOTIFY_CFG
    final_urgency = c.get(f"{urgency}_urgency", c.get(f"urg_{urgency}", urgency))
    final_icon = icon or c.get(f"icon_{urgency}", c.get("icon_info", DEFAULT_ICON))
    # Kiem tra icon co ton tai khong, fallback ve dialog-information
    if final_icon and not final_icon.startswith("dialog-") and not os.path.exists(final_icon):
        final_icon = "dialog-information"
    subprocess.run(
        ["notify-send", "-u", final_urgency, "-i", final_icon, "PomoTrack", msg],
        stderr=subprocess.DEVNULL
    )


def get_active_session():
    """Lay session dang chay tu DB"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM pomodoro_sessions WHERE status = 'running' ORDER BY start_time DESC LIMIT 1"
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def start_session(minutes=25, tags=None, has_timer=True):
    """Start a new Pomodoro session"""
    stop_break()  # Clear any lingering break
    active = get_active_session()
    if active:
        return {"error": f"Session already running (ID={active['id']})"}, False

    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    tags_str = json.dumps(tags) if tags else None

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO pomodoro_sessions (start_time, target_minutes, status, tags) VALUES (?, ?, ?, ?)",
        (now, minutes, "running", tags_str)
    )
    session_id = cursor.lastrowid
    conn.commit()
    conn.close()

    # Reset violation state cho session moi
    Path("/tmp/pomo_violation.json").write_text('{"grace_started_at": null, "violation_count": 0, "last_warn_time": 0}')
    # Ghi state file de main.py doc duoc (timer chay trong main.py)
    state = {
        "session_id": session_id,
        "start_time": now,
        "target_minutes": minutes,
        "tags": tags,
        "status": "running"
    }
    Path(STATE_PATH).write_text(json.dumps(state))

    return state, True


def stop_session(session_id=None, auto_complete=False):
    """Stop the current session"""
    if session_id:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return {"error": "Session not found"}, False
        active = dict(row) if isinstance(row, sqlite3.Row) else {"id": row[0], "start_time": row[1], "target_minutes": row[3], "status": row[4], "tags": row[5] if len(row) > 5 else None}
    else:
        active = get_active_session()
        if not active:
            return {"error": "No active session"}, False

    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    status = "completed" if auto_complete else "interrupted"

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE pomodoro_sessions SET end_time = ?, status = ? WHERE id = ?",
        (now, status, active["id"])
    )
    conn.commit()
    conn.close()

    # Xoa state file
    try:
        Path(STATE_PATH).unlink()
    except FileNotFoundError:
        pass

    active["end_time"] = now
    active["status"] = status
    return active, True


def get_status():
    """Lay thong tin session dang chay, output JSON cho Waybar"""
    active = get_active_session()
    if not active:
        return {"status": "idle"}

    start = datetime.datetime.fromisoformat(active["start_time"].replace("Z", "+00:00"))
    elapsed = (datetime.datetime.now(datetime.timezone.utc) - start).total_seconds()
    remaining = active["target_minutes"] * 60 - elapsed

    return {
        "status": "running",
        "session_id": active["id"],
        "elapsed_seconds": int(elapsed),
        "remaining_seconds": max(0, int(remaining)),
        "target_minutes": active["target_minutes"],
        "tags": json.loads(active["tags"]) if active["tags"] else None,
        "start_time": active["start_time"],
        "progress": min(1.0, elapsed / (active["target_minutes"] * 60))
    }


def add_note(note_text, source="cli"):
    """Ghi context note, tu dong link voi session dang chay neu co"""
    active = get_active_session()
    session_id = active["id"] if active else None
    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO context_logs (timestamp, note, session_id, source) VALUES (?, ?, ?, ?)",
        (now, note_text, session_id, source)
    )
    conn.commit()
    conn.close()

    # Ghi vao Obsidian Daily Note
    obsidian_vault = os.path.expanduser("~/Documents/ObsidianVault")
    if os.path.isdir(obsidian_vault):
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        daily_path = os.path.join(obsidian_vault, "Dailynote", f"{today}.md")
        timestamp = datetime.datetime.now().strftime("%H:%M")
        entry = f"\n- [{timestamp}] {note_text}"
        try:
            with open(daily_path, "a") as f:
                f.write(entry)
        except OSError:
            pass

    return {"id": cursor.lastrowid, "timestamp": now, "note": note_text, "session_id": session_id}


def get_notes(limit=20):
    """Lay notes gan nhat"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM context_logs ORDER BY timestamp DESC LIMIT ?",
        (limit,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]



def start_break(session_id, minutes=5):
    """Start break sau session completed"""
    active = get_active_break()
    if active:
        return {"error": "Break already running"}, False

    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    state = {
        "session_id": session_id,
        "start_time": now,
        "break_minutes": minutes,
        "status": "running"
    }
    Path(BREAK_PATH).write_text(json.dumps(state))
    notify(f"Break started - {minutes} min", "info", "dialog-information")
    return state, True


def stop_break():
    """Stop break hien tai"""
    active = get_active_break()
    if not active:
        return {"error": "No active break"}, False

    elapsed = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(active["start_time"].replace("Z", "+00:00"))).total_seconds()
    try:
        Path(BREAK_PATH).unlink()
    except FileNotFoundError:
        pass

    notify(f"Break ended - {int(elapsed/60)} min", "info", "dialog-information")
    return {"elapsed_seconds": int(elapsed), "break_minutes": active["break_minutes"]}, True


def get_active_break():
    """Lay break dang chay tu state file"""
    try:
        with open(BREAK_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def get_log(today_only=False):
    """Lay lich su Pomodoro sessions"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if today_only:
        today = datetime.date.today().isoformat()
        cursor.execute(
            "SELECT * FROM pomodoro_sessions WHERE date(start_time) = ? ORDER BY start_time DESC",
            (today,)
        )
    else:
        cursor.execute(
            "SELECT * FROM pomodoro_sessions ORDER BY start_time DESC LIMIT 20"
        )

    rows = cursor.fetchall()
    conn.close()

    return [dict(r) for r in rows]
