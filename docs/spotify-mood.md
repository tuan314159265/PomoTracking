# Spotify, Mood Inference & AI Narrative

> Đọc file này khi implement Giai đoạn 3.
> Bổ sung schema, flow, và quyết định kiến trúc.

---

## 1. Schema bổ sung (cần thêm vào DB)

```sql
CREATE TABLE spotify_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp  INTEGER NOT NULL,
    track_id   TEXT,
    track_name TEXT,
    artist     TEXT,
    genre      TEXT,       -- Lấy từ /artists/{id}, không có trong currently-playing
    session_id INTEGER,
    FOREIGN KEY (session_id) REFERENCES pomodoro_sessions(id)
);

CREATE TABLE mood_logs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    date           TEXT NOT NULL,          -- YYYY-MM-DD
    mood_label     TEXT,                   -- focused | restless | burned_out | recovering
    switch_rate    REAL,
    afk_count      INTEGER,
    distracting_pct REAL,                 -- % distracting / total
    raw_signals    TEXT                    -- JSON dump signals
);
```

---

## 2. Spotify Integration

**Setup một lần:**
1. Tạo app tại developer.spotify.com → lấy `CLIENT_ID`, `CLIENT_SECRET`
2. OAuth flow → lưu `refresh_token` vào `~/.config/insight-tracker/spotify.toml` (gitignored)
3. Poll `currently-playing` mỗi 15s, ghi vào `spotify_logs`

**Lưu ý:** `genre` không có trong endpoint `currently-playing` — phải gọi thêm `/artists/{id}`.

---

## 3. Mood Inference

Tự động từ behavior signals, không cần nhập tay:

| Signal | Cách lấy | Ý nghĩa |
|---|---|---|
| Switch rate | Đếm INSERT mới trong `window_logs` / giờ | Cao = restless |
| AFK duration | `afk_logs` join theo ngày | Nhiều AFK = mệt/mất tập trung |
| Distracting % | `json_extract` category / total duration | Cao = mood thấp |
| Pomodoro completion | `status = 'completed'` / total | Thấp = không vào guồng |

**Flow:**
```
Query signals từ SQLite
→ Build prompt tự động
→ Gọi Gemini Flash API
→ Nhận mood_label + reasoning
→ INSERT vào mood_logs
→ Dùng làm input cho daily_narrative.py
```

---

## 4. AI Narrative — Daily Report

**Model:** Gemini Flash (free tier) — 1 call/ngày.

**Flow:**
```
daily_narrative.py (chạy 23:30 qua systemd timer)
→ Query today stats từ SQLite
→ Query mood_logs hôm nay
→ Build prompt với data thật
→ Gọi Gemini Flash API
→ Nhận narrative text
→ obsidian.py inject vào Daily Note
→ notify-send "Daily report ready"
```

**Systemd timer:**
```ini
# insight-daily.timer
[Unit]
Description=Daily Insight Narrative
[Timer]
OnCalendar=*-*-* 23:30:00
Persistent=true
```

```ini
# insight-daily.service
[Unit]
Description=Generate daily insight narrative
[Service]
ExecStart=/path/to/.venv/bin/python /path/to/analysis/daily_narrative.py
```

---

## 5. Insight Queries

```sql
-- Top 5 app hôm nay
SELECT json_extract(datastr, '$.app') as app,
       SUM(duration)/60 as minutes
FROM window_logs
WHERE timestamp > strftime('%s', 'now', 'start of day')
GROUP BY app ORDER BY minutes DESC LIMIT 5;

-- Context switching rate (switches/hour)
SELECT COUNT(*) * 1.0 /
       ((MAX(timestamp) - MIN(timestamp)) / 3600.0) as switches_per_hour
FROM window_logs
WHERE timestamp > strftime('%s', 'now', 'start of day');

-- Productive time hôm nay
SELECT SUM(duration)/60 as productive_minutes
FROM window_logs
WHERE timestamp > strftime('%s', 'now', 'start of day')
AND json_extract(datastr, '$.category') = 'productive';

-- Flow state: uninterrupted productive streak > 20 phút
SELECT * FROM window_logs
WHERE duration > 1200
AND json_extract(datastr, '$.category') = 'productive'
ORDER BY timestamp DESC;
```

---

*Cập nhật khi thêm signal mới, thay đổi model, hoặc sửa flow.*
