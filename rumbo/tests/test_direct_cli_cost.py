"""Retain the direct CLI startup gate independently of the prompt-hook gate."""
import statistics
import subprocess
import sys
import time

from test_finishes_by import Project, SCRIPT, document, kitchen, quote


class CostTests(Project):
    def median_ms(self, runs=11):
        times = []
        for _ in range(runs):
            start = time.perf_counter()
            result = subprocess.run([sys.executable, SCRIPT, "show", "--record", self.path], input="",
                                    text=True, capture_output=True, env=self.env, timeout=20)
            times.append((time.perf_counter() - start) * 1000)
            self.assertEqual(result.returncode, 0, result.stderr)
        return statistics.median(times)

    def test_show_on_a_ten_task_schedule_stays_under_150_ms(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        self.assertLess(self.median_ms(), 150)
