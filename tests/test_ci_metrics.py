"""Tests for skills/delivery/scripts/metrics.py and the ci_metrics.py command."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_support import (  # noqa: E402
    FIXTURES, SCRIPTS, install_fake_gh, load, path_with, read_calls,
)

metrics = load("metrics")
gh_source = load("gh_source")
ci_metrics = load("ci_metrics")

POSIX_ONLY = unittest.skipIf(sys.platform == "win32", "the fake gh is a POSIX executable")
T0 = "2026-01-01T10:00:00Z"


def job(name, seconds, start="2026-01-01T10:00:10Z", conclusion="success"):
    """A job that started at ``start`` and ran for ``seconds``."""
    begin = datetime.strptime(start, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    end = begin + timedelta(seconds=seconds)
    return {"name": name, "status": "completed", "conclusion": conclusion,
            "startedAt": start, "completedAt": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "url": f"https://example.test/actions/runs/1/job/{name}"}


def run(run_id, event, sha, **extra):
    return {"databaseId": run_id, "event": event, "headSha": sha, "headBranch": "b",
            "status": "completed", "conclusion": "success", "createdAt": T0,
            "startedAt": T0, "updatedAt": "2026-01-01T10:05:00Z", "workflowName": "CI", **extra}


class DuplicateRunsTest(unittest.TestCase):
    def test_duplicate_runs_finds_push_and_pr_on_same_sha(self):
        runs, _ = gh_source.load_recorded(FIXTURES / "duplicates")
        self.assertEqual(metrics.duplicate_runs(runs),
                         [{"workflow": "Pages", "head_sha": "2a38f4d638f7cf7fe686cf9d30bc560265f88069"}])

    def test_no_duplicates_in_a_clean_history(self):
        runs, _ = gh_source.load_recorded(FIXTURES / "clean")
        self.assertEqual(metrics.duplicate_runs(runs), [])

    def test_same_event_twice_is_not_a_duplicate(self):
        runs = [run(1, "push", "a"), run(2, "push", "a"), run(3, "pull_request", "b")]
        self.assertEqual(metrics.duplicate_runs(runs), [])

    def test_push_and_pr_in_different_workflows_is_not_a_duplicate(self):
        runs = [run(1, "push", "a", workflowName="Release"), run(2, "pull_request", "a")]
        self.assertEqual(metrics.duplicate_runs(runs), [])


def durations(jobs_by_run, workflows=None):
    """job_durations keyed by (workflow, job); runs are in workflow "CI" unless ``workflows`` says."""
    runs = [run(i, "push", "a", workflowName=(workflows or {}).get(i, "CI")) for i in jobs_by_run]
    return {(s.workflow, s.job): s for s in metrics.job_durations(runs, jobs_by_run)}


class JobDurationsTest(unittest.TestCase):
    def test_job_durations_p50_p95(self):
        jobs_by_run = {i: [job("build", 10 * i)] for i in range(1, 21)}  # 10 s .. 200 s
        stats = durations(jobs_by_run)[("CI", "build")]
        self.assertEqual(stats.count, 20)
        self.assertEqual(stats.p50_s, 100)
        self.assertEqual(stats.p95_s, 190)

    def test_billable_minutes_rounds_up_per_job(self):
        jobs_by_run = {1: [job("build", 61)], 2: [job("build", 60)], 3: [job("lint", 1)]}
        stats = durations(jobs_by_run)
        self.assertEqual(stats[("CI", "build")].billable_min, 2 + 1)
        self.assertEqual(stats[("CI", "lint")].billable_min, 1)

    def test_skipped_and_unfinished_jobs_are_not_counted(self):
        unfinished = job("build", 30)
        unfinished["completedAt"] = "0001-01-01T00:00:00Z"
        jobs_by_run = {1: [job("build", 30), job("build", 5, conclusion="skipped"), unfinished]}
        self.assertEqual(durations(jobs_by_run)[("CI", "build")].count, 1)

    def test_a_job_that_never_ran_has_no_stats(self):
        self.assertEqual(durations({1: [job("deploy", 5, conclusion="skipped")]}), {})

    def test_the_same_job_name_in_two_workflows_is_counted_apart(self):
        stats = durations({1: [job("build", 30)], 2: [job("build", 300)]}, {2: "Release"})
        self.assertEqual(set(stats), {("CI", "build"), ("Release", "build")})
        self.assertEqual(stats[("Release", "build")].p50_s, 300)


class QueueSecondsTest(unittest.TestCase):
    def test_queue_seconds(self):
        jobs = [job("b", 5, start="2026-01-01T10:00:40Z"), job("a", 5, start="2026-01-01T10:00:25Z")]
        self.assertEqual(metrics.queue_seconds(run(1, "push", "a"), jobs), 25.0)

    def test_skipped_jobs_do_not_set_the_start(self):
        jobs = [job("early", 1, start="2026-01-01T10:00:01Z", conclusion="skipped"), job("b", 5)]
        self.assertEqual(metrics.queue_seconds(run(1, "push", "a"), jobs), 10.0)

    def test_a_rerun_is_measured_from_its_own_start(self):
        rerun = run(1, "push", "a", startedAt="2026-01-01T12:00:00Z")  # createdAt stays at 10:00
        jobs = [job("carried", 5, start="2026-01-01T10:00:10Z"),  # from the first attempt
                job("b", 5, start="2026-01-01T12:00:30Z")]
        self.assertEqual(metrics.queue_seconds(rerun, jobs), 30.0)

    def test_no_started_job_has_no_queue_time(self):
        self.assertIsNone(metrics.queue_seconds(run(1, "push", "a"), []))
        self.assertIsNone(metrics.queue_seconds(run(1, "push", "a"), [job("b", 5, conclusion="skipped")]))

    def test_runs_with_no_started_job_are_left_out_of_the_queue_figures(self):
        runs = [run(1, "push", "a"), run(2, "push", "b"), run(3, "push", "c")]
        jobs_by_run = {1: [job("b", 5, start="2026-01-01T10:01:00Z")], 2: [], 3: []}
        summary = metrics.summarize("o/r", runs, jobs_by_run, [])
        self.assertEqual((summary["runs"]["queue_p50_s"], summary["runs"]["queue_p95_s"]), (60.0, 60.0))

    def test_the_run_start_is_a_requested_field(self):
        self.assertIn("startedAt", gh_source.RUN_FIELDS)


class ParseTimeTest(unittest.TestCase):
    def test_malformed_timestamps_raise_a_time_format_error(self):
        for value in ("yesterday", 1735725600, ["2026-01-01T10:00:00Z"]):
            with self.subTest(value=value), self.assertRaises(metrics.TimeFormatError):
                metrics.parse_time(value)


def pr_job_fixture(name):
    runs, jobs_by_run = gh_source.load_recorded(FIXTURES / name)
    prs = gh_source.load_recorded_prs(FIXTURES / name)
    return metrics.link_pr_runs(runs, prs, jobs_by_run)


class SkippedThenFailedTest(unittest.TestCase):
    def check(self, name, pr, run_id):
        pr_runs, post_merge, merge_sha = pr_job_fixture(name)
        misses = metrics.skipped_then_failed(pr_runs, post_merge, merge_sha)
        self.assertEqual(len(misses), 1)
        self.assertEqual(misses[0].pr, pr)
        self.assertEqual(misses[0].job, "deploy")
        self.assertTrue(misses[0].run_url.endswith(f"/actions/runs/{run_id}"), misses[0].run_url)

    def test_skipped_then_failed_after_squash_merge(self):
        self.check("squash-miss", 8, 46485026375)

    def test_skipped_then_failed_after_rebase_merge(self):
        self.check("rebase-miss", 7, 46482052603)

    def test_nothing_flagged_when_the_merge_run_passes(self):
        pr_runs, post_merge, merge_sha = pr_job_fixture("clean")
        self.assertEqual(metrics.skipped_then_failed(pr_runs, post_merge, merge_sha), [])

    def test_a_job_that_ran_in_the_pr_is_not_flagged(self):
        pr_runs = {1: [{**run(10, "pull_request", "head"), "jobs": [job("deploy", 5)]}]}
        merged = [{**run(11, "push", "merge"), "jobs": [job("deploy", 5, conclusion="failure")]}]
        self.assertEqual(metrics.skipped_then_failed(pr_runs, merged, {1: "merge"}), [])

    def test_the_same_job_name_in_another_workflow_is_not_matched(self):
        pr_runs = {1: [{**run(10, "pull_request", "head"), "jobs": [job("deploy", 5, conclusion="skipped")]}]}
        merged = [{**run(11, "push", "merge", workflowName="Release"),
                   "jobs": [job("deploy", 5, conclusion="failure")]}]
        self.assertEqual(metrics.skipped_then_failed(pr_runs, merged, {1: "merge"}), [])

    def test_a_timed_out_job_counts_as_failed(self):
        for conclusion in ("timed_out", "startup_failure"):
            pr_runs = {1: [{**run(10, "pull_request", "head"),
                            "jobs": [job("deploy", 5, conclusion="skipped")]}]}
            merged = [{**run(11, "push", "merge"), "jobs": [job("deploy", 5, conclusion=conclusion)]}]
            with self.subTest(conclusion=conclusion):
                misses = metrics.skipped_then_failed(pr_runs, merged, {1: "merge"})
                self.assertEqual([m.job for m in misses], ["deploy"])

    def test_runs_of_unmerged_shas_are_ignored(self):
        pr_runs, post_merge, merge_sha = pr_job_fixture("squash-miss")
        self.assertEqual(metrics.skipped_then_failed(pr_runs, post_merge, {}), [])


class SummaryTest(unittest.TestCase):
    def test_summary_of_a_recording(self):
        runs, jobs_by_run = gh_source.load_recorded(FIXTURES / "squash-miss")
        prs = gh_source.load_recorded_prs(FIXTURES / "squash-miss")
        summary = metrics.summarize("o/r", runs, jobs_by_run, prs)
        self.assertEqual(summary["repo"], "o/r")
        self.assertEqual(summary["runs"]["count"], 4)
        self.assertEqual({(j["workflow"], j["job"]) for j in summary["jobs"]},
                         {("Pages", "build"), ("Pages", "deploy")})
        self.assertEqual(summary["duplicate_runs"], [])
        self.assertEqual([m["pr"] for m in summary["skipped_then_failed"]], [8])
        json.dumps(summary)  # plain data only


def run_main(*argv, path=None):
    out, err = io.StringIO(), io.StringIO()
    env = {"PATH": path} if path is not None else {}
    with mock.patch.dict(os.environ, env), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = ci_metrics.main(list(argv))
        except SystemExit as exit_:
            code = exit_.code
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def test_input_md_report(self):
        code, out, err = run_main("--repo", "o/r", "--input", str(FIXTURES / "squash-miss"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("## Skipped in PR, failed after merge", out)
        self.assertIn("deploy", out)

    def test_input_json_report(self):
        code, out, _ = run_main("--repo", "o/r", "--input", str(FIXTURES / "duplicates"),
                                "--format", "json")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["duplicate_runs"]), 1)

    def test_missing_field_names_it(self):
        code, out, err = run_main("--repo", "o/r", "--input", str(FIXTURES / "missing-created-at"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("missing field 'createdAt'", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_malformed_timestamp_is_one_line_exit_1(self):
        runs, jobs_by_run = gh_source.load_recorded(FIXTURES / "clean")
        prs = gh_source.load_recorded_prs(FIXTURES / "clean")
        runs[0] = {**runs[0], "startedAt": "not a time"}
        with tempfile.TemporaryDirectory() as tmp:
            gh_source.save_recorded(Path(tmp), runs, jobs_by_run, prs)
            code, out, err = run_main("--repo", "o/r", "--input", tmp)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("invalid timestamp", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_non_utf8_recording_is_one_line_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "runs.json").write_bytes(b'["\xff\xfe"]')
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "ci_metrics.py"), "--repo", "o/r", "--input", tmp],
                capture_output=True, text=True)
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("not UTF-8", proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)

    def test_no_runs_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "runs.json").write_text("[]", encoding="utf-8")
            code, out, err = run_main("--repo", "o/r", "--input", tmp)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no workflow runs", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_gh_missing_message(self):
        with tempfile.TemporaryDirectory() as empty:
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "ci_metrics.py"), "--repo", "o/r"],
                capture_output=True, text=True, env={**os.environ, "PATH": empty})
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("gh", proc.stderr)

    def test_bad_argument_is_one_line_exit_1(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "ci_metrics.py"), "--repo", "o/r", "--limit", "0"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)

    def test_input_and_record_are_exclusive(self):
        code, _, err = run_main("--repo", "o/r", "--input", "a", "--record", "b")
        self.assertEqual(code, 1)
        self.assertEqual(len(err.strip().splitlines()), 1)

    @POSIX_ONLY
    def test_live_fetch_passes_filters_and_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, rec = Path(tmp) / "bin", Path(tmp) / "rec"
            bin_dir.mkdir()
            log = install_fake_gh(bin_dir, FIXTURES / "squash-miss")
            code, out, err = run_main(
                "--repo", "o/r", "--workflow", "Pages", "--branch", "main", "--base", "trunk",
                "--limit", "9", "--record", str(rec), path=path_with(bin_dir))
            self.assertEqual((code, err), (0, ""))
            self.assertIn("## Jobs", out)
            calls = read_calls(log)
            self.assertEqual(calls[0][calls[0].index("--workflow") + 1], "Pages")
            pr_call = [c for c in calls if c[:2] == ["pr", "list"]][0]
            self.assertEqual(pr_call[pr_call.index("--base") + 1], "trunk")
            self.assertEqual(len([c for c in calls if c[:2] == ["run", "view"]]), 4)
            self.assertIn("2 entries were saved outside `trunk`", out)
            _, replayed, _ = run_main("--repo", "o/r", "--input", str(rec), "--base", "trunk")
            self.assertEqual(replayed, out)

    @POSIX_ONLY
    def test_cache_fetch_failure_leaves_caches_unmeasured(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            install_fake_gh(bin_dir, FIXTURES / "clean")
            (bin_dir / "gh").write_text((bin_dir / "gh").read_text(encoding="utf-8").replace(
                'elif args[:1] == ["api"]', 'elif False'), encoding="utf-8")
            code, out, _ = run_main("--repo", "o/r", path=path_with(bin_dir))
        self.assertEqual(code, 0)
        self.assertIn("## Caches", out)
        self.assertIn("Not measured: gh api --paginate failed", out)

    def test_old_recording_without_caches_still_replays(self):
        code, out, _ = run_main("--repo", "o/r", "--input", str(FIXTURES / "clean"))
        self.assertEqual(code, 0)
        self.assertIn("Not measured: no caches.json in the recording.", out)


    def test_malformed_recorded_caches_leave_caches_unmeasured(self):
        with tempfile.TemporaryDirectory() as tmp:
            rec = Path(tmp)
            for f in (FIXTURES / "clean").iterdir():
                (rec / f.name).write_bytes(f.read_bytes())
            (rec / "caches.json").write_text('[{"ref": "refs/heads/main", "size_in_bytes": null}]', encoding="utf-8")
            code, out, _ = run_main("--repo", "o/r", "--input", str(rec))
        self.assertEqual(code, 0)
        self.assertIn("Not measured: cache entry 0", out)

    @POSIX_ONLY
    def test_failed_cache_fetch_drops_a_stale_recording(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, rec = Path(tmp) / "bin", Path(tmp) / "rec"
            bin_dir.mkdir()
            rec.mkdir()
            (rec / "caches.json").write_text("[]", encoding="utf-8")
            install_fake_gh(bin_dir, FIXTURES / "clean")
            (bin_dir / "gh").write_text((bin_dir / "gh").read_text(encoding="utf-8").replace(
                'elif args[:1] == ["api"]', 'elif False'), encoding="utf-8")
            code, _, _ = run_main("--repo", "o/r", "--record", str(rec), path=path_with(bin_dir))
            self.assertEqual(code, 0)
            self.assertFalse((rec / "caches.json").exists())


class CacheUsageTest(unittest.TestCase):
    def test_groups_entries_by_the_ref_that_saved_them(self):
        entries = [{"ref": "refs/heads/main", "size_in_bytes": 2 * 1048576},
                   {"ref": "refs/pull/3/merge", "size_in_bytes": 1048576},
                   {"ref": "refs/pull/4/merge", "size_in_bytes": 1048576},
                   {"ref": "refs/tags/v1", "size_in_bytes": 0}]
        usage = metrics.cache_usage((entries, ""), "main")
        self.assertEqual((usage["entries"], usage["size_mb"]), (4, 4.0))
        self.assertEqual({o["origin"]: o["entries"] for o in usage["by_origin"]},
                         {"integration branch": 1, "pull requests": 2, "other refs": 1})

    def test_unmeasured_keeps_the_reason(self):
        self.assertEqual(metrics.cache_usage((None, "no access"), "main"),
                         {"measured": False, "reason": "no access"})

    def test_cache_entry_without_size_is_a_format_error(self):
        with self.assertRaises(gh_source.GhFormatError):
            gh_source.parse_caches([{"ref": "refs/heads/main"}])


if __name__ == "__main__":
    unittest.main()
