"""Tests for skills/delivery/scripts/delivery_gates.py (checks delivery-map and gate-guard)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "delivery" / "scripts" / "delivery_gates.py"

TAILORING = """\
---
security_policy: report
gates:
  - {id: build-and-test, stage: check, blocking: true, rules: [OPS-D1]}
  - {id: sbom, stage: sbom, blocking: false}
paths:
  - {when: ["src/**"], stages: [check]}
---

# delivery
"""

WORKFLOW = """\
name: CI
on:
  pull_request:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - run: ./check.sh
  sbom:
    runs-on: ubuntu-latest
    continue-on-error: true
    steps:
      - run: echo sbom
"""


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return out.stdout


class Repo:
    """A throwaway git repository with a tailoring file and one workflow."""

    def __init__(self, tailoring: str | None = TAILORING, workflow: str | None = WORKFLOW) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "test@example.com")
        git(self.root, "config", "user.name", "Test")
        if tailoring is not None:
            self.write(".ops-skills/delivery.md", tailoring)
        if workflow is not None:
            self.write(".github/workflows/ci.yml", workflow)
        self.write("src/app.txt", "v1\n")
        self.commit("base")
        git(self.root, "checkout", "-q", "-b", "change")

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def delete(self, rel: str) -> None:
        (self.root / rel).unlink()

    def commit(self, message: str) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message, "--allow-empty")

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.root, capture_output=True, text=True)

    def close(self) -> None:
        self._tmp.cleanup()


class MapTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()

    def tearDown(self) -> None:
        self.repo.close()

    def test_matching_map_passes(self) -> None:
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gate_on_missing_job_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("stage: check", "stage: build"))
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)
        self.assertIn("build", result.stdout)

    def test_path_stage_on_missing_job_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("stages: [check]", "stages: [docs]"))
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs", result.stdout)

    def test_blocking_gate_that_continues_on_error_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("blocking: false", "blocking: true"))
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)
        self.assertIn("continue-on-error", result.stdout)

    def test_jobs_without_gates_fail(self) -> None:
        self.repo.write(".ops-skills/delivery.md", "---\nsecurity_policy: report\n---\n")
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no gates", result.stdout)

    def test_finding_cites_workflow_line(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("blocking: false", "blocking: true"))
        result = self.repo.run("map")
        self.assertIn(".github/workflows/ci.yml:9", result.stdout)

    def test_missing_tailoring_is_not_run(self) -> None:
        self.repo.delete(".ops-skills/delivery.md")
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not run", result.stdout)

    def test_missing_workflows_is_not_run(self) -> None:
        self.repo.delete(".github/workflows/ci.yml")
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 2)

    def test_broken_front_matter_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", "---\ngates: [\n---\n")
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)


class BranchesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()

    def tearDown(self) -> None:
        self.repo.close()

    def with_branches(self, *entries: str) -> subprocess.CompletedProcess:
        block = "branches:\n" + "".join(f"  - {e}\n" for e in entries)
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("paths:\n", block + "paths:\n"))
        return self.repo.run("map")

    def test_valid_branches_pass(self) -> None:
        result = self.with_branches("{name: develop, role: development, verification: light, deferred: [sbom]}",
                                    "{name: main, role: production, verification: full}")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_production_lighter_than_full_fails(self) -> None:
        result = self.with_branches("{name: main, role: production, verification: scoped}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("OPS-D13", result.stdout)

    def test_pre_production_lighter_than_full_fails(self) -> None:
        result = self.with_branches("{name: rc, role: pre-production, verification: light}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("OPS-D13", result.stdout)

    def test_unknown_role_and_depth_fail(self) -> None:
        result = self.with_branches("{name: qa, role: staging, verification: deep}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("role must be one of", result.stdout)
        self.assertIn("verification must be one of", result.stdout)

    def test_deferred_job_must_exist(self) -> None:
        result = self.with_branches("{name: develop, role: development, verification: light, deferred: [e2e]}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("deferred job e2e", result.stdout)

    def test_branches_must_be_a_list(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("paths:\n", "branches: main\npaths:\n"))
        result = self.repo.run("map")
        self.assertEqual(result.returncode, 1)
        self.assertIn("branches must be a list", result.stdout)

    def test_deferred_needs_light(self) -> None:
        result = self.with_branches("{name: develop, role: development, verification: scoped, deferred: [sbom]}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("need verification light", result.stdout)


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()

    def tearDown(self) -> None:
        self.repo.close()

    def guard(self) -> subprocess.CompletedProcess:
        return self.repo.run("guard", "--base", "main")

    def test_code_change_alone_passes(self) -> None:
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("code")
        self.assertEqual(self.guard().returncode, 0)

    def test_gate_removed_with_code_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace(
            "  - {id: build-and-test, stage: check, blocking: true, rules: [OPS-D1]}\n", ""))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("mixed")
        result = self.guard()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("build-and-test", result.stdout)
        self.assertIn("src/app.txt", result.stdout)

    def test_gate_made_non_blocking_with_code_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("blocking: true", "blocking: false", 1))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("mixed")
        self.assertEqual(self.guard().returncode, 1)

    def test_gate_rules_narrowed_with_code_fails(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("rules: [OPS-D1]", "rules: []"))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("mixed")
        self.assertEqual(self.guard().returncode, 1)

    def test_gate_job_continuing_on_error_with_code_fails(self) -> None:
        self.repo.write(".github/workflows/ci.yml", WORKFLOW.replace(
            "  check:\n    runs-on: ubuntu-latest\n",
            "  check:\n    runs-on: ubuntu-latest\n    continue-on-error: true\n"))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("mixed")
        result = self.guard()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("continue-on-error", result.stdout)

    def test_gate_job_removed_with_code_fails(self) -> None:
        self.repo.write(".github/workflows/ci.yml", WORKFLOW.replace(
            "  check:\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./check.sh\n", ""))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("mixed")
        self.assertEqual(self.guard().returncode, 1)

    def test_loosening_alone_passes_with_notice(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("blocking: true", "blocking: false", 1))
        self.repo.commit("loosen alone")
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("build-and-test", result.stdout)

    def test_non_blocking_gate_change_with_code_passes(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace(
            "  - {id: sbom, stage: sbom, blocking: false}\n", ""))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("drop optional gate")
        self.assertEqual(self.guard().returncode, 0)

    def test_tightening_with_code_passes(self) -> None:
        self.repo.write(".ops-skills/delivery.md", TAILORING.replace("blocking: false", "blocking: true"))
        self.repo.write(".github/workflows/ci.yml", WORKFLOW.replace("    continue-on-error: true\n", ""))
        self.repo.write("src/app.txt", "v2\n")
        self.repo.commit("tighten")
        self.assertEqual(self.guard().returncode, 0)

    def test_unresolved_base_is_not_run(self) -> None:
        result = self.repo.run("guard", "--base", "no-such-ref")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not run", result.stdout)

    def test_tailoring_new_in_change_passes(self) -> None:
        repo = Repo(tailoring=None)
        try:
            repo.write(".ops-skills/delivery.md", TAILORING)
            repo.write("src/app.txt", "v2\n")
            repo.commit("introduce gates")
            self.assertEqual(repo.run("guard", "--base", "main").returncode, 0)
        finally:
            repo.close()


class FrontMatterTest(unittest.TestCase):
    def test_unknown_fields_are_ignored(self) -> None:
        repo = Repo(tailoring=TAILORING.replace("security_policy: report", "security_policy: report\nowner: x"))
        try:
            self.assertEqual(repo.run("map").returncode, 0)
        finally:
            repo.close()

    def test_workflow_yaml_on_key_does_not_break_parsing(self) -> None:
        workflow = textwrap.dedent(WORKFLOW).replace("on:\n  pull_request:\n", "on: [push, pull_request]\n")
        repo = Repo(workflow=workflow)
        try:
            self.assertEqual(repo.run("map").returncode, 0)
        finally:
            repo.close()


if __name__ == "__main__":
    unittest.main()
