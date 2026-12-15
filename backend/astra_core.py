"""Astra Core v1: durable task orchestration for four logical worker roles.

This module schedules work; it does not pretend that workers or hardware are online.
Workers must explicitly claim, heartbeat, and complete tasks through the authenticated API.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone

import storage


AGENT_ROLES = {
    "planner": "تحليل الطلب وتقسيمه إلى مهام",
    "engineer": "تنفيذ العمل البرمجي أو التقني",
    "reviewer": "مراجعة الجودة والأمان والاختبارات",
    "researcher": "جمع المعلومات والتحقق من المصادر",
}
TASK_STATES = {"queued", "running", "completed", "failed", "cancelled"}
MAX_TITLE_CHARS = 160
MAX_DESCRIPTION_CHARS = 6000
MAX_PAYLOAD_CHARS = 24000
MAX_RESULT_CHARS = 48000


class AstraError(Exception):
    """Expected orchestration error with a safe API code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_load(value, fallback=None):
    if value in (None, ""):
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _task_from_row(row):
    if not row:
        return None
    keys = (
        "id", "owner_id", "role", "title", "description", "payload_json", "status",
        "priority", "assigned_agent", "lease_expires_at", "attempts", "max_attempts",
        "result_json", "error_message", "created_at", "updated_at",
    )
    item = dict(zip(keys, row))
    item["payload"] = _json_load(item.pop("payload_json"), {})
    item["result"] = _json_load(item.pop("result_json"), None)
    item.pop("owner_id", None)
    return item


class AstraCore:
    """Database-backed task broker with PostgreSQL SKIP LOCKED claiming."""

    def __init__(self, connection_factory=None, backend=None):
        self.connection_factory = connection_factory or storage.connect
        self.backend = backend or storage.backend_name()
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def _connect(self):
        db = self.connection_factory()
        if not self._schema_ready:
            try:
                with self._schema_lock:
                    if not self._schema_ready:
                        self._ensure_schema(db)
                        self._schema_ready = True
            except Exception:
                db.close()
                raise
        return db

    def _ensure_schema(self, db):
        lease_type = "DOUBLE PRECISION" if self.backend == "postgresql" else "REAL"
        event_id_type = "TEXT"
        statements = [
            f"""CREATE TABLE IF NOT EXISTS astra_tasks (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                role TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 5,
                assigned_agent TEXT,
                lease_token_hash TEXT,
                lease_expires_at {lease_type},
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                result_json TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_astra_tasks_queue ON astra_tasks(owner_id, status, role, priority, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_astra_tasks_lease ON astra_tasks(status, lease_expires_at)",
            f"""CREATE TABLE IF NOT EXISTS astra_task_events (
                event_id {event_id_type} PRIMARY KEY,
                task_id TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_astra_events_task ON astra_task_events(owner_id, task_id, created_at)",
            f"""CREATE TABLE IF NOT EXISTS astra_agents (
                owner_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                role TEXT NOT NULL,
                status TEXT NOT NULL,
                last_seen {lease_type} NOT NULL,
                metadata_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(owner_id, agent_id)
            )""",
        ]
        for statement in statements:
            db.execute(statement)
        db.commit()

    @staticmethod
    def _require_owner(owner_id):
        owner = str(owner_id or "").strip()
        if not owner or len(owner) > 160:
            raise AstraError("INVALID_OWNER", "تعذر تحديد مالك المهمة.")
        return owner

    @staticmethod
    def _validate_role(role):
        value = str(role or "any").strip().lower()
        if value not in (*AGENT_ROLES.keys(), "any"):
            raise AstraError("INVALID_ROLE", "دور الوكيل غير معروف.")
        return value

    @staticmethod
    def _validate_agent(agent_id):
        value = str(agent_id or "").strip()
        if not value or len(value) > 80 or any(ord(ch) < 33 for ch in value):
            raise AstraError("INVALID_AGENT", "معرّف الوكيل غير صالح.")
        return value

    def _event(self, db, task_id, owner_id, actor_id, event_type, detail=None):
        db.execute(
            """INSERT INTO astra_task_events
               (event_id, task_id, owner_id, actor_id, event_type, detail_json, created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex, task_id, owner_id, actor_id, event_type,
                json.dumps(detail or {}, ensure_ascii=False, separators=(",", ":")),
                _utc_now(),
            ),
        )

    def create_task(self, owner_id, title, description="", role="any", priority=5,
                    payload=None, max_attempts=3):
        owner = self._require_owner(owner_id)
        clean_title = str(title or "").strip()
        clean_description = str(description or "").strip()
        if not clean_title or len(clean_title) > MAX_TITLE_CHARS:
            raise AstraError("INVALID_TITLE", f"عنوان المهمة مطلوب وبحد أقصى {MAX_TITLE_CHARS} حرفًا.")
        if len(clean_description) > MAX_DESCRIPTION_CHARS:
            raise AstraError("DESCRIPTION_TOO_LARGE", "وصف المهمة أطول من الحد المسموح.")
        task_role = self._validate_role(role)
        try:
            task_priority = int(priority)
            attempts_limit = int(max_attempts)
        except (TypeError, ValueError):
            raise AstraError("INVALID_LIMIT", "الأولوية أو عدد المحاولات غير صالح.")
        if not 0 <= task_priority <= 9 or not 1 <= attempts_limit <= 5:
            raise AstraError("INVALID_LIMIT", "الأولوية بين 0 و9 وعدد المحاولات بين 1 و5.")
        payload_obj = payload if isinstance(payload, dict) else {}
        payload_json = json.dumps(payload_obj, ensure_ascii=False, separators=(",", ":"))
        if len(payload_json) > MAX_PAYLOAD_CHARS:
            raise AstraError("PAYLOAD_TOO_LARGE", "بيانات المهمة أكبر من الحد المسموح.")

        task_id = "task_" + uuid.uuid4().hex
        now = _utc_now()
        db = self._connect()
        try:
            db.execute(
                """INSERT INTO astra_tasks
                   (id,owner_id,role,title,description,payload_json,status,priority,
                    attempts,max_attempts,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,'queued',?,0,?,?,?)""",
                (task_id, owner, task_role, clean_title, clean_description,
                 payload_json, task_priority, attempts_limit, now, now),
            )
            self._event(db, task_id, owner, owner, "created", {"role": task_role, "priority": task_priority})
            db.commit()
            return self.get_task(owner, task_id)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get_task(self, owner_id, task_id, include_events=False):
        owner = self._require_owner(owner_id)
        db = self._connect()
        try:
            row = db.execute(
                """SELECT id,owner_id,role,title,description,payload_json,status,priority,
                          assigned_agent,lease_expires_at,attempts,max_attempts,result_json,
                          error_message,created_at,updated_at
                   FROM astra_tasks WHERE owner_id=? AND id=?""",
                (owner, str(task_id)),
            ).fetchone()
            task = _task_from_row(row)
            if task and include_events:
                events = db.execute(
                    """SELECT actor_id,event_type,detail_json,created_at
                       FROM astra_task_events WHERE owner_id=? AND task_id=?
                       ORDER BY created_at ASC""",
                    (owner, str(task_id)),
                ).fetchall()
                task["events"] = [
                    {"actor_id": x[0], "type": x[1], "detail": _json_load(x[2], {}), "at": x[3]}
                    for x in events
                ]
            return task
        finally:
            db.close()

    def list_tasks(self, owner_id, status=None, limit=30):
        owner = self._require_owner(owner_id)
        try:
            amount = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            raise AstraError("INVALID_LIMIT", "قيمة limit غير صالحة.")
        if status and status not in TASK_STATES:
            raise AstraError("INVALID_STATUS", "حالة المهمة غير معروفة.")
        db = self._connect()
        try:
            if status:
                rows = db.execute(
                    """SELECT id,owner_id,role,title,description,payload_json,status,priority,
                              assigned_agent,lease_expires_at,attempts,max_attempts,result_json,
                              error_message,created_at,updated_at
                       FROM astra_tasks WHERE owner_id=? AND status=?
                       ORDER BY priority DESC,created_at DESC LIMIT ?""",
                    (owner, status, amount),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT id,owner_id,role,title,description,payload_json,status,priority,
                              assigned_agent,lease_expires_at,attempts,max_attempts,result_json,
                              error_message,created_at,updated_at
                       FROM astra_tasks WHERE owner_id=?
                       ORDER BY priority DESC,created_at DESC LIMIT ?""",
                    (owner, amount),
                ).fetchall()
            return [_task_from_row(row) for row in rows]
        finally:
            db.close()

    def status(self, owner_id):
        owner = self._require_owner(owner_id)
        db = self._connect()
        try:
            rows = db.execute(
                "SELECT status,COUNT(*) FROM astra_tasks WHERE owner_id=? GROUP BY status",
                (owner,),
            ).fetchall()
            counts = {state: 0 for state in TASK_STATES}
            counts.update({row[0]: int(row[1]) for row in rows if row[0] in TASK_STATES})
            agents = db.execute(
                "SELECT COUNT(*) FROM astra_agents WHERE owner_id=? AND last_seen>=?",
                (owner, time.time() - 90),
            ).fetchone()[0]
            return {
                "storage": self.backend,
                "task_counts": counts,
                "registered_agents_seen_90s": int(agents),
                "agent_roles": [{"id": key, "description": value} for key, value in AGENT_ROLES.items()],
                "max_logical_agents": len(AGENT_ROLES),
            }
        finally:
            db.close()

    def list_agents(self, owner_id):
        owner = self._require_owner(owner_id)
        db = self._connect()
        try:
            rows = db.execute(
                """SELECT agent_id,role,status,last_seen,metadata_json,updated_at
                   FROM astra_agents WHERE owner_id=? ORDER BY role,agent_id""",
                (owner,),
            ).fetchall()
            registered = [
                {"agent_id": row[0], "role": row[1], "status": row[2],
                 "last_seen": row[3], "metadata": _json_load(row[4], {}), "updated_at": row[5]}
                for row in rows
            ]
            return {
                "roles": [{"id": key, "description": value} for key, value in AGENT_ROLES.items()],
                "registered_workers": registered,
                "note": "الأدوار الأربعة تعريفات منطقية؛ لا يُعد أي وكيل متصلاً قبل تسجيل عامل فعلي.",
            }
        finally:
            db.close()

    def _upsert_agent(self, db, owner, agent_id, role, status):
        now = time.time()
        db.execute(
            """INSERT INTO astra_agents(owner_id,agent_id,role,status,last_seen,metadata_json,updated_at)
               VALUES(?,?,?,?,?,'{}',?)
               ON CONFLICT(owner_id,agent_id) DO UPDATE SET
                 role=excluded.role,status=excluded.status,last_seen=excluded.last_seen,
                 updated_at=excluded.updated_at""",
            (owner, agent_id, role, status, now, _utc_now()),
        )

    def claim_task(self, owner_id, agent_id, role, lease_seconds=60):
        owner = self._require_owner(owner_id)
        agent = self._validate_agent(agent_id)
        agent_role = self._validate_role(role)
        if agent_role == "any":
            raise AstraError("INVALID_ROLE", "يجب تحديد دور معروف للوكيل عند استلام المهام.")
        try:
            lease = max(15, min(int(lease_seconds), 600))
        except (TypeError, ValueError):
            raise AstraError("INVALID_LEASE", "مدة الحجز غير صالحة.")
        now = time.time()
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE" if self.backend != "postgresql" else "BEGIN")
            # Exhausted leases become terminal failures instead of remaining stuck forever.
            db.execute(
                """UPDATE astra_tasks SET status='failed',lease_token_hash=NULL,
                          lease_expires_at=NULL,error_message='worker_lease_expired',
                          updated_at=?
                   WHERE owner_id=? AND status='running' AND lease_expires_at<=?
                     AND attempts>=max_attempts""",
                (_utc_now(), owner, now),
            )
            suffix = " FOR UPDATE SKIP LOCKED" if self.backend == "postgresql" else ""
            row = db.execute(
                """SELECT id,owner_id,role,title,description,payload_json,status,priority,
                          assigned_agent,lease_expires_at,attempts,max_attempts,result_json,
                          error_message,created_at,updated_at
                   FROM astra_tasks
                   WHERE owner_id=? AND role IN (?, 'any') AND attempts<max_attempts
                     AND (status='queued' OR (status='running' AND lease_expires_at<=?))
                   ORDER BY priority DESC,created_at ASC LIMIT 1""" + suffix,
                (owner, agent_role, now),
            ).fetchone()
            if not row:
                self._upsert_agent(db, owner, agent, agent_role, "idle")
                db.commit()
                return None
            task_id = row[0]
            expires = now + lease
            db.execute(
                """UPDATE astra_tasks SET status='running',assigned_agent=?,lease_token_hash=?,
                          lease_expires_at=?,attempts=attempts+1,updated_at=?,error_message=NULL
                   WHERE owner_id=? AND id=?""",
                (agent, token_hash, expires, _utc_now(), owner, task_id),
            )
            self._upsert_agent(db, owner, agent, agent_role, "busy")
            self._event(db, task_id, owner, agent, "claimed", {"lease_seconds": lease})
            db.commit()
            task = self.get_task(owner, task_id)
            return {"task": task, "lease_token": token, "lease_expires_at": expires}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _check_lease(self, db, owner, task_id, agent_id, lease_token):
        agent = self._validate_agent(agent_id)
        suffix = " FOR UPDATE" if self.backend == "postgresql" else ""
        task = db.execute(
            """SELECT lease_token_hash,status,assigned_agent,attempts,max_attempts,lease_expires_at
               FROM astra_tasks WHERE owner_id=? AND id=?""" + suffix,
            (owner, str(task_id)),
        ).fetchone()
        supplied = hashlib.sha256(str(lease_token or "").encode("utf-8")).hexdigest()
        expired = not task or task[5] is None or float(task[5]) <= time.time()
        if expired or task[1] != "running" or task[2] != agent or not task[0] or not hmac.compare_digest(task[0], supplied):
            raise AstraError("INVALID_LEASE_TOKEN", "حجز المهمة غير صالح أو انتهت صلاحيته.")
        return agent, int(task[3]), int(task[4])

    def heartbeat_task(self, owner_id, task_id, agent_id, lease_token, lease_seconds=60):
        owner = self._require_owner(owner_id)
        try:
            lease = max(15, min(int(lease_seconds), 600))
        except (TypeError, ValueError):
            raise AstraError("INVALID_LEASE", "مدة الحجز غير صالحة.")
        db = self._connect()
        try:
            db.execute("BEGIN" if self.backend == "postgresql" else "BEGIN IMMEDIATE")
            agent, _, _ = self._check_lease(db, owner, task_id, agent_id, lease_token)
            expires = time.time() + lease
            db.execute(
                """UPDATE astra_tasks SET lease_expires_at=?,updated_at=?
                   WHERE owner_id=? AND id=?""",
                (expires, _utc_now(), owner, str(task_id)),
            )
            row = db.execute("SELECT role FROM astra_tasks WHERE owner_id=? AND id=?", (owner, str(task_id))).fetchone()
            self._upsert_agent(db, owner, agent, row[0], "busy")
            self._event(db, str(task_id), owner, agent, "heartbeat", {"lease_seconds": lease})
            db.commit()
            return {"ok": True, "lease_expires_at": expires}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def complete_task(self, owner_id, task_id, agent_id, lease_token, result=None):
        owner = self._require_owner(owner_id)
        result_obj = result if isinstance(result, dict) else {"value": result}
        result_json = json.dumps(result_obj, ensure_ascii=False, separators=(",", ":"))
        if len(result_json) > MAX_RESULT_CHARS:
            raise AstraError("RESULT_TOO_LARGE", "نتيجة المهمة أكبر من الحد المسموح.")
        db = self._connect()
        try:
            db.execute("BEGIN" if self.backend == "postgresql" else "BEGIN IMMEDIATE")
            agent, _, _ = self._check_lease(db, owner, task_id, agent_id, lease_token)
            db.execute(
                """UPDATE astra_tasks SET status='completed',result_json=?,error_message=NULL,
                          lease_token_hash=NULL,lease_expires_at=NULL,updated_at=?
                   WHERE owner_id=? AND id=?""",
                (result_json, _utc_now(), owner, str(task_id)),
            )
            row = db.execute("SELECT role FROM astra_tasks WHERE owner_id=? AND id=?", (owner, str(task_id))).fetchone()
            self._upsert_agent(db, owner, agent, row[0], "idle")
            self._event(db, str(task_id), owner, agent, "completed", {"result_bytes": len(result_json)})
            db.commit()
            return self.get_task(owner, task_id)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def fail_task(self, owner_id, task_id, agent_id, lease_token, error_message):
        owner = self._require_owner(owner_id)
        safe_error = str(error_message or "worker_failed").replace("\x00", "")[:500]
        db = self._connect()
        try:
            db.execute("BEGIN" if self.backend == "postgresql" else "BEGIN IMMEDIATE")
            agent, attempts, max_attempts = self._check_lease(db, owner, task_id, agent_id, lease_token)
            state = "queued" if attempts < max_attempts else "failed"
            db.execute(
                """UPDATE astra_tasks SET status=?,error_message=?,lease_token_hash=NULL,
                          lease_expires_at=NULL,updated_at=?
                   WHERE owner_id=? AND id=?""",
                (state, safe_error, _utc_now(), owner, str(task_id)),
            )
            row = db.execute("SELECT role FROM astra_tasks WHERE owner_id=? AND id=?", (owner, str(task_id))).fetchone()
            self._upsert_agent(db, owner, agent, row[0], "idle")
            self._event(db, str(task_id), owner, agent, "failed", {"retry_scheduled": state == "queued", "error": safe_error})
            db.commit()
            return self.get_task(owner, task_id)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def cancel_task(self, owner_id, task_id):
        owner = self._require_owner(owner_id)
        db = self._connect()
        try:
            db.execute("BEGIN" if self.backend == "postgresql" else "BEGIN IMMEDIATE")
            suffix = " FOR UPDATE" if self.backend == "postgresql" else ""
            row = db.execute(
                "SELECT status FROM astra_tasks WHERE owner_id=? AND id=?" + suffix,
                (owner, str(task_id)),
            ).fetchone()
            if not row:
                raise AstraError("TASK_NOT_FOUND", "المهمة غير موجودة.")
            if row[0] in ("completed", "failed", "cancelled"):
                raise AstraError("TASK_ALREADY_FINISHED", "لا يمكن إلغاء مهمة منتهية.")
            db.execute(
                """UPDATE astra_tasks SET status='cancelled',lease_token_hash=NULL,
                          lease_expires_at=NULL,updated_at=? WHERE owner_id=? AND id=?""",
                (_utc_now(), owner, str(task_id)),
            )
            self._event(db, str(task_id), owner, owner, "cancelled")
            db.commit()
            return self.get_task(owner, task_id)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
