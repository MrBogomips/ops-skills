"""Tests for skills/delivery/scripts/migrate_tailoring.py."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "delivery" / "scripts" / "migrate_tailoring.py"
OLD = ".eng-skills/cicd-pipelines.md"
NEW = ".ops-skills/delivery.md"

LEGACY = """\
# cicd-pipelines

- Security policy: enforce
- Cost context: private repository, hosted runners, monthly minutes budget: shared with two others
- Required checks: ci-passed, lint
- Platforms: GitHub Actions
- Visibility: private

## Notes

The platform's own actions are pinned by tag; third-party actions by commit SHA.
"""


class MigrateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.root, capture_output=True, text=True)

    def migrated(self) -> tuple[dict, str]:
        text = (self.root / NEW).read_text(encoding="utf-8")
        _, header, body = text.split("---\n", 2)
        return yaml.safe_load(header), body

    def test_values_carry_over(self) -> None:
        self.write(OLD, LEGACY)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data, _ = self.migrated()
        self.assertEqual(data, {
            "security_policy": "enforce",
            "cost_context": "private repository, hosted runners, monthly minutes budget: shared with two others",
            "required_checks": ["ci-passed", "lint"],
            "platforms": ["github-actions"],
            "visibility": "private",
        })

    def test_notes_carry_over(self) -> None:
        self.write(OLD, LEGACY)
        self.run_script()
        _, body = self.migrated()
        self.assertIn("## Notes", body)
        self.assertIn("pinned by tag", body)

    def test_old_file_is_kept(self) -> None:
        self.write(OLD, LEGACY)
        self.run_script()
        self.assertTrue((self.root / OLD).is_file())

    def test_missing_keys_are_left_out(self) -> None:
        self.write(OLD, "# cicd-pipelines\n\n- Security policy: report\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data, {"security_policy": "report"})

    def test_placeholders_are_left_out(self) -> None:
        self.write(OLD, "# cicd-pipelines\n\n- Security policy: {enforce | report | ignore}\n- Platforms: GitHub Actions\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data, {"platforms": ["github-actions"]})

    def test_unknown_platform_is_normalized(self) -> None:
        self.write(OLD, "- Platforms: GitHub Actions, Buildkite\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data["platforms"], ["github-actions", "buildkite"])

    def test_unknown_keys_are_kept(self) -> None:
        self.write(OLD, "- Security policy: report\n- Runner pool: shared-large\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data, {"security_policy": "report", "runner_pool": "shared-large"})

    def test_unknown_label_never_overwrites_a_known_key(self) -> None:
        self.write(OLD, "- Security policy: report\n- Security Policy: enforce\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data, {"security_policy": "report", "security_policy_": "enforce"})

    def test_wrapped_value_is_read_whole(self) -> None:
        self.write(OLD, "- Cost context: private repository, hosted runners,\n  monthly minutes budget\n")
        self.run_script()
        data, _ = self.migrated()
        self.assertEqual(data["cost_context"], "private repository, hosted runners, monthly minutes budget")

    def test_existing_target_is_not_overwritten(self) -> None:
        self.write(OLD, LEGACY)
        self.write(NEW, "---\nsecurity_policy: ignore\n---\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ignore", (self.root / NEW).read_text(encoding="utf-8"))

    def test_missing_source_fails(self) -> None:
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn(OLD, result.stdout)

    def test_explicit_paths(self) -> None:
        self.write("ci/old.md", LEGACY)
        result = self.run_script("--from", "ci/old.md", "--to", "ci/new.md")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.root / "ci/new.md").is_file())


if __name__ == "__main__":
    unittest.main()
