import tempfile
import unittest
from pathlib import Path

from jassim_cloud.control_plane import Conflict, ControlPlane, ControlPlaneError, NotFound


class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cp = ControlPlane(Path(self.tmp.name) / "state.sqlite3")
        self.worker, self.secret = self.cp.provision_worker(["qwen2.5:1.5b"], now=100)
        self.cp.heartbeat(self.worker, self.secret, ["qwen2.5:1.5b"], now=100)

    def tearDown(self):
        self.tmp.cleanup()

    def _leased_running_job(self, *, now=101, lease_seconds=60):
        job = self.cp.create_job({"prompt": "hello"}, now=now)
        lease = self.cp.lease_next_job(
            self.worker, self.secret, lease_seconds=lease_seconds, now=now + 1
        )
        self.cp.start_job(
            self.worker, job, lease["attempt_id"], lease["lease_token"], now=now + 2
        )
        return job, lease

    def test_authentication_and_capability_filter(self):
        self.assertTrue(self.cp.authenticate(self.worker, self.secret))
        self.assertFalse(self.cp.authenticate(self.worker, "wrong"))
        self.cp.create_job({"prompt": "hello"}, required_capability="other", now=101)
        self.assertIsNone(self.cp.lease_next_job(self.worker, self.secret, now=102))

    def test_heartbeat_cannot_escalate_capabilities(self):
        with self.assertRaises(Conflict):
            self.cp.heartbeat(self.worker, self.secret, ["qwen2.5:1.5b", "admin"], now=101)
        with self.assertRaises(ValueError):
            self.cp.heartbeat(self.worker, self.secret, [" "], now=101)

    def test_worker_cannot_lease_multiple_active_jobs(self):
        self.cp.create_job({"prompt": "first"}, now=101)
        self.cp.create_job({"prompt": "second"}, now=102)
        first = self.cp.lease_next_job(self.worker, self.secret, now=103)
        self.assertIsNotNone(first)
        with self.assertRaises(Conflict):
            self.cp.lease_next_job(self.worker, self.secret, now=104)

    def test_lease_lifecycle_and_replay_rejection(self):
        job = self.cp.create_job({"prompt": "hello"}, required_capability="qwen2.5:1.5b", now=101)
        lease = self.cp.lease_next_job(self.worker, self.secret, now=102)
        self.assertEqual(lease["job_id"], job)
        self.cp.start_job(self.worker, job, lease["attempt_id"], lease["lease_token"], now=103)
        self.cp.finish_job(
            self.worker, job, lease["attempt_id"], lease["lease_token"],
            result={"text": "hi"}, now=104,
        )
        self.assertEqual(self.cp.get_job_status(job)["status"], "succeeded")
        with self.assertRaises(Conflict):
            self.cp.start_job(self.worker, job, lease["attempt_id"], lease["lease_token"], now=105)

    def test_expired_lease_is_requeued_once(self):
        job = self.cp.create_job({"prompt": "hello"}, now=101)
        lease = self.cp.lease_next_job(self.worker, self.secret, lease_seconds=10, now=102)
        self.assertEqual(self.cp.recover_expired_jobs(now=113), 1)
        self.assertEqual(self.cp.recover_expired_jobs(now=114), 0)
        retry = self.cp.lease_next_job(self.worker, self.secret, now=115)
        self.assertEqual(retry["job_id"], job)
        self.assertNotEqual(retry["attempt_id"], lease["attempt_id"])

    def test_expired_worker_cannot_claim(self):
        self.cp.create_job({"prompt": "x"}, now=101)
        with self.assertRaises(Conflict):
            self.cp.lease_next_job(self.worker, self.secret, now=200)

    def test_lease_renewal_and_safe_status(self):
        job, lease = self._leased_running_job(now=101, lease_seconds=10)
        expiry = self.cp.renew_job_lease(
            self.worker, job, lease["attempt_id"], lease["lease_token"],
            lease_seconds=30, now=104,
        )
        self.assertEqual(expiry, 134)
        status = self.cp.get_job_status(job)
        self.assertEqual(status["status"], "running")
        self.assertNotIn("payload_json", status)
        self.assertNotIn("lease_token", status)

    def test_cancel_active_job_invalidates_lease(self):
        job, lease = self._leased_running_job()
        self.cp.cancel_job(job, now=104)
        self.assertEqual(self.cp.get_job_status(job)["status"], "cancelled")
        with self.assertRaises(Conflict):
            self.cp.renew_job_lease(
                self.worker, job, lease["attempt_id"], lease["lease_token"], now=105
            )
        with self.assertRaises(Conflict):
            self.cp.cancel_job(job, now=106)

    def test_secret_rotation_invalidates_old_credential_and_active_lease(self):
        job, lease = self._leased_running_job()
        new_secret = self.cp.rotate_worker_secret(self.worker, now=104)
        self.assertFalse(self.cp.authenticate(self.worker, self.secret))
        self.assertTrue(self.cp.authenticate(self.worker, new_secret))
        self.assertEqual(self.cp.get_job_status(job)["status"], "queued")
        with self.assertRaises(ControlPlaneError):
            self.cp.heartbeat(self.worker, self.secret, ["qwen2.5:1.5b"], now=105)
        self.cp.heartbeat(self.worker, new_secret, ["qwen2.5:1.5b"], now=105)
        with self.assertRaises(Conflict):
            self.cp.finish_job(
                self.worker, job, lease["attempt_id"], lease["lease_token"],
                result={"ok": True}, now=106,
            )

    def test_revocation_is_permanent(self):
        self.cp.revoke_worker(self.worker, now=101)
        self.assertFalse(self.cp.authenticate(self.worker, self.secret))
        with self.assertRaises(ControlPlaneError):
            self.cp.heartbeat(self.worker, self.secret, ["qwen2.5:1.5b"], now=102)
        with self.assertRaises(Conflict):
            self.cp.rotate_worker_secret(self.worker, now=103)

    def test_job_payload_size_is_bounded(self):
        with self.assertRaises(ValueError):
            self.cp.create_job({"large": "x" * (ControlPlane.MAX_PAYLOAD_BYTES + 1)}, now=101)

    def test_missing_job_status(self):
        with self.assertRaises(NotFound):
            self.cp.get_job_status("job_missing")


if __name__ == "__main__":
    unittest.main()
