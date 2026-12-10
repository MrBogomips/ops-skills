"""Tests for skills/delivery/scripts/report.py."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_support import load  # noqa: E402

report = load("report")

SUMMARY = {
    "repo": "o/r",
    "runs": {"count": 4, "p50_s": 120.0, "p95_s": 150.0, "queue_p50_s": 3.0, "queue_p95_s": 9.0},
    "jobs": [{"workflow": "CI", "job": "build", "count": 4, "p50_s": 90.0, "p95_s": 99.0,
              "billable_min": 8}],
    "duplicate_runs": [{"workflow": "CI", "head_sha": "abc123"}],
    "skipped_then_failed": [{"pr": 8, "job": "deploy", "run_url": "https://example.test/runs/1"}],
    "caches": {"measured": True, "base": "main", "entries": 3, "size_mb": 4.0,
               "by_origin": [{"origin": "integration branch", "entries": 1, "size_mb": 3.0},
                             {"origin": "pull requests", "entries": 2, "size_mb": 1.0},
                             {"origin": "other refs", "entries": 0, "size_mb": 0.0}]},
}
EMPTY = {**SUMMARY, "jobs": [], "duplicate_runs": [], "skipped_then_failed": []}


class RenderTest(unittest.TestCase):
    def test_render_md_has_sections(self):
        out = report.render(SUMMARY, "md")
        for heading in ("Jobs", "Duplicate runs", "Skipped in PR, failed after merge"):
            self.assertRegex(out, rf"(?m)^## {heading}$")

    def test_md_shows_the_values(self):
        out = report.render(SUMMARY, "md")
        self.assertIn("| CI | build | 4 | 90 s | 99 s | 8 |", out)
        self.assertIn("- `abc123` (CI)", out)
        self.assertIn("#8", out)
        self.assertIn("https://example.test/runs/1", out)

    def test_md_says_when_a_section_is_empty(self):
        out = report.render(EMPTY, "md")
        self.assertEqual(out.count("None found."), 3)

    def test_md_shows_caches_and_flags_writers_outside_the_integration_branch(self):
        out = report.render(SUMMARY, "md")
        self.assertRegex(out, r"(?m)^## Caches$")
        self.assertIn("| pull requests | 2 | 1.0 |", out)
        self.assertIn("2 entries were saved outside `main`", out)

    def test_md_says_why_caches_were_not_measured(self):
        out = report.render({**SUMMARY, "caches": {"measured": False, "reason": "no access"}}, "md")
        self.assertIn("Not measured: no access.", out)

    def test_render_json_roundtrip(self):
        self.assertEqual(json.loads(report.render(SUMMARY, "json")), SUMMARY)

    def test_unknown_format_is_rejected(self):
        with self.assertRaises(ValueError):
            report.render(SUMMARY, "xml")


if __name__ == "__main__":
    unittest.main()
