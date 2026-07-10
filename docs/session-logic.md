# Session Logic — State Machine, Violation, CLI

> Đọc file này khi implement hoặc debug pomodoro session behavior.
> Bổ sung cho CLAUDE.md chính.

---

## 1. Hai chế độ session

Phân biệt bởi `target_minutes` trong DB:

| Mode | Khởi động | `target_minutes` | Behavior với distracting app |
|---|---|---|---|
| **deepwork** | `pomo start --mode deepwork` | `NULL` | Warn, **không stop** |
| **focus** | `pomo start <minutes>` | số nguyên dương | Warn nếu còn giờ; **auto-stop** nếu quá giờ |

`--mode focus` là default nếu truyền số phút. `target_minutes IS NULL` đã phân biệt hai mode, không cần thêm cột.

```bash
pomo start 25                # focus 25 phút
pomo start --mode deepwork   # deepwork không giới hạn
pomo start                   # deepwork (default)
```

---

## 2. State machine

```
IDLE
 │
 ├─ pomo start ──────────────────────────► RUNNING
 │                                            │
 │                              app switch detected (mỗi 2s poll)
 │                                            │
 │                              ┌─────────────┴─────────────┐
 │                              │                           │
 │                         productive/neutral          distracting
 │                              │                           │
 │                         tag session_id            ┌──────┴──────┐
 │                         vào window_logs           │             │
 │                                              deepwork?      focus?
 │                                                  │             │
 │                                               WARN         còn giờ?
 │                                           (notify-send)    │       │
 │                                           session chạy    yes     no
 │                                           tiếp             │       │
 │                                                          WARN   GRACE
 │                                                      log vi-  PERIOD
 │                                                      phạm     (60s)
 │                                                                 │
 │                                                          vẫn distracting?
 │                                                          │             │
 │                                                         yes            no
 │                                                          │             │
 │                                                       AUTO-STOP    RUNNING
 │                                                    status=failed   (tiếp)
 │
 ├─ pomo stop ─────────────────────────────────────────────────► STOPPED
 │                                                              completed
 │
 └─ target_minutes hết (focus) + đang productive ─────────────► STOPPED (completed)
```

**Status values trong DB:** `running` | `completed` | `failed` (auto-stop) | `interrupted` (stop thủ công khi distracting)

---

## 3. Violation detection

Gọi từ vòng poll 2s của `main.py` → `check_pomo_timer()`:

```python
def check_violation(session, app, title):
    cat = categorizer.classify(app, title)
    if cat != 'distracting': return 'ok'
    mode = 'deepwork' if session['target_minutes'] is None else 'focus'
    if mode == 'deepwork': return 'warn'
    elapsed = time.time() - session['start_time']
    if elapsed < session['target_minutes'] * 60: return 'warn'
    return 'grace'
```

- **ok**: cancel grace nếu đang đếm, tag session_id vào window_logs
- **warn**: log violation + `notify-send` (có cooldown `warn_cooldown_seconds`)
- **grace start**: bắt đầu đếm 60s (`grace_seconds`), nếu hết → auto-stop với status `failed`
- **grace cancel**: quay lại productive/neutral → cancel grace, session tiếp tục

Grace period chỉ khởi động **một lần** mỗi session — nếu cancel rồi quay lại distracting, đếm lại từ đầu.

**State file:** `/tmp/pomo_violation.json`
```json
{"grace_started_at": null, "violation_count": 0, "last_warn_time": 0}
```

---

## 4. Schema violation_logs

```sql
CREATE TABLE violation_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL,
    timestamp   DATETIME NOT NULL,
    app         TEXT, title TEXT,
    action      TEXT NOT NULL  -- 'warn' | 'grace_start' | 'grace_cancel' | 'auto_stop'
);
```

Dùng để hiển thị dashboard, tính `distracting_pct` cho mood inference.

---

## 5. Config trong settings.toml

```toml
[pomodoro]
default_mode = "focus"
grace_seconds = 60
warn_cooldown_seconds = 120
break_minutes = 5

[notifications]
warn_urgency = "normal"
stop_urgency = "critical"
icon_warn = "dialog-warning"
icon_stop = "dialog-error"
```

---

## 6. CLI spec

```bash
pomo start 25                    # focus 25 phút
pomo start 25 --tags coding,rust
pomo start --mode deepwork       # deepwork không giới hạn

pomo status --json               # output JSON cho Waybar
pomo stop                        # completed / interrupted
pomo log                         # hôm nay
pomo note "đang debug X"         # context note
```

`pomo status --json` output:
```json
{"mode":"focus","elapsed":847,"target":1500,"remaining":653,
 "tags":["coding"],"violation_count":0,"status":"running"}
```

---

## 7. Chia sẻ state watcher ↔ CLI

Dùng `/tmp/pomo_state.json` thay vì DB (tránh SQLite write lock):

```
watcher (main.py)          CLI (pomo)
     ├── write state ──────┤
     │   mỗi 2s            ├── read state (pomo status)
     │                     ├── write state (pomo start/stop)
     └── read state ───────┘
         detect new session
```

Race condition không đáng kể: 1 watcher process, CLI write tức thì, watcher đọc chu kỳ 2s.

---

*Cập nhật khi thay đổi state machine hoặc thêm mode mới.*
