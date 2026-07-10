import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")

def init_db():
    """Khởi tạo cấu trúc Database (nếu chưa có)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 1. Bảng lưu Lịch sử Cửa sổ (Window Logs)
    # Lưu dưới dạng JSON chuỗi (datastr) để dễ linh hoạt như AW gốc
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS window_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME NOT NULL,
            duration REAL NOT NULL DEFAULT 0,
            datastr TEXT NOT NULL,
            session_id INTEGER DEFAULT NULL
        )
    ''')

    # 2. Bảng lưu các phiên Pomodoro
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pomodoro_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time DATETIME NOT NULL,
            end_time DATETIME,
            target_minutes INTEGER NOT NULL,
            status TEXT NOT NULL, -- 'running', 'completed', 'failed'
            tags TEXT
        )
    ''')

    # 3. Bảng lưu lịch sử AFK (Away From Keyboard)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS afk_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time DATETIME NOT NULL,
            end_time DATETIME,
            duration REAL DEFAULT 0
        )
    ''')

    # 4. Bảng lưu context notes (ghi chú ngữ cảnh)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS context_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   DATETIME NOT NULL,
            note        TEXT NOT NULL,
            session_id  INTEGER DEFAULT NULL,
            source      TEXT DEFAULT 'cli',  -- 'cli' | 'obsidian' | 'auto_git'
            FOREIGN KEY (session_id) REFERENCES pomodoro_sessions(id)
        )
    ''')

    # 5. Bảng lưu lịch sử vi phạm (Violation Logs)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS violation_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  INTEGER NOT NULL,
            timestamp   DATETIME NOT NULL,
            app         TEXT,
            title       TEXT,
            action      TEXT NOT NULL, -- 'warn' | 'grace_start' | 'grace_cancel' | 'auto_stop'
            FOREIGN KEY (session_id) REFERENCES pomodoro_sessions(id)
        )
    ''')

    # 5. Đánh Chỉ mục (Index) - Vũ khí bí mật cho tốc độ query
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_window_time ON window_logs (timestamp)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_pomo_time ON pomodoro_sessions (start_time)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_afk_time ON afk_logs (start_time)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_viol_session ON violation_logs(session_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_context_time ON context_logs(timestamp)')

    conn.commit()
    conn.close()
    print(f"✅ Đã khởi tạo SQLite Database tại: {DB_PATH}")
    print("✅ Đã thiết lập Index cho các cột thời gian (Time-series optimization).")

if __name__ == "__main__":
    init_db()
