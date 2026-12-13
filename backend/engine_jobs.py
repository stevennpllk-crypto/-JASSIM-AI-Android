"""Persistent account-scoped queue for Unity engine jobs.

This module only accepts and records work. A separate trusted worker must execute
Unity builds; API requests never execute shell commands or invoke Unity directly.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone

ALLOWED_OPERATIONS = frozenset({
    "project.create", "scene.generate", "project.validate", "build.android"
})
MAX_PAYLOAD_CHARS = 32768
MAX_JOBS_PER_ACCOUNT = 100
# A worker may spend up to two hours in Unity; recover only after a wider safety window.
STALE_RUNNING_JOB_SECONDS = 3 * 60 * 60


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS engine_jobs (
        job_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        operation TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0,
        message TEXT NOT NULL DEFAULT '',
        artifact_url TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_engine_jobs_user_created ON engine_jobs(user_id, created_at)")
    db.commit()


def _valid_id(value, field):
    if not isinstance(value, str) or not value or len(value) > 64:
        raise ValueError("invalid_" + field)
    if any(not (c.isalnum() or c in "-_") for c in value):
        raise ValueError("invalid_" + field)
    return value


def normalize(payload):
    if not isinstance(payload, dict):
        raise ValueError("json_object_required")
    if set(payload) - {"project_id", "operation", "payload"}:
        raise ValueError("unknown_engine_job_fields")
    project_id = _valid_id(payload.get("project_id"), "project_id")
    operation = payload.get("operation")
    if not isinstance(operation, str) or operation not in ALLOWED_OPERATIONS:
        raise ValueError("unsupported_engine_operation")
    data = payload.get("payload", {})
    if not isinstance(data, dict):
        raise ValueError("engine_payload_must_be_object")
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > MAX_PAYLOAD_CHARS:
        raise ValueError("engine_payload_too_large")
    return project_id, operation, encoded


def create_job(db, user_id, payload):
    ensure_schema(db)
    if not isinstance(user_id, str) or not user_id or len(user_id) > 200:
        raise ValueError("invalid_user")
    project_id, operation, encoded = normalize(payload)
    count = db.execute("SELECT COUNT(*) FROM engine_jobs WHERE user_id=?", (user_id,)).fetchone()[0]
    if count >= MAX_JOBS_PER_ACCOUNT:
        raise ValueError("engine_job_limit_reached")
    now = datetime.now(timezone.utc).isoformat()
    job_id = secrets.token_hex(12)
    db.execute(
        """INSERT INTO engine_jobs
           (job_id,user_id,project_id,operation,payload_json,status,progress,message,artifact_url,created_at,updated_at)
           VALUES(?,?,?,?,?,'queued',0,'Waiting for a Unity worker.','',?,?)""",
        (job_id, user_id, project_id, operation, encoded, now, now),
    )
    db.commit()
    return get_job(db, user_id, job_id)


def _row_to_job(row):
    if not row:
        return None
    keys = ("job_id", "project_id", "operation", "payload", "status", "progress",
            "message", "artifact_url", "created_at", "updated_at")
    values = list(row)
    try:
        values[3] = json.loads(values[3])
    except (TypeError, ValueError):
        values[3] = {}
    return dict(zip(keys, values))


def get_job(db, user_id, job_id):
    ensure_schema(db)
    row = db.execute(
        """SELECT job_id,project_id,operation,payload_json,status,progress,message,
                  artifact_url,created_at,updated_at
           FROM engine_jobs WHERE job_id=? AND user_id=?""",
        (job_id, user_id),
    ).fetchone()
    return _row_to_job(row)


def list_jobs(db, user_id, limit=50):
    ensure_schema(db)
    rows = db.execute(
        """SELECT job_id,project_id,operation,payload_json,status,progress,message,
                  artifact_url,created_at,updated_at
           FROM engine_jobs WHERE user_id=? ORDER BY created_at DESC,job_id DESC LIMIT ?""",
        (user_id, max(1, min(int(limit), 100))),
    ).fetchall()
    return [_row_to_job(row) for row in rows]


def recover_stale_jobs(db, stale_after_seconds=STALE_RUNNING_JOB_SECONDS):
    """Return abandoned running jobs to the queue after the worker safety window."""
    ensure_schema(db)
    try:
        timeout = max(60, min(int(stale_after_seconds), 24 * 60 * 60))
    except (TypeError, ValueError):
        raise ValueError("invalid_stale_job_timeout")
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=timeout)).isoformat()
    now = datetime.now(timezone.utc).isoformat()
    cursor = db.execute(
        """UPDATE engine_jobs SET status='queued',progress=0,
                  message='Worker lease expired; job returned to queue.',updated_at=?
           WHERE status='running' AND updated_at < ?""",
        (now, cutoff),
    )
    db.commit()
    return cursor.rowcount


def claim_next_job(db):
    """Atomically recover abandoned work, then claim the oldest queued job."""
    ensure_schema(db)
    recover_stale_jobs(db)
    row = db.execute(
        """SELECT job_id,user_id,project_id,operation,payload_json
           FROM engine_jobs WHERE status='queued'
           ORDER BY created_at ASC,job_id ASC LIMIT 1"""
    ).fetchone()
    if not row:
        return None
    job_id, user_id, project_id, operation, payload_json = row
    now = datetime.now(timezone.utc).isoformat()
    cursor = db.execute(
        """UPDATE engine_jobs SET status='running',message=?,updated_at=?
           WHERE job_id=? AND status='queued'""",
        ("Claimed by a trusted worker.", now, job_id),
    )
    if cursor.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return {
        "job_id": job_id,
        "user_id": user_id,
        "project_id": project_id,
        "operation": operation,
        "payload": json.loads(payload_json),
        "status": "running",
    }


def finish_job(db, job_id, success, message="", artifact_url=""):
    """Record a worker result. The HTTP layer must authenticate the worker."""
    ensure_schema(db)
    if not isinstance(job_id, str) or len(job_id) != 24 or any(c not in "0123456789abcdef" for c in job_id):
        raise ValueError("invalid_job_id")
    if not isinstance(message, str) or len(message) > 1000:
        raise ValueError("invalid_job_message")
    if not isinstance(artifact_url, str) or len(artifact_url) > 2048:
        raise ValueError("invalid_artifact_url")
    if artifact_url and not artifact_url.startswith("https://"):
        raise ValueError("artifact_url_must_be_https")
    status = "succeeded" if success else "failed"
    now = datetime.now(timezone.utc).isoformat()
    cursor = db.execute(
        """UPDATE engine_jobs SET status=?,progress=?,message=?,artifact_url=?,updated_at=?
           WHERE job_id=? AND status='running'""",
        (status, 100 if success else 0, message, artifact_url, now, job_id),
    )
    db.commit()
    return cursor.rowcount == 1
