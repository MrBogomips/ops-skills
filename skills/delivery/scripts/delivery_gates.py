#!/usr/bin/env python3
"""Checks the pipeline against the gates and path map declared in the delivery tailoring file.

Subcommands, run from the project root:

  map     every job named in `gates`, `paths` and `branches` exists in the workflows, the job of a blocking
          gate does not continue on error, a pipeline with jobs declares at least one gate, and the declared
          branches keep a full verification on pre-production and production (OPS-D1, OPS-D2, OPS-D6, OPS-D13);
  guard   a change that removes or loosens a blocking gate carries nothing but the tailoring file and the
          workflows (OPS-D1).

Exit status: 0 passed, 1 failed, 2 not run. The last line states the outcome.
Requires Python 3.9+ and PyYAML.

When the environment variable HARNESS_TRACE_DIR names a folder, each run appends one event to
`<plugin>.jsonl` there: names, times and the outcome only. The file is copied alone into projects, so
the writer is inline and the plugin's name and version are constants.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import PurePosixPath

TAILORING = ".ops-skills/delivery.md"
WORKFLOWS = ".github/workflows"
PASS, FAIL, NOT_RUN = 0, 1, 2
PLUGIN, VERSION = "ops-skills", "0.2.0"  # the plugin's manifest; a unit test keeps them equal
SCRIPT = "skills/delivery/scripts/delivery_gates.py"
TRACE_VARIABLE = "HARNESS_TRACE_DIR"
OUTCOMES = {PASS: "ok", FAIL: "failed", NOT_RUN: "not_run"}
ROLES = ("development", "acceptance", "pre-production", "production")
VERIFICATIONS = ("full", "scoped", "light")
PROMOTION_ROLES = ("pre-production", "production")

try:
    import yaml
except ImportError:  # reported as not run by main()
    yaml = None


class NotRun(Exception):
    """The check cannot run: missing input, missing dependency, unresolved ref."""


class Invalid(Exception):
    """An input exists but cannot be read as declared: the check fails."""


@dataclass(frozen=True)
class Job:
    workflow: str
    line: int
    continue_on_error: bool

    @property
    def where(self) -> str:
        return f"{self.workflow}:{self.line}"


@dataclass(frozen=True)
class Gate:
    id: str
    stage: str
    blocking: bool
    rules: frozenset


# ---------------------------------------------------------------- reading


def front_matter(text: str, where: str) -> dict:
    match = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(\r?\n|\Z)", text, re.DOTALL)
    if not match:
        return {}
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise Invalid(f"{where}: front matter is not valid YAML: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise Invalid(f"{where}: front matter is not a mapping")
    return data


def gates_of(data: dict, where: str) -> dict[str, Gate]:
    gates: dict[str, Gate] = {}
    for i, entry in enumerate(data.get("gates") or []):
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("stage"):
            raise Invalid(f"{where}: gates[{i}] needs an id and a stage")
        gates[str(entry["id"])] = Gate(
            id=str(entry["id"]),
            stage=str(entry["stage"]),
            blocking=entry.get("blocking") is True,
            rules=frozenset(str(r) for r in entry.get("rules") or []),
        )
    return gates


def path_stages(data: dict, where: str) -> list[str]:
    stages: list[str] = []
    for i, entry in enumerate(data.get("paths") or []):
        if not isinstance(entry, dict) or not isinstance(entry.get("stages", []), list):
            raise Invalid(f"{where}: paths[{i}] needs a list of stages")
        stages += [str(s) for s in entry.get("stages") or []]
    return stages


def branch_findings(data: dict, where: str, jobs: dict) -> list[str]:
    """Findings on the declared `branches`: roles, depth of verification and deferred jobs."""
    declared = data.get("branches") or []
    if not isinstance(declared, list):
        return [f"{where}: branches must be a list of branches (OPS-D6)"]
    findings = []
    for i, entry in enumerate(declared):
        if not isinstance(entry, dict) or not entry.get("name"):
            findings.append(f"{where}: branches[{i}] needs a name (OPS-D6)")
            continue
        name, role, depth = entry["name"], entry.get("role"), entry.get("verification")
        deferred = entry.get("deferred") or []
        if role not in ROLES:
            findings.append(f"{where}: branch {name}: role must be one of {', '.join(ROLES)} (OPS-D6)")
        if depth not in VERIFICATIONS:
            findings.append(f"{where}: branch {name}: verification must be one of {', '.join(VERIFICATIONS)} (OPS-D6)")
        elif role in PROMOTION_ROLES and depth != "full":
            findings.append(f"{where}: branch {name}: a {role} branch is verified in full, not {depth} (OPS-D13)")
        if not isinstance(deferred, list):
            findings.append(f"{where}: branch {name}: deferred must be a list of jobs (OPS-D6)")
            continue
        if deferred and depth != "light":
            findings.append(f"{where}: branch {name}: deferred jobs need verification light (OPS-D6)")
        findings += [f"{where}: branch {name}: deferred job {job} is not in the workflows (OPS-D2)"
                     for job in sorted(map(str, deferred)) if job not in jobs]
    return findings


def job_line(text: str, job: str) -> int:
    for number, line in enumerate(text.splitlines(), start=1):
        if re.match(rf"^\s+['\"]?{re.escape(job)}['\"]?\s*:", line):
            return number
    return 1


def jobs_of(files: dict[str, str]) -> dict[str, Job]:
    jobs: dict[str, Job] = {}
    for rel, text in sorted(files.items()):
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise Invalid(f"{rel}: not valid YAML: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), dict):
            continue
        for name, body in data["jobs"].items():
            body = body if isinstance(body, dict) else {}
            jobs.setdefault(str(name), Job(rel, job_line(text, str(name)), body.get("continue-on-error") is True))
    return jobs


def is_workflow(rel: str) -> bool:
    path = PurePosixPath(rel)
    return str(path.parent) == WORKFLOWS and path.suffix in (".yml", ".yaml")


def worktree_workflows() -> dict[str, str]:
    if not os.path.isdir(WORKFLOWS):
        return {}
    files = {}
    for name in sorted(os.listdir(WORKFLOWS)):
        rel = f"{WORKFLOWS}/{name}"
        if is_workflow(rel) and os.path.isfile(rel):
            with open(rel, encoding="utf-8") as handle:
                files[rel] = handle.read()
    return files


def read_tailoring(path: str) -> str:
    if not os.path.isfile(path):
        raise NotRun(f"no tailoring file at {path}")
    with open(path, encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------- git


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise NotRun(f"git {' '.join(args)}: {result.stderr.strip() or 'failed'}")
    return result.stdout


def default_base() -> str:
    branch = os.environ.get("GITHUB_BASE_REF")
    return f"origin/{branch}" if branch else "origin/HEAD"


def at_base(base: str, rel: str) -> str | None:
    result = subprocess.run(["git", "show", f"{base}:{rel}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def base_workflows(base: str) -> dict[str, str]:
    names = git("ls-tree", "-r", "--name-only", base, "--", WORKFLOWS).splitlines()
    return {rel: at_base(base, rel) or "" for rel in names if is_workflow(rel)}


# ---------------------------------------------------------------- checks


def check_map(tailoring: str) -> list[str]:
    data = front_matter(read_tailoring(tailoring), tailoring)
    workflows = worktree_workflows()
    if not workflows:
        raise NotRun(f"no workflows under {WORKFLOWS}")
    jobs = jobs_of(workflows)
    gates = gates_of(data, tailoring)
    findings = []
    if jobs and not gates:
        findings.append(f"{tailoring}: no gates declared, but the workflows define {len(jobs)} jobs (OPS-D1)")
    for gate in gates.values():
        job = jobs.get(gate.stage)
        if job is None:
            findings.append(f"{tailoring}: gate {gate.id}: no job {gate.stage} in the workflows (OPS-D2)")
        elif gate.blocking and job.continue_on_error:
            findings.append(f"{job.where}: blocking gate {gate.id}: job {gate.stage} has continue-on-error (OPS-D2)")
    for stage in sorted(set(path_stages(data, tailoring))):
        if stage not in jobs:
            findings.append(f"{tailoring}: paths: no job {stage} in the workflows (OPS-D2)")
    return findings + branch_findings(data, tailoring, jobs)


def loosenings(old: dict[str, Gate], new: dict[str, Gate], old_jobs: dict[str, Job],
               new_jobs: dict[str, Job]) -> list[str]:
    out = []
    for gate in old.values():
        if not gate.blocking:
            continue
        now = new.get(gate.id)
        if now is None:
            out.append(f"blocking gate {gate.id} removed")
            continue
        if not now.blocking:
            out.append(f"gate {gate.id} no longer blocking")
        if now.stage != gate.stage:
            out.append(f"gate {gate.id} moved from job {gate.stage} to {now.stage}")
        if gate.rules - now.rules:
            out.append(f"gate {gate.id} answers fewer rules: {', '.join(sorted(gate.rules - now.rules))}")
    for gate in new.values():
        before = old.get(gate.id)
        if not gate.blocking or before is None or not before.blocking:
            continue
        job_before, job_now = old_jobs.get(gate.stage), new_jobs.get(gate.stage)
        if job_before is not None and job_now is None:
            out.append(f"gate {gate.id}: job {gate.stage} removed from the workflows")
        elif job_before is not None and job_now.continue_on_error and not job_before.continue_on_error:
            out.append(f"gate {gate.id}: job {gate.stage} now has continue-on-error ({job_now.where})")
    return out


def check_guard(tailoring: str, base: str) -> tuple[list[str], list[str]]:
    """Returns (findings, notices)."""
    head_text = read_tailoring(tailoring)
    try:
        merge_base = git("merge-base", base, "HEAD").strip()
    except NotRun as exc:
        raise NotRun(f"base {base} cannot be resolved; fetch it or pass --base ({exc})") from exc
    base_text = at_base(merge_base, tailoring)
    if base_text is None:
        return [], [f"{tailoring} is new in this change: no gate to compare with"]
    old = gates_of(front_matter(base_text, f"{base}:{tailoring}"), f"{base}:{tailoring}")
    new = gates_of(front_matter(head_text, tailoring), tailoring)
    found = loosenings(old, new, jobs_of(base_workflows(merge_base)), jobs_of(worktree_workflows()))
    if not found:
        return [], []
    changed = git("diff", "--name-only", "--no-renames", merge_base).splitlines()
    changed += git("ls-files", "--others", "--exclude-standard").splitlines()
    others = sorted({p for p in changed if p != tailoring and not is_workflow(p)})
    if not others:
        return [], [f"{item}: in a change of its own, for the reviewer" for item in found]
    findings = [f"{item} (OPS-D1)" for item in found]
    findings.append("the same change also touches: " + ", ".join(others))
    return findings, []


# ---------------------------------------------------------------- trace


def write_trace(started: float, elapsed_s: float, outcome: str) -> None:
    """Append this run's event in one binary write; a trace that cannot be written is dropped."""
    folder = os.environ.get(TRACE_VARIABLE, "")
    if not folder or not os.path.isabs(folder):  # the variable names an absolute path, or nothing is written
        return
    try:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(started)) + f".{int(started * 1000) % 1000:03d}Z"
        event = {"plugin": PLUGIN, "version": VERSION, "skill": "delivery", "script": SCRIPT, "start": stamp,
                 "duration_ms": int(elapsed_s * 1000), "outcome": outcome}
        os.makedirs(folder, exist_ok=True)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(os.path.join(folder, f"{PLUGIN}.jsonl"), flags, 0o644)
        try:
            os.write(fd, (json.dumps(event, separators=(", ", ": ")) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
    except Exception:
        pass


# ---------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    started, clock = time.time(), time.monotonic()
    outcome = "failed"
    try:
        code = run_checks(argv)
        outcome = OUTCOMES.get(code, "failed")
        return code
    except SystemExit:
        outcome = "not_run"
        raise
    finally:
        write_trace(started, time.monotonic() - clock, outcome)


def run_checks(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["map", "guard"])
    parser.add_argument("--tailoring", default=TAILORING, help=f"tailoring file (default {TAILORING})")
    parser.add_argument("--base", help="base ref for guard (default origin/$GITHUB_BASE_REF or origin/HEAD)")
    args = parser.parse_args(argv)
    check = f"delivery-{args.command}" if args.command == "map" else "gate-guard"
    try:
        if yaml is None:
            raise NotRun("PyYAML is not installed (pip install pyyaml)")
        if args.command == "map":
            findings, notices = check_map(args.tailoring), []
        else:
            findings, notices = check_guard(args.tailoring, args.base or default_base())
    except NotRun as exc:
        print(f"{check}: not run: {exc}")
        return NOT_RUN
    except Invalid as exc:
        print(f"{check}: failed: {exc}")
        return FAIL
    for line in notices:
        print(f"notice: {line}")
    for line in findings:
        print(f"finding: {line}")
    if findings:
        print(f"{check}: failed: {len(findings)} finding(s)")
        return FAIL
    print(f"{check}: passed")
    return PASS


if __name__ == "__main__":
    sys.exit(main())
