"""洛谷错题本 —— 桌面端入口（pywebview + SQLite + 离线 OCR）。"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import sys
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path

import webview
import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.lexers.special import TextLexer

from core import mobile as mobile_mod
from core import notes as notes_mod
from core import ocr as ocr_mod
from core import review as review_mod
from core.db import Database

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
UI_DIR = ROOT / "ui"

DATA_URL_RE = re.compile(r"^data:(?P<mime>image/[\w.+-]+);base64,(?P<data>.+)$", re.S)


def _decode_data_url(data_url: str) -> tuple[str, bytes]:
    match = DATA_URL_RE.match(data_url or "")
    if not match:
        raise ValueError("图片格式无法识别")
    raw = base64.b64decode(match.group("data"))
    return match.group("mime"), raw


class Api:
    """暴露给前端的接口，全部返回可 JSON 序列化的结构。"""

    def __init__(self, db: Database):
        self.db = db
        self._md = None
        self._mobile = None

    # ---------- 基础 ----------

    def bootstrap(self):
        with self.db.lock:
            return {
                "data_dir": self.db.data_dir,
                "stats": self.db.stats(),
                "due_count": self.db.scheduled_count()["due"],
            }

    def render_markdown(self, text: str) -> str:
        if not text:
            return ""
        if self._md is None:
            self._md = markdown.Markdown(
                extensions=["fenced_code", "codehilite", "tables", "sane_lists", "nl2br"],
                extension_configs={"codehilite": {"noclasses": False, "guess_lang": False}},
            )
        self._md.reset()
        return self._md.convert(text)

    def render_note(self, text: str) -> str:
        """错误点解析 / 收获知识点：先整理成 Markdown 再渲染。"""
        return self.render_markdown(notes_mod.beautify(text))

    def highlight_css(self) -> str:
        formatter = HtmlFormatter(style="default")
        # highlight_code 输出 .highlight，Markdown 代码块输出 .codehilite，两者都要着色
        css = formatter.get_style_defs(".codehilite") + "\n" + formatter.get_style_defs(".highlight")
        # Pygments 自带浅色背景，会把应用内的深色代码块刷成白底浅字，这里强制透明
        css += "\n.highlight, .codehilite { background: transparent; }\n"
        return css

    def highlight_code(self, code: str, language: str = "cpp") -> str:
        try:
            lexer = get_lexer_by_name((language or "cpp").lower())
        except Exception:
            lexer = TextLexer()
        return highlight(code or "", lexer, HtmlFormatter(style="default"))

    # ---------- 题目 ----------

    def list_problems(self, filters: dict | None = None):
        filters = filters or {}
        with self.db.lock:
            return self.db.list_problems(
                search=(filters.get("search") or "").strip(),
                status=filters.get("status") or "",
                sort=filters.get("sort") or "updated",
            )

    def get_problem(self, problem_id: int):
        with self.db.lock:
            return self.db.get_problem(int(problem_id))

    def save_problem(self, data: dict):
        with self.db.lock:
            problem_id = data.get("id")
            if problem_id:
                self.db.update_problem(int(problem_id), data)
                return {"id": int(problem_id)}
            return {"id": self.db.create_problem(data)}

    def delete_problem(self, problem_id: int):
        with self.db.lock:
            self.db.delete_problem(int(problem_id))
            return {"ok": True}

    # ---------- 时间线 ----------

    def add_timeline(self, problem_id: int, kind: str, title: str, content: str):
        with self.db.lock:
            entry_id = self.db.add_timeline(int(problem_id), kind, title, content)
            return {"id": entry_id}

    def update_timeline(self, entry_id: int, title: str, content: str):
        with self.db.lock:
            self.db.update_timeline(int(entry_id), title, content)
            return {"ok": True}

    def delete_timeline(self, entry_id: int):
        with self.db.lock:
            self.db.delete_timeline(int(entry_id))
            return {"ok": True}

    # ---------- 截图与 OCR ----------

    def ocr_image(self, data_url: str):
        try:
            _, raw = _decode_data_url(data_url)
            text = ocr_mod.recognize(raw)
            return {"ok": True, "text": text}
        except Exception as exc:  # OCR 失败不应中断使用
            traceback.print_exc()
            return {"ok": False, "error": f"识别失败：{exc}"}

    def save_image(self, problem_id: int, data_url: str, filename: str = "截图.png"):
        with self.db.lock:
            mime, raw = _decode_data_url(data_url)
            image_id = self.db.add_image(int(problem_id), filename, mime, raw)
            return {"id": image_id}

    def get_image(self, image_id: int):
        with self.db.lock:
            image = self.db.get_image(int(image_id))
        if not image:
            return ""
        encoded = base64.b64encode(image["data"]).decode("ascii")
        return f"data:{image['mime']};base64,{encoded}"

    def delete_image(self, image_id: int):
        with self.db.lock:
            self.db.delete_image(int(image_id))
            return {"ok": True}

    # ---------- 复习 ----------

    def due_list(self):
        with self.db.lock:
            items = self.db.due_problems()
            return {"items": items, "counts": self.db.scheduled_count()}

    def grade(self, problem_id: int, grade: str):
        with self.db.lock:
            current = self.db.get_review(int(problem_id))
            new_state = review_mod.schedule(current, grade)
            self.db.save_review(int(problem_id), **new_state)
            self.db.log_review(int(problem_id), review_mod.GRADES.get(grade, 4), new_state["interval"])
            return new_state

    def stats(self):
        with self.db.lock:
            return self.db.stats()

    # ---------- 其他 ----------

    def open_data_dir(self):
        os.startfile(self.db.data_dir)  # noqa: S606 - 本地目录
        return {"ok": True}

    def open_url(self, url: str):
        if url.startswith(("http://", "https://")):
            webbrowser.open(url)
        return {"ok": True}

    def start_mobile_server(self):
        """启动手机访问服务，返回局域网地址。"""
        if self._mobile is None:
            self._mobile = mobile_mod.MobileServer(self.db, self, UI_DIR)
        return self._mobile.start()

    def export_markdown(self):
        with self.db.lock:
            rows = self.db.all_for_export()
        lines: list[str] = [f"# 洛谷错题本 导出（{datetime.now():%Y-%m-%d %H:%M}）\n"]
        for p in rows:
            lines.append(f"## {p['pid']} {p['title']}\n".strip() + "\n")
            meta = [f"- 状态：{p['status']}"]
            if p["difficulty"]:
                meta.append(f"- 难度：{p['difficulty']}")
            if p["url"]:
                meta.append(f"- 链接：{p['url']}")
            lines.append("\n".join(meta) + "\n")
            if p["answer"]:
                lines.append(f"### 题目答案\n\n```{p['language']}\n{p['answer']}\n```\n")
            if p["my_answer"]:
                lines.append(f"### 我的答案\n\n```{p['language']}\n{p['my_answer']}\n```\n")
            if p["error_analysis"]:
                lines.append("### 错误点解析\n\n" + p["error_analysis"] + "\n")
            if p["takeaways"]:
                lines.append("### 收获知识点\n\n" + p["takeaways"] + "\n")
            if p["timeline"]:
                lines.append("### 记录\n")
                for item in p["timeline"]:
                    lines.append(f"- `{item['created_at']}` **{item['title'] or item['kind']}**：{item['content']}\n")
        out_dir = Path(self.db.data_dir) / "导出"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"错题本-{datetime.now():%Y%m%d-%H%M}.md"
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return {"path": str(out_path)}

    def export_mobile(self):
        """导出手机版只读数据：渲染好的 HTML、高亮样式与截图。"""
        with self.db.lock:
            rows = self.db.all_for_export()
            items = []
            for p in rows:
                detail = self.db.get_problem(p["id"]) or {}
                images = []
                for img in detail.get("images") or []:
                    blob = self.db.get_image(img["id"])
                    if not blob:
                        continue
                    encoded = base64.b64encode(blob["data"]).decode("ascii")
                    images.append({
                        "name": img["filename"],
                        "src": f"data:{blob['mime']};base64,{encoded}",
                    })
                answer = (p.get("answer") or "").strip()
                my_answer = (p.get("my_answer") or "").strip()
                items.append({
                    "id": p["id"],
                    "pid": p["pid"],
                    "title": p["title"],
                    "difficulty": p["difficulty"],
                    "status": p["status"],
                    "url": p["url"],
                    "updated_at": p.get("updated_at", ""),
                    "answer_html": self.highlight_code(p.get("answer") or "", p.get("language") or "cpp") if answer else "",
                    "my_answer_html": self.highlight_code(p.get("my_answer") or "", p.get("language") or "cpp") if my_answer else "",
                    "error_html": self.render_note(p.get("error_analysis") or ""),
                    "takeaway_html": self.render_note(p.get("takeaways") or ""),
                    "images": images,
                    "timeline": [
                        {
                            "kind": t["kind"],
                            "title": t["title"],
                            "content": html.escape(t["content"] or ""),
                            "created_at": t["created_at"],
                        }
                        for t in p.get("timeline") or []
                    ],
                })
            css = self.highlight_css()
        payload = {
            "version": 1,
            "exported_at": f"{datetime.now():%Y-%m-%d %H:%M}",
            "css": css,
            "items": items,
        }
        out_dir = Path(self.db.data_dir) / "导出"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"手机版-{datetime.now():%Y%m%d-%H%M}.json"
        body = json.dumps(payload, ensure_ascii=False)
        out_path.write_text(body, encoding="utf-8")
        return {"path": str(out_path), "count": len(items), "size": len(body.encode("utf-8"))}


def main():
    db = Database()
    api = Api(db)
    webview.create_window(
        "洛谷错题本",
        url=str(UI_DIR / "index.html"),
        js_api=api,
        width=1440,
        height=920,
        min_size=(1080, 700),
        background_color="#0f1720",
    )
    webview.start(debug=bool(os.environ.get("LUOGU_BOOK_DEBUG")), private_mode=False)


if __name__ == "__main__":
    sys.exit(main())
