"""手机端只读访问服务：在同一局域网内用浏览器或安卓 App 查看错题。"""

from __future__ import annotations

import html
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def lan_ip() -> str:
    """获取本机在局域网中的 IPv4 地址。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


class _Handler(BaseHTTPRequestHandler):
    server_version = "LuoguBookMobile/1.0"

    def log_message(self, fmt, *args):  # 静默日志，避免刷屏
        pass

    def do_GET(self):
        self.server.app.handle(self)  # type: ignore[attr-defined]

    # 只读服务，其余方法一律 405
    def do_POST(self):
        self.send_error(405)


class _Server(ThreadingHTTPServer):
    daemon_threads = True


class MobileServer:
    """把错题数据以 HTTP 形式暴露给同局域网的手机。"""

    def __init__(self, db, api, ui_dir: Path):
        self.db = db
        self.api = api
        self.ui_dir = Path(ui_dir)
        self.httpd = None
        self.port = None
        self._render_lock = threading.Lock()

    # ---------- 生命周期 ----------

    def start(self) -> dict:
        if self.httpd is not None:
            return self.info()
        for port in (8765, 8766, 8767, 0):
            try:
                httpd = _Server(("0.0.0.0", port), _Handler)
                break
            except OSError:
                continue
        else:
            raise RuntimeError("找不到可用端口")
        httpd.app = self  # type: ignore[attr-defined]
        self.httpd = httpd
        self.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return self.info()

    def info(self) -> dict:
        return {"url": f"http://{lan_ip()}:{self.port}/", "port": self.port}

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    # ---------- 路由 ----------

    def handle(self, req: _Handler) -> None:
        parsed = urlparse(req.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                self._send_file(req, self.ui_dir / "mobile.html", "text/html; charset=utf-8")
            elif path == "/api/list":
                self._send_json(req, self._list_payload())
            elif path == "/api/detail":
                problem_id = int((query.get("id") or ["0"])[0])
                payload = self._detail_payload(problem_id)
                if payload is None:
                    req.send_error(404, "题目不存在")
                else:
                    self._send_json(req, payload)
            elif path == "/api/css":
                with self._render_lock:
                    css = self.api.highlight_css()
                self._send_bytes(req, css.encode("utf-8"), "text/css; charset=utf-8")
            elif path == "/api/image":
                image_id = int((query.get("id") or ["0"])[0])
                with self.db.lock:
                    image = self.db.get_image(image_id)
                if not image:
                    req.send_error(404, "图片不存在")
                else:
                    self._send_bytes(req, image["data"], image["mime"])
            else:
                req.send_error(404)
        except (ValueError, KeyError):
            req.send_error(400)
        except Exception:
            req.send_error(500)

    # ---------- 数据 ----------

    def _list_payload(self) -> dict:
        with self.db.lock:
            rows = self.db.list_problems()
        items = [
            {
                "id": r["id"],
                "pid": r["pid"],
                "title": r["title"],
                "difficulty": r["difficulty"],
                "status": r["status"],
                "updated_at": r.get("updated_at", ""),
                "has_error": bool((r.get("error_analysis") or "").strip()),
            }
            for r in rows
        ]
        return {"count": len(items), "items": items}

    def _detail_payload(self, problem_id: int) -> dict | None:
        with self.db.lock:
            p = self.db.get_problem(problem_id)
        if not p:
            return None
        with self._render_lock:
            answer_html = self.api.highlight_code(p.get("answer") or "", p.get("language") or "cpp")
            my_answer_html = self.api.highlight_code(p.get("my_answer") or "", p.get("language") or "cpp")
            error_html = self.api.render_note(p.get("error_analysis") or "")
            takeaway_html = self.api.render_note(p.get("takeaways") or "")
        return {
            "id": p["id"],
            "pid": p["pid"],
            "title": p["title"],
            "difficulty": p["difficulty"],
            "status": p["status"],
            "url": p["url"],
            "answer": p.get("answer") or "",
            "my_answer": p.get("my_answer") or "",
            "answer_html": answer_html if (p.get("answer") or "").strip() else "",
            "my_answer_html": my_answer_html if (p.get("my_answer") or "").strip() else "",
            "error_text": p.get("error_analysis") or "",
            "takeaway_text": p.get("takeaways") or "",
            "error_html": error_html,
            "takeaway_html": takeaway_html,
            "updated_at": p.get("updated_at", ""),
            "images": [
                {"id": img["id"], "filename": img["filename"]}
                for img in p.get("images") or []
            ],
            "timeline": [
                {
                    "kind": t["kind"],
                    "title": t["title"],
                    "content": html.escape(t["content"] or ""),
                    "created_at": t["created_at"],
                }
                for t in p.get("timeline") or []
            ],
        }

    # ---------- 响应 ----------

    def _send_json(self, req: _Handler, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(req, body, "application/json; charset=utf-8")

    def _send_file(self, req: _Handler, path: Path, content_type: str) -> None:
        if not path.is_file():
            req.send_error(404, "页面不存在")
            return
        self._send_bytes(req, path.read_bytes(), content_type)

    def _send_bytes(self, req: _Handler, body: bytes, content_type: str) -> None:
        req.send_response(200)
        req.send_header("Content-Type", content_type)
        req.send_header("Content-Length", str(len(body)))
        req.send_header("Cache-Control", "no-store")
        req.end_headers()
        req.wfile.write(body)
