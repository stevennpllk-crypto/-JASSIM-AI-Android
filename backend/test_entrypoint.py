import importlib.util
import os
import signal
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class FakeProcess:
    def __init__(self, returncode=None):
        self.returncode = returncode
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True
        self.returncode = -9


class EntrypointStartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        with patch.dict(os.environ, {"JASSIM_DATA_DIR": self.temp.name}):
            path = Path(__file__).with_name("entrypoint.py")
            spec = importlib.util.spec_from_file_location("jassim_entrypoint_test", path)
            self.entrypoint = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.entrypoint)

    def tearDown(self):
        self.temp.cleanup()

    def test_local_ollama_starts_model_setup_in_background(self):
        module = self.entrypoint
        fake_ollama = FakeProcess()
        fake_thread = Mock()
        account = SimpleNamespace(
            pw_uid=10002,
            pw_gid=10002,
            pw_dir=str(Path(self.temp.name) / "ollama-home"),
        )

        with patch.object(module.pwd, "getpwnam", return_value=account), \
             patch.object(module.os, "chown"), \
             patch.dict(module.os.environ, {"OLLAMA_MODELS": str(Path(self.temp.name) / "ollama-models")}), \
             patch.object(module.subprocess, "Popen", return_value=fake_ollama) as spawn, \
             patch.object(module.threading, "Thread", return_value=fake_thread) as thread_factory:
            module.start_local_ollama()

        spawn.assert_called_once()
        self.assertEqual(spawn.call_args.args[0], ["ollama", "serve"])
        self.assertEqual(spawn.call_args.kwargs["env"]["HOME"], account.pw_dir)
        self.assertEqual(spawn.call_args.kwargs["env"]["USER"], "ollama")
        self.assertEqual(
            (spawn.call_args.kwargs["user"], spawn.call_args.kwargs["group"], spawn.call_args.kwargs["extra_groups"]),
            (10002, 10002, ()),
        )
        thread_factory.assert_called_once()
        self.assertTrue(thread_factory.call_args.kwargs["daemon"])
        fake_thread.start.assert_called_once()
        self.assertIs(module.ollama_process, fake_ollama)

    def test_api_starts_without_waiting_for_model_setup(self):
        module = self.entrypoint
        module.LOCAL_OLLAMA = True
        module.shutdown_event.clear()
        api = FakeProcess()
        old_term = signal.getsignal(signal.SIGTERM)
        old_int = signal.getsignal(signal.SIGINT)
        try:
            # main() owns a persistent watchdog loop. In this unit test, let
            # one monitoring cycle run, then simulate an orderly shutdown.
            with patch.object(module, "start_local_ollama") as start_model, \
                 patch.object(module.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=10001, pw_gid=10001)), \
                 patch.object(module.os, "chown"), \
                 patch.object(module.subprocess, "Popen", return_value=api) as spawn, \
                 patch.object(module.shutdown_event, "wait", side_effect=[False, True]):
                self.assertEqual(module.main(), 0)
            start_model.assert_called_once()
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0], [module.sys.executable, "/app/server.py"])
            self.assertEqual(
                (spawn.call_args.kwargs["user"], spawn.call_args.kwargs["group"], spawn.call_args.kwargs["extra_groups"]),
                (10001, 10001, ()),
            )
        finally:
            signal.signal(signal.SIGTERM, old_term)
            signal.signal(signal.SIGINT, old_int)

    def test_model_download_runs_as_ollama_user(self):
        module = self.entrypoint
        module.shutdown_event.clear()
        module.ollama_process = FakeProcess()
        module.ollama_pull_process = None
        empty = {"models": []}
        installed = {"models": [{"name": module.OLLAMA_MODEL}]}

        with patch.object(module, "ollama_json", side_effect=[empty, empty, installed]), \
             patch.object(module.pwd, "getpwnam", return_value=SimpleNamespace(
                 pw_uid=10002, pw_gid=10002,
                 pw_dir=str(Path(self.temp.name) / "ollama-home")
             )), \
             patch.object(module.subprocess, "Popen", return_value=FakeProcess()) as spawn:
            module.ensure_private_model({"OLLAMA_MODELS": "/tmp/ollama-models"})

        spawn.assert_called_once()
        self.assertEqual(spawn.call_args.args[0], ["ollama", "pull", module.OLLAMA_MODEL])
        self.assertEqual(spawn.call_args.kwargs["env"]["HOME"], str(Path(self.temp.name) / "ollama-home"))
        self.assertEqual(spawn.call_args.kwargs["env"]["USER"], "ollama")
        self.assertEqual(
            (spawn.call_args.kwargs["user"], spawn.call_args.kwargs["group"], spawn.call_args.kwargs["extra_groups"]),
            (10002, 10002, ()),
        )
        self.assertIsNone(module.ollama_pull_process)


if __name__ == "__main__":
    unittest.main()
