"""JASSIM-owned worker registry and lease-based job queue.

Transport-agnostic core: no network routes are exposed here. An authenticated
API adapter must be implemented and reviewed before remote access is enabled.
"""
from __future__ import annotations
import hashlib, hmac, json, secrets, sqlite3, time, uuid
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
        db=sqlite3.connect(self.database, timeout=10, isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value,separators=(",",":"),sort_keys=True)

    def provision_worker(self, capabilities: list[str], *, now: float | None=None) -> tuple[str,str]:
        """Local/operator-only provisioning. Secret is returned once."""
        if not capabilities or any(not isinstance(x,str) or not x or len(x)>100 for x in capabilities):
            raise ValueError("capabilities must contain non-empty strings")
        worker="wrk_"+uuid.uuid4().hex
        secret=secrets.token_urlsafe(32)
        stamp=time.time() if now is None else now
        digest=hashlib.sha256(secret.encode()).hexdigest()
        with closing(self._connect()) as db:
            db.execute("INSERT INTO workers(worker_id,secret_hash,status,capabilities_json,last_seen,lease_until,created_at) VALUES(?,?,?,?,?,?,?)",
                       (worker,digest,"offline",self._json(sorted(set(capabilities))),0,0,stamp))
        return worker,secret

    def authenticate(self, worker_id: str, secret: str) -> bool:
        with closing(self._connect()) as db:
            row=db.execute("SELECT secret_hash,revoked FROM workers WHERE worker_id=?",(worker_id,)).fetchone()
        if row is None or row["revoked"]:
            return False
        return hmac.compare_digest(hashlib.sha256(secret.encode()).hexdigest(),row["secret_hash"])

    def heartbeat(self, worker_id: str, secret: str, capabilities: list[str], *, ttl: int=45, now: float | None=None) -> float:
        stamp=time.time() if now is None else now
        if ttl<10 or ttl>300: raise ValueError("ttl must be between 10 and 300 seconds")
        if not self.authenticate(worker_id,secret): raise ControlPlaneError("worker authentication failed")
        with closing(self._connect()) as db:
            row=db.execute("SELECT status FROM workers WHERE worker_id=?",(worker_id,)).fetchone()
            if row is None: raise NotFound("worker not found")
            status="draining" if row["status"]=="draining" else "ready"
            db.execute("UPDATE workers SET status=?,capabilities_json=?,last_seen=?,lease_until=? WHERE worker_id=?",
                       (status,self._json(sorted(set(capabilities))),stamp,stamp+ttl,worker_id))
        return stamp+ttl

    def create_job(self, payload: dict[str,Any], *, required_capability: str | None=None, max_attempts: int=3, now: float | None=None) -> str:
        if not isinstance(payload,dict) or max_attempts<1 or max_attempts>10: raise ValueError("invalid job payload or max_attempts")
        stamp=time.time() if now is None else now
        job="job_"+uuid.uuid4().hex
        with closing(self._connect()) as db:
            db.execute("INSERT INTO jobs(job_id,payload_json,required_capability,status,max_attempts,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                       (job,self._json(payload),required_capability,"queued",max_attempts,stamp,stamp))
        return job

    def lease_next_job(self, worker_id: str, secret: str, *, lease_seconds: int=60, now: float | None=None) -> dict[str,Any] | None:
        stamp=time.time() if now is None else now
        if lease_seconds<10 or lease_seconds>600: raise ValueError("lease_seconds must be between 10 and 600")
        if not self.authenticate(worker_id,secret): raise ControlPlaneError("worker authentication failed")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            worker=db.execute("SELECT status,capabilities_json,lease_until FROM workers WHERE worker_id=? AND revoked=0",(worker_id,)).fetchone()
            if worker is None: raise NotFound("worker not found")
            if worker["status"] not in ("ready","busy") or worker["lease_until"]<=stamp: raise Conflict("worker is not healthy or heartbeat expired")
            caps=set(json.loads(worker["capabilities_json"]))
            jobs=db.execute("SELECT * FROM jobs WHERE status='queued' AND attempts<max_attempts ORDER BY created_at,job_id").fetchall()
            job=next((r for r in jobs if r["required_capability"] is None or r["required_capability"] in caps),None)
            if job is None:
                db.commit()
                return None
            attempt=uuid.uuid4().hex
            token=secrets.token_urlsafe(32)
            expires=stamp+lease_seconds
            changed=db.execute("UPDATE jobs SET status='leased',worker_id=?,attempt_id=?,lease_token_hash=?,lease_until=?,attempts=attempts+1,updated_at=? WHERE job_id=? AND status='queued'",
                               (worker_id,attempt,hashlib.sha256(token.encode()).hexdigest(),expires,stamp,job["job_id"])).rowcount
            if changed!=1:
                db.rollback()
                raise Conflict("job claimed concurrently; retry poll")
            db.execute("UPDATE workers SET status='busy' WHERE worker_id=?",(worker_id,))
            db.commit()
            return {"job_id":job["job_id"],"attempt_id":attempt,"lease_token":token,"lease_until":expires,"payload":json.loads(job["payload_json"])}

    @staticmethod
    def _check_lease(row, worker_id: str, attempt_id: str, token: str, now: float, expected: str) -> None:
        if row is None: raise NotFound("job not found")
        digest=hashlib.sha256(token.encode()).hexdigest()
        if row["status"]!=expected or row["worker_id"]!=worker_id or row["attempt_id"]!=attempt_id: raise Conflict("job state or lease owner mismatch")
        if row["lease_until"] is None or row["lease_until"]<=now: raise Conflict("job lease expired")
        if row["lease_token_hash"] is None or not hmac.compare_digest(digest,row["lease_token_hash"]): raise ControlPlaneError("invalid lease token")

    def start_job(self, worker_id: str, job_id: str, attempt_id: str, lease_token: str, *, now: float | None=None) -> None:
        stamp=time.time() if now is None else now
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM jobs WHERE job_id=?",(job_id,)).fetchone()
            self._check_lease(row,worker_id,attempt_id,lease_token,stamp,"leased")
            db.execute("UPDATE jobs SET status='running',updated_at=? WHERE job_id=?",(stamp,job_id))
            db.commit()

    def finish_job(self, worker_id: str, job_id: str, attempt_id: str, lease_token: str, *, result: dict[str,Any] | None=None, error_code: str | None=None, now: float | None=None) -> None:
        if (result is None)==(error_code is None): raise ValueError("provide exactly one of result or error_code")
        stamp=time.time() if now is None else now
        terminal="succeeded" if result is not None else "failed"
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM jobs WHERE job_id=?",(job_id,)).fetchone()
            self._check_lease(row,worker_id,attempt_id,lease_token,stamp,"running")
            db.execute("UPDATE jobs SET status=?,result_json=?,error_code=?,lease_token_hash=NULL,lease_until=NULL,updated_at=? WHERE job_id=?",
                       (terminal,self._json(result) if result is not None else None,error_code,stamp,job_id))
            db.execute("UPDATE workers SET status='ready' WHERE worker_id=? AND revoked=0",(worker_id,))
            db.commit()

    def recover_expired_jobs(self, *, now: float | None=None) -> int:
        stamp=time.time() if now is None else now
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            count=db.execute("UPDATE jobs SET status=CASE WHEN attempts<max_attempts THEN 'queued' ELSE 'failed' END,worker_id=NULL,attempt_id=NULL,lease_token_hash=NULL,lease_until=NULL,error_code=CASE WHEN attempts<max_attempts THEN NULL ELSE 'lease_expired_retry_limit' END,updated_at=? WHERE status IN ('leased','running') AND lease_until<=?",
                            (stamp,stamp)).rowcount
            db.execute("UPDATE workers SET status='offline' WHERE lease_until<=? AND status!='draining'",(stamp,))
            db.commit()
            return count
