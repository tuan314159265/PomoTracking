#!/usr/bin/env python3
import datetime
import subprocess
import sqlite3
import os
from tracker.db import get_conn
from config.settings import load_settings

_SETTINGS = load_settings()
_AFK_CFG = _SETTINGS.get("tracker", {})
AFK_MERGE_THRESHOLD = _AFK_CFG.get("afk_merge_threshold", 30)
CURSOR_FAIL_ESCAPE = _AFK_CFG.get("cursor_fail_escape", 10)

_LOGIND_SESSION = os.environ.get("XDG_SESSION_ID")


def _system_idle():
    """Check systemd-logind IdleHint — covers keyboard + mouse"""
    if not _LOGIND_SESSION:
        return None
    try:
        r = subprocess.run(
            ["loginctl", "show-session", _LOGIND_SESSION, "-p", "IdleHint"],
            capture_output=True, text=True, timeout=2
        )
        if r.returncode != 0:
            return None
        val = r.stdout.strip()
        if val == "IdleHint=yes":
            return True
        if val == "IdleHint=no":
            return False
    except Exception:
        pass
    return None


class AfkTracker:
    def __init__(self, afk_timeout=120):
        self.conn = get_conn()
        self.cursor = self.conn.cursor()
        self.afk_timeout = afk_timeout
        self.was_afk = False
        self.active_afk_id = None
        self.last_cursor = None
        self.last_window = None
        self.last_activity_time = datetime.datetime.now(datetime.timezone.utc)
        self._cursor_fail_count = 0
        self._no_logind = False

    def get_cursor(self):
        try:
            r = subprocess.run(
                ["hyprctl", "cursorpos"], capture_output=True, text=True, timeout=2
            )
            if r.stdout.strip():
                parts = r.stdout.strip().split()
                return int(parts[0]), int(parts[1])
        except Exception:
            return None
        return None

    def poll(self, current_app=None, current_title=None):
        import pomodoro.session as ps

        now = datetime.datetime.now(datetime.timezone.utc)

        # --- Activity detection: 3 sources ---
        # 1. systemd-logind (covers keyboard + mouse)
        sys_idle = _system_idle()
        if sys_idle is not None:
            logind_has_activity = not sys_idle
        else:
            logind_has_activity = None

        # 2. cursor position
        cursor = self.get_cursor()
        if cursor is not None:
            self._cursor_fail_count = 0
        else:
            self._cursor_fail_count += 1
        cursor_moved = cursor is not None and cursor != self.last_cursor

        # 3. window change
        current_window = (current_app, current_title)
        window_changed = (current_window != self.last_window and current_app is not None)

        # Combine: if logind says active -> definitely active
        if logind_has_activity is True:
            cursor_moved = False  # already marked active below
        # Track last cursor/window for future detection
        if cursor_moved:
            self.last_cursor = cursor
        if window_changed:
            self.last_window = current_window

        # idle_seconds tracks last known activity
        idle_seconds = (now - self.last_activity_time).total_seconds()
        is_afk = idle_seconds >= self.afk_timeout

        # But override is_afk if systemd says active
        if logind_has_activity is True:
            is_afk = False

        if self.was_afk:
            # --- Currently AFK ---
            if not is_afk:
                # Came back
                self.was_afk = False
                if self.active_afk_id:
                    elapsed = min(86400, idle_seconds)
                    self.cursor.execute(
                        "UPDATE afk_logs SET end_time = ?, duration = ? WHERE id = ?",
                        (
                            now.isoformat().replace("+00:00", "Z"),
                            elapsed,
                            self.active_afk_id,
                        ),
                    )
                    self.conn.commit()
                    ps.notify(
                        f"Back! AFK for {elapsed:.0f}s - tracking resumed",
                        "info",
                        "dialog-information",
                    )
                    print(
                        f"[{datetime.datetime.now().strftime('%H:%M:%S')}] AFK: came back ({elapsed:.0f}s away)"
                    )
                self.active_afk_id = None
                self.last_activity_time = now
                if cursor is not None:
                    self.last_cursor = cursor
                if current_app is not None:
                    self.last_window = current_window
            else:
                # Still AFK: force-close if cursor keeps failing
                if self._cursor_fail_count > CURSOR_FAIL_ESCAPE:
                    if self.active_afk_id:
                        elapsed = min(86400, idle_seconds)
                        self.cursor.execute(
                            "UPDATE afk_logs SET end_time = ?, duration = ? WHERE id = ?",
                            (
                                now.isoformat().replace("+00:00", "Z"),
                                elapsed,
                                self.active_afk_id,
                            ),
                        )
                        self.conn.commit()
                    print(
                        f"[{datetime.datetime.now().strftime('%H:%M:%S')}] AFK: force-closed (cursor fail {self._cursor_fail_count} polls)"
                    )
                    self._cursor_fail_count = 0
                    self.was_afk = False
                    self.active_afk_id = None
                    self.last_activity_time = now

        else:
            # --- Currently active ---
            # Update last_activity on any activity signal
            if cursor_moved or window_changed:
                self.last_activity_time = now
            if cursor_moved:
                self.last_cursor = cursor
            if window_changed:
                self.last_window = current_window

            if is_afk:
                # Try to merge with recent AFK block
                merged = False
                last = self.cursor.execute(
                    "SELECT id, end_time FROM afk_logs WHERE end_time IS NOT NULL ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if last:
                    last_end = datetime.datetime.fromisoformat(
                        last[1].replace("Z", "+00:00")
                    )
                    if (now - last_end).total_seconds() < AFK_MERGE_THRESHOLD:
                        self.cursor.execute(
                            "UPDATE afk_logs SET end_time = NULL, duration = 0 WHERE id = ?",
                            (last[0],),
                        )
                        self.active_afk_id = last[0]
                        self.was_afk = True
                        merged = True
                        print(
                            f"[{datetime.datetime.now().strftime('%H:%M:%S')}] AFK: continued (merged)"
                        )

                if not merged:
                    self.was_afk = True
                    self.cursor.execute(
                        "INSERT INTO afk_logs (start_time, duration) VALUES (?, ?)",
                        (now.isoformat().replace("+00:00", "Z"), 0),
                    )
                    self.active_afk_id = self.cursor.lastrowid
                    ps.notify(
                        "Away from keyboard - tracking paused",
                        "info",
                        "dialog-information",
                    )
                    print(
                        f"[{datetime.datetime.now().strftime('%H:%M:%S')}] AFK: left desk ({self.afk_timeout}s idle)"
                    )

    def is_afk_now(self):
        return self.was_afk
