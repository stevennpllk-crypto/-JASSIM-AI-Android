"""JASSIM AI knowledge store: source-attributed, user-scoped text retrieval.

This module is deliberately independent of the chat server so it can be tested
and migrated without changing the existing conversation database. It uses
SQLite FTS5 when available and a bounded LIKE fallback otherwise.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable, Mapping

MAX_DOCUMENT_CHARS = 30_000
MAX_QUERY_CHARS = 500
DEFAULT_LIMIT = 8
MAX_LIMIT = 20


class KnowledgeStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _initialize(self):
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    source_key TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'und',
                    source_url TEXT NOT NULL DEFAULT '',
                    license_name TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(owner_id, source_key)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_knowledge_owner_updated
                ON knowledge_documents(owner_id, updated_at DESC)
            """)
            try:
                db.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts
                    USING fts5(title, content, content='knowledge_documents',
                               content_rowid='id', tokenize='unicode61')
                """)
                db.execute("""
                    CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT
                    ON knowledge_documents BEGIN
                      INSERT INTO knowledge_fts(rowid,title,content)
                      VALUES(new.id,new.title,new.content);
                    END
                """)
                db.execute("""
                    CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE
                    ON knowledge_documents BEGIN
                      INSERT INTO knowledge_fts(knowledge_fts,rowid,title,content)
                      VALUES('delete',old.id,old.title,old.content);
                    END
                """)
                db.execute("""
                    CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE
                    ON knowledge_documents BEGIN
                      INSERT INTO knowledge_fts(knowledge_fts,rowid,title,content)
                      VALUES('delete',old.id,old.title,old.content);
                      INSERT INTO knowledge_fts(rowid,title,content)
                      VALUES(new.id,new.title,new.content);
                    END
                """)
                db.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES('rebuild')")
                self.fts_available = True
            except sqlite3.OperationalError:
                self.fts_available = False

    @staticmethod
    def _validate_document(document: Mapping):
        owner_id = str(document.get("owner_id", "")).strip()
        source_key = str(document.get("source_key", "")).strip()
        title = str(document.get("title", "")).strip()
        content = str(document.get("content", "")).strip()
        if not owner_id or len(owner_id) > 200:
            raise ValueError("owner_id_required")
        if not source_key or len(source_key) > 1000:
            raise ValueError("source_key_required")
        if not title:
            raise ValueError("title_required")
        if not content:
            raise ValueError("content_required")
        if len(content) > MAX_DOCUMENT_CHARS:
            raise ValueError("document_too_large")
        metadata = document.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("metadata_must_be_object")
        return {
            "owner_id": owner_id,
            "source_key": source_key,
            "title": title[:500],
            "content": content,
            "language": str(document.get("language", "und"))[:24],
            "source_url": str(document.get("source_url", ""))[:2000],
            "license_name": str(document.get("license_name", ""))[:200],
            "metadata_json": json.dumps(metadata, ensure_ascii=False),
            "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        }

    def upsert(self, document: Mapping) -> dict:
        item = self._validate_document(document)
        with self._connect() as db:
            existing = db.execute(
                "SELECT id,content_hash FROM knowledge_documents WHERE owner_id=? AND source_key=?",
                (item["owner_id"], item["source_key"]),
            ).fetchone()
            if existing and existing["content_hash"] == item["content_hash"]:
                return {"id": existing["id"], "changed": False}
            if existing:
                db.execute("""
                    UPDATE knowledge_documents
                    SET content_hash=?,title=?,content=?,language=?,source_url=?,
                        license_name=?,metadata_json=?,updated_at=CURRENT_TIMESTAMP
                    WHERE id=? AND owner_id=?
                """, (
                    item["content_hash"], item["title"], item["content"],
                    item["language"], item["source_url"], item["license_name"],
                    item["metadata_json"], existing["id"], item["owner_id"],
                ))
                return {"id": existing["id"], "changed": True}
            cur = db.execute("""
                INSERT INTO knowledge_documents
                (owner_id,source_key,content_hash,title,content,language,
                 source_url,license_name,metadata_json)
                VALUES(?,?,?,?,?,?,?,?,?)
            """, tuple(item[k] for k in (
                "owner_id","source_key","content_hash","title","content",
                "language","source_url","license_name","metadata_json"
            )))
            return {"id": cur.lastrowid, "changed": True}

    def ingest(self, documents: Iterable[Mapping]) -> dict:
        added = changed = unchanged = 0
        for document in documents:
            result = self.upsert(document)
            if not result["changed"]:
                unchanged += 1
            elif result["id"]:
                # A stable source key may already exist; upsert reports changed.
                with self._connect() as db:
                    row = db.execute(
                        "SELECT created_at=updated_at AS fresh FROM knowledge_documents WHERE id=?",
                        (result["id"],),
                    ).fetchone()
                if row and row["fresh"]:
                    added += 1
                else:
                    changed += 1
        return {"added": added, "changed": changed, "unchanged": unchanged}

    def search(self, owner_id: str, query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
        owner_id = str(owner_id).strip()
        query = str(query).strip()
        if not owner_id:
            raise ValueError("owner_id_required")
        if not query:
            return []
        if len(query) > MAX_QUERY_CHARS:
            raise ValueError("query_too_long")
        limit = max(1, min(int(limit), MAX_LIMIT))
        with self._connect() as db:
            rows = []
            if self.fts_available:
                # Quoting user terms prevents FTS operators from changing the query.
                terms = re.findall(r"[\w\u0600-\u06ff]+", query, flags=re.UNICODE)
                if terms:
                    match = " AND ".join('"' + term.replace('"', '""') + '"' for term in terms[:20])
                    try:
                        rows = db.execute("""
                            SELECT d.id,d.title,d.content,d.language,d.source_url,
                                   d.license_name,d.metadata_json,
                                   bm25(knowledge_fts) AS rank
                            FROM knowledge_fts f
                            JOIN knowledge_documents d ON d.id=f.rowid
                            WHERE knowledge_fts MATCH ? AND d.owner_id=?
                            ORDER BY rank LIMIT ?
                        """, (match, owner_id, limit)).fetchall()
                    except sqlite3.OperationalError:
                        rows = []
            if not rows:
                terms = [t for t in re.findall(r"[\w\u0600-\u06ff]+", query, flags=re.UNICODE) if len(t) > 1][:8]
                if not terms:
                    return []
                where = " AND ".join("(title LIKE ? OR content LIKE ?)" for _ in terms)
                params = []
                for term in terms:
                    pattern = "%" + term.replace("%", "\\%").replace("_", "\\_") + "%"
                    params.extend([pattern, pattern])
                rows = db.execute(f"""
                    SELECT id,title,content,language,source_url,license_name,metadata_json
                    FROM knowledge_documents
                    WHERE owner_id=? AND {where}
                    ORDER BY updated_at DESC LIMIT ?
                """, [owner_id, *params, limit]).fetchall()
            return [{
                "id": row["id"],
                "title": row["title"],
                "content": row["content"],
                "language": row["language"],
                "source_url": row["source_url"],
                "license_name": row["license_name"],
                "metadata": json.loads(row["metadata_json"] or "{}"),
            } for row in rows]

    def delete(self, owner_id: str, source_key: str) -> bool:
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM knowledge_documents WHERE owner_id=? AND source_key=?",
                (str(owner_id), str(source_key)),
            )
            return cur.rowcount > 0

    def stats(self, owner_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS documents, COALESCE(SUM(length(content)),0) AS characters
                FROM knowledge_documents WHERE owner_id=?
            """, (str(owner_id),)).fetchone()
            return {
                "documents": row["documents"],
                "characters": row["characters"],
                "search_backend": "sqlite-fts5" if self.fts_available else "sqlite-like",
            }
