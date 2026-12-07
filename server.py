"""Small local web server for the quit-smoking timer and its message board."""

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
MESSAGES_FILE = ROOT / "messages.json"
MAX_BODY_SIZE = 8_192
messages_lock = Lock()


def read_messages():
    try:
        content = json.loads(MESSAGES_FILE.read_text(encoding="utf-8"))
        return content if isinstance(content, list) else []
    except (OSError, json.JSONDecodeError):
        return []


class SiteHandler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/messages":
            with messages_lock:
                return self.send_json(200, read_messages())

        page = {"/": "index.html", "/show": "show.html", "/show/": "show.html"}.get(path)
        if page:
            content = (ROOT / page).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        self.send_error(404, "Not found")

    def do_POST(self):
        if urlparse(self.path).path != "/api/messages":
            return self.send_error(404, "Not found")

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_json(400, {"error": "تعذر قراءة الطلب."})
        if length <= 0 or length > MAX_BODY_SIZE:
            return self.send_json(413, {"error": "حجم الرسالة غير صالح."})

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            name = " ".join(str(payload.get("name", "")).split())[:60]
            message = str(payload.get("message", "")).strip()
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            return self.send_json(400, {"error": "صيغة الرسالة غير صالحة."})

        if not message:
            return self.send_json(400, {"error": "اكتب رسالة قبل الإرسال."})
        if len(message) > 500:
            return self.send_json(400, {"error": "يجب ألا تتجاوز الرسالة 500 حرف."})

        item = {
            "name": name,
            "message": message,
            "createdAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with messages_lock:
            messages = read_messages()
            messages.insert(0, item)
            try:
                MESSAGES_FILE.write_text(
                    json.dumps(messages, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            except OSError:
                return self.send_json(500, {"error": "تعذر حفظ الرسالة في messages.json."})
        self.send_json(201, {"ok": True})

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


if __name__ == "__main__":
    address = ("127.0.0.1", 8000)
    print(f"Serving at http://{address[0]}:{address[1]}")
    ThreadingHTTPServer(address, SiteHandler).serve_forever()
