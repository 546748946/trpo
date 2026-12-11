import json
import os
import re
import sqlite3
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DATABASE = os.environ.get("ARTICLES_DB", ROOT / "articles.db")
ARTICLE_PAGE = re.compile(r"/articles/([0-9]{1,18})/edit")
ARTICLE_API = re.compile(r"/api/articles/([0-9]{1,18})")


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        if connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 0:
            connection.executemany("INSERT INTO articles (title, content) VALUES (?, ?)", [
                ("Что читать в выходные",
                 "Для неспешного утра подойдёт сборник рассказов. Начните с одного короткого текста за завтраком и оставьте остальные на вечер."),
                ("Как вести заметки",
                 "Начните с простой привычки: записывайте одну мысль в день. Через неделю перечитайте записи и отметьте идеи, к которым хочется вернуться."),
                ("Небольшая прогулка по городу",
                 "Иногда достаточно свернуть с привычного маршрута, чтобы заметить новый двор, тихий сквер или книжный магазин. В этот раз я пошёл пешком от набережной до старого вокзала."),
            ])


class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, content_type, data):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, data):
        self.send_data(status, "application/json; charset=utf-8",
                       json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def send_static(self, filename, content_type):
        self.send_data(200, f"{content_type}; charset=utf-8",
                       (ROOT / "static" / filename).read_bytes())

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/articles")
            self.end_headers()
        elif path in ("/articles", "/articles/create") or ARTICLE_PAGE.fullmatch(path):
            self.send_static("index.html", "text/html")
        elif path == "/style.css":
            self.send_static("style.css", "text/css")
        elif path == "/articles.js":
            self.send_static("articles.js", "text/javascript")
        elif path == "/api/articles":
            with database() as connection:
                rows = connection.execute("SELECT * FROM articles ORDER BY id DESC").fetchall()
            self.send_json(200, [dict(row) for row in rows])
        elif match := ARTICLE_API.fullmatch(path):
            with database() as connection:
                row = connection.execute("SELECT * FROM articles WHERE id = ?",
                                         (int(match[1]),)).fetchone()
            if row:
                self.send_json(200, dict(row))
            else:
                self.send_json(404, {"error": "Статья не найдена."})
        elif path.startswith("/api/"):
            self.send_json(404, {"error": "Маршрут не найден."})
        else:
            self.send_error(404)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api/articles":
            self.save_article()
        else:
            self.send_json(404, {"error": "Маршрут не найден."})

    def do_PUT(self):
        match = ARTICLE_API.fullmatch(urlsplit(self.path).path)
        if match:
            self.save_article(int(match[1]))
        else:
            self.send_json(404, {"error": "Маршрут не найден."})

    def save_article(self, article_id=None):
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Ожидается Content-Type: application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length > 128_000:
            self.send_json(413, {"error": "Слишком большой запрос."})
            return
        try:
            data = json.loads(self.rfile.read(max(0, length)).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            title, content = data.get("title"), data.get("content")
            if not isinstance(title, str) or not isinstance(content, str):
                raise ValueError
            title, content = title.strip(), content.strip()
            title.encode("utf-8")
            content.encode("utf-8")
        except ValueError:
            self.send_json(400, {"error": "Укажите заголовок и текст статьи в JSON."})
            return
        if not (1 <= len(title) <= 120 and 1 <= len(content) <= 10_000):
            self.send_json(400, {"error": "Заголовок должен содержать от 1 до 120 символов, текст — от 1 до 10 000."})
            return

        with database() as connection:
            if article_id is None:
                cursor = connection.execute("INSERT INTO articles (title, content) VALUES (?, ?)",
                                            (title, content))
                row = connection.execute("SELECT * FROM articles WHERE id = ?",
                                         (cursor.lastrowid,)).fetchone()
            else:
                cursor = connection.execute("""
                    UPDATE articles SET title = ?, content = ?, updated_at = datetime('now')
                    WHERE id = ?
                """, (title, content, article_id))
                row = connection.execute("SELECT * FROM articles WHERE id = ?",
                                         (article_id,)).fetchone() if cursor.rowcount else None
        if row is None:
            self.send_json(404, {"error": "Статья не найдена."})
        else:
            self.send_json(201 if article_id is None else 200, dict(row))


if __name__ == "__main__":
    initialize()
    port = int(os.environ.get("PORT", "3000"))
    address = os.environ.get("HOST", "127.0.0.1")
    with ThreadingHTTPServer((address, port), Handler) as server:
        print(f"Сайт запущен на {address}:{port}", flush=True)
        server.serve_forever()
