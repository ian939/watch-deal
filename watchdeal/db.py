"""매물 저장소 (SQLite). 한 매물 = (source, source_id) 한 줄. 다시 보면 last_seen 과 가격·상태만 갱신한다."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "watch.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  source TEXT NOT NULL,          -- daangn / bunjang / cafe
  source_id TEXT NOT NULL,
  url TEXT,
  title TEXT,
  body TEXT,
  price INTEGER,                 -- 원
  status TEXT,                   -- selling / reserved / sold
  created_at TEXT,               -- 등록일 (ISO, UTC)
  updated_at TEXT,               -- 끌올·수정 시각
  region TEXT,
  lat REAL, lon REAL,
  seller_id TEXT,
  seller_reviews INTEGER,
  seller_sales INTEGER,
  image TEXT,
  query TEXT,                    -- 처음 걸린 검색어
  brand TEXT,                    -- 검색어의 브랜드
  first_seen TEXT, last_seen TEXT,
  raw TEXT,
  PRIMARY KEY (source, source_id)
);
CREATE TABLE IF NOT EXISTS price_history (
  source TEXT, source_id TEXT, seen_at TEXT, price INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  started_at TEXT, source TEXT, query TEXT, found INTEGER, new INTEGER, note TEXT
);
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def upsert(con, item):
    """item: dict (listings 열 이름). 새 매물이면 True."""
    t = now()
    cur = con.execute("SELECT price, status, body FROM listings WHERE source=? AND source_id=?",
                      (item["source"], item["source_id"]))
    old = cur.fetchone()
    raw = item.get("raw")
    if raw is not None and not isinstance(raw, str):
        item["raw"] = json.dumps(raw, ensure_ascii=False)
    if old is None:
        item = {**item, "first_seen": t, "last_seen": t}
        cols = ",".join(item.keys())
        con.execute(f"INSERT INTO listings ({cols}) VALUES ({','.join('?' * len(item))})", list(item.values()))
        con.execute("INSERT INTO price_history VALUES (?,?,?,?,?)",
                    (item["source"], item["source_id"], t, item.get("price"), item.get("status")))
        return True
    upd = {k: v for k, v in item.items() if k not in ("source", "source_id", "query", "brand") and v is not None}
    upd["last_seen"] = t
    con.execute(f"UPDATE listings SET {','.join(k + '=?' for k in upd)} WHERE source=? AND source_id=?",
                list(upd.values()) + [item["source"], item["source_id"]])
    if old["price"] != item.get("price") or old["status"] != item.get("status"):
        con.execute("INSERT INTO price_history VALUES (?,?,?,?,?)",
                    (item["source"], item["source_id"], t, item.get("price"), item.get("status")))
    return False


def log_run(con, source, query, found, new, note=""):
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", (now(), source, query, found, new, note))
    con.commit()
