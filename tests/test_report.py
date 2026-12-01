from pathlib import Path
import re
import tempfile
import unittest

from app import EvacuationApp
from simulation import Exit, FloorPlan, Simulation


class ReportTests(unittest.TestCase):
    def test_completed_run_exports_valid_pdf_report(self):
        run = Simulation(
            FloorPlan(exits=[Exit("E1", "south", 20.0, 6 * 0.3048)]),
            people_count=100,
            seed=42,
            walking_speed_m_s=1.2,
        )
        self.assertTrue(run.run_to_completion())

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "evacuation-report.pdf"
            EvacuationApp._write_pdf(path, run.snapshot())
            output = path.read_bytes()

        self.assertTrue(output.startswith(b"%PDF-"))
        self.assertTrue(output.endswith(b"%%EOF\n"))
        page_count = re.search(rb"/Count (\d+) /Kids", output)
        self.assertIsNotNone(page_count)
        page_objects = re.findall(rb"/Type /Page\b", output)
        self.assertEqual(len(page_objects), int(page_count.group(1)))
        self.assertGreater(len(page_objects), 0)
        self.assertGreater(len(output), 1000)


if __name__ == "__main__":
    unittest.main()
