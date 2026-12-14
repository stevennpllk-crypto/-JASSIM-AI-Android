import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from worker import unity_worker
from worker.unity_preflight import validate_android_support, validate_editor_version, validate_unity_android_installation


class UnityWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.project = self.root / "UnityProject"
        (self.project / "Assets").mkdir(parents=True)
        (self.project / "ProjectSettings").mkdir()
        (self.project / "ProjectSettings" / "ProjectVersion.txt").write_text(
            "m_EditorVersion: 6000.0.0f1\n", encoding="utf-8"
        )
        self.editor = self.root / "Unity"
        self.editor.write_text("test executable placeholder", encoding="utf-8")
        self.artifacts = self.root / "artifacts"
        self.patches = [
            patch.object(unity_worker, "API_URL", "https://api.example.test"),
            patch.object(unity_worker, "WORKER_TOKEN", "test-worker-secret"),
            patch.object(unity_worker, "UNITY_EDITOR", str(self.editor)),
            patch.object(unity_worker, "UNITY_PROJECT", self.project),
            patch.object(unity_worker, "ARTIFACT_DIR", self.artifacts),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def write_unity_player_apk(self, path, *, unity_runtime=True, unity_data=True):
        entries = {
            "AndroidManifest.xml": b"manifest",
            "classes.dex": b"dex",
        }
        if unity_runtime:
            entries["lib/arm64-v8a/libunity.so"] = b"unity-runtime"
        if unity_data:
            entries["assets/bin/Data/globalgamemanagers"] = b"unity-player-data"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
            archive.writestr("assets/padding.bin", b"x" * 12000)

    def test_config_requires_https_secret_and_unity_project(self):
        unity_worker.validate_config()
        with patch.object(unity_worker, "API_URL", "http://api.example.test"):
            with self.assertRaisesRegex(unity_worker.WorkerError, "HTTPS"):
                unity_worker.validate_config()

    def test_rejects_unknown_operation_before_launch(self):
        job = {"job_id": "a" * 24, "operation": "shell.exec", "payload": {}}
        with patch.object(unity_worker.subprocess, "run") as run:
            with self.assertRaisesRegex(unity_worker.WorkerError, "unsupported_operation"):
                unity_worker.run_job(job)
            run.assert_not_called()

    def test_rejects_malformed_job_id(self):
        with self.assertRaisesRegex(unity_worker.WorkerError, "invalid_job_id"):
            unity_worker.run_job({"job_id": "../bad", "operation": "project.create"})

    def test_job_id_validation_accepts_only_opaque_route_safe_ids(self):
        self.assertTrue(unity_worker.is_valid_job_id("a" * 24))
        self.assertTrue(unity_worker.is_valid_job_id("A1_-" * 6))
        for value in ("../" + "a" * 21, "a" * 23, "a" * 25, "a" * 23 + "/", None):
            with self.subTest(value=value):
                self.assertFalse(unity_worker.is_valid_job_id(value))

    def test_rejects_invalid_project_id_before_launch(self):
        for project_id in ("../outside", "contains/slash", "", "x" * 65, None):
            job = {"job_id": "p" * 24, "project_id": project_id,
                   "operation": "build.android", "payload": {"scene_name": "Main"}}
            with self.subTest(project_id=project_id):
                with patch.object(unity_worker.subprocess, "run") as run:
                    with self.assertRaisesRegex(unity_worker.WorkerError, "invalid_project_id"):
                        unity_worker.run_job(job)
                    run.assert_not_called()

    def test_editor_is_invoked_with_fixed_arguments_without_shell(self):
        job = {
            "job_id": "b" * 24,
            "project_id": "demo",
            "operation": "project.create",
            "payload": {"scene_name": "Main"},
        }
        with patch.object(
            unity_worker.subprocess, "run",
            return_value=SimpleNamespace(returncode=0, stdout="ok"),
        ) as run:
            result = unity_worker.run_job(job)
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], str(self.editor))
        self.assertIn("-batchmode", args[0])
        self.assertIn("Jassim.Editor.EngineJobEntrypoint.Run", args[0])
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["cwd"], str(self.project))
        self.assertEqual(result, "Unity operation completed: project.create")

    def test_prepare_job_assets_resolves_registered_glb_reference(self):
        cached = self.root / "earth.glb"
        cached.write_bytes(b"verified")
        job = {
            "user_id": "user-a",
            "project_id": "project-a",
            "payload": {"models": [{"name": "Earth", "asset_id": "earth-v1", "sha256": "a" * 64}]},
        }
        with patch.object(unity_worker, "download_glb_asset", return_value=cached) as download:
            prepared = unity_worker.prepare_job_assets(job)
        download.assert_called_once_with("user-a", "project-a", "earth-v1", "a" * 64)
        model = prepared["payload"]["models"][0]
        self.assertTrue(model["uri"].startswith("streamingassets://JASSIMModels/"))
        packaged = self.project / "Assets" / "StreamingAssets" / model["uri"].removeprefix("streamingassets://")
        self.assertEqual(packaged.read_bytes(), b"verified")
        self.assertNotIn("file://", model["uri"])
        self.assertNotIn("asset_id", model)
        self.assertNotIn("sha256", model)
        self.assertIn("asset_id", job["payload"]["models"][0])

    def test_prepare_job_assets_rejects_non_array_models(self):
        with self.assertRaisesRegex(unity_worker.WorkerError, "invalid_models_payload"):
            unity_worker.prepare_job_assets({"payload": {"models": {}}})

    def test_editor_preflight_requires_exact_project_version(self):
        result = validate_editor_version(
            self.editor, self.project,
            runner=lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout="Unity Editor version: 6000.0.0f1"
            ),
        )
        self.assertEqual(result, "6000.0.0f1")

    def test_editor_preflight_rejects_version_mismatch(self):
        with self.assertRaisesRegex(RuntimeError, "version mismatch"):
            validate_editor_version(
                self.editor, self.project,
                runner=lambda *args, **kwargs: SimpleNamespace(
                    returncode=0, stdout="Unity Editor version: 6000.1.0f1"
                ),
            )

    def test_worker_installation_preflight_checks_editor_and_android_module(self):
        module = self.editor.parent / "Data" / "PlaybackEngines" / "AndroidPlayer"
        module.mkdir(parents=True)
        result = validate_unity_android_installation(
            self.editor, self.project,
            runner=lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout="Unity Editor version: 6000.0.0f1"
            ),
        )
        self.assertEqual(result["unity_version"], "6000.0.0f1")
        self.assertEqual(result["android_module"], str(module))

    def test_android_preflight_rejects_missing_build_support(self):
        with self.assertRaisesRegex(RuntimeError, "Android Build Support is missing"):
            validate_android_support(self.editor)

    def test_android_build_requires_real_unity_player_apk(self):
        module = self.editor.parent / "Data" / "PlaybackEngines" / "AndroidPlayer"
        module.mkdir(parents=True)
        job = {"job_id": "c" * 24, "project_id": "project-c", "operation": "build.android", "payload": {"scene_name": "Main"}}

        def successful_editor(args, **kwargs):
            output_path = Path(kwargs["env"]["JASSIM_ENGINE_OUTPUT_APK"])
            self.write_unity_player_apk(output_path)
            return SimpleNamespace(returncode=0, stdout="build complete")

        with patch.object(unity_worker.subprocess, "run", side_effect=successful_editor), patch.object(
            unity_worker, "upload_android_artifact",
            return_value="https://api.example/api/engine/jobs/" + ("c" * 24) + "/artifact",
        ) as upload:
            result = unity_worker.run_job(job)
        self.assertIn("Unity Android Player APK built and stored", result)
        self.assertIn("/artifact", result)
        upload.assert_called_once()
        self.assertGreaterEqual((self.artifacts / ("c" * 24 + ".apk")).stat().st_size, 10240)

    def test_android_build_rejects_webview_shell_before_upload(self):
        module = self.editor.parent / "Data" / "PlaybackEngines" / "AndroidPlayer"
        module.mkdir(parents=True)
        job = {"job_id": "e" * 24, "project_id": "project-e", "operation": "build.android", "payload": {"scene_name": "Main"}}

        def shell_editor(args, **kwargs):
            output_path = Path(kwargs["env"]["JASSIM_ENGINE_OUTPUT_APK"])
            self.write_unity_player_apk(output_path, unity_runtime=False)
            return SimpleNamespace(returncode=0, stdout="build complete")

        with patch.object(unity_worker.subprocess, "run", side_effect=shell_editor), patch.object(
            unity_worker, "upload_android_artifact"
        ) as upload:
            with self.assertRaisesRegex(unity_worker.WorkerError, "libunity.so"):
                unity_worker.run_job(job)
        upload.assert_not_called()

    def test_android_build_fails_if_editor_does_not_produce_apk(self):
        module = self.editor.parent / "Data" / "PlaybackEngines" / "AndroidPlayer"
        module.mkdir(parents=True)
        job = {"job_id": "d" * 24, "project_id": "project-d", "operation": "build.android", "payload": {"scene_name": "Main"}}
        self.artifacts.mkdir(parents=True, exist_ok=True)
        stale_apk = self.artifacts / ("d" * 24 + ".apk")
        self.write_unity_player_apk(stale_apk)
        with patch.object(
            unity_worker.subprocess, "run",
            return_value=SimpleNamespace(returncode=0, stdout="no output"),
        ):
            with self.assertRaisesRegex(unity_worker.WorkerError, "APK is missing"):
                unity_worker.run_job(job)


if __name__ == "__main__":
    unittest.main()
