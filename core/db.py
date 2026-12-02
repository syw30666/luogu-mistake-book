"""SQLite 数据层：题目、时间线、截图、复习记录。"""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS problems (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pid         TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    difficulty  TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',
    statement   TEXT NOT NULL DEFAULT '',
    my_code     TEXT NOT NULL DEFAULT '',
    language    TEXT NOT NULL DEFAULT 'cpp',
    status      TEXT NOT NULL DEFAULT 'WA',
    cause       TEXT NOT NULL DEFAULT '',
    solution    TEXT NOT NULL DEFAULT '',
    answer        TEXT NOT NULL DEFAULT '',
    my_answer     TEXT NOT NULL DEFAULT '',
    error_analysis TEXT NOT NULL DEFAULT '',
    takeaways     TEXT NOT NULL DEFAULT '',
    mastery     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS timeline (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL,
    kind       TEXT NOT NULL DEFAULT 'note',
    title      TEXT NOT NULL DEFAULT '',
    content    TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS images (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER,
    filename   TEXT NOT NULL DEFAULT '',
    mime       TEXT NOT NULL DEFAULT 'image/png',
    data       BLOB NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    problem_id  INTEGER PRIMARY KEY,
    ease        REAL NOT NULL DEFAULT 2.5,
    interval    INTEGER NOT NULL DEFAULT 0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    lapses      INTEGER NOT NULL DEFAULT 0,
    due_date    TEXT,
    last_review TEXT
);

CREATE TABLE IF NOT EXISTS review_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id  INTEGER NOT NULL,
    quality     INTEGER NOT NULL,
    interval    INTEGER NOT NULL DEFAULT 0,
    reviewed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_timeline_problem ON timeline(problem_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_images_problem ON images(problem_id);
CREATE INDEX IF NOT EXISTS idx_reviews_due ON reviews(due_date);
"""

TIMELINE_KINDS = ("attempt", "cause", "solution", "question", "note")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def default_data_dir() -> str:
    override = os.environ.get("LUOGU_BOOK_DATA")
    if override:
        return override
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "洛谷错题本数据")


class Database:
    def __init__(self, data_dir: str | None = None):
        self.data_dir = data_dir or default_data_dir()
        os.makedirs(self.data_dir, exist_ok=True)
        self.path = os.path.join(self.data_dir, "错题本.db")
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(problems)")}
        for name in ("answer", "my_answer", "error_analysis", "takeaways"):
            if name not in cols:
                self.conn.execute(
                    f"ALTER TABLE problems ADD COLUMN {name} TEXT NOT NULL DEFAULT ''"
                )

    # ---------- 内部工具 ----------

    def _rows(self, sql: str, args: Iterable[Any] = ()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, tuple(args)).fetchall()]

    def _one(self, sql: str, args: Iterable[Any] = ()) -> dict | None:
        row = self.conn.execute(sql, tuple(args)).fetchone()
        return dict(row) if row else None

    # ---------- 题目 ----------

    def list_problems(self, search: str = "", status: str = "",
                      sort: str = "updated") -> list[dict]:
        sql = "SELECT * FROM problems WHERE 1=1"
        args: list[Any] = []
        if search:
            sql += " AND (title LIKE ? OR pid LIKE ? OR error_analysis LIKE ? OR takeaways LIKE ? OR answer LIKE ? OR my_answer LIKE ?)"
            like = f"%{search}%"
            args += [like, like, like, like, like, like]
        if status:
            sql += " AND status = ?"
            args.append(status)
        if sort == "title":
            sql += " ORDER BY pid = '', pid, title"
        elif sort == "mastery":
            sql += " ORDER BY mastery ASC, updated_at DESC"
        else:
            sql += " ORDER BY updated_at DESC, id DESC"

        rows = self._rows(sql, args)
        reviews = {r["problem_id"]: r for r in self._rows("SELECT * FROM reviews")}
        for row in rows:
            row["review"] = reviews.get(row["id"])
        return rows

    def get_problem(self, problem_id: int) -> dict | None:
        row = self._one("SELECT * FROM problems WHERE id = ?", (problem_id,))
        if not row:
            return None
        row["timeline"] = self._rows(
            "SELECT * FROM timeline WHERE problem_id = ? ORDER BY id DESC", (problem_id,)
        )
        row["images"] = self._rows(
            "SELECT id, filename, mime, created_at FROM images WHERE problem_id = ? ORDER BY id", (problem_id,)
        )
        row["review"] = self._one("SELECT * FROM reviews WHERE problem_id = ?", (problem_id,))
        return row

    def create_problem(self, data: dict) -> int:
        ts = now()
        cur = self.conn.execute(
            """INSERT INTO problems (pid, title, difficulty, url, statement, my_code,
                                     language, status, cause, solution,
                                     answer, my_answer, error_analysis, takeaways,
                                     mastery, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data.get("pid", "").strip(),
                data.get("title", "").strip() or "未命名题目",
                data.get("difficulty", ""),
                data.get("url", "").strip(),
                data.get("statement", ""),
                data.get("my_code", ""),
                data.get("language", "cpp"),
                data.get("status", "WA"),
                data.get("cause", ""),
                data.get("solution", ""),
                data.get("answer", ""),
                data.get("my_answer", ""),
                data.get("error_analysis", ""),
                data.get("takeaways", ""),
                int(data.get("mastery", 0) or 0),
                ts,
                ts,
            ),
        )
        problem_id = cur.lastrowid
        self.conn.commit()
        return problem_id

    def update_problem(self, problem_id: int, data: dict) -> None:
        fields = ["pid", "title", "difficulty", "url", "statement", "my_code",
                  "language", "status", "cause", "solution",
                  "answer", "my_answer", "error_analysis", "takeaways", "mastery"]
        sets, args = [], []
        for f in fields:
            if f in data:
                sets.append(f"{f} = ?")
                args.append(int(data[f] or 0) if f == "mastery" else str(data[f]))
        sets.append("updated_at = ?")
        args.append(now())
        args.append(problem_id)
        self.conn.execute(f"UPDATE problems SET {', '.join(sets)} WHERE id = ?", args)
        self.conn.commit()

    def touch(self, problem_id: int) -> None:
        self.conn.execute("UPDATE problems SET updated_at = ? WHERE id = ?", (now(), problem_id))
        self.conn.commit()

    def delete_problem(self, problem_id: int) -> None:
        self.conn.execute("DELETE FROM timeline WHERE problem_id = ?", (problem_id,))
        self.conn.execute("DELETE FROM images WHERE problem_id = ?", (problem_id,))
        self.conn.execute("DELETE FROM reviews WHERE problem_id = ?", (problem_id,))
        self.conn.execute("DELETE FROM problems WHERE id = ?", (problem_id,))
        self.conn.commit()

    # ---------- 时间线 ----------

    def add_timeline(self, problem_id: int, kind: str, title: str, content: str) -> int:
        kind = kind if kind in TIMELINE_KINDS else "note"
        cur = self.conn.execute(
            "INSERT INTO timeline (problem_id, kind, title, content, created_at) VALUES (?,?,?,?,?)",
            (problem_id, kind, title, content, now()),
        )
        self.touch(problem_id)
        return cur.lastrowid

    def update_timeline(self, entry_id: int, title: str, content: str) -> None:
        self.conn.execute(
            "UPDATE timeline SET title = ?, content = ? WHERE id = ?", (title, content, entry_id)
        )
        self.conn.commit()

    def delete_timeline(self, entry_id: int) -> None:
        self.conn.execute("DELETE FROM timeline WHERE id = ?", (entry_id,))
        self.conn.commit()

    # ---------- 截图 ----------

    def add_image(self, problem_id: int | None, filename: str, mime: str, data: bytes) -> int:
        cur = self.conn.execute(
            "INSERT INTO images (problem_id, filename, mime, data, created_at) VALUES (?,?,?,?,?)",
            (problem_id, filename, mime, sqlite3.Binary(data), now()),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_image(self, image_id: int) -> dict | None:
        row = self.conn.execute("SELECT mime, data FROM images WHERE id = ?", (image_id,)).fetchone()
        if not row:
            return None
        return {"mime": row["mime"], "data": bytes(row["data"])}

    def delete_image(self, image_id: int) -> None:
        self.conn.execute("DELETE FROM images WHERE id = ?", (image_id,))
        self.conn.commit()

    # ---------- 复习 ----------

    def get_review(self, problem_id: int) -> dict | None:
        return self._one("SELECT * FROM reviews WHERE problem_id = ?", (problem_id,))

    def save_review(self, problem_id: int, ease: float, interval: int, repetitions: int,
                    lapses: int, due_date: str, last_review: str) -> None:
        self.conn.execute(
            """INSERT INTO reviews (problem_id, ease, interval, repetitions, lapses, due_date, last_review)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(problem_id) DO UPDATE SET
                 ease=excluded.ease, interval=excluded.interval, repetitions=excluded.repetitions,
                 lapses=excluded.lapses, due_date=excluded.due_date, last_review=excluded.last_review""",
            (problem_id, ease, interval, repetitions, lapses, due_date, last_review),
        )
        self.conn.commit()

    def log_review(self, problem_id: int, quality: int, interval: int) -> None:
        self.conn.execute(
            "INSERT INTO review_log (problem_id, quality, interval, reviewed_at) VALUES (?,?,?,?)",
            (problem_id, quality, interval, now()),
        )
        self.conn.commit()

    def due_problems(self, limit: int = 100) -> list[dict]:
        rows = self._rows(
            """SELECT p.*, r.due_date, r.interval, r.repetitions, r.ease, r.lapses
               FROM problems p JOIN reviews r ON r.problem_id = p.id
               WHERE r.due_date <= ? ORDER BY r.due_date ASC, r.interval ASC LIMIT ?""",
            (today(), limit),
        )
        return rows

    def scheduled_count(self) -> dict:
        row = self._one(
            """SELECT
                 SUM(CASE WHEN due_date <= ? THEN 1 ELSE 0 END) AS due,
                 SUM(CASE WHEN due_date >  ? THEN 1 ELSE 0 END) AS later,
                 COUNT(*) AS total
               FROM reviews""",
            (today(), today()),
        )
        return {k: int(v or 0) for k, v in (row or {}).items()}

    # ---------- 统计 ----------

    def stats(self) -> dict:
        total = self._one("SELECT COUNT(*) AS c FROM problems")["c"]
        by_status = self._rows(
            "SELECT status, COUNT(*) AS count FROM problems GROUP BY status ORDER BY count DESC"
        )
        by_difficulty = self._rows(
            "SELECT difficulty, COUNT(*) AS count FROM problems WHERE difficulty <> '' GROUP BY difficulty ORDER BY count DESC"
        )
        days = self._rows(
            """SELECT substr(reviewed_at, 1, 10) AS day, COUNT(*) AS count
               FROM review_log WHERE reviewed_at >= date('now', '-29 day')
               GROUP BY day ORDER BY day"""
        )
        got_right = self._one("SELECT COALESCE(SUM(quality >= 3), 0) AS c FROM review_log")["c"]
        reviews = self._one("SELECT COUNT(*) AS c FROM review_log")["c"]
        return {
            "total": total,
            "by_status": by_status,
            "by_difficulty": by_difficulty,
            "review_days": days,
            "review_total": reviews,
            "review_remembered": int(got_right),
            "scheduled": self.scheduled_count(),
            "data_dir": self.data_dir,
        }

    def all_for_export(self) -> list[dict]:
        rows = self._rows("SELECT * FROM problems ORDER BY pid = '', pid, title")
        for row in rows:
            row["timeline"] = self._rows(
                "SELECT kind, title, content, created_at FROM timeline WHERE problem_id = ? ORDER BY id",
                (row["id"],),
            )
        return rows
