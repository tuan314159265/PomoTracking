#!/usr/bin/env python3
import time
import threading

from tracker.window_tracker import TrackerCore, get_hyprland_window
from tracker.afk_tracker import AfkTracker
from config.settings import load_settings
from api.server import run_server, set_afk_instance
from pomodoro.state import check_pomo_timer, check_break_timer

_SETTINGS = load_settings()
POLL_TIME = _SETTINGS.get("tracker", {}).get("poll_time", 2)
_RUNNING = True


def run_tracker():
    tracker = TrackerCore()
    _AFK_TIMEOUT = _SETTINGS.get("tracker", {}).get("afk_timeout", 120)
    afk = AfkTracker(afk_timeout=_AFK_TIMEOUT)
    set_afk_instance(afk)

    global _RUNNING
    while _RUNNING:
        app, title = get_hyprland_window()
        afk.poll(app, title)
        if not afk.is_afk_now():
            if app and title:
                tracker.heartbeat(app, title)
        else:
            tracker.last_app = None
            tracker.last_title = None
        check_pomo_timer(app, title)
        check_break_timer()
        time.sleep(POLL_TIME)


def _handle_signal(signum, frame):
    global _RUNNING
    if _RUNNING:
        print("\nShutting down...")
        _RUNNING = False

if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    print("PomodoroTracking: tracker & API server...")
    api_thread = threading.Thread(target=run_server, daemon=True)
    api_thread.start()

    try:
        run_tracker()
    except (KeyboardInterrupt, SystemExit):
        _handle_signal(None, None)
    print("Tracker stopped.")
