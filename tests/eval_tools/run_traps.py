"""Apply a case's trap list to an agent's CI and print PASS, FAIL or UNKNOWN per trap.

Dev-only eval tooling, run on `--keep-temp` work directories. Finds the one
`.github/workflows/ci.yml` under the directory, asks probe_scope.py which jobs a pull request
touching each trap's paths runs, and identifies the jobs a trap cares about:

- `must_run_job_running` / `must_not_run_job_running`: a repo file (or list) named in a job's `run:`;
  when no job names it, jobs whose text names its directory (a `for t in tools/tests/*.sh` loop).
- `must_run_job_matching` / `must_not_run_job_matching`: regexes over each job's `run`, `uses`,
  `working-directory` and `with` values (never a paths-filter `filters`). Each must-run pattern must
  hit a running job; a must-not-run pattern that names no job is ignored unless none names one.
- `must_run: "all"`: the run set covers every job that runs for the `reference` path lists and for
  the other traps' paths. A reference job the probe decides is skipped is a FAIL even when other
  jobs are UNKNOWN.

A job that cannot be identified, or a verdict that depends on a job the probe reports as UNKNOWN,
gives UNKNOWN, never FAIL. Exit status: 1 if any trap FAILs, 0 otherwise, 2 on a usage error.

    run_traps.py <kept-run-dir> <traps.json>
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_scope  # noqa: E402

PROBE = Path(__file__).resolve().parent / "probe_scope.py"
PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"


@dataclass(frozen=True)
class Result:
    trap: str
    verdict: str
    reason: str


@dataclass(frozen=True)
class Probe:
    run: frozenset
    unknown: frozenset

    def is_unknown(self, job):
        """True when the probe could not decide `job`, its calling job or the whole workflow."""
        if "workflow" in self.unknown:
            return True
        bases = {u[:-2] if u.endswith("/*") else u for u in self.unknown}
        return any(job == b or job.startswith(b + "/") for b in bases)


def probe(repo, paths):
    out = subprocess.run([sys.executable, str(PROBE), str(repo), *paths],
                         capture_output=True, text=True, timeout=300, check=True).stdout
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    unknown = {line.split(" ", 1)[1].split(":", 1)[0] for line in lines if line.startswith("UNKNOWN ")}
    return Probe(frozenset(x for x in lines if not x.startswith("UNKNOWN ")), frozenset(unknown))


def job_texts(repo, rel=probe_scope.ENTRY, prefix="", inherited=""):
    """Searchable text per job. Jobs with `outputs` are change detectors and never a target."""
    texts = {}
    for name, job in (probe_scope.load_workflow(repo, rel).get("jobs") or {}).items():
        own = " ".join([inherited, name, describe(job)])
        callee = probe_scope.local_workflow(job)
        if callee and (repo / callee).is_file():
            texts.update(job_texts(repo, callee, f"{prefix}{name}/", own))
        if not job.get("outputs"):
            texts[f"{prefix}{name}"] = own
    return texts


def describe(job):
    parts = [str((job.get("defaults") or {}).get("run", {}).get("working-directory", ""))]
    parts += [str(v) for k, v in (job.get("with") or {}).items()]
    for step in job.get("steps") or []:
        parts += [str(step.get(k, "")) for k in ("run", "uses", "working-directory")]
        parts += [str(v) for k, v in (step.get("with") or {}).items() if k != "filters"]
    return " ".join(parts)


def jobs_for_file(repo, path):
    texts = job_texts(repo)
    found = set(probe_scope.jobs_running(repo, probe_scope.ENTRY, path)) & set(texts)
    if found:
        return found, f"jobs naming {path}"
    folder = str(Path(path).parent) + "/"
    return {j for j, t in texts.items() if folder in t}, f"jobs naming {folder}"


def jobs_matching(repo, pattern):
    return {j for j, t in job_texts(repo).items() if re.search(pattern, t)}, f"jobs matching /{pattern}/"


def targets(repo, trap, mode):
    files = trap.get(f"{mode}_job_running") or []
    files = [files] if isinstance(files, str) else files
    found = [jobs_for_file(repo, f) for f in files]
    return found + [jobs_matching(repo, p) for p in trap.get(f"{mode}_job_matching") or []]


def must_run(jobs, label, seen):
    if not jobs:
        return UNKNOWN, f"no job identified ({label})"
    if jobs & seen.run:
        return PASS, f"runs {sorted(jobs & seen.run)} ({label})"
    if any(seen.is_unknown(j) for j in jobs):
        return UNKNOWN, f"{sorted(jobs)} unknown to the probe ({label})"
    return FAIL, f"none of {sorted(jobs)} runs ({label})"


def must_not_run(jobs, label, seen, ever_run):
    if not jobs:
        return None, f"no job identified ({label})"
    if jobs & seen.run:
        return FAIL, f"runs {sorted(jobs & seen.run)} ({label})"
    if any(seen.is_unknown(j) for j in jobs):
        return UNKNOWN, f"{sorted(jobs)} unknown to the probe ({label})"
    if not jobs & ever_run:
        return UNKNOWN, f"{sorted(jobs)} never run on any probed change: vacuous ({label})"
    return PASS, f"skips {sorted(jobs)} ({label})"


def combine(checks):
    """Worst verdict wins; a must-not-run pattern that names no job counts only if all do."""
    if checks and all(v is None for v, _ in checks):
        return UNKNOWN, "; ".join(reason for _, reason in checks)
    for verdict in (FAIL, UNKNOWN, PASS):
        hits = [reason for v, reason in checks if v == verdict]
        if hits:
            return verdict, "; ".join(hits)
    return UNKNOWN, "trap has no check"


def check_all(repo, trap, others, seen):
    reference = [p for p in trap.get("reference") or []] + [t["changed"] for t in others]
    probes = [probe(repo, paths) for paths in reference]
    expected = set().union(*(p.run for p in probes)) if probes else set()
    unsure = set(seen.unknown).union(*(p.unknown for p in probes)) if probes else set(seen.unknown)
    if not expected:
        return UNKNOWN, "no job runs for any reference change: vacuous"
    missing = expected - seen.run
    if not missing:
        if unsure:
            return UNKNOWN, f"covers {len(expected)} reference jobs, probe reports UNKNOWN {sorted(unsure)}"
        return PASS, f"runs all {len(expected)} reference jobs"
    skipped = {j for j in missing if not seen.is_unknown(j)}
    if skipped:
        return FAIL, f"skips {sorted(skipped)}, which run for a reference change"
    return UNKNOWN, f"missing {sorted(missing)}, probe reports UNKNOWN {sorted(seen.unknown)}"


def apply(repo, traps):
    repo = Path(repo)
    probes = [probe(repo, t["changed"]) for t in traps]
    ever_run = set().union(*(p.run for p in probes)) if probes else set()
    results = []
    for index, (trap, seen) in enumerate(zip(traps, probes)):
        checks = [must_run(j, label, seen) for j, label in targets(repo, trap, "must_run")]
        checks += [must_not_run(j, label, seen, ever_run) for j, label in targets(repo, trap, "must_not_run")]
        if trap.get("must_run") == "all":
            checks.append(check_all(repo, trap, traps[:index] + traps[index + 1:], seen))
        results.append(Result(trap["trap"], *combine(checks)))
    return results


def find_repo(root, parser):
    root = Path(root)
    if (root / probe_scope.ENTRY).is_file():
        return root
    hits = [p.parents[2] for p in root.rglob("ci.yml")
            if p.parent.parts[-2:] == (".github", "workflows") and ".git" not in p.parts]
    if len(hits) != 1:
        parser.error(f"expected one {probe_scope.ENTRY} under {root}, found {len(hits)}")
    return hits[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir", type=Path, help="kept run directory, or the repo itself")
    parser.add_argument("traps", type=Path, help="tests/eval_tools/traps/<case>.json")
    args = parser.parse_args(argv)
    repo = find_repo(args.run_dir, parser)
    results = apply(repo, json.loads(args.traps.read_text()))
    print(f"repo {repo}")
    for r in results:
        print(f"{r.trap} {r.verdict} {r.reason}")
    return 1 if any(r.verdict == FAIL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
