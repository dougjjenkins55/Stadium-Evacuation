import json
import tempfile
import unittest
from pathlib import Path

from scenario_store import load_scenarios, write_scenarios


class ScenarioStoreTests(unittest.TestCase):
    def test_round_trip_creates_parent_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "scenarios.json"
            records = [{"name": "Test run", "people": 500}]
            write_scenarios(path, records)
            self.assertEqual(load_scenarios(path), records)
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_invalid_saved_data_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scenarios.json"
            path.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "JSON list"):
                load_scenarios(path)


if __name__ == "__main__":
    unittest.main()
