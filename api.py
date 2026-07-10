#!/usr/bin/env python3
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import sqlite3
import os
import urllib.parse
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")

class SimpleAPI(BaseHTTPRequestHandler):
    def _set_headers(self):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        # Bật CORS để cho phép file dashboard.html (chạy dưới dạng file://) đọc được
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()

    def do_GET(self):
        # Router đơn giản
        parsed_path = urllib.parse.urlparse(self.path)
        
        if parsed_path.path == '/api/events':
            self._set_headers()
            
            # Lấy các tham số (ví dụ: lấy dữ liệu 24h qua)
            now = datetime.utcnow()
            yesterday = now - timedelta(days=1)
            
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Lấy data
            cursor.execute(
                "SELECT datastr, duration, timestamp FROM window_logs WHERE timestamp >= ?",
                (yesterday.isoformat(),)
            )
            rows = cursor.fetchall()
            
            # Xào nấu dữ liệu cho giống format của AW để file HTML cũ không bị lỗi
            events = []
            for row in rows:
                try:
                    data_obj = json.loads(row['datastr'])
                    events.append({
                        "timestamp": row['timestamp'],
                        "duration": row['duration'],
                        "data": data_obj
                    })
                except:
                    pass
                    
            conn.close()
            self.wfile.write(json.dumps(events).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error": "Not found"}')

def run_server(port=5601):
    server_address = ('', port)
    httpd = HTTPServer(server_address, SimpleAPI)
    print(f"🌐 Mini API Server đang chạy tại http://localhost:{port}/api/events")
    httpd.serve_forever()

if __name__ == '__main__':
    run_server()
