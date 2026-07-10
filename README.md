# PomoTrack

> Native Hyprland activity tracker + Pomodoro timer. Zero bloat. One binary.

Tracks window activity, detects AFK via systemd-logind, runs Pomodoro sessions with violation detection. All data in local SQLite. Dashboard served on `localhost:5601`.

Built to replace ActivityWatch on Arch + Hyprland + Wayland — no X11, no Electron, no bloated dependencies.

---

## Features

### Window Tracking
- Polls `hyprctl activewindow -j` every 2s
- Heartbeat merge: same app+title within 5s → UPDATE duration, else INSERT
- Categorizes windows: **productive** / **distracting** / **neutral** based on `config/categories.json`
- Automatically tags `session_id` when Pomodoro is running

### AFK Detection
- Uses `systemd-logind IdleHint` (covers keyboard + mouse) — no false positives when typing
- Falls back to `hyprctl cursorpos` + window change if logind unavailable
- Merges consecutive AFK blocks (configurable threshold)
- Force-closes AFK if cursor keeps failing (Hyprland lock screen, etc.)

### Pomodoro Timer
- Two modes: **focus** (timed, default 25 min) and **deepwork** (no time limit)
- Violation detection: warns when on distracting apps, 60s grace period, auto-stop
- Auto-break after completed session
- Desktop notifications via `notify-send`

### Dashboard
- Zero-dependency SPA: pure HTML + CSS + JS (Chart.js + vis-timeline from CDN)
- 6 tabs: Timeline, Calendar heatmap, Analysis, Week/Month trend, Pomodoro, Settings
- Auto-refreshes every 30s
- Light/dark theme (persisted in localStorage)

### CLI
```
pomo start [minutes] [--mode focus|deepwork] [--tags ...]
pomo stop
pomo status [--json]
pomo log [--today]
pomo note "<text>"
pomo notes [--limit N]
```

### API (port 5601)
- `/api/events`, `/api/summary`, `/api/analysis` — data for dashboard
- `/api/pomo/start|stop|status|log` — Pomodoro CRUD
- `/api/pomo/note|notes` — context notes
- `/api/pomo/reload-categorizer`, `/api/pomo/reload-settings` — hot-reload
- `/api/afk`, `/api/afk/status` — AFK logs + live state
- `/assets/` — static files

---

## Quick Start

```bash
# Start tracker + API server
cd ~/Documents/Project/PomodoroTracking
python3 main.py &

# Open dashboard
firefox http://localhost:5601
```

### Auto-start with Hyprland

Add to `~/.config/hypr/hyprland/execs.conf`:
```
exec-once = cd /home/tuan/Documents/Project/PomodoroTracking && python3 main.py
```

Or use the provided `pomo` shell wrapper:
```bash
pomo start 25
```

---

## Project Structure

```
PomodoroTracking/
├── main.py                  # Watcher + entry point
├── dashboard.html           # SPA frontend
├── assets/
│   ├── app.js              # Dashboard logic, charts, timers
│   └── style.css           # Design system, layout
├── pomodoro/
│   ├── cli.py              # CLI: pomo command
│   ├── session.py          # Session CRUD, state files, notifications
│   └── state.py            # Timer check, violation detection, break timer
├── tracker/
│   ├── window_tracker.py   # Hyprland polling + heartbeat
│   ├── afk_tracker.py      # AFK detection (loginctl + cursor)
│   ├── categorizer.py      # Window classification
│   └── db.py               # SQLite helpers (WAL mode)
├── api/server.py           # HTTP server for dashboard + REST API
├── config/
│   ├── settings.toml       # All tunables
│   ├── settings.py         # TOML loader with hot-reload
│   └── categories.json     # App → category mapping
├── database.py             # Schema init
├── docs/
│   ├── session-logic.md    # State machine, violation, CLI spec
│   ├── dashboard-waybar.md # Frontend details, Waybar module
│   └── spotify-mood.md     # Spotify, Mood, AI Narrative (future)
└── tracker.db              # SQLite database (gitignored)
```

---

## Configuration

### `config/settings.toml`
```toml
[tracker]
poll_time = 2           # seconds between polls
pulse_time = 5          # merge window_logs within N seconds
api_port = 5601
afk_timeout = 120       # seconds idle before AFK

[pomodoro]
default_mode = "focus"
grace_seconds = 60      # grace period before auto-stop
warn_cooldown_seconds = 30
break_minutes = 5
```

### `config/categories.json`
```json
{
  "productive": {
    "apps": ["kitty", "nvim", "code", "obsidian"],
    "title_keywords": ["github", "stackoverflow", "docs."]
  },
  "distracting": {
    "apps": ["discord", "steam", "twitch"],
    "title_keywords": ["youtube", "facebook", "reddit"]
  }
}
```

---

## Architecture Decisions

| Decision | Rationale |
|---|---|
| SQLite (no PostgreSQL) | Zero setup, single file, sufficient for single user |
| `datastr TEXT (JSON)` instead of flat fields | Flexible when hyprctl adds new fields |
| Poll 2s, merge 5s | Good accuracy, DB doesn't bloat |
| `/tmp/pomo_*.json` for live state | Avoids SQLite write-lock complexity |
| WAL mode on SQLite | Prevents `database is locked` with concurrent tracker + API |
| systemd-logind for AFK | Detects keyboard input, not just mouse |
| Hot-reload via `/tmp/*_reload` flags | Change categories/settings without restart |

---

## Development

```bash
# Run
python3 main.py

# Reload categorizer
touch /tmp/pomo_categorizer_reload
# Or via API: curl http://localhost:5601/api/pomo/reload-categorizer

# Reload settings
touch /tmp/pomo_settings_reload
# Or via API: curl http://localhost:5601/api/pomo/reload-settings

# Init database (fresh)
python3 database.py
```

---

## Roadmap

- [ ] Spotify: OAuth flow, poll currently-playing every 15s
- [ ] Mood inference from behavior signals
- [ ] AI narrative: daily report via Gemini Flash (free)
- [ ] Sleep resume: detect suspend/resume, tag "sleep" instead of "afk"
- [ ] Waybar module: countdown, Spotify, status
- [ ] Obsidian daily note injection at 23:30

---

Built for [Caelestia](https://github.com/tuan314159265) dotfiles. Arch + Hyprland + Wayland only.
