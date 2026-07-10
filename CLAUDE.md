# CLAUDE.md — Insight Tracker + Pomodoro (Zero-Bloatware)

> File này dành cho Claude hoặc bất kỳ ai tiếp tục phát triển project.
> Đọc file này trước, sau đó dùng Index tài liệu ở cuối để biết cần đọc thêm docs/*.md nào.

---

## 1. Bối cảnh

ActivityWatch bị loại bỏ hoàn toàn vì:
- Bloated: chứa code X11/Windows/Mac không cần thiết trên Wayland
- Lỗi "Unknown" window trên Hyprland (dùng X11 API để detect active window)
- Không có Pomodoro, không tích hợp được vào Rice setup

**Thay thế:** Tự build từ 0 — Native Hyprland, SQLite local, hiển thị qua Waybar + AGS.

**Xóa AW (nếu chưa xong):**
```bash
sudo pacman -Rns activitywatch-bin activitywatch-bin-debug
rm -rf ~/.config/activitywatch ~/.local/share/activitywatch
rm -f /etc/xdg/autostart/aw-qt.desktop
```

---

## 2. Trạng thái hiện tại

### ✅ Giai đoạn 1 — ĐÃ XONG

**DB Schema (thực tế đang dùng):**

Bảng `window_logs` dùng `datastr TEXT` (JSON) chứa `{app, title, category}` — xem `database.py` để biết schema đầy đủ.

- `window_logs` (id, timestamp, duration, datastr JSON, session_id) — index trên timestamp
- `pomodoro_sessions` (id, start_time, end_time, target_minutes, status, tags) — index trên start_time
- `afk_logs` (id, start_time, end_time, duration) — index trên start_time
- `violation_logs` (id, session_id, timestamp, app, title, action) — index trên session_id
- `context_logs` (id, timestamp, note, session_id, source)

> ⚠️ Mọi query phải dùng `json_extract(datastr, '$.app')` thay vì field `app` riêng.

**Tracker core (`main.py`):**
- Poll `hyprctl activewindow -j` mỗi 2 giây
- Heartbeat/merge: cùng app+title trong 5s → UPDATE duration, khác → INSERT mới
- HTTP server thread tại port 5601: serve dashboard + API REST
- AfkTracker: dùng `hyprctl cursorpos` + window change detection

**Dashboard (`dashboard.html` + `assets/`):**
- 6 tabs: Timeline, Days (heatmap), Analysis (donut charts), Week/Month (trend), Pomodoro, Settings
- Stat row: 3 cards (active time, activity, top app) — multi-line hint
- Nguồn dữ liệu đồng nhất: stat cards + charts cùng dùng `/api/summary`

**Môi trường:**
- Compositor: Hyprland (Wayland) — `hyprctl activewindow -j` ✅ verified
- Proxy: 9router transparent proxy — mọi HTTPS call tự đi qua

---

### ✅ Giai đoạn 2 — ĐÃ XONG

- [x] CLI tool: `pomo start|stop|status|log|note`
- [x] `pomo status` output JSON — Waybar query
- [x] Tag `session_id` vào `window_logs` khi pomodoro chạy (tự động qua heartbeat)
- [x] Break tự động sau session completed (config `break_minutes`, state file `/tmp/pomo_break.json`)
- [x] Auto-refresh dashboard 5s khi pomodoro/break active, refresh ngay khi state transition
- [x] Chia sẻ state giữa watcher và CLI: `/tmp/pomo_state.json` + `/tmp/pomo_violation.json`
- [x] Phân loại window: Productive / Distracting / Neutral qua `categorizer.py`
- [x] Violation detection: warn + grace period 60s + auto-stop
- [x] `notify-send` cho warn, grace, auto-stop, break

### ⏳ Giai đoạn 3 — Chưa làm

- [ ] Spotify API: OAuth flow, poll `currently-playing` mỗi 15s
- [ ] Bảng `spotify_logs` + `mood_logs` (xem `docs/spotify-mood.md`)
- [ ] Mood inference tự động từ behavior signals
- [ ] AI Narrative: Gemini Flash (free) cho daily report
- [ ] Analyzer: SQL queries aggregate + correlation

### ⏳ Giai đoạn 4 — Chưa làm

- [ ] Sleep resume: sanity check idle_seconds spike → tag "sleep" thay vì "afk"
- [ ] Magic numbers: đưa `AFK_MERGE_THRESHOLD`, `POLL_TIME`, cursor-fail thresholds vào config/settings.toml
- [ ] WAL mode: thêm `PRAGMA journal_mode=WAL` cho mọi connection SQLite
- [ ] Gộp `hyprctl activewindow -j` + `hyprctl cursorpos` (socket trực tiếp)  — khi cần poll rate < 1s
- [ ] Waybar module: Pomodoro countdown, Spotify, trạng thái
- [ ] Obsidian daily report: inject Daily Note lúc 23:30

---

## 3. Cấu trúc Project

```
~/Documents/Project/PomodoroTracking/
├── CLAUDE.md                  ← File này (tổng quan + index)
├── main.py                    ← Watcher + HTTP server (mọi endpoints)
├── database.py                ← Init schema
├── api.py                     ← Legacy (deprecated)
├── dashboard.html             ← Frontend SPA
├── assets/
│   ├── style.css              ← Design system, layout
│   ├── app.js                 ← Dashboard logic, charts, timers
│   └── icon.{png,svg}
├── docs/
│   ├── session-logic.md       ← State machine, violation, CLI spec
│   ├── spotify-mood.md        ← Spotify, Mood, AI Narrative
│   └── dashboard-waybar.md    ← Frontend details, Waybar module
├── tracker/
│   ├── categorizer.py         ← Phân loại app (productive/distracting/neutral)
│   └── __init__.py
├── pomodoro/
│   ├── cli.py                 ← CLI entry point: pomo command
│   ├── session.py             ← Session CRUD, state file, notifications
│   └── __init__.py
├── config/
│   ├── settings.toml          ← AFK timeout, pomodoro defaults
│   ├── settings.py            ← Loader cho settings.toml
│   └── categories.json        ← App → category mapping
├── refactor.py                ← Scratchpad
└── tracker.db (gitignored)
```

---

## 4. Categorizer Config

`config/categories.json`:
```json
{
  "productive": {
    "apps": ["kitty", "foot", "nvim", "code", "obsidian"],
    "title_keywords": ["github", "stackoverflow", "docs.", "localhost"]
  },
  "distracting": {
    "apps": ["discord", "telegram-desktop", "steam", "steamwebhelper", "twitch"],
    "title_keywords": [
      "facebook", "messenger", "youtube", "netflix",
      "twitter", "reddit", "tiktok", "instagram",
      "twitch", "9gag",
      "đọc truyện", "truyện chữ", "chapter", "chương"
    ]
  }
}
```

Logic: check `class` trước → `title` keywords → fallback `"neutral"`.

---

## 5. Auto-start Watcher

`~/.config/hypr/hyprland/execs.conf`:
```
exec-once = cd /home/tuan/Documents/Project/PomodoroTracking && python3 main.py
```

Hoặc systemd user service (`~/.config/systemd/user/pomodoro-tracking.service`).

---

## 6. .gitignore

```
*.db
__pycache__/
*.pyc
.venv/
config/spotify.toml
```

---

## 7. Quyết định kiến trúc

| Quyết định | Lý do |
|---|---|
| SQLite, không PostgreSQL | Zero setup, single file, đủ cho 1 user |
| `datastr JSON` thay vì flat fields | Linh hoạt khi hyprctl thêm field mới |
| Poll 2s, merge 5s | Accuracy đủ tốt, DB không bloat |
| HTTP server 5601 | Waybar query local thay vì đọc DB trực tiếp |
| API trả về aggregate (`/api/summary`, `/api/analysis`) | Frontend dùng chung nguồn, tránh sai lệch số liệu |
| Dashboard dùng vis-timeline + canvas tự vẽ | Gantt chart cho timeline, heatmap canvas cho days view |
| Floating card cho Pomodoro | Gọn, collapsible history, settings panel ẩn/hiện |
| AGS, không Eww | Tích hợp mượt với Caelestia dotfiles, không LISP |
| Gemini Flash cho narrative | Free tier, 1 call/ngày |
| Anthropic API cho interactive | Query ad-hoc qua Claude CLI |
| Mood inferred, không manual | Behavior không nói dối, không cần nhập tay |
| 9router transparent proxy | Mọi HTTPS call tự đi qua, không config thêm |
| Hai mode (deepwork/focus) phân biệt bằng `target_minutes IS NULL` | Không cần thêm cột |
| Grace period 60s thay vì stop ngay | Tránh false positive (đang copy link, paste) |
| `warn_cooldown_seconds` để tránh spam notify | Không cần 300 notification khi ngồi YouTube 10 phút |
| `/tmp/pomo_state.json` thay vì SQLite cho live state | SQLite write lock phức tạp hơn cần thiết |
| `violation_logs` riêng, không nhét vào `window_logs` | Query sạch hơn, không ảnh hưởng timeline chart |
| `pomo stop` → `completed` (productive) / `interrupted` (đang vi phạm) | Phân biệt chủ động dừng vs bị ép dừng |
| WAL mode cho SQLite (chưa làm) | Tránh database is locked khi tracker + API ghi đồng thời — thêm `PRAGMA journal_mode=WAL` sau mỗi `sqlite3.connect()` |
| Magic numbers vẫn hardcode (chưa dọn) | `AFK_MERGE_THRESHOLD`, `POLL_TIME`, `PULSE_TIME`, cursor-fail thresholds — nên đưa vào `config/settings.toml` thay vì hardcode |
| Sleep resume chưa xử lý (chưa làm) | Sau suspend/resume, `idle_seconds` nhảy đột biến → AFK block khổng lồ. Cần sanity check delta > poll_time × N → tag "sleep" thay vì "afk" |

---

## Index tài liệu

| File | Đọc khi nào |
|---|---|
| `docs/session-logic.md` | Muốn hiểu state machine, violation detection, grace period, CLI spec, state sharing |
| `docs/spotify-mood.md` | Implement Giai đoạn 3: Spotify, Mood Inference, AI Narrative |
| `docs/dashboard-waybar.md` | Sửa frontend dashboard, làm Waybar module |

*Cập nhật file này khi thay đổi schema, API, components, hoặc quyết định kiến trúc lớn.*
