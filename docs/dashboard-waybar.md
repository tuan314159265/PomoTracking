# Dashboard & Waybar Module

> Đọc file này khi sửa frontend dashboard hoặc làm Waybar module.

---

## 1. Dashboard Overview

`dashboard.html` + `assets/style.css` + `assets/app.js` (~750 lines vanilla JS).

**Layout:** Sidebar rail (6 tabs) + top bar (range picker, auto-refresh toggle) + content area.

### Tabs

| Tab | Nội dung | Công nghệ |
|---|---|---|
| Timeline | Gantt chart grouped by app, scroll+zoom | vis-timeline (CDN) |
| Days | Heatmap: trục dọc T2→CN, ngang 0h→23h, màu đậm nhạt = intensity | Canvas tự vẽ |
| Analysis | Donut charts (app+browser), app table, flow states, hourly bar | Chart.js 4.4 (CDN) |
| Week/Month | Daily trend line + top apps period | Chart.js |
| Pomodoro | Floating card, clock ring 140px, collapsible history, settings ẩn/hiện | Canvas tự vẽ |
| Settings | AFK history, notes, categories, tracker stats | — |

### Stat row

3 cards: Active time (total + AFK + app count), Activity (switch count + rate + productivity), Top app.

Nguồn dữ liệu đồng nhất: stat cards + charts cùng dùng `/api/summary`.

### Auto-refresh

- `tickClock()` (1s interval) — poll `/api/pomo/status`, theo dõi state transition (idle↔running↔break), gọi `fl()` khi chuyển trạng thái + mỗi 5s khi đang active
- Auto-refresh toggle (`ta()`): `setInterval(fl, 30000)` — user bật/tắt

---

## 2. API Endpoints (port 5601)

| Endpoint | Trả về |
|---|---|
| `/api/events?range=today\|week\|month\|all` | window_logs + afk_logs merged |
| `/api/summary?range=...&top=N` | total_seconds, switch_count, top_apps, top_websites |
| `/api/analysis?range=...` | categories %, switch_rate, flow_states, hourly |
| `/api/pomo/status` | session + break info (mode: idle/running/break) |
| `/api/pomo/start?minutes=N` | Start session |
| `/api/pomo/stop` | Stop session |
| `/api/pomo/log` | Session history (last 20) |
| `/api/pomo/notes` + `/api/pomo/note?text=...` | Context notes CRUD |
| `/api/afk` + `/api/afk/status` | AFK logs + trạng thái live |
| `/api/pomo/categories` | categories.json config |

---

## 3. Waybar Module

```json
"custom/pomodoro": {
    "exec": "python ~/.config/waybar/modules/waybar_module.py",
    "interval": 5,
    "return-type": "json",
    "on-click": "pomo status"
}
```

`waybar_module.py` query `http://localhost:5601/api/pomo/status` → output:

```json
{
  "text": "18:42",
  "tooltip": "Focus: coding,rust | Vi phạm: 0 | Mood: focused",
  "class": "active"
}
```

---

*Cập nhật khi thêm tab mới, sửa API endpoints, hoặc thay đổi frontend framework.*
