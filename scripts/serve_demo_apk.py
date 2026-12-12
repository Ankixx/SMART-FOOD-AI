"""Serve only the current debug APK; never expose the project directory."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil

APK = Path(__file__).resolve().parents[1] / 'mobile/build/app/outputs/flutter-apk/app-debug.apk'

class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        if self.path != '/smartfood-ai-debug.apk' or not APK.is_file():
            self.send_error(404)
            return False
        self.send_response(200)
        self.send_header('Content-Type', 'application/vnd.android.package-archive')
        self.send_header('Content-Length', str(APK.stat().st_size))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        return True

    def do_GET(self):
        if self.do_HEAD():
            try:
                with APK.open('rb') as source:
                    shutil.copyfileobj(source, self.wfile)
            except (ConnectionResetError, BrokenPipeError):
                pass

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args()
    ThreadingHTTPServer((args.host, 8085), Handler).serve_forever()
