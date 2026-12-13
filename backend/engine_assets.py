"""Account-scoped metadata catalog for verified 3D assets.

Binary upload/storage is deliberately handled by a separate storage adapter.
This module never accepts a client-supplied filesystem path.
"""
import hashlib
import json
import re
from datetime import datetime, timezone

MAX_ASSET_BYTES = 50 * 1024 * 1024
ALLOWED_FORMATS = frozenset({"glb"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{12,64}$")


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS engine_assets (
        asset_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        display_name TEXT NOT NULL,
        format TEXT NOT NULL,
        byte_size INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        license_name TEXT NOT NULL,
        license_url TEXT NOT NULL,
        storage_key TEXT NOT NULL,
        download_url TEXT NOT NULL,
        metadata_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(user_id, project_id, sha256)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_engine_assets_user_project ON engine_assets(user_id, project_id, created_at)")
    db.commit()


def _text(value, field, limit):
    if not isinstance(value, str):
        raise ValueError("invalid_" + field)
    value = value.strip()
    if not value or len(value) > limit:
        raise ValueError("invalid_" + field)
    return value


def normalize_asset(payload):
    if not isinstance(payload, dict):
        raise ValueError("asset_object_required")
    allowed = {
        "asset_id", "project_id", "display_name", "format", "byte_size",
        "sha256", "license_name", "license_url", "storage_key",
        "download_url", "metadata"
    }
    if set(payload) - allowed:
        raise ValueError("unknown_asset_fields")

    asset_id = _text(payload.get("asset_id"), "asset_id", 64)
    if not ASSET_ID_RE.fullmatch(asset_id):
        raise ValueError("invalid_asset_id")
    project_id = _text(payload.get("project_id"), "project_id", 64)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project_id):
        raise ValueError("invalid_project_id")
    display_name = _text(payload.get("display_name"), "display_name", 120)
    asset_format = payload.get("format")
    if asset_format not in ALLOWED_FORMATS:
        raise ValueError("unsupported_asset_format")
    byte_size = payload.get("byte_size")
    if isinstance(byte_size, bool) or not isinstance(byte_size, int) or not 1 <= byte_size <= MAX_ASSET_BYTES:
        raise ValueError("invalid_asset_size")
    digest = payload.get("sha256")
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        raise ValueError("invalid_asset_sha256")
    license_name = _text(payload.get("license_name"), "license_name", 160)
    license_url = _text(payload.get("license_url"), "license_url", 2048)
    storage_key = _text(payload.get("storage_key"), "storage_key", 512)
    download_url = _text(payload.get("download_url"), "download_url", 2048)
    if not license_url.startswith("https://"):
        raise ValueError("license_url_must_be_https")
    if not download_url.startswith("https://"):
        raise ValueError("download_url_must_be_https")
    if storage_key.startswith("/") or ".." in storage_key.split("/") or "\\" in storage_key:
        raise ValueError("invalid_storage_key")
    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("invalid_asset_metadata")
    metadata_json = json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))
    if len(metadata_json) > 8192:
        raise ValueError("asset_metadata_too_large")
    return {
        "asset_id": asset_id, "project_id": project_id,
        "display_name": display_name, "format": asset_format,
        "byte_size": byte_size, "sha256": digest,
        "license_name": license_name, "license_url": license_url,
        "storage_key": storage_key, "download_url": download_url,
        "metadata_json": metadata_json,
    }


def register_asset(db, user_id, payload):
    if not isinstance(user_id, str) or not user_id or len(user_id) > 200:
        raise ValueError("invalid_user")
    asset = normalize_asset(payload)
    ensure_schema(db)
    now = datetime.now(timezone.utc).isoformat()
    try:
        db.execute(
            """INSERT INTO engine_assets
               (asset_id,user_id,project_id,display_name,format,byte_size,sha256,
                license_name,license_url,storage_key,download_url,metadata_json,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (asset["asset_id"], user_id, asset["project_id"], asset["display_name"],
             asset["format"], asset["byte_size"], asset["sha256"], asset["license_name"],
             asset["license_url"], asset["storage_key"], asset["download_url"],
             asset["metadata_json"], now),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_asset(db, user_id, asset["asset_id"])


def _row_to_asset(row):
    if not row:
        return None
    keys = ("asset_id", "project_id", "display_name", "format", "byte_size",
            "sha256", "license_name", "license_url", "storage_key",
            "download_url", "metadata", "created_at")
    values = list(row)
    try:
        values[10] = json.loads(values[10])
    except (TypeError, ValueError):
        values[10] = {}
    return dict(zip(keys, values))


def get_asset(db, user_id, asset_id):
    ensure_schema(db)
    row = db.execute(
        """SELECT asset_id,project_id,display_name,format,byte_size,sha256,
                  license_name,license_url,storage_key,download_url,metadata_json,created_at
           FROM engine_assets WHERE asset_id=? AND user_id=?""",
        (asset_id, user_id),
    ).fetchone()
    return _row_to_asset(row)


def list_assets(db, user_id, project_id, limit=100):
    ensure_schema(db)
    rows = db.execute(
        """SELECT asset_id,project_id,display_name,format,byte_size,sha256,
                  license_name,license_url,storage_key,download_url,metadata_json,created_at
           FROM engine_assets WHERE user_id=? AND project_id=?
           ORDER BY created_at DESC,asset_id DESC LIMIT ?""",
        (user_id, project_id, max(1, min(int(limit), 200))),
    ).fetchall()
    return [_row_to_asset(row) for row in rows]
