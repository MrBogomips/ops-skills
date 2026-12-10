"""Run metrics computed from validated gh data: durations, queue time, waste and misses.

Pure functions: nothing here runs gh or reads files. A run passed to the PR functions is
a run dict with its jobs under the key ``jobs`` (see ``attach_jobs``).
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

SECONDS_PER_MINUTE = 60
BYTES_PER_MB = 1024 * 1024
JOB_SUFFIX = re.compile(r"/job/\d+$")
FAILED = {"failure", "timed_out", "startup_failure"}


class TimeFormatError(ValueError):
    """A timestamp gh (or a recording) returned is not ISO 8601; reported as one line."""


@dataclass(frozen=True)
class JobStats:
    workflow: str
    job: str
    count: int
    p50_s: float
    p95_s: float
    billable_min: int


@dataclass(frozen=True)
class Miss:
    pr: int
    job: str
    run_url: str


def parse_time(value: str) -> datetime | None:
    """A gh timestamp, or None for the zero value gh reports for a job that never started."""
    if not value or (isinstance(value, str) and value.startswith("0001-")):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (TypeError, ValueError, AttributeError) as exc:
        raise TimeFormatError(f"invalid timestamp {value!r}") from exc


def _seconds_between(start: str, end: str) -> float | None:
    begin, finish = parse_time(start), parse_time(end)
    if begin is None or finish is None:
        return None
    return max((finish - begin).total_seconds(), 0.0)


def _percentile(sorted_values: list[float], fraction: float) -> float:
    """Nearest-rank percentile of a sorted, non-empty list."""
    rank = max(math.ceil(fraction * len(sorted_values)), 1)
    return sorted_values[rank - 1]


def _job_seconds(job: dict) -> float | None:
    if job["conclusion"] == "skipped":
        return None
    return _seconds_between(job["startedAt"], job["completedAt"])


def job_durations(runs: list[dict], jobs_by_run: dict[int, list[dict]]) -> list[JobStats]:
    """Per (workflow, job): runs counted, p50 and p95 duration, billable minutes (rounded up per job)."""
    durations: dict[tuple[str, str], list[float]] = defaultdict(list)
    for run in runs:
        for job in jobs_by_run[run["databaseId"]]:
            seconds = _job_seconds(job)
            if seconds is not None:
                durations[(run["workflowName"], job["name"])].append(seconds)
    stats = []
    for (workflow, name), values in sorted(durations.items()):
        values.sort()
        billable = sum(math.ceil(v / SECONDS_PER_MINUTE) for v in values)
        stats.append(JobStats(workflow, name, len(values), _percentile(values, 0.5),
                              _percentile(values, 0.95), billable))
    return stats


def queue_seconds(run: dict, jobs: list[dict]) -> float | None:
    """First job start minus the start of the run's latest attempt; None when no job started.

    The jobs gh returns are those of the latest attempt, and the run's ``startedAt`` resets on
    each re-run, unlike ``createdAt``. Jobs carried over from an earlier attempt started before
    it and are left out.
    """
    started = parse_time(run["startedAt"])
    if started is None:
        return None
    starts = [parse_time(j["startedAt"]) for j in jobs if j["conclusion"] != "skipped"]
    starts = [s for s in starts if s is not None and s >= started]
    if not starts:
        return None
    return (min(starts) - started).total_seconds()


def duplicate_runs(runs: list[dict]) -> list[dict]:
    """(workflow, head SHA) pairs that have both a push run and a pull_request run."""
    events: dict[tuple[str, str], set[str]] = defaultdict(set)
    for run in runs:
        events[(run["workflowName"], run["headSha"])].add(run["event"])
    return [{"workflow": workflow, "head_sha": sha} for (workflow, sha), seen in sorted(events.items())
            if {"push", "pull_request"} <= seen]


def attach_jobs(runs: list[dict], jobs_by_run: dict[int, list[dict]]) -> list[dict]:
    return [{**run, "jobs": jobs_by_run[run["databaseId"]]} for run in runs]


def link_pr_runs(runs: list[dict], prs: list[dict], jobs_by_run: dict[int, list[dict]]
                 ) -> tuple[dict[int, list[dict]], list[dict], dict[int, str]]:
    """The inputs of ``skipped_then_failed``: runs on each PR head, all runs, merge SHA per PR.

    A PR's runs match on ``headSha == headRefOid``; its post-merge runs are matched later
    on the merge commit, which is the squash, rebase or merge commit alike.
    """
    full = attach_jobs(runs, jobs_by_run)
    pr_runs = {pr["number"]: [r for r in full if r["headSha"] == pr["headRefOid"]] for pr in prs}
    merge_sha = {pr["number"]: pr["mergeCommit"]["oid"] for pr in prs}
    return pr_runs, full, merge_sha


def _skipped_in_pr(runs: list[dict]) -> set[tuple[str, str]]:
    """(workflow, job) pairs skipped in a PR run and never run in any of them."""
    skipped, ran = set(), set()
    for run in runs:
        for job in run["jobs"]:
            key = (run["workflowName"], job["name"])
            (skipped if job["conclusion"] == "skipped" else ran).add(key)
    return skipped - ran


def _run_url(job: dict) -> str:
    return JOB_SUFFIX.sub("", job["url"])


def skipped_then_failed(pr_runs: dict[int, list[dict]], post_merge_runs: list[dict],
                        merge_sha_by_pr: dict[int, str]) -> list[Miss]:
    """Jobs skipped in a PR that failed on its merged commit: scope rules that are too narrow."""
    misses = []
    for pr, runs in sorted(pr_runs.items()):
        merge_sha = merge_sha_by_pr.get(pr)
        skipped = _skipped_in_pr(runs)
        seen = set()
        for run in post_merge_runs:
            if run["headSha"] != merge_sha:
                continue
            for job in run["jobs"]:
                key = (run["workflowName"], job["name"])
                if job["conclusion"] in FAILED and key in skipped and key not in seen:
                    seen.add(key)
                    misses.append(Miss(pr, job["name"], _run_url(job)))
    return misses


def _spread(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    ordered = sorted(values)
    return _percentile(ordered, 0.5), _percentile(ordered, 0.95)


def _runs_summary(runs: list[dict], jobs_by_run: dict[int, list[dict]]) -> dict:
    walls = [s for r in runs if r["status"] == "completed"
             if (s := _seconds_between(r["startedAt"], r["updatedAt"])) is not None]
    queues = [q for r in runs if (q := queue_seconds(r, jobs_by_run[r["databaseId"]])) is not None]
    wall_p50, wall_p95 = _spread(walls)
    queue_p50, queue_p95 = _spread(queues)
    return {"count": len(runs), "p50_s": wall_p50, "p95_s": wall_p95,
            "queue_p50_s": queue_p50, "queue_p95_s": queue_p95}


def _origin(ref: str, base: str) -> str:
    if ref == f"refs/heads/{base}":
        return "integration branch"
    if ref.startswith("refs/pull/"):
        return "pull requests"
    return "other refs"


def cache_usage(caches: tuple[list[dict] | None, str], base: str) -> dict:
    """Cache entries and size by the ref that saved them: integration branch, pull requests, other refs.

    Entries saved outside the integration branch are what OPS-D7 forbids.
    """
    entries, reason = caches
    if entries is None:
        return {"measured": False, "reason": reason}
    totals: dict[str, list[int]] = {o: [0, 0] for o in ("integration branch", "pull requests", "other refs")}
    for entry in entries:
        bucket = totals[_origin(str(entry["ref"]), base)]
        bucket[0] += 1
        bucket[1] += int(entry["size_in_bytes"])
    return {
        "measured": True,
        "base": base,
        "entries": len(entries),
        "size_mb": round(sum(b[1] for b in totals.values()) / BYTES_PER_MB, 1),
        "by_origin": [{"origin": o, "entries": n, "size_mb": round(size / BYTES_PER_MB, 1)}
                      for o, (n, size) in totals.items()],
    }


def summarize(repo: str, runs: list[dict], jobs_by_run: dict[int, list[dict]],
              prs: list[dict]) -> dict:
    """The plain-data summary that ``report.render`` prints."""
    pr_runs, full, merge_sha = link_pr_runs(runs, prs, jobs_by_run)
    return {
        "repo": repo,
        "runs": _runs_summary(runs, jobs_by_run),
        "jobs": [asdict(s) for s in job_durations(runs, jobs_by_run)],
        "duplicate_runs": duplicate_runs(runs),
        "skipped_then_failed": [asdict(m) for m in skipped_then_failed(pr_runs, full, merge_sha)],
    }
