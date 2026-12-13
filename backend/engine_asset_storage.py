"""Account-scoped binary storage for Unity GLB assets.

Objects are stored in the configured shared database (PostgreSQL in cloud
deployments); no user-supplied filesystem paths or remote URLs are accessed.
"""
import hashlib
import hmac
import re
from datetime import datetime, timezone

MAX_ASSET_BYTES = 100 * 1024 * 1024
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class AssetStorageError(ValueError):
    """Raised when an asset object is invalid or not owned by the caller."""


def ensure_schema(db):
    # BYTEA is PostgreSQL binary storage and has BLOB affinity in SQLite.
    db.execute("""CREATE TABLE IF NOT EXISTS engine_asset_blobs (
        user_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        asset_id TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        content BYTEA NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (user_id, project_id, asset_id)
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS idx_engine_asset_blobs_project
        ON engine_asset_blobs(user_id, project_id)""")
    db.commit()


def _validate_scope(user_id, project_id, asset_id):
    if not isinstance(user_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", user_id):
        raise AssetStorageError("invalid_user")
    if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", project_id):
        raise AssetStorageError("invalid_project_id")
    if not isinstance(asset_id, str) or not ASSET_ID_RE.fullmatch(asset_id):
        raise AssetStorageError("invalid_asset_id")


def _validate_glb_container(content):
    """Validate the GLB 2 container and its required leading JSON chunk."""
    import json
    import struct

    if len(content) < 20:
        raise AssetStorageError("invalid_glb")
    magic, version, declared_length = struct.unpack("<III", content[:12])
    if magic != 0x46546C67 or version != 2 or declared_length != len(content):
        raise AssetStorageError("invalid_glb")
    offset = 12
    chunk_index = 0
    while offset < len(content):
        if offset + 8 > len(content):
            raise AssetStorageError("invalid_glb_chunk")
        chunk_length, chunk_type = struct.unpack("<II", content[offset:offset + 8])
        chunk_start = offset + 8
        chunk_end = chunk_start + chunk_length
        if chunk_length % 4 or chunk_end > len(content):
            raise AssetStorageError("invalid_glb_chunk")
        if chunk_index == 0:
            if chunk_type != 0x4E4F534A:
                raise AssetStorageError("glb_json_chunk_required")
            try:
                document = json.loads(content[chunk_start:chunk_end].decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise AssetStorageError("invalid_glb_json") from exc
            asset_header = document.get("asset") if isinstance(document, dict) else None
            if not isinstance(asset_header, dict) or asset_header.get("version") != "2.0":
                raise AssetStorageError("invalid_glb_json")
        offset = chunk_end
        chunk_index += 1
    if offset != len(content) or chunk_index == 0:
        raise AssetStorageError("invalid_glb")


def put_asset(db, user_id, project_id, asset_id, content, expected_sha256):
    """Persist bytes after enforcing size and digest; duplicate uploads are rejected."""
    _validate_scope(user_id, project_id, asset_id)
    if not isinstance(content, (bytes, bytearray, memoryview)):
        raise AssetStorageError("content_must_be_bytes")
    content = bytes(content)
    if not 20 <= len(content) <= MAX_ASSET_BYTES:
        raise AssetStorageError("invalid_asset_size")
    _validate_glb_container(content)
    digest = hashlib.sha256(content).hexdigest()
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise AssetStorageError("invalid_sha256")
    if not hmac.compare_digest(digest, expected_sha256):
        raise AssetStorageError("sha256_mismatch")
    ensure_schema(db)
    now = datetime.now(timezone.utc).isoformat()
    try:
        db.execute("""INSERT INTO engine_asset_blobs
            (user_id,project_id,asset_id,sha256,size_bytes,content,created_at)
            VALUES(?,?,?,?,?,?,?)""",
            (user_id, project_id, asset_id, digest, len(content), content, now))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"asset_id": asset_id, "sha256": digest, "size_bytes": len(content)}


def get_asset(db, user_id, project_id, asset_id):
    """Read bytes only for the exact authenticated account/project scope."""
    _validate_scope(user_id, project_id, asset_id)
    ensure_schema(db)
    row = db.execute("""SELECT sha256,size_bytes,content FROM engine_asset_blobs
        WHERE user_id=? AND project_id=? AND asset_id=?""",
        (user_id, project_id, asset_id)).fetchone()
    if not row:
        return None
    digest, size_bytes, content = row
    content = bytes(content)
    if len(content) != size_bytes or hashlib.sha256(content).hexdigest() != digest:
        raise AssetStorageError("stored_asset_integrity_failure")
    return {"sha256": digest, "size_bytes": size_bytes, "content": content}
