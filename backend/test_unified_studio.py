import unittest

import unified_studio


class UnifiedStudioTests(unittest.TestCase):
    def valid_plan(self):
        return {
            "scene_name": "JASSIM_Generated",
            "objects": [{
                "type": "Sphere",
                "name": "Planet",
                "color_hex": "#3979B8",
                "x": 0,
                "y": 1,
                "z": 0,
                "scale": 2,
            }],
            "models": [],
        }

    def test_valid_plan_matches_unity_payload_contract(self):
        result = unified_studio.normalize_scene_plan(self.valid_plan())
        self.assertEqual(result["scene_name"], "JASSIM_Generated")
        self.assertEqual(result["objects"][0]["type"], "Sphere")
        self.assertEqual(result["models"], [])
        self.assertIn("physics_enabled", result["objects"][0])

    def test_json_fence_is_accepted(self):
        import json
        raw = " ```json\n" + json.dumps(self.valid_plan()) + "\n``` "
        self.assertEqual(
            unified_studio.normalize_scene_plan(raw)["scene_name"],
            "JASSIM_Generated",
        )

    def test_unknown_primitive_is_rejected(self):
        plan = self.valid_plan()
        plan["objects"][0]["type"] = "Torus"
        with self.assertRaises(ValueError):
            unified_studio.normalize_scene_plan(plan)

    def test_out_of_range_transform_is_rejected(self):
        plan = self.valid_plan()
        plan["objects"][0]["x"] = 1001
        with self.assertRaises(ValueError):
            unified_studio.normalize_scene_plan(plan)

    def test_non_finite_scale_is_rejected(self):
        plan = self.valid_plan()
        plan["objects"][0]["scale"] = float("nan")
        with self.assertRaises(ValueError):
            unified_studio.normalize_scene_plan(plan)

    def test_model_cannot_invent_glb_references(self):
        plan = self.valid_plan()
        plan["models"] = [{"name": "Earth", "uri": "https://example.invalid/earth.glb"}]
        with self.assertRaises(ValueError):
            unified_studio.normalize_scene_plan(plan)

    def test_invalid_scene_name_is_rejected(self):
        plan = self.valid_plan()
        plan["scene_name"] = "../outside"
        with self.assertRaises(ValueError):
            unified_studio.normalize_scene_plan(plan)

    def test_prompt_length_is_bounded(self):
        with self.assertRaises(ValueError):
            unified_studio.scene_generation_instruction("x" * 12001)


if __name__ == "__main__":
    unittest.main()
