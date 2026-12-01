import unittest

from app.intelligence.allocation_engine import build_tasks, recommend_allocations


class AllocationEngineTests(unittest.TestCase):
    def setUp(self):
        self.analysis = {
            "requirements": [
                {"id": 11, "title": "Build API", "description": "Build a Python API", "category": "technical", "priority": "high"},
                {"id": 12, "title": "Write guide", "description": "Create documentation", "category": "functional", "priority": "low"},
            ],
            "dependencies": [{"requirement_title": "Write guide", "depends_on_title": "Build API", "origin": "user_text"}],
        }

    def test_tasks_trace_to_requirements_and_keep_declared_dependencies(self):
        tasks = build_tasks(self.analysis)
        self.assertEqual([task["task_id"] for task in tasks], ["TASK-001", "TASK-002"])
        self.assertEqual(tasks[0]["requirement_ids"], [11])
        self.assertEqual(tasks[1]["dependencies"], ["TASK-001"])
        self.assertIsNone(tasks[0]["estimated_effort"])
        self.assertEqual(tasks[0]["approval_status"], "pending")

    def test_unknown_model_capabilities_are_not_guessed(self):
        tasks = recommend_allocations(build_tasks(self.analysis), [
            {"name": "installed-model", "provider": "ollama", "available": True, "capabilities": []},
        ])
        self.assertEqual(tasks[0]["recommendation"]["resource_type"], "human")
        self.assertIn("No available model", tasks[0]["recommendation"]["reason"])

    def test_verified_capability_match_is_scored_and_keeps_alternatives(self):
        models = [
            {"name": "python-model", "provider": "ollama", "capabilities": ["python"]},
            {"name": "tech-model", "provider": "ollama", "capabilities": ["technical specialist", "python"]},
        ]
        result = recommend_allocations(build_tasks(self.analysis), models)
        self.assertEqual(result[0]["recommendation"]["resource_type"], "ai_model")
        self.assertEqual(result[0]["recommendation"]["resource"], "python-model")
        self.assertEqual(result[0]["recommendation"]["alternatives"][0]["model"], "tech-model")
        self.assertTrue(result[0]["recommendation"]["human_approval_required"])

    def test_unavailable_or_partial_models_are_not_selected_as_suitable(self):
        analysis = {"requirements": [{"id": 1, "title": "Build React API", "description": "Create a React frontend with a Python API", "category": "technical"}], "dependencies": []}
        tasks = build_tasks(analysis)
        result = recommend_allocations(tasks, [
            {"name": "offline", "provider": "ollama", "available": False, "capabilities": ["python", "react"]},
            {"name": "partial", "provider": "ollama", "available": True, "capabilities": ["python"]},
        ])
        self.assertEqual(result[0]["recommendation"]["resource_type"], "human")
        self.assertEqual(result[0]["recommendation"]["alternatives"][0]["model"], "partial")
        self.assertEqual(result[0]["recommendation"]["alternatives"][0]["score"], 33)

    def test_partial_model_must_not_be_selected_when_task_needs_multiple_skills(self):
        analysis = {"requirements": [{"id": 1, "title": "Build React API", "description": "Create a React frontend with a Python API", "category": "technical"}], "dependencies": []}
        task = build_tasks(analysis)
        result = recommend_allocations(task, [
            {"name": "python-only", "provider": "ollama", "available": True, "capabilities": ["python"]},
        ])
        self.assertEqual(result[0]["recommendation"]["resource_type"], "human")
        self.assertLess(result[0]["recommendation"]["alternatives"][0]["score"], 100)

    def test_unconfirmed_dependency_is_ignored_and_confirmed_cycle_is_rejected(self):
        analysis = {"requirements": [
            {"id": 1, "title": "A", "description": "Requirement A"},
            {"id": 2, "title": "B", "description": "Requirement B"},
        ], "dependencies": [
            {"requirement_title": "B", "depends_on_title": "A", "origin": "inferred"},
        ]}
        self.assertEqual(build_tasks(analysis)[1]["dependencies"], [])
        analysis["dependencies"] = [
            {"requirement_title": "A", "depends_on_title": "B", "origin": "user_text"},
            {"requirement_title": "B", "depends_on_title": "A", "origin": "user_text"},
        ]
        with self.assertRaisesRegex(ValueError, "Circular"):
            build_tasks(analysis)

    def test_missing_requirement_id_and_unknown_confirmed_dependency_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "persisted requirement ID"):
            build_tasks({"requirements": [{"title": "A", "description": "Req A"}]})
        with self.assertRaisesRegex(ValueError, "outside this plan"):
            build_tasks({"requirements": [{"id": 1, "title": "A", "description": "Req A"}],
                         "dependencies": [{"requirement_title": "A", "depends_on_title": "Missing", "origin": "user_text"}]})

    def test_java_and_javascript_skills_are_not_confused(self):
        java = build_tasks({"requirements": [{"id": 1, "title": "Java API", "description": "Implement with Java", "category": "technical"}]})
        javascript = build_tasks({"requirements": [{"id": 2, "title": "React frontend", "description": "Implement a React JavaScript frontend", "category": "functional"}]})
        self.assertIn("java", java[0]["required_skills"])
        self.assertNotIn("javascript", java[0]["required_skills"])
        self.assertIn("javascript", javascript[0]["required_skills"])
        self.assertNotIn("java", javascript[0]["required_skills"])


if __name__ == "__main__":
    unittest.main()
