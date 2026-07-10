#!/usr/bin/env python3
import subprocess
import json
import datetime
import sqlite3
from tracker.db import get_conn
from tracker.categorizer import get_categorizer
from config.settings import load_settings

_SETTINGS = load_settings()
_TRACKER_CFG = _SETTINGS.get("tracker", {})
PULSE_TIME = _TRACKER_CFG.get("pulse_time", 5)


def get_hyprland_window():
    try:
        res = subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True, text=True)
        if not res.stdout.strip():
            return None, None
        data = json.loads(res.stdout)
        if not data:
            return None, None
        return data.get("class", None), data.get("title", None)
    except Exception:
        return None, None


class TrackerCore:
    def __init__(self):
        self.conn = get_conn()
        self.cursor = self.conn.cursor()
        self.last_id = None
        self.last_app = None
        self.last_title = None
        self.last_time = None
        self.categorizer = get_categorizer()

    def heartbeat(self, app, title):
        from pomodoro.state import is_active_session

        now = datetime.datetime.now(datetime.timezone.utc)

        if self.last_id and app == self.last_app and title == self.last_title:
            time_diff = (now - self.last_time).total_seconds()
            if time_diff <= PULSE_TIME:
                self.cursor.execute(
                    "UPDATE window_logs SET duration = duration + ? WHERE id = ?",
                    (time_diff, self.last_id),
                )
                self.conn.commit()
                self.last_time = now
                return

        cat = self.categorizer.get_state_json(app, title)
        datastr = json.dumps(cat)
        session = is_active_session()
        sid = session["session_id"] if session else None
        self.cursor.execute(
            "INSERT INTO window_logs (timestamp, duration, datastr, session_id) VALUES (?, ?, ?, ?)",
            (now.isoformat().replace("+00:00", "Z"), 0, datastr, sid),
        )
        self.conn.commit()
        self.last_id = self.cursor.lastrowid
        self.last_app = app
        self.last_title = title
        self.last_time = now
        print(
            f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {app} | {title}"
        )
