"""Measure a repository's CI runs: job durations, queue time, duplicate runs, scope misses, caches.

Run it before and after an optimization and compare. Fetches with the gh CLI, or replays
a folder written by ``--record``. Exit 0 with a report; exit 1 with one line on stderr when
gh is missing or fails, a field is missing or malformed, there are no runs or an argument is
bad.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import gh_source
import metrics
import trace_event
from report import render

DEFAULT_LIMIT = 50
SCRIPT = "skills/delivery/scripts/ci_metrics.py"


class OneLineParser(argparse.ArgumentParser):
    """Argument errors are one line and exit 1, like every other error of this command."""

    def error(self, message: str):
        sys.stderr.write(f"ci_metrics: {message}\n")
        raise SystemExit(1)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = OneLineParser(prog="ci_metrics.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", required=True, metavar="OWNER/NAME")
    parser.add_argument("--workflow", help="only runs of this workflow (name or file); live fetch only")
    parser.add_argument("--branch", help="only runs of this branch; live fetch only")
    parser.add_argument("--base", default="main",
                        help="branch the pull requests were merged into (default: main); live fetch only")
    parser.add_argument("--limit", type=_positive, default=DEFAULT_LIMIT,
                        help="runs and pull requests to fetch (default: %(default)s)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", type=Path, metavar="DIR", help="replay a folder written by --record")
    source.add_argument("--record", type=Path, metavar="DIR", help="fetch, then save the raw data here")
    parser.add_argument("--format", choices=["md", "json"], default="md")
    return parser


def _no_runs(repo: str) -> gh_source.GhError:
    return gh_source.GhError(f"no workflow runs found for {repo}; check the repository, workflow and branch")


def _fetch(args: argparse.Namespace) -> tuple[list[dict], dict[int, list[dict]], list[dict]]:
    runs = gh_source.fetch_runs(args.repo, args.workflow, args.branch, args.limit)
    if not runs:
        raise _no_runs(args.repo)
    jobs_by_run = {run["databaseId"]: gh_source.fetch_jobs(args.repo, run["databaseId"]) for run in runs}
    prs = gh_source.fetch_merged_prs(args.repo, args.base, args.limit)
    if args.record:
        gh_source.save_recorded(args.record, runs, jobs_by_run, prs)
    return runs, jobs_by_run, prs


def _replay(args: argparse.Namespace) -> tuple[list[dict], dict[int, list[dict]], list[dict]]:
    runs, jobs_by_run = gh_source.load_recorded(args.input)
    if not runs:
        raise _no_runs(args.repo)
    return runs, jobs_by_run, gh_source.load_recorded_prs(args.input)


def _caches(args: argparse.Namespace) -> tuple[list[dict] | None, str]:
    """Cache entries and an empty reason, or None and why they were not measured.

    Caches are secondary to the runs: a live fetch that fails leaves them unmeasured, with the
    reason, and the report goes on.
    """
    try:
        if args.input:
            return gh_source.load_recorded_caches(args.input)
        caches = gh_source.fetch_caches(args.repo)
    except gh_source.GhError as exc:
        if args.record:
            gh_source.drop_recorded_caches(args.record)  # never replay caches from an earlier recording
        return None, str(exc)
    if args.record:
        gh_source.save_recorded_caches(args.record, caches)
    return caches, ""


def _outcome(exc: Exception) -> str:
    """Data that cannot be read is a failed run; gh missing, failing or finding nothing is not a run."""
    return "failed" if isinstance(exc, (gh_source.GhFormatError, metrics.TimeFormatError)) else "not_run"


def _main(argv: list[str] | None, trace: trace_event.Trace) -> int:
    args = build_parser().parse_args(argv)
    try:
        with trace.phase("replay" if args.input else "fetch"):
            runs, jobs_by_run, prs = _replay(args) if args.input else _fetch(args)
            caches = _caches(args)
        with trace.phase("summarize"):
            summary = metrics.summarize(args.repo, runs, jobs_by_run, prs)
            summary["caches"] = metrics.cache_usage(caches, args.base)
    except (gh_source.GhError, metrics.TimeFormatError) as exc:
        trace.outcome = _outcome(exc)
        sys.stderr.write(f"ci_metrics: {exc}\n")
        return 1
    sys.stdout.write(render(summary, args.format))
    return 0


def main(argv: list[str] | None = None) -> int:
    return trace_event.run(SCRIPT, lambda trace: _main(argv, trace), lambda code: "ok" if code == 0 else "failed")


if __name__ == "__main__":
    sys.exit(main())
