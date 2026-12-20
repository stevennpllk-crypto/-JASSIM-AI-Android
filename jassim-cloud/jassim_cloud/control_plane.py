"""JASSIM-owned worker registry and lease-based job queue.

Transport-agnostic core: no network routes are exposed here. An authenticated
API adapter must be implemented and reviewed before remote access is enabled.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any


class ControlPlaneError(Exception):
    pass


class NotFound(ControlPlaneError):
    pass


class Conflict(ControlPlaneError):
    pass


class ControlPlane:
    MAX_CAPABILITIES = 64
    MAX_CAPABILITY_LENGTH = 100
    MAX_PAYLOAD_BYTES = 256 * 1024
    MAX_RESULT_BYTES = 256 * 1024

    def __init__(self, database: str | Path = "jassim-cloud.sqlite3") -> None:
        self.database = str(database)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS workers(
                    worker_id TEXT PRIMARY KEY, secret_hash TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('offline','ready','busy','draining')),
                    capabilities_json TEXT NOT NULL, last_seen REAL NOT NULL,
                    lease_until REAL NOT NULL, created_at REAL NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS jobs(
                    job_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
                    required_capability TEXT,
                    status TEXT NOT NULL CHECK(status IN ('queued','leased','running','succeeded','failed','cancelled')),
                    worker_id TEXT REFERENCES workers(worker_id), attempt_id TEXT,
                    lease_token_hash TEXT, lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3, result_json TEXT, error_code TEXT,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS jobs_queue_idx ON jobs(status,created_at);
                CREATE INDEX IF NOT EXISTS jobs_lease_idx ON jobs(status,lease_until);
            """)

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)

    @classmethod
    def _validate_capabilities(cls, capabilities: list[str]) -> list[str]:
        if not isinstance(capabilities, list) or not capabilities or len(capabilities) > cls.MAX_CAPABILITIES:
            raise ValueError("capabilities must be a non-empty list of at most 64 entries")
        normalized = []
        for item in capabilities:
            if (not isinstance(item, str) or not item or item != item.strip()
                    or len(item) > cls.MAX_CAPABILITY_LENGTH
                    or any(ord(char) < 32 for char in item)):
                raise ValueError("invalid capability")
            normalized.append(item)
        return sorted(set(normalized))

    @classmethod
    def _bounded_json(cls, value: Any, limit: int, label: str) -> str:
        try:
            encoded = cls._json(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be JSON-serializable without NaN or Infinity") from exc
        if len(encoded.encode("utf-8")) > limit:
            raise ValueError(f"{label} exceeds {limit} bytes")
        return encoded

    @staticmethod
    def _stamp(now: float | None) -> float:
        value = time.time() if now is None else now
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError("now must be a finite timestamp")
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("now must be a finite timestamp")
        return float(value)

    def provision_worker(self, capabilities: list[str], *, now: float | None = None) -> tuple[str, str]:
        """Local/operator-only provisioning. Secret is returned once."""
        caps = self._validate_capabilities(capabilities)
        stamp = self._stamp(now)
        worker = "wrk_" + uuid.uuid4().hex
        secret = secrets.token_urlsafe(32)
        digest = hashlib.sha256(secret.encode()).hexdigest()
        with closing(self._connect()) as db:
            db.execute(
                "INSERT INTO workers(worker_id,secret_hash,status,capabilities_json,last_seen,lease_until,created_at) VALUES(?,?,?,?,?,?,?)",
                (worker, digest, "offline", self._json(caps), 0, 0, stamp),
            )
        return worker, secret

    def authenticate(self, worker_id: str, secret: str) -> bool:
        if not isinstance(worker_id, str) or not isinstance(secret, str):
            return False
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT secret_hash,revoked FROM workers WHERE worker_id=?", (worker_id,)
            ).fetchone()
        if row is None or row["revoked"]:
            return False
        candidate = hashlib.sha256(secret.encode()).hexdigest()
        return hmac.compare_digest(candidate, row["secret_hash"])

    def rotate_worker_secret(self, worker_id: str, *, now: float | None = None) -> str:
        """Operator-only credential rotation; returns the new secret once."""
        stamp = self._stamp(now)
        secret = secrets.token_urlsafe(32)
        digest = hashlib.sha256(secret.encode()).hexdigest()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT revoked FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if row is None:
                raise NotFound("worker not found")
            if row["revoked"]:
                raise Conflict("worker is revoked")
            db.execute(
                "UPDATE workers SET secret_hash=?,status='offline',lease_until=0,last_seen=? WHERE worker_id=?",
                (digest, stamp, worker_id),
            )
            db.execute(
                "UPDATE jobs SET status=CASE WHEN attempts<max_attempts THEN 'queued' ELSE 'failed' END,"
                "worker_id=NULL,attempt_id=NULL,lease_token_hash=NULL,lease_until=NULL,"
                "error_code=CASE WHEN attempts<max_attempts THEN NULL ELSE 'worker_secret_rotated' END,updated_at=? "
                "WHERE worker_id=? AND status IN ('leased','running')",
                (stamp, worker_id),
            )
            db.commit()
        return secret

    def revoke_worker(self, worker_id: str, *, now: float | None = None) -> None:
        """Operator-only permanent revocation."""
        stamp = self._stamp(now)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT worker_id FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if row is None:
                raise NotFound("worker not found")
            db.execute(
                "UPDATE workers SET revoked=1,status='offline',lease_until=0,last_seen=? WHERE worker_id=?",
                (stamp, worker_id),
            )
            db.execute(
                "UPDATE jobs SET status='failed',worker_id=NULL,attempt_id=NULL,lease_token_hash=NULL,"
                "lease_until=NULL,error_code='worker_revoked',updated_at=? "
                "WHERE worker_id=? AND status IN ('leased','running')",
                (stamp, worker_id),
            )
            db.commit()

    def heartbeat(
        self, worker_id: str, secret: str, capabilities: list[str],
        *, ttl: int = 45, now: float | None = None,
    ) -> float:
        stamp = self._stamp(now)
        caps = self._validate_capabilities(capabilities)
        if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 10 or ttl > 300:
            raise ValueError("ttl must be between 10 and 300 seconds")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT secret_hash,revoked,status,capabilities_json FROM workers WHERE worker_id=?",
                (worker_id,),
            ).fetchone()
            if row is None or row["revoked"]:
                raise ControlPlaneError("worker authentication failed")
            candidate = hashlib.sha256(secret.encode()).hexdigest() if isinstance(secret, str) else ""
            if not hmac.compare_digest(candidate, row["secret_hash"]):
                raise ControlPlaneError("worker authentication failed")
            provisioned = set(json.loads(row["capabilities_json"]))
            if not set(caps).issubset(provisioned):
                raise Conflict("heartbeat cannot add capabilities not provisioned by operator")
            status = "draining" if row["status"] == "draining" else "ready"
            db.execute(
                "UPDATE workers SET status=?,last_seen=?,lease_until=? WHERE worker_id=?",
                (status, stamp, stamp + ttl, worker_id),
            )
            db.commit()
        return stamp + ttl

    def create_job(
        self, payload: dict[str, Any], *, required_capability: str | None = None,
        max_attempts: int = 3, now: float | None = None,
    ) -> str:
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not 1 <= max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10")
        if required_capability is not None:
            required_capability = self._validate_capabilities([required_capability])[0]
        encoded = self._bounded_json(payload, self.MAX_PAYLOAD_BYTES, "payload")
        stamp = self._stamp(now)
        job = "job_" + uuid.uuid4().hex
        with closing(self._connect()) as db:
            db.execute(
                "INSERT INTO jobs(job_id,payload_json,required_capability,status,max_attempts,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (job, encoded, required_capability, "queued", max_attempts, stamp, stamp),
            )
        return job

    def lease_next_job(
        self, worker_id: str, secret: str, *, lease_seconds: int = 60,
        now: float | None = None,
    ) -> dict[str, Any] | None:
        stamp = self._stamp(now)
        if not isinstance(lease_seconds, int) or isinstance(lease_seconds, bool) or not 10 <= lease_seconds <= 600:
            raise ValueError("lease_seconds must be between 10 and 600 seconds")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            worker = db.execute(
                "SELECT * FROM workers WHERE worker_id=? AND revoked=0", (worker_id,)
            ).fetchone()
            if worker is None:
                raise NotFound("worker not found")
            candidate = hashlib.sha256(secret.encode()).hexdigest() if isinstance(secret, str) else ""
            if not hmac.compare_digest(candidate, worker["secret_hash"]):
                raise ControlPlaneError("worker authentication failed")
            if worker["status"] not in ("ready", "busy") or worker["lease_until"] <= stamp:
                raise Conflict("worker is not healthy or heartbeat expired")
            active = db.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE worker_id=? AND status IN ('leased','running')",
                (worker_id,),
            ).fetchone()["n"]
            if active:
                db.commit()
                raise Conflict("worker already owns an active job")
            caps = set(json.loads(worker["capabilities_json"]))
            jobs = db.execute(
                "SELECT * FROM jobs WHERE status='queued' AND attempts<max_attempts ORDER BY created_at,job_id"
            ).fetchall()
            job = next((r for r in jobs if r["required_capability"] is None or r["required_capability"] in caps), None)
            if job is None:
                db.commit()
                return None
            attempt = uuid.uuid4().hex
            token = secrets.token_urlsafe(32)
            expires = stamp + lease_seconds
            changed = db.execute(
                "UPDATE jobs SET status='leased',worker_id=?,attempt_id=?,lease_token_hash=?,lease_until=?,attempts=attempts+1,updated_at=? WHERE job_id=? AND status='queued'",
                (worker_id, attempt, hashlib.sha256(token.encode()).hexdigest(), expires, stamp, job["job_id"]),
            ).rowcount
            if changed != 1:
                db.rollback()
                raise Conflict("job claimed concurrently; retry poll")
            db.execute("UPDATE workers SET status='busy' WHERE worker_id=?", (worker_id,))
            db.commit()
            return {
                "job_id": job["job_id"], "attempt_id": attempt,
                "lease_token": token, "lease_until": expires,
                "payload": json.loads(job["payload_json"]),
            }

    @staticmethod
    def _check_lease(row, worker_id: str, attempt_id: str, token: str, now: float, expected: str) -> None:
        if row is None:
            raise NotFound("job not found")
        digest = hashlib.sha256(token.encode()).hexdigest()
        if row["status"] != expected or row["worker_id"] != worker_id or row["attempt_id"] != attempt_id:
            raise Conflict("job state or lease owner mismatch")
        if row["lease_until"] is None or row["lease_until"] <= now:
            raise Conflict("job lease expired")
        if row["lease_token_hash"] is None or not hmac.compare_digest(digest, row["lease_token_hash"]):
            raise ControlPlaneError("invalid lease token")

    def start_job(
        self, worker_id: str, job_id: str, attempt_id: str, lease_token: str,
        *, now: float | None = None,
    ) -> None:
        stamp = self._stamp(now)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            self._check_lease(row, worker_id, attempt_id, lease_token, stamp, "leased")
            worker = db.execute(
                "SELECT revoked,lease_until FROM workers WHERE worker_id=?", (worker_id,)
            ).fetchone()
            if worker is None or worker["revoked"] or worker["lease_until"] <= stamp:
                raise Conflict("worker heartbeat expired or worker revoked")
            db.execute("UPDATE jobs SET status='running',updated_at=? WHERE job_id=?", (stamp, job_id))
            db.commit()

    def renew_job_lease(
        self, worker_id: str, job_id: str, attempt_id: str, lease_token: str,
        *, lease_seconds: int = 60, now: float | None = None,
    ) -> float:
        stamp = self._stamp(now)
        if not isinstance(lease_seconds, int) or isinstance(lease_seconds, bool) or not 10 <= lease_seconds <= 600:
            raise ValueError("lease_seconds must be between 10 and 600 seconds")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise NotFound("job not found")
            if row["status"] not in ("leased", "running"):
                raise Conflict("job is not active")
            self._check_lease(row, worker_id, attempt_id, lease_token, stamp, row["status"])
            worker = db.execute(
                "SELECT revoked,lease_until FROM workers WHERE worker_id=?", (worker_id,)
            ).fetchone()
            if worker is None or worker["revoked"] or worker["lease_until"] <= stamp:
                raise Conflict("worker heartbeat expired or worker revoked")
            expires = stamp + lease_seconds
            db.execute("UPDATE jobs SET lease_until=?,updated_at=? WHERE job_id=?", (expires, stamp, job_id))
            db.commit()
            return expires

    def finish_job(
        self, worker_id: str, job_id: str, attempt_id: str, lease_token: str,
        *, result: dict[str, Any] | None = None, error_code: str | None = None,
        now: float | None = None,
    ) -> None:
        if (result is None) == (error_code is None):
            raise ValueError("provide exactly one of result or error_code")
        if error_code is not None and (
            not isinstance(error_code, str) or not error_code or len(error_code) > 100
        ):
            raise ValueError("error_code must be a non-empty string of at most 100 characters")
        encoded_result = self._bounded_json(result, self.MAX_RESULT_BYTES, "result") if result is not None else None
        stamp = self._stamp(now)
        terminal = "succeeded" if result is not None else "failed"
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            self._check_lease(row, worker_id, attempt_id, lease_token, stamp, "running")
            worker = db.execute(
                "SELECT revoked,lease_until,status FROM workers WHERE worker_id=?", (worker_id,)
            ).fetchone()
            if worker is None or worker["revoked"] or worker["lease_until"] <= stamp:
                raise Conflict("worker heartbeat expired or worker revoked")
            db.execute(
                "UPDATE jobs SET status=?,result_json=?,error_code=?,lease_token_hash=NULL,lease_until=NULL,updated_at=? WHERE job_id=?",
                (terminal, encoded_result, error_code, stamp, job_id),
            )
            next_status = "draining" if worker["status"] == "draining" else "ready"
            db.execute(
                "UPDATE workers SET status=? WHERE worker_id=? AND revoked=0",
                (next_status, worker_id),
            )
            db.commit()

    def cancel_job(self, job_id: str, *, now: float | None = None) -> None:
        """Operator-only cancellation. Terminal jobs cannot be changed."""
        stamp = self._stamp(now)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,worker_id FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise NotFound("job not found")
            if row["status"] in ("succeeded", "failed", "cancelled"):
                raise Conflict("terminal job cannot be cancelled")
            db.execute(
                "UPDATE jobs SET status='cancelled',worker_id=NULL,attempt_id=NULL,lease_token_hash=NULL,lease_until=NULL,error_code='cancelled_by_operator',updated_at=? WHERE job_id=?",
                (stamp, job_id),
            )
            if row["worker_id"] is not None:
                db.execute(
                    "UPDATE workers SET status=CASE WHEN status='draining' THEN 'draining' ELSE 'ready' END "
                    "WHERE worker_id=? AND revoked=0 AND lease_until>?",
                    (row["worker_id"], stamp),
                )
            db.commit()

    def get_job_status(self, job_id: str) -> dict[str, Any]:
        """Return safe metadata only; never expose payloads or lease credentials."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT job_id,status,worker_id,attempts,max_attempts,error_code,created_at,updated_at "
                "FROM jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        if row is None:
            raise NotFound("job not found")
        return dict(row)

    def recover_expired_jobs(self, *, now: float | None = None) -> int:
        stamp = self._stamp(now)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                "UPDATE jobs SET status=CASE WHEN attempts<max_attempts THEN 'queued' ELSE 'failed' END,"
                "worker_id=NULL,attempt_id=NULL,lease_token_hash=NULL,lease_until=NULL,"
                "error_code=CASE WHEN attempts<max_attempts THEN NULL ELSE 'lease_expired_retry_limit' END,"
                "updated_at=? WHERE status IN ('leased','running') AND lease_until<=?",
                (stamp, stamp),
            ).rowcount
            db.execute(
                "UPDATE workers SET status='offline' WHERE lease_until<=? AND status NOT IN ('draining') AND revoked=0",
                (stamp,),
            )
            db.commit()
            return count
