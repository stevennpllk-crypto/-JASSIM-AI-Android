"""Owner-scoped, source-attributed knowledge storage for JASSIM AI.

SQLite uses FTS5 when available; PostgreSQL uses its built-in full-text search.
The store accepts an injected connection factory so chat data and knowledge can
share the same durable database in deployed environments.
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
SHARED_KNOWLEDGE_OWNER = "__jassim_shared_knowledge__"
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


class KnowledgeStore:
    def __init__(self, database_path: str | Path | None = None, *,
                 connection_factory=None, backend: str = "sqlite"):
        if connection_factory is None and database_path is None:
            raise ValueError("database_path_or_connection_factory_required")
        self.path = Path(database_path) if database_path is not None else None
        self.connection_factory = connection_factory
        self.backend = "postgresql" if backend == "postgresql" else "sqlite"
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fts_available = False
        self._initialize()

    def _connect(self):
        if self.connection_factory is not None:
            return self.connection_factory()
        db = sqlite3.connect(self.path, timeout=20)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _initialize(self):
        db = self._connect()
        try:
            if self.backend == "postgresql":
                db.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_documents (
                        id BIGSERIAL PRIMARY KEY,
                        owner_id TEXT NOT NULL,
                        source_key TEXT NOT NULL,
                        content_hash TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        language TEXT NOT NULL DEFAULT 'und',
                        source_url TEXT NOT NULL DEFAULT '',
                        license_name TEXT NOT NULL DEFAULT '',
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        UNIQUE(owner_id, source_key)
                    )
                """)
                db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_knowledge_owner_updated
                    ON knowledge_documents(owner_id, updated_at DESC)
                """)
                db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_knowledge_search
                    ON knowledge_documents USING GIN
                    (to_tsvector('simple', title || ' ' || content))
                """)
                db.commit()
                return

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
                fts_existed = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_fts'"
                ).fetchone() is not None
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
                if not fts_existed:
                    db.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES('rebuild')")
                self.fts_available = True
            except sqlite3.OperationalError:
                self.fts_available = False
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _validate_document(document: Mapping):
        if not isinstance(document, Mapping):
            raise ValueError("document_must_be_object")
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

    def _upsert_on_connection(self, db, item: dict) -> dict:
        existing = db.execute(
            "SELECT id,content_hash FROM knowledge_documents WHERE owner_id=? AND source_key=?",
            (item["owner_id"], item["source_key"]),
        ).fetchone()
        if existing and existing[1] == item["content_hash"]:
            return {"id": existing[0], "action": "unchanged"}
        if existing:
            db.execute("""
                UPDATE knowledge_documents
                SET content_hash=?,title=?,content=?,language=?,source_url=?,
                    license_name=?,metadata_json=?,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND owner_id=?
            """, (
                item["content_hash"], item["title"], item["content"],
                item["language"], item["source_url"], item["license_name"],
                item["metadata_json"], existing[0], item["owner_id"],
            ))
            return {"id": existing[0], "action": "updated"}
        insert_sql = """
            INSERT INTO knowledge_documents
            (owner_id,source_key,content_hash,title,content,language,
             source_url,license_name,metadata_json)
            VALUES(?,?,?,?,?,?,?,?,?)
        """
        values = tuple(item[k] for k in (
            "owner_id", "source_key", "content_hash", "title", "content",
            "language", "source_url", "license_name", "metadata_json"
        ))
        if self.backend == "postgresql":
            cur = db.execute(insert_sql + " RETURNING id", values)
            doc_id = cur.fetchone()[0]
        else:
            cur = db.execute(insert_sql, values)
            doc_id = cur.lastrowid
        return {"id": doc_id, "action": "added"}

    def upsert(self, document: Mapping) -> dict:
        item = self._validate_document(document)
        db = self._connect()
        try:
            result = self._upsert_on_connection(db, item)
            db.commit()
            return result
        finally:
            db.close()

    def ingest(self, documents: Iterable[Mapping], batch_size: int = 250) -> dict:
        """Stream documents in bounded transactions; never materialize the corpus."""
        from itertools import islice

        try:
            batch_size = max(1, min(int(batch_size), 1000))
        except (TypeError, ValueError):
            batch_size = 250
        counts = {"added": 0, "changed": 0, "unchanged": 0}
        iterator = iter(documents)
        while True:
            batch = list(islice(iterator, batch_size))
            if not batch:
                break
            prepared = [self._validate_document(document) for document in batch]
            db = self._connect()
            try:
                for item in prepared:
                    result = self._upsert_on_connection(db, item)
                    action = "changed" if result["action"] == "updated" else result["action"]
                    counts[action] += 1
                db.commit()
            finally:
                db.close()
        return counts

    def search(self, owner_id: str, query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
        owner_id = str(owner_id or "").strip()
        query = str(query or "").strip()
        if not owner_id or len(owner_id) > 200:
            raise ValueError("owner_id_required")
        if not query:
            return []
        if len(query) > MAX_QUERY_CHARS:
            raise ValueError("query_too_large")
        try:
            limit = max(1, min(int(limit), MAX_LIMIT))
        except (TypeError, ValueError):
            limit = DEFAULT_LIMIT
        tokens = _TOKEN_RE.findall(query)[:12]
        if not tokens:
            return []
        db = self._connect()
        try:
            if self.backend == "postgresql":
                rows = db.execute("""
                    SELECT id,title,content,language,source_url,license_name,
                           metadata_json,source_key,updated_at
                    FROM knowledge_documents
                    WHERE owner_id=?
                      AND to_tsvector('simple', title || ' ' || content)
                          @@ plainto_tsquery('simple', ?)
                    ORDER BY ts_rank(
                        to_tsvector('simple', title || ' ' || content),
                        plainto_tsquery('simple', ?)
                    ) DESC
                    LIMIT ?
                """, (owner_id, " ".join(tokens), " ".join(tokens), limit)).fetchall()
            elif self.fts_available:
                fts_query = " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens)
                try:
                    rows = db.execute("""
                        SELECT d.id,d.title,d.content,d.language,d.source_url,
                               d.license_name,d.metadata_json,d.source_key,d.updated_at
                        FROM knowledge_fts
                        JOIN knowledge_documents d ON d.id=knowledge_fts.rowid
                        WHERE knowledge_fts MATCH ? AND d.owner_id=?
                        ORDER BY bm25(knowledge_fts)
                        LIMIT ?
                    """, (fts_query, owner_id, limit)).fetchall()
                except sqlite3.OperationalError:
                    rows = self._like_search(db, owner_id, tokens, limit)
            else:
                rows = self._like_search(db, owner_id, tokens, limit)
            return [{
                "id": row[0], "title": row[1], "content": row[2],
                "language": row[3], "source_url": row[4],
                "license_name": row[5],
                "metadata": self._parse_metadata(row[6]),
                "source_key": row[7], "updated_at": str(row[8]),
            } for row in rows]
        finally:
            db.close()

    @staticmethod
    def _parse_metadata(raw):
        try:
            value = json.loads(raw or "{}")
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _like_search(db, owner_id, tokens, limit):
        clauses = " AND ".join("(LOWER(title || ' ' || content) LIKE ?)" for _ in tokens)
        params = [owner_id] + ["%" + token.lower() + "%" for token in tokens] + [limit]
        return db.execute(f"""
            SELECT id,title,content,language,source_url,license_name,
                   metadata_json,source_key,updated_at
            FROM knowledge_documents
            WHERE owner_id=? AND {clauses}
            ORDER BY updated_at DESC
            LIMIT ?
        """, tuple(params)).fetchall()

    def delete(self, owner_id: str, source_key: str) -> bool:
        owner_id = str(owner_id or "").strip()
        source_key = str(source_key or "").strip()
        if not owner_id or not source_key:
            return False
        db = self._connect()
        try:
            cursor = db.execute(
                "DELETE FROM knowledge_documents WHERE owner_id=? AND source_key=?",
                (owner_id, source_key),
            )
            db.commit()
            return cursor.rowcount > 0
        finally:
            db.close()

    def stats(self, owner_id: str) -> dict:
        owner_id = str(owner_id or "").strip()
        if not owner_id:
            raise ValueError("owner_id_required")
        db = self._connect()
        try:
            row = db.execute("""
                SELECT COUNT(*),COALESCE(SUM(LENGTH(content)),0)
                FROM knowledge_documents WHERE owner_id=?
            """, (owner_id,)).fetchone()
            return {"documents": int(row[0]), "characters": int(row[1])}
        finally:
            db.close()
