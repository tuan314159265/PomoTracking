#!/usr/bin/env python3
"""
HTTP server + routing cho pomotrack dashboard API.

Giữ `_afk_instance` global để các handler co AFK truy cập,
được set tu main.py khi khoi tao tracker.
"""

import json
import datetime
import os
import sqlite3
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse

from tracker.db import get_conn, DB_PATH
from config.settings import load_settings

SETTINGS = load_settings()

RANGES = {"today": 0, "week": 7, "month": 30, "all": 365}

# Set tu main.py sau khi khoi tao AfkTracker
_afk_instance = None


def set_afk_instance(inst):
    global _afk_instance
    _afk_instance = inst


def get_afk_instance():
    return _afk_instance


class SimpleAPI(BaseHTTPRequestHandler):
    def _set_headers(self):
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)

        # Serve static assets
        if parsed_path.path.startswith("/assets/"):
            self._serve_asset(parsed_path.path)
            return

        # Serve HTML
        if parsed_path.path in ("/", "/dashboard"):
            self._serve_html()
            return

        # API routes
        routes = {
            "/api/events": self._handle_events,
            "/api/summary": self._handle_summary,
            "/api/analysis": self._handle_analysis,
            "/api/pomo/start": self._handle_pomo_start,
            "/api/pomo/stop": self._handle_pomo_stop,
            "/api/pomo/status": self._handle_pomo_status,
            "/api/pomo/log": self._handle_pomo_log,
            "/api/pomo/categories": self._handle_categories,
            "/api/pomo/notes": self._handle_notes,
            "/api/pomo/note": self._handle_note,
            "/api/pomo/reload-categorizer": self._handle_reload_categorizer,
            "/api/pomo/reload-settings": self._handle_reload_settings,
            "/api/afk": self._handle_afk_log,
            "/api/afk/status": self._handle_afk_status,
        }

        handler = routes.get(parsed_path.path)
        if handler:
            self._set_headers()
            handler(params)
        else:
            self.send_response(404)
            self.end_headers()

    def _serve_asset(self, path):
        asset_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            path.lstrip("/"),
        )
        try:
            with open(asset_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            if asset_path.endswith(".css"):
                self.send_header("Content-type", "text/css")
            elif asset_path.endswith(".js"):
                self.send_header("Content-type", "application/javascript")
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()

    def _serve_html(self):
        dashboard_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "dashboard.html",
        )
        try:
            with open(dashboard_path, "r") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-type", "text/html")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Dashboard not found")

    # ─── Events endpoint ────────────────────────────────────────────

    def _handle_events(self, params):
        now = datetime.datetime.now(datetime.timezone.utc)
        since_str = params.get("since", [None])[0]
        until_str = params.get("until", [None])[0]

        if since_str and until_str:
            since = datetime.datetime.fromisoformat(since_str.replace("Z", "+00:00"))
            until = datetime.datetime.fromisoformat(until_str.replace("Z", "+00:00"))
            since_iso = since.isoformat()
            until_iso = until.isoformat()
            use_until = True
        else:
            _range = params.get("range", ["today"])[0]
            days = RANGES.get(_range, 0)
            since = (
                now - datetime.timedelta(days=days)
                if days
                else now.replace(hour=0, minute=0, second=0, microsecond=0)
            )
            since_iso = since.isoformat()
            use_until = False

        conn = get_conn(sqlite3.Row)
        cursor = conn.cursor()

        # Window events
        sql = "SELECT datastr, duration, timestamp FROM window_logs WHERE timestamp >= ?"
        args = [since_iso]
        if use_until:
            sql += " AND timestamp <= ?"
            args.append(until_iso)
        sql += " ORDER BY timestamp"
        cursor.execute(sql, args)
        events = []
        for row in cursor.fetchall():
            try:
                events.append(
                    {
                        "timestamp": row["timestamp"],
                        "duration": row["duration"],
                        "data": json.loads(row["datastr"]),
                    }
                )
            except:
                pass

        # AFK events
        afk_sql = "SELECT start_time, end_time, duration FROM afk_logs WHERE start_time >= ?"
        afk_args = [since_iso]
        if use_until:
            afk_sql += " AND start_time <= ?"
            afk_args.append(until_iso)
        afk_sql += " ORDER BY start_time"
        cursor.execute(afk_sql, afk_args)
        for row in cursor.fetchall():
            start = row["start_time"]
            dur = row["duration"] or 0
            if dur > 0:
                events.append(
                    {
                        "timestamp": start,
                        "duration": dur,
                        "data": {"app": "AFK", "title": "Away From Keyboard", "category": "afk"},
                    }
                )
            else:
                afk_dur = (
                    now
                    - datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))
                ).total_seconds()
                if afk_dur > 0:
                    events.append(
                        {
                            "timestamp": start,
                            "duration": afk_dur,
                            "data": {
                                "app": "AFK",
                                "title": "Away From Keyboard",
                                "category": "afk",
                            },
                        }
                    )

        conn.close()
        events.sort(key=lambda e: e["timestamp"])
        self.wfile.write(json.dumps(events).encode("utf-8"))

    # ─── Summary endpoint ────────────────────────────────────────────

    def _handle_summary(self, params):
        now = datetime.datetime.now(datetime.timezone.utc)
        _range = params.get("range", ["today"])[0]
        days = RANGES.get(_range, 0)
        since = (
            now - datetime.timedelta(days=days)
            if days
            else now.replace(hour=0, minute=0, second=0, microsecond=0)
        )
        top_n = int(params.get("top", [10])[0])

        conn = get_conn(sqlite3.Row)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT COALESCE(SUM(duration), 0) as total FROM window_logs WHERE timestamp >= ? AND duration > 0",
            (since.isoformat(),),
        )
        total_seconds = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) as cnt FROM window_logs WHERE timestamp >= ? AND json_extract(datastr, '$.app') IS NOT NULL",
            (since.isoformat(),),
        )
        switch_count = cursor.fetchone()["cnt"]

        cursor.execute(
            "SELECT datastr, SUM(duration) as total FROM window_logs WHERE timestamp >= ? AND duration > 0 GROUP BY json_extract(datastr, '$.app') ORDER BY total DESC LIMIT ?",
            (since.isoformat(), top_n),
        )
        top_apps = []
        for row in cursor.fetchall():
            try:
                app = json.loads(row["datastr"]).get("app", "unknown")
                top_apps.append({"app": app, "seconds": row["total"]})
            except:
                pass

        cursor.execute(
            "SELECT datastr, duration FROM window_logs WHERE timestamp >= ? AND duration > 0 AND json_extract(datastr, '$.app') IN ('firefox', 'google-chrome', 'chromium')",
            (since.isoformat(),),
        )

        def norm_title(title):
            t = (
                title.replace(" — Mozilla Firefox", "")
                .replace(" - Google Chrome", "")
                .replace(" - Chromium", "")
                .strip()
            )
            t = __import__("re").sub(r"^\(\d+\)\s*", "", t)
            return t or "unknown"

        web_totals = {}
        for row in cursor.fetchall():
            try:
                d = json.loads(row["datastr"])
                title = d.get("title", "unknown")
                page = norm_title(title)
                web_totals[page] = web_totals.get(page, 0) + row["duration"]
            except:
                pass
        top_webs = sorted(web_totals.items(), key=lambda x: -x[1])[:top_n]
        top_websites = [{"page": k, "seconds": v} for k, v in top_webs]

        conn.close()

        summary = {
            "range": _range,
            "total_seconds": total_seconds,
            "total_hours": round(total_seconds / 3600, 2),
            "switch_count": switch_count,
            "top_apps": top_apps,
            "top_websites": top_websites,
        }
        self.wfile.write(json.dumps(summary).encode("utf-8"))

    # ─── Analysis endpoint ──────────────────────────────────────────

    def _handle_analysis(self, params):
        now = datetime.datetime.now(datetime.timezone.utc)
        _range = params.get("range", ["today"])[0]
        days = RANGES.get(_range, 0)
        since = (
            now - datetime.timedelta(days=days)
            if days
            else now.replace(hour=0, minute=0, second=0, microsecond=0)
        )

        conn = get_conn(sqlite3.Row)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT json_extract(datastr, '$.category') as cat, SUM(duration) as total FROM window_logs WHERE timestamp >= ? AND duration > 0 AND json_extract(datastr, '$.category') IS NOT NULL GROUP BY cat",
            (since.isoformat(),),
        )
        categories = {}
        for row in cursor.fetchall():
            cat = row["cat"]
            if cat:
                categories[cat] = round(row["total"] / 60, 1)
        total_tracked = sum(categories.values())
        cats_pct = {}
        if total_tracked > 0:
            for cat, val in categories.items():
                cats_pct[cat + "_pct"] = round(val / total_tracked * 100, 1)
        categories.update(cats_pct)

        cursor.execute(
            "SELECT COUNT(*) as switches, MIN(timestamp) as t_min, MAX(timestamp) as t_max FROM window_logs WHERE timestamp >= ? AND json_extract(datastr, '$.app') IS NOT NULL",
            (since.isoformat(),),
        )
        row = cursor.fetchone()
        switch_count_analysis = row["switches"] if row else 0
        if row and row["t_min"] and row["t_max"] and row["t_min"] != row["t_max"]:
            try:
                t_min = datetime.datetime.fromisoformat(
                    row["t_min"].replace("Z", "+00:00")
                )
                t_max = datetime.datetime.fromisoformat(
                    row["t_max"].replace("Z", "+00:00")
                )
                span_hours = max((t_max - t_min).total_seconds() / 3600, 0.017)
            except Exception:
                span_hours = 1.0
        else:
            span_hours = 1.0
        switch_rate = round(switch_count_analysis / span_hours, 1)

        cursor.execute(
            "SELECT datastr, duration, timestamp FROM window_logs WHERE timestamp >= ? AND duration > 1200 AND json_extract(datastr, '$.category') = 'productive' ORDER BY duration DESC LIMIT 10",
            (since.isoformat(),),
        )
        flow_states = []
        for row in cursor.fetchall():
            try:
                d = json.loads(row["datastr"])
                flow_states.append(
                    {
                        "app": d.get("app", "?"),
                        "duration_min": round(row["duration"] / 60, 1),
                        "timestamp": row["timestamp"],
                    }
                )
            except:
                pass

        cursor.execute(
            "SELECT json_extract(datastr, '$.title') as title, json_extract(datastr, '$.category') as cat, json_extract(datastr, '$.app') as app, SUM(duration) as total FROM window_logs WHERE timestamp >= ? AND duration > 0 AND json_extract(datastr, '$.app') IN ('firefox', 'google-chrome', 'chromium') GROUP BY title, cat ORDER BY total DESC LIMIT 10",
            (since.isoformat(),),
        )
        top_webs = []
        for row in cursor.fetchall():
            title = (
                (row["title"] or "?")
                .replace(" — Mozilla Firefox", "")
                .replace(" - Google Chrome", "")
                .strip()
            )
            top_webs.append(
                {
                    "page": title,
                    "minutes": round(row["total"] / 60, 1),
                    "category": row["cat"] or "?",
                    "app": row["app"] or "?",
                }
            )

        cursor.execute(
            "SELECT strftime('%H', timestamp) as hour, SUM(duration) as total FROM window_logs WHERE timestamp >= ? AND duration > 0 GROUP BY hour ORDER BY hour",
            (since.isoformat(),),
        )
        hourly = [
            {"hour": int(r["hour"]), "minutes": round(r["total"] / 60, 1)}
            for r in cursor.fetchall()
        ]

        conn.close()

        result = {
            "range": _range,
            "total_minutes": round(total_tracked, 1),
            "categories": categories,
            "switch_rate_per_hour": switch_rate,
            "flow_states": flow_states[:5],
            "top_websites": top_webs[:10],
            "hourly": hourly,
        }
        self.wfile.write(json.dumps(result).encode("utf-8"))

    # ─── Pomodoro endpoints ─────────────────────────────────────────

    def _handle_pomo_start(self, params):
        minutes = params.get("minutes", ["25"])
        try:
            m = int(minutes[0])
        except ValueError:
            m = 25
        import pomodoro.session as ps

        result, ok = ps.start_session(m, tags=["web"])
        if ok:
            ps.notify(
                f"Session #{result['session_id']} bat dau - {m}ph",
                "info",
                "alarm-clock",
            )
            self.wfile.write(json.dumps(result).encode("utf-8"))
        else:
            self.wfile.write(json.dumps({"error": result["error"]}).encode("utf-8"))

    def _handle_pomo_stop(self, params):
        import pomodoro.session as ps

        result, ok = ps.stop_session()
        if ok:
            self.wfile.write(json.dumps(result).encode("utf-8"))
        else:
            self.wfile.write(json.dumps({"error": result["error"]}).encode("utf-8"))

    def _handle_pomo_status(self, params):
        import pomodoro.session as ps

        status = ps.get_status()
        session = ps.get_active_session()
        if session:
            status["mode"] = (
                "deepwork" if session["target_minutes"] is None else "focus"
            )
        else:
            status["mode"] = "idle"
        br = ps.get_active_break()
        if br:
            now = datetime.datetime.now(datetime.timezone.utc)
            start = datetime.datetime.fromisoformat(
                br["start_time"].replace("Z", "+00:00")
            )
            elapsed = int((now - start).total_seconds())
            target = br["break_minutes"] * 60
            status["break"] = {
                "session_id": br["session_id"],
                "break_minutes": br["break_minutes"],
                "start_time": br["start_time"],
                "elapsed_seconds": elapsed,
                "remaining_seconds": max(0, target - elapsed),
                "progress": min(1.0, elapsed / target),
            }
            status["mode"] = "break"
        self.wfile.write(json.dumps(status).encode("utf-8"))

    def _handle_pomo_log(self, params):
        import pomodoro.session as ps

        sessions = ps.get_log()
        self.wfile.write(json.dumps(sessions).encode("utf-8"))

    def _handle_categories(self, params):
        cat_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "config",
            "categories.json",
        )
        try:
            with open(cat_path) as f:
                self.wfile.write(f.read().encode("utf-8"))
        except FileNotFoundError:
            self.wfile.write(json.dumps({}).encode("utf-8"))

    def _handle_notes(self, params):
        import pomodoro.session as ps

        notes = ps.get_notes(limit=20)
        self.wfile.write(json.dumps(notes).encode("utf-8"))

    def _handle_note(self, params):
        note_text = params.get("text", [None])[0]
        if note_text:
            import pomodoro.session as ps

            result = ps.add_note(note_text, source="web")
            self.wfile.write(json.dumps(result).encode("utf-8"))
        else:
            self.wfile.write(json.dumps({"error": "missing text"}).encode("utf-8"))

    def _handle_reload_categorizer(self, params):
        Path("/tmp/pomo_categorizer_reload").touch()
        self.wfile.write(
            json.dumps({"status": "Reload signal sent (may take 2s)"}).encode("utf-8")
        )

    def _handle_reload_settings(self, params):
        Path("/tmp/pomo_settings_reload").touch()
        self.wfile.write(
            json.dumps({"status": "Settings reload triggered"}).encode("utf-8")
        )

    # ─── AFK endpoints ──────────────────────────────────────────────

    def _handle_afk_log(self, params):
        now = datetime.datetime.now(datetime.timezone.utc)
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        conn = get_conn(sqlite3.Row)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT start_time, end_time, duration FROM afk_logs WHERE start_time >= ? ORDER BY start_time DESC LIMIT 20",
            (today.isoformat(),),
        )
        rows = cursor.fetchall()
        conn.close()
        self.wfile.write(json.dumps([dict(r) for r in rows]).encode("utf-8"))

    def _handle_afk_status(self, params):
        afk = get_afk_instance()
        if afk:
            self.wfile.write(
                json.dumps(
                    {"is_afk": afk.was_afk, "afk_timeout": afk.afk_timeout}
                ).encode("utf-8")
            )
        else:
            self.wfile.write(
                json.dumps({"is_afk": False, "afk_timeout": 120}).encode("utf-8")
            )


def run_server(port=5601, afk_instance=None):
    if afk_instance:
        set_afk_instance(afk_instance)

    class ReuseAddrHTTPServer(HTTPServer):
        allow_reuse_address = True

    server = ReuseAddrHTTPServer(("", port), SimpleAPI)
    print(f"API Server at http://localhost:{port}/api/events")
    server.serve_forever()
