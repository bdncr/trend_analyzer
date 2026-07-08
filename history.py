"""Мэдээний түүх, watchlist, сонордуулгын лог, embedding-ийг SQLite-д хадгална."""
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "trends.db"


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.execute("""
        CREATE TABLE IF NOT EXISTS articles(
            key        TEXT PRIMARY KEY,   -- link (байхгүй бол гарчиг)
            title      TEXT NOT NULL,
            link       TEXT,
            source     TEXT,
            published  TEXT,
            first_seen REAL NOT NULL       -- unix timestamp, анх татагдсан үе
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS watchlist(
            keyword       TEXT PRIMARY KEY,  -- хянах түлхүүр үг (жижиг үсгээр)
            threshold_pct REAL NOT NULL,     -- өсөлт энэ %-иас давбал сонордуулна
            created       REAL NOT NULL
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS alerts_log(
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword    TEXT NOT NULL,
            growth_pct REAL,
            message    TEXT,
            sent_via   TEXT,                 -- "telegram,email" эсвэл "none"
            ts         REAL NOT NULL
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS embeddings(
            key    TEXT PRIMARY KEY,         -- articles.key-тэй ижил
            vector BLOB NOT NULL,            -- float32 массив
            dim    INTEGER NOT NULL
        )""")
    return c


# ---------------- Мэдээ ----------------

def save_articles(articles: list[dict]) -> int:
    """Шинэ мэдээг хадгална (давхардсаныг алгасна). Шинээр нэмэгдсэн тоог буцаана."""
    c = _conn()
    now = time.time()
    added = 0
    for a in articles:
        key = a.get("link") or a["title"]
        cur = c.execute(
            "INSERT OR IGNORE INTO articles(key, title, link, source, published, first_seen) "
            "VALUES(?,?,?,?,?,?)",
            (key, a["title"], a.get("link", ""), a.get("source", ""), a.get("published", ""), now),
        )
        added += cur.rowcount
    c.commit()
    c.close()
    return added


def get_articles(hours_from: float, hours_to: float = 0) -> list[dict]:
    """first_seen нь [одоо - hours_from, одоо - hours_to] хооронд байгаа мэдээнүүд."""
    c = _conn()
    now = time.time()
    rows = c.execute(
        "SELECT title, link, source, published FROM articles "
        "WHERE first_seen >= ? AND first_seen <= ?",
        (now - hours_from * 3600, now - hours_to * 3600),
    ).fetchall()
    c.close()
    return [{"title": r[0], "link": r[1], "source": r[2], "published": r[3]} for r in rows]


def get_all_articles(limit: int = 5000) -> list[dict]:
    """Бүх түүхэн мэдээ (семантик хайлт, экспортод). Хамгийн шинэ нь эхэндээ."""
    c = _conn()
    rows = c.execute(
        "SELECT key, title, link, source, published, first_seen FROM articles "
        "ORDER BY first_seen DESC LIMIT ?", (limit,),
    ).fetchall()
    c.close()
    return [{"key": r[0], "title": r[1], "link": r[2], "source": r[3],
             "published": r[4], "first_seen": r[5]} for r in rows]


def history_span_days() -> float:
    """Хамгийн эртний мэдээнээс хойшхи хоногийн тоо (баазын түүх хэр урттайг харуулна)."""
    c = _conn()
    row = c.execute("SELECT MIN(first_seen) FROM articles").fetchone()
    c.close()
    if not row or row[0] is None:
        return 0.0
    return (time.time() - row[0]) / 86400


def daily_keyword_counts(keyword: str, days: int = 30) -> list[dict]:
    """Түлхүүр үг гарчигт орсон мэдээний тоог өдрөөр бүлэглэнэ (таамаглалын оролт).

    Буцаана: [{"date": "YYYY-MM-DD", "count": n}], хоосон өдрүүд 0-ээр дүүргэгдэнэ.
    """
    c = _conn()
    now = time.time()
    rows = c.execute(
        "SELECT date(first_seen, 'unixepoch', 'localtime') d, COUNT(*) "
        "FROM articles WHERE first_seen >= ? AND lower(title) LIKE ? GROUP BY d",
        (now - days * 86400, f"%{keyword.lower()}%"),
    ).fetchall()
    c.close()
    counts = {r[0]: r[1] for r in rows}
    out = []
    for i in range(days - 1, -1, -1):
        day = time.strftime("%Y-%m-%d", time.localtime(now - i * 86400))
        out.append({"date": day, "count": counts.get(day, 0)})
    return out


def daily_total_counts(days: int = 30) -> list[dict]:
    """Нийт мэдээний урсгалыг өдрөөр (нормчлол, KPI-д ашиглана)."""
    c = _conn()
    now = time.time()
    rows = c.execute(
        "SELECT date(first_seen, 'unixepoch', 'localtime') d, COUNT(*) "
        "FROM articles WHERE first_seen >= ? GROUP BY d",
        (now - days * 86400,),
    ).fetchall()
    c.close()
    counts = {r[0]: r[1] for r in rows}
    out = []
    for i in range(days - 1, -1, -1):
        day = time.strftime("%Y-%m-%d", time.localtime(now - i * 86400))
        out.append({"date": day, "count": counts.get(day, 0)})
    return out


# ---------------- Watchlist (сонордуулгын жагсаалт) ----------------

def watchlist_all() -> list[dict]:
    c = _conn()
    rows = c.execute("SELECT keyword, threshold_pct, created FROM watchlist ORDER BY created").fetchall()
    c.close()
    return [{"keyword": r[0], "threshold_pct": r[1], "created": r[2]} for r in rows]


def watchlist_add(keyword: str, threshold_pct: float) -> None:
    c = _conn()
    c.execute("INSERT OR REPLACE INTO watchlist(keyword, threshold_pct, created) VALUES(?,?,?)",
              (keyword.strip().lower(), threshold_pct, time.time()))
    c.commit()
    c.close()


def watchlist_remove(keyword: str) -> None:
    c = _conn()
    c.execute("DELETE FROM watchlist WHERE keyword = ?", (keyword.strip().lower(),))
    c.commit()
    c.close()


# ---------------- Сонордуулгын лог ----------------

def alert_log_add(keyword: str, growth_pct: float, message: str, sent_via: str) -> None:
    c = _conn()
    c.execute("INSERT INTO alerts_log(keyword, growth_pct, message, sent_via, ts) VALUES(?,?,?,?,?)",
              (keyword, growth_pct, message, sent_via, time.time()))
    c.commit()
    c.close()


def alert_log_recent(limit: int = 50) -> list[dict]:
    c = _conn()
    rows = c.execute(
        "SELECT keyword, growth_pct, message, sent_via, ts FROM alerts_log "
        "ORDER BY ts DESC LIMIT ?", (limit,),
    ).fetchall()
    c.close()
    return [{"keyword": r[0], "growth_pct": r[1], "message": r[2], "sent_via": r[3], "ts": r[4]}
            for r in rows]


def last_alert_time(keyword: str) -> float:
    """Тухайн үгээр хамгийн сүүлд сонордуулга явуулсан хугацаа (cooldown-д)."""
    c = _conn()
    row = c.execute("SELECT MAX(ts) FROM alerts_log WHERE keyword = ?", (keyword,)).fetchone()
    c.close()
    return row[0] or 0.0


# ---------------- Embedding (семантик хайлт) ----------------

def embeddings_missing_keys(limit: int = 500) -> list[dict]:
    """Embedding хийгдээгүй мэдээнүүд (background индексжүүлэлтэд)."""
    c = _conn()
    rows = c.execute(
        "SELECT a.key, a.title FROM articles a LEFT JOIN embeddings e ON a.key = e.key "
        "WHERE e.key IS NULL ORDER BY a.first_seen DESC LIMIT ?", (limit,),
    ).fetchall()
    c.close()
    return [{"key": r[0], "title": r[1]} for r in rows]


def embeddings_save(items: list[tuple[str, bytes, int]]) -> None:
    """items: [(key, vector_bytes, dim)]"""
    c = _conn()
    c.executemany("INSERT OR REPLACE INTO embeddings(key, vector, dim) VALUES(?,?,?)", items)
    c.commit()
    c.close()


def embeddings_all() -> list[tuple[str, bytes]]:
    c = _conn()
    rows = c.execute("SELECT key, vector FROM embeddings").fetchall()
    c.close()
    return rows


def embeddings_count() -> int:
    c = _conn()
    n = c.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
    c.close()
    return n


def articles_by_keys(keys: list[str]) -> list[dict]:
    """Семантик хайлтын үр дүнг мэдээний мэдээлэлтэй холбоно."""
    if not keys:
        return []
    c = _conn()
    q = ",".join("?" * len(keys))
    rows = c.execute(
        f"SELECT key, title, link, source, published, first_seen FROM articles WHERE key IN ({q})",
        keys,
    ).fetchall()
    c.close()
    by_key = {r[0]: {"key": r[0], "title": r[1], "link": r[2], "source": r[3],
                     "published": r[4], "first_seen": r[5]} for r in rows}
    return [by_key[k] for k in keys if k in by_key]
