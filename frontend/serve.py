# frontend/serve.py
# Serves the dashboard HTML on http://localhost:3000
# Run this alongside FastAPI to access the dashboard

import http.server
import socketserver
import os
import webbrowser
from pathlib import Path

PORT = 3000
DASHBOARD_DIR = Path(__file__).parent

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        super().end_headers()

    def log_message(self, format, *args):
        # Suppress request logs to keep terminal clean
        pass

def serve_dashboard():
    port = PORT
    max_attempts = 10
    httpd = None
    
    # Allow immediate reuse of socket address
    socketserver.TCPServer.allow_reuse_address = True
    
    for attempt in range(max_attempts):
        try:
            httpd = socketserver.TCPServer(("", port), Handler)
            break
        except OSError as e:
            if attempt == max_attempts - 1:
                print(f"[ERROR] Failed to start dashboard server after {max_attempts} attempts: {e}")
                raise
            print(f"[WARN] Port {port} is blocked or in use. Trying port {port + 1}...")
            port += 1
            
    if httpd:
        with httpd:
            print(f"PostPilot Dashboard running at http://localhost:{port}/dashboard.html")
            print(f"   Press Ctrl+C to stop")
            # Auto open browser
            webbrowser.open(f"http://localhost:{port}/dashboard.html")
            httpd.serve_forever()

if __name__ == "__main__":
    serve_dashboard()
