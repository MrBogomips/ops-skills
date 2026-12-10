"""Execution traces written by the delivery scripts when HARNESS_TRACE_DIR is set."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_support import FIXTURES, ROOT, SCRIPTS, load  # noqa: E402

MANIFEST = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
START = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
REQUIRED = {"plugin", "version", "skill", "script", "start", "duration_ms", "outcome"}


def run_script(name: str, *args: str, trace_dir: str | None, cwd: str | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "HARNESS_TRACE_DIR"}
    if trace_dir is not None:
        env["HARNESS_TRACE_DIR"] = trace_dir
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], capture_output=True, text=True,
                          env=env, cwd=cwd)


class TraceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.traces = self.tmp / "traces"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def events(self) -> list[dict]:
        raw = (self.traces / f"{MANIFEST['name']}.jsonl").read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        events = [json.loads(line) for line in raw.decode("utf-8").split("\n")[:-1]]
        for event in events:
            self.assertLessEqual(REQUIRED, set(event))
            self.assertEqual((event["plugin"], event["version"], event["skill"]),
                             (MANIFEST["name"], MANIFEST["version"], "delivery"))
            self.assertRegex(event["start"], START)
            self.assertIsInstance(event["duration_ms"], int)
            self.assertTrue((ROOT / event["script"]).is_file(), event["script"])
        return events

    def metrics(self, *args: str, trace_dir: str | None = None) -> subprocess.CompletedProcess:
        return run_script("ci_metrics.py", "--repo", "o/r", *args,
                          trace_dir=str(self.traces) if trace_dir is None else trace_dir)

    def test_no_variable_writes_nothing(self) -> None:
        result = run_script("ci_metrics.py", "--repo", "o/r", "--input", str(FIXTURES / "clean"), trace_dir=None)
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.traces.exists())

    def test_empty_variable_writes_nothing(self) -> None:
        result = self.metrics("--input", str(FIXTURES / "clean"), trace_dir="")
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.traces.exists())

    def test_relative_variable_writes_nothing(self) -> None:
        result = run_script("ci_metrics.py", "--repo", "o/r", "--input", str(FIXTURES / "clean"),
                            trace_dir="traces", cwd=str(self.tmp))
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.traces.exists())

    def test_metrics_run_is_ok_with_phases(self) -> None:
        result = self.metrics("--input", str(FIXTURES / "clean"))
        self.assertEqual(result.returncode, 0)
        [event] = self.events()
        self.assertEqual((event["script"], event["outcome"]), ("skills/delivery/scripts/ci_metrics.py", "ok"))
        self.assertEqual([p["name"] for p in event["phases"]], ["replay", "summarize"])

    def test_runs_append(self) -> None:
        self.metrics("--input", str(FIXTURES / "clean"))
        self.metrics("--input", str(FIXTURES / "clean"))
        self.assertEqual(len(self.events()), 2)

    def test_metrics_without_runs_is_not_run(self) -> None:
        (self.tmp / "rec").mkdir()
        (self.tmp / "rec" / "runs.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.metrics("--input", str(self.tmp / "rec")).returncode, 1)
        self.assertEqual(self.events()[0]["outcome"], "not_run")

    def test_metrics_on_unreadable_data_failed(self) -> None:
        (self.tmp / "rec").mkdir()
        (self.tmp / "rec" / "runs.json").write_text('[{"databaseId": 1}]', encoding="utf-8")
        self.assertEqual(self.metrics("--input", str(self.tmp / "rec")).returncode, 1)
        self.assertEqual(self.events()[0]["outcome"], "failed")

    def test_argument_error_is_not_run(self) -> None:
        self.assertEqual(self.metrics("--limit", "0").returncode, 1)
        self.assertEqual(self.events()[0]["outcome"], "not_run")

    def test_unwritable_folder_changes_nothing(self) -> None:
        blocker = self.tmp / "file"
        blocker.write_text("", encoding="utf-8")
        plain = self.metrics("--input", str(FIXTURES / "clean"), trace_dir="")
        traced = self.metrics("--input", str(FIXTURES / "clean"), trace_dir=str(blocker / "sub"))
        self.assertEqual((traced.returncode, traced.stdout, traced.stderr),
                         (plain.returncode, plain.stdout, plain.stderr))

    def test_migration_outcomes(self) -> None:
        project = self.tmp / "project"
        (project / ".eng-skills").mkdir(parents=True)

        def migrate() -> int:
            return run_script("migrate_tailoring.py", trace_dir=str(self.traces), cwd=str(project)).returncode

        self.assertEqual(migrate(), 1)  # no source
        (project / ".eng-skills" / "cicd-pipelines.md").write_text("- Security policy: report\n", encoding="utf-8")
        self.assertEqual(migrate(), 0)
        self.assertEqual(migrate(), 1)  # the target exists
        self.assertEqual([e["outcome"] for e in self.events()], ["not_run", "ok", "not_run"])

    def test_gate_check_without_tailoring_is_not_run(self) -> None:
        project = self.tmp / "project"
        project.mkdir()
        result = run_script("delivery_gates.py", "map", trace_dir=str(self.traces), cwd=str(project))
        if "PyYAML" in result.stdout:
            self.skipTest("PyYAML is not installed")
        self.assertEqual(result.returncode, 2)
        [event] = self.events()
        self.assertEqual((event["script"], event["outcome"]), ("skills/delivery/scripts/delivery_gates.py", "not_run"))


class CopiedScriptTest(unittest.TestCase):
    def test_gate_script_constants_match_the_manifest(self) -> None:
        source = (SCRIPTS / "delivery_gates.py").read_text(encoding="utf-8")
        match = re.search(r'^PLUGIN, VERSION = "([^"]+)", "([^"]+)"', source, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual(match.groups(), (MANIFEST["name"], MANIFEST["version"]))

    def test_shared_writer_reads_the_manifest(self) -> None:
        self.assertEqual(load("trace_event").manifest(), (MANIFEST["name"], MANIFEST["version"]))


if __name__ == "__main__":
    unittest.main()
