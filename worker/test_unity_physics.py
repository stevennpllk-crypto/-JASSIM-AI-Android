import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "unity" / "JASSIMUnityEngine" / "Assets" / "Editor" / "EngineJobEntrypoint.cs"


class UnityGeneratedPhysicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = ENTRYPOINT.read_text(encoding="utf-8")

    def test_generated_primitive_payload_exposes_opt_in_physics(self):
        for field in (
            "public bool physics_enabled;",
            "public bool use_gravity = true;",
            "public bool is_kinematic;",
            "public float mass = 1f;",
        ):
            with self.subTest(field=field):
                self.assertIn(field, self.source)

    def test_physics_is_added_only_when_requested_and_uses_primitive_collider(self):
        self.assertIn("if (item.physics_enabled)", self.source)
        self.assertIn("created.GetComponent<Collider>()", self.source)
        self.assertIn("created.AddComponent<Rigidbody>()", self.source)
        self.assertIn("body.useGravity = item.use_gravity;", self.source)
        self.assertIn("body.isKinematic = item.is_kinematic;", self.source)

    def test_physics_parameters_are_bounded_before_scene_mutation(self):
        generate_scene = self.source.split("private static void GenerateScene", 1)[1].split(
            "private static void ValidateSpecs", 1
        )[0]
        validation = generate_scene.index("ValidateSpecs(specs, models);")
        creation = generate_scene.index("GameObject created = GameObject.CreatePrimitive")
        self.assertLess(validation, creation)
        self.assertIn("!Finite(item.mass)", self.source)
        self.assertIn("item.mass <= 0.001f", self.source)
        self.assertIn("item.mass > 10000f", self.source)

    def test_non_physics_scene_objects_remain_static_by_default(self):
        self.assertIn("public bool physics_enabled;", self.source)
        self.assertNotIn("created.AddComponent<Rigidbody>();", self.source.split("if (item.physics_enabled)", 1)[0])


if __name__ == "__main__":
    unittest.main()
