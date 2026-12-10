"""Fetch workflow runs, jobs and merged pull requests with the gh CLI, and validate them.

This is the only module that runs ``gh``. Every object it returns holds just the fields
the metrics need; a field that gh did not return stops the run with an error naming it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

GH_TIMEOUT = 120
RUN_FIELDS = ("databaseId", "event", "headSha", "headBranch", "status", "conclusion",
              "createdAt", "startedAt", "updatedAt", "workflowName")
JOB_FIELDS = ("name", "status", "conclusion", "startedAt", "completedAt", "url")
PR_FIELDS = "number,headRefOid,mergeCommit"
CACHE_FIELDS = ("ref", "size_in_bytes")
CACHE_JQ = ".actions_caches[] | {ref, size_in_bytes}"
CACHES_FILE = "caches.json"


class GhError(Exception):
    """gh is missing, failed, or a recorded file cannot be read; reported as one line."""


class GhFormatError(GhError):
    """gh (or a recording) returned data without a field the metrics need."""


def require(obj: dict, field: str, where: str) -> object:
    """The value of ``field``, or a GhFormatError naming the field and where it was expected."""
    if not isinstance(obj, dict) or field not in obj:
        raise GhFormatError(f"missing field '{field}' in {where}")
    return obj[field]


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _gh_json(args: list[str]) -> object:
    return _parse_json(_gh_text(args), f"gh {' '.join(args[:2])}")


def _gh_text(args: list[str]) -> str:
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=GH_TIMEOUT)
    except FileNotFoundError as exc:
        raise GhError("gh not found on PATH: install the GitHub CLI and run 'gh auth login'") from exc
    except subprocess.TimeoutExpired as exc:
        raise GhError(f"gh {' '.join(args[:2])} timed out after {GH_TIMEOUT} s") from exc
    except OSError as exc:
        raise GhError(f"cannot run gh: {_one_line(str(exc))}") from exc
    if proc.returncode != 0:
        detail = _one_line(proc.stderr) or f"exit status {proc.returncode}"
        raise GhError(f"gh {' '.join(args[:2])} failed: {detail}")
    return proc.stdout


def _parse_json(text: str, where: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise GhFormatError(f"invalid JSON in {where}: {exc.msg}") from exc


def _pick(obj: dict, fields: tuple[str, ...], where: str) -> dict:
    return {field: require(obj, field, where) for field in fields}


def parse_runs(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        raise GhFormatError("run list is not a JSON list")
    runs = []
    for index, item in enumerate(raw):
        run_id = item.get("databaseId", index) if isinstance(item, dict) else index
        runs.append(_pick(item, RUN_FIELDS, f"run {run_id}"))
    return runs


def parse_jobs(raw: object, run_id: int) -> list[dict]:
    where = f"jobs of run {run_id}"
    jobs = require(raw, "jobs", where)
    if not isinstance(jobs, list):
        raise GhFormatError(f"'jobs' is not a list in {where}")
    return [_pick(job, JOB_FIELDS, where) for job in jobs]


def parse_prs(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        raise GhFormatError("pull request list is not a JSON list")
    prs = []
    for item in raw:
        where = f"pull request {item.get('number', '?') if isinstance(item, dict) else '?'}"
        merge = require(item, "mergeCommit", where)
        prs.append({"number": require(item, "number", where),
                    "headRefOid": require(item, "headRefOid", where),
                    "mergeCommit": {"oid": require(merge, "oid", f"mergeCommit of {where}")}})
    return prs


def parse_caches(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        raise GhFormatError("cache list is not a JSON list")
    entries = [_pick(item, CACHE_FIELDS, f"cache entry {index}") for index, item in enumerate(raw)]
    for index, entry in enumerate(entries):
        size = entry["size_in_bytes"]
        if not isinstance(entry["ref"], str) or not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise GhFormatError(f"cache entry {index}: ref must be text and size_in_bytes a whole number")
    return entries


def fetch_runs(repo: str, workflow: str | None, branch: str | None, limit: int) -> list[dict]:
    args = ["run", "list", "--repo", repo, "--limit", str(limit), "--json", ",".join(RUN_FIELDS)]
    if workflow:
        args += ["--workflow", workflow]
    if branch:
        args += ["--branch", branch]
    return parse_runs(_gh_json(args))


def fetch_jobs(repo: str, run_id: int) -> list[dict]:
    raw = _gh_json(["run", "view", str(run_id), "--repo", repo, "--json", "jobs"])
    return parse_jobs(raw, run_id)


def fetch_merged_prs(repo: str, base: str, limit: int) -> list[dict]:
    args = ["pr", "list", "--repo", repo, "--state", "merged", "--base", base,
            "--limit", str(limit), "--json", PR_FIELDS]
    return parse_prs(_gh_json(args))


def fetch_caches(repo: str) -> list[dict]:
    """The repository's Actions cache entries: the ref that saved each one and its size."""
    args = ["api", "--paginate", f"repos/{repo}/actions/caches?per_page=100", "--jq", CACHE_JQ]
    text = _gh_text(args)
    return parse_caches([_parse_json(line, "gh api caches") for line in text.splitlines() if line.strip()])


def _read_json(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GhError(f"cannot read {path}: {_one_line(exc.strerror or str(exc))}") from exc
    except UnicodeDecodeError as exc:
        raise GhFormatError(f"{path} is not UTF-8 text: byte {exc.start}") from exc
    return _parse_json(text, str(path))


def load_recorded(path: Path) -> tuple[list[dict], dict[int, list[dict]]]:
    """Runs and the jobs of each run from a folder written by ``save_recorded``."""
    runs = parse_runs(_read_json(path / "runs.json"))
    jobs_by_run = {run["databaseId"]: parse_jobs(_read_json(path / f"jobs-{run['databaseId']}.json"),
                                                 run["databaseId"])
                   for run in runs}
    return runs, jobs_by_run


def load_recorded_prs(path: Path) -> list[dict]:
    return parse_prs(_read_json(path / "prs.json"))


def load_recorded_caches(path: Path) -> tuple[list[dict] | None, str]:
    """Recorded cache entries, or None with the reason when the recording has none."""
    if not (path / CACHES_FILE).is_file():
        return None, f"no {CACHES_FILE} in the recording"
    return parse_caches(_read_json(path / CACHES_FILE)), ""


def save_recorded_caches(path: Path, caches: list[dict]) -> None:
    _write_json(path / CACHES_FILE, caches)


def drop_recorded_caches(path: Path) -> None:
    try:
        (path / CACHES_FILE).unlink(missing_ok=True)
    except OSError as exc:
        raise GhError(f"cannot remove {path / CACHES_FILE}: {_one_line(exc.strerror or str(exc))}") from exc


def _write_json(path: Path, data: object) -> None:
    try:
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError as exc:
        raise GhError(f"cannot write {path}: {_one_line(exc.strerror or str(exc))}") from exc


def save_recorded(path: Path, runs: list[dict], jobs_by_run: dict[int, list[dict]],
                  prs: list[dict]) -> None:
    """Write what was fetched, in the layout ``load_recorded`` reads (the ``--record`` option)."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GhError(f"cannot create {path}: {_one_line(exc.strerror or str(exc))}") from exc
    _write_json(path / "runs.json", runs)
    _write_json(path / "prs.json", prs)
    for run_id, jobs in jobs_by_run.items():
        _write_json(path / f"jobs-{run_id}.json", {"jobs": jobs})
