"""Render the run-metrics summary as Markdown or JSON."""

from __future__ import annotations

import json
from typing import Literal

NONE_FOUND = "None found."


def _seconds(value: float) -> str:
    return f"{value:.0f} s"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _runs_section(runs: dict) -> list[str]:
    return [
        "## Runs", "",
        f"- Runs analysed: {runs['count']}",
        f"- Wall clock, p50 / p95: {_seconds(runs['p50_s'])} / {_seconds(runs['p95_s'])}",
        f"- Queue, p50 / p95: {_seconds(runs['queue_p50_s'])} / {_seconds(runs['queue_p95_s'])}",
        "",
    ]


def _jobs_section(jobs: list[dict]) -> list[str]:
    lines = ["## Jobs", ""]
    if not jobs:
        return lines + [NONE_FOUND, ""]
    rows = [[s["workflow"], s["job"], str(s["count"]), _seconds(s["p50_s"]), _seconds(s["p95_s"]),
             str(s["billable_min"])] for s in jobs]
    return lines + _table(["Workflow", "Job", "Runs", "p50", "p95", "Billable min"], rows) + [""]


def _duplicates_section(duplicates: list[dict]) -> list[str]:
    lines = ["## Duplicate runs", "",
             "Head commits that ran the same workflow for both a push and a pull request:", ""]
    rows = [f"- `{d['head_sha']}` ({d['workflow']})" for d in duplicates]
    return lines + (rows or [NONE_FOUND]) + [""]


def _misses_section(misses: list[dict]) -> list[str]:
    lines = ["## Skipped in PR, failed after merge", "",
             "A job skipped before the merge and failed on the merged commit: "
             "the change-scope rules that skipped it may be too narrow.", ""]
    rows = [f"- #{m['pr']}: `{m['job']}` ({m['run_url']})" for m in misses]
    return lines + (rows or [NONE_FOUND]) + [""]


def _caches_section(caches: dict | None) -> list[str]:
    lines = ["## Caches", ""]
    if not caches or not caches.get("measured"):
        reason = (caches or {}).get("reason") or "not measured"
        return lines + [f"Not measured: {reason}.", ""]
    lines += [f"- Entries: {caches['entries']}, {caches['size_mb']} MB in all", ""]
    rows = [[c["origin"], str(c["entries"]), f"{c['size_mb']}"] for c in caches["by_origin"]]
    lines += _table(["Saved from", "Entries", "MB"], rows) + [""]
    outside = sum(c["entries"] for c in caches["by_origin"] if c["origin"] != "integration branch")
    if outside:
        lines += [f"{outside} entries were saved outside `{caches['base']}`: a cache writer saves on pull "
                  "requests or other refs (OPS-D7), and those entries crowd out the integration branch's.", ""]
    return lines


def _render_md(summary: dict) -> str:
    lines = [f"# CI run metrics: {summary['repo']}", ""]
    lines += _runs_section(summary["runs"])
    lines += _jobs_section(summary["jobs"])
    lines += _duplicates_section(summary["duplicate_runs"])
    lines += _misses_section(summary["skipped_then_failed"])
    lines += _caches_section(summary.get("caches"))
    return "\n".join(lines).rstrip("\n") + "\n"


def render(summary: dict, fmt: Literal["md", "json"]) -> str:
    if fmt == "md":
        return _render_md(summary)
    if fmt == "json":
        return json.dumps(summary, indent=2, sort_keys=True) + "\n"
    raise ValueError(f"unknown format '{fmt}'")
