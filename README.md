# PomodoroTracking

A custom Activity Watcher + Pomodoro Timer designed specifically for Hyprland/Wayland.
Built entirely from scratch, bypassing legacy X11/Mac/Windows bloatware.

## Core Features
1. **Window Watcher (Hyprland Native):** Uses `hyprctl` to reliably capture active window data.
2. **AFK Watcher:** Tracks system idle time.
3. **Pomodoro Integration:** Links window tracking with focused Pomodoro sessions.
4. **ActivityWatch API:** Sends data directly to `aw-server` (localhost:5600).
