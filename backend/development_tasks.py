"""Account-scoped persistent development task ledger."""
import secrets
from datetime import datetime, timezone

STATUSES = frozenset({"todo", "in_progress", "blocked", "done"})
FIELDS = frozenset({"title", "description", "status", "evidence"})


def _clean_text(value, field, limit, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(field + "_must_be_text")
    value = value.strip()
    if required and not value:
        raise ValueError(field + "_required")
    if len(value) > limit:
        raise ValueError(field + "_too_long")
    return value


def normalize_create(payload):
    if not isinstance(payload, dict):
        raise ValueError("json_object_required")
    unknown = set(payload) - FIELDS
    if unknown:
        raise ValueError("unknown_task_fields")
    title = _clean_text(payload.get("title"), "title", 160, required=True)
    description = _clean_text(payload.get("description", ""), "description", 2000)
    evidence = _clean_text(payload.get("evidence", ""), "evidence", 3000)
    status = payload.get("status", "todo")
    if not isinstance(status, str) or status not in STATUSES:
        raise ValueError("invalid_task_status")
    return {"title": title, "description": description, "evidence": evidence, "status": status}


def normalize_update(payload):
    if not isinstance(payload, dict) or not payload:
        raise ValueError("json_object_required")
    unknown = set(payload) - FIELDS
    if unknown:
        raise ValueError("unknown_task_fields")
    normalized = {}
    if "title" in payload:
        normalized["title"] = _clean_text(payload["title"], "title", 160, required=True)
    if "description" in payload:
        normalized["description"] = _clean_text(payload["description"], "description", 2000)
    if "evidence" in payload:
        normalized["evidence"] = _clean_text(payload["evidence"], "evidence", 3000)
    if "status" in payload:
        status = payload["status"]
        if not isinstance(status, str) or status not in STATUSES:
            raise ValueError("invalid_task_status")
        normalized["status"] = status
    if not normalized:
        raise ValueError("no_task_fields")
    return normalized


def create_task(db, user_id, payload, max_tasks=100):
    values = normalize_create(payload)
    count = db.execute(
        "SELECT COUNT(*) FROM development_tasks WHERE user_id=?", (user_id,)
    ).fetchone()[0]
    if count >= max_tasks:
        raise ValueError("task_limit_reached")
    now = datetime.now(timezone.utc).isoformat()
    task_id = secrets.token_hex(8)
    db.execute(
        """INSERT INTO development_tasks
           (task_id,user_id,title,description,status,evidence,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (task_id, user_id, values["title"], values["description"], values["status"],
         values["evidence"], now, now),
    )
    db.commit()
    return get_task(db, user_id, task_id)


def get_task(db, user_id, task_id):
    row = db.execute(
        """SELECT task_id,title,description,status,evidence,created_at,updated_at
           FROM development_tasks WHERE task_id=? AND user_id=?""",
        (task_id, user_id),
    ).fetchone()
    if not row:
        return None
    keys = ("task_id", "title", "description", "status", "evidence", "created_at", "updated_at")
    return dict(zip(keys, row))


def list_tasks(db, user_id, limit=100):
    rows = db.execute(
        """SELECT task_id,title,description,status,evidence,created_at,updated_at
           FROM development_tasks WHERE user_id=? ORDER BY updated_at DESC, task_id DESC LIMIT ?""",
        (user_id, limit),
    ).fetchall()
    keys = ("task_id", "title", "description", "status", "evidence", "created_at", "updated_at")
    return [dict(zip(keys, row)) for row in rows]


def update_task(db, user_id, task_id, payload):
    values = normalize_update(payload)
    now = datetime.now(timezone.utc).isoformat()
    assignments = ", ".join(f"{field}=?" for field in values)
    params = [*values.values(), now, task_id, user_id]
    cursor = db.execute(
        f"UPDATE development_tasks SET {assignments}, updated_at=? WHERE task_id=? AND user_id=?",
        params,
    )
    db.commit()
    if cursor.rowcount == 0:
        return None
    return get_task(db, user_id, task_id)
