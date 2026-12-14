"""Validation primitives for the JASSIM 3D asset catalog.

This module validates metadata only; it does not download remote URLs.
"""
import hashlib
import ipaddress
import re
from urllib.parse import urlsplit

MAX_ASSET_BYTES = 100 * 1024 * 1024
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ASSET_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
ALLOWED_FORMATS = frozenset({"glb"})
ALLOWED_KINDS = frozenset({"planet", "moon", "star", "spacecraft", "environment", "prop", "other"})


class AssetValidationError(ValueError):
    """Raised when asset metadata is unsafe or incomplete."""


def _required_text(value, field, limit):
    if not isinstance(value, str):
        raise AssetValidationError(field + "_must_be_text")
    value = value.strip()
    if not value or len(value) > limit:
        raise AssetValidationError("invalid_" + field)
    return value


def validate_https_url(value):
    value = _required_text(value, "url", 2048)
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise AssetValidationError("invalid_url") from exc
    if parsed.scheme != "https" or not parsed.hostname:
        raise AssetValidationError("https_url_required")
    if parsed.username or parsed.password:
        raise AssetValidationError("url_credentials_forbidden")
    if port not in (None, 443):
        raise AssetValidationError("nonstandard_url_port_forbidden")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise AssetValidationError("local_url_forbidden")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and (not address.is_global):
        raise AssetValidationError("non_public_url_forbidden")
    if parsed.fragment:
        raise AssetValidationError("url_fragment_forbidden")
    return value


def validate_asset(record):
    if not isinstance(record, dict):
        raise AssetValidationError("asset_must_be_object")
    required = {"asset_id", "name", "kind", "format", "url", "sha256",
                "license", "attribution", "size_bytes"}
    missing = required - set(record)
    unknown = set(record) - required
    if missing:
        raise AssetValidationError("missing_fields:" + ",".join(sorted(missing)))
    if unknown:
        raise AssetValidationError("unknown_fields:" + ",".join(sorted(unknown)))

    asset_id = _required_text(record["asset_id"], "asset_id", 64)
    if not ASSET_ID_RE.fullmatch(asset_id):
        raise AssetValidationError("invalid_asset_id")
    name = _required_text(record["name"], "name", 160)
    kind = _required_text(record["kind"], "kind", 40)
    if kind not in ALLOWED_KINDS:
        raise AssetValidationError("unsupported_asset_kind")
    fmt = _required_text(record["format"], "format", 8).lower()
    if fmt not in ALLOWED_FORMATS:
        raise AssetValidationError("unsupported_asset_format")
    url = validate_https_url(record["url"])
    digest = _required_text(record["sha256"], "sha256", 64).lower()
    if not SHA256_RE.fullmatch(digest):
        raise AssetValidationError("invalid_sha256")
    license_name = _required_text(record["license"], "license", 120)
    attribution = _required_text(record["attribution"], "attribution", 500)
    size = record["size_bytes"]
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= MAX_ASSET_BYTES:
        raise AssetValidationError("invalid_asset_size")
    return {
        "asset_id": asset_id, "name": name, "kind": kind, "format": fmt,
        "url": url, "sha256": digest, "license": license_name,
        "attribution": attribution, "size_bytes": size,
    }


def validate_manifest(records):
    if not isinstance(records, list):
        raise AssetValidationError("manifest_must_be_list")
    if len(records) > 5000:
        raise AssetValidationError("manifest_too_large")
    validated = [validate_asset(record) for record in records]
    ids = [item["asset_id"] for item in validated]
    if len(ids) != len(set(ids)):
        raise AssetValidationError("duplicate_asset_id")
    return validated


def verify_sha256(content, expected):
    if not isinstance(content, (bytes, bytearray)):
        raise AssetValidationError("content_must_be_bytes")
    if not isinstance(expected, str) or not SHA256_RE.fullmatch(expected):
        raise AssetValidationError("invalid_sha256")
    return hashlib.sha256(content).hexdigest() == expected


def ensure_catalog_schema(db):
    """Create an account-scoped metadata catalog; binary objects live in storage."""
    db.execute("""CREATE TABLE IF NOT EXISTS engine_assets (
        user_id TEXT NOT NULL,
        asset_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        format TEXT NOT NULL,
        url TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        license TEXT NOT NULL,
        attribution TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (user_id, asset_id)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_engine_assets_project ON engine_assets(user_id, project_id, created_at)")
    db.commit()


def register_asset(db, user_id, project_id, record):
    """Register validated metadata for the authenticated owner; never fetches the URL."""
    from datetime import datetime, timezone
    if not isinstance(user_id, str) or not user_id or len(user_id) > 200:
        raise AssetValidationError("invalid_user")
    if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", project_id):
        raise AssetValidationError("invalid_project_id")
    asset = validate_asset(record)
    ensure_catalog_schema(db)
    now = datetime.now(timezone.utc).isoformat()
    try:
        db.execute(
            """INSERT INTO engine_assets
               (user_id,asset_id,project_id,name,kind,format,url,sha256,license,attribution,size_bytes,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (user_id, asset["asset_id"], project_id, asset["name"], asset["kind"],
             asset["format"], asset["url"], asset["sha256"], asset["license"],
             asset["attribution"], asset["size_bytes"], now),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return asset


def list_assets(db, user_id, project_id, limit=100):
    """List only assets owned by user_id within the selected project."""
    ensure_catalog_schema(db)
    if not isinstance(user_id, str) or not user_id:
        raise AssetValidationError("invalid_user")
    if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", project_id):
        raise AssetValidationError("invalid_project_id")
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 100
    limit = max(1, min(limit, 200))
    rows = db.execute(
        """SELECT asset_id,name,kind,format,url,sha256,license,attribution,size_bytes
           FROM engine_assets WHERE user_id=? AND project_id=?
           ORDER BY created_at DESC,asset_id ASC LIMIT ?""",
        (user_id, project_id, limit),
    ).fetchall()
    fields = ("asset_id","name","kind","format","url","sha256","license","attribution","size_bytes")
    return [dict(zip(fields, row)) for row in rows]
