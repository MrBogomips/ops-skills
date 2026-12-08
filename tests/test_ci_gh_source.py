"""Tests for skills/delivery/scripts/gh_source.py."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_support import FIXTURES, install_fake_gh, load, path_with, read_calls  # noqa: E402

gh_source = load("gh_source")  # noqa: E402

POSIX_ONLY = unittest.skipIf(sys.platform == "win32", "the fake gh is a POSIX executable")
ID_PR = 46484416259


class RequireTest(unittest.TestCase):
    def test_returns_the_value(self):
        self.assertEqual(gh_source.require({"a": 0}, "a", "x"), 0)

    def test_missing_field_names_it(self):
        with self.assertRaises(gh_source.GhFormatError) as ctx:
            gh_source.require({}, "createdAt", "run 1")
        self.assertEqual(str(ctx.exception), "missing field 'createdAt' in run 1")


class LoadRecordedTest(unittest.TestCase):
    def test_loads_runs_and_jobs_by_run(self):
        runs, jobs_by_run = gh_source.load_recorded(FIXTURES / "clean")
        self.assertEqual(len(runs), 4)
        self.assertEqual(set(jobs_by_run), {r["databaseId"] for r in runs})
        self.assertEqual([j["name"] for j in jobs_by_run[ID_PR]], ["build", "deploy"])

    def test_missing_field_names_it(self):
        with self.assertRaises(gh_source.GhFormatError) as ctx:
            gh_source.load_recorded(FIXTURES / "missing-created-at")
        self.assertIn("missing field 'createdAt'", str(ctx.exception))

    def test_loads_merged_prs(self):
        prs = gh_source.load_recorded_prs(FIXTURES / "clean")
        self.assertEqual({p["number"] for p in prs}, {7, 8})
        self.assertEqual(len(prs[0]["mergeCommit"]["oid"]), 40)

    def test_unreadable_folder_is_a_gh_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(gh_source.GhError) as ctx:
                gh_source.load_recorded(Path(tmp))
        self.assertNotIn("\n", str(ctx.exception))

    def test_invalid_json_is_a_format_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "runs.json").write_text("{not json", encoding="utf-8")
            with self.assertRaises(gh_source.GhFormatError):
                gh_source.load_recorded(Path(tmp))

    def test_non_utf8_file_is_a_format_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "runs.json").write_bytes(b"\xff\xfe[]")
            with self.assertRaises(gh_source.GhFormatError) as ctx:
                gh_source.load_recorded(Path(tmp))
        self.assertIn("not UTF-8", str(ctx.exception))
        self.assertNotIn("\n", str(ctx.exception))

    def test_job_without_a_field_names_it(self):
        raw = {"jobs": [{"name": "build"}]}
        with self.assertRaises(gh_source.GhFormatError) as ctx:
            gh_source.parse_jobs(raw, 5)
        self.assertIn("missing field 'status'", str(ctx.exception))

    def test_pr_without_merge_commit_oid_names_it(self):
        raw = [{"number": 3, "headRefOid": "a", "mergeCommit": {}}]
        with self.assertRaises(gh_source.GhFormatError) as ctx:
            gh_source.parse_prs(raw)
        self.assertIn("missing field 'oid'", str(ctx.exception))


@POSIX_ONLY
class FetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name)
        self.log = install_fake_gh(self.bin, FIXTURES / "clean")
        patcher = mock.patch.dict(os.environ, {"PATH": path_with(self.bin)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_fetch_runs_builds_the_gh_command(self):
        runs = gh_source.fetch_runs("o/r", "Pages", "main", 7)
        self.assertEqual(len(runs), 4)
        args = read_calls(self.log)[0]
        self.assertEqual(args[:2], ["run", "list"])
        self.assertEqual(args[args.index("--repo") + 1], "o/r")
        self.assertEqual(args[args.index("--workflow") + 1], "Pages")
        self.assertEqual(args[args.index("--branch") + 1], "main")
        self.assertEqual(args[args.index("--limit") + 1], "7")
        self.assertIn("databaseId,event,headSha,headBranch,status,conclusion,createdAt,startedAt,"
                      "updatedAt,workflowName", args)

    def test_fetch_runs_omits_unset_filters(self):
        gh_source.fetch_runs("o/r", None, None, 5)
        args = read_calls(self.log)[0]
        self.assertNotIn("--workflow", args)
        self.assertNotIn("--branch", args)

    def test_fetch_jobs(self):
        jobs = gh_source.fetch_jobs("o/r", ID_PR)
        self.assertEqual([j["conclusion"] for j in jobs], ["success", "skipped"])
        self.assertEqual(read_calls(self.log)[0][:3], ["run", "view", str(ID_PR)])

    def test_fetch_merged_prs(self):
        prs = gh_source.fetch_merged_prs("o/r", "main", 9)
        self.assertEqual({p["number"] for p in prs}, {7, 8})
        args = read_calls(self.log)[0]
        self.assertEqual(args[:2], ["pr", "list"])
        self.assertEqual(args[args.index("--state") + 1], "merged")
        self.assertEqual(args[args.index("--base") + 1], "main")

    def test_gh_failure_is_one_line(self):
        shutil.rmtree(self.bin)
        self.bin.mkdir()
        (self.bin / "gh").write_text(f"#!{sys.executable}\nimport sys\n"
                                     "sys.exit('boom\\nsecond line')\n", encoding="utf-8")
        (self.bin / "gh").chmod(0o755)
        with self.assertRaises(gh_source.GhError) as ctx:
            gh_source.fetch_runs("o/r", None, None, 1)
        self.assertNotIn("\n", str(ctx.exception))
        self.assertIn("boom", str(ctx.exception))

    def test_save_then_load_round_trips(self):
        runs = gh_source.fetch_runs("o/r", None, None, 5)
        jobs = {r["databaseId"]: gh_source.fetch_jobs("o/r", r["databaseId"]) for r in runs}
        prs = gh_source.fetch_merged_prs("o/r", "main", 5)
        with tempfile.TemporaryDirectory() as tmp:
            gh_source.save_recorded(Path(tmp), runs, jobs, prs)
            self.assertEqual(gh_source.load_recorded(Path(tmp)), (runs, jobs))
            self.assertEqual(gh_source.load_recorded_prs(Path(tmp)), prs)


class MissingGhTest(unittest.TestCase):
    def test_gh_absent_from_path_is_a_gh_error(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"PATH": empty}):
            with self.assertRaises(gh_source.GhError) as ctx:
                gh_source.fetch_runs("o/r", None, None, 1)
        self.assertIn("gh", str(ctx.exception))
        self.assertNotIn("\n", str(ctx.exception))
