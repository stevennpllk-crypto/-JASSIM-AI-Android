import tempfile
import unittest
from pathlib import Path
from jassim_cloud.control_plane import Conflict, ControlPlane


class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.cp=ControlPlane(Path(self.tmp.name)/"state.sqlite3")
        self.worker,self.secret=self.cp.provision_worker(["qwen2.5:1.5b"],now=100)
        self.cp.heartbeat(self.worker,self.secret,["qwen2.5:1.5b"],now=100)

    def tearDown(self):
        self.tmp.cleanup()

    def test_authentication_and_capability_filter(self):
        self.assertTrue(self.cp.authenticate(self.worker,self.secret))
        self.assertFalse(self.cp.authenticate(self.worker,"wrong"))
        self.cp.create_job({"prompt":"hello"},required_capability="other",now=101)
        self.assertIsNone(self.cp.lease_next_job(self.worker,self.secret,now=102))

    def test_lease_lifecycle_and_replay_rejection(self):
        job=self.cp.create_job({"prompt":"hello"},required_capability="qwen2.5:1.5b",now=101)
        lease=self.cp.lease_next_job(self.worker,self.secret,now=102)
        self.assertEqual(lease["job_id"],job)
        self.cp.start_job(self.worker,job,lease["attempt_id"],lease["lease_token"],now=103)
        self.cp.finish_job(self.worker,job,lease["attempt_id"],lease["lease_token"],result={"text":"hi"},now=104)
        with self.assertRaises(Conflict):
            self.cp.start_job(self.worker,job,lease["attempt_id"],lease["lease_token"],now=105)

    def test_expired_lease_is_requeued_once(self):
        job=self.cp.create_job({"prompt":"hello"},now=101)
        lease=self.cp.lease_next_job(self.worker,self.secret,lease_seconds=10,now=102)
        self.assertEqual(self.cp.recover_expired_jobs(now=113),1)
        self.assertEqual(self.cp.recover_expired_jobs(now=114),0)
        retry=self.cp.lease_next_job(self.worker,self.secret,now=115)
        self.assertEqual(retry["job_id"],job)
        self.assertNotEqual(retry["attempt_id"],lease["attempt_id"])

    def test_expired_worker_cannot_claim(self):
        self.cp.create_job({"prompt":"x"},now=101)
        with self.assertRaises(Conflict):
            self.cp.lease_next_job(self.worker,self.secret,now=200)


if __name__=="__main__":
    unittest.main()
