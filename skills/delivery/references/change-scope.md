# Change scope

Read this only after SKILL.md section 5 has decided that the repository needs change scoping. A path map that is too
narrow produces a green check that is indistinguishable from a real one, so every rule below errs towards running
more.

## Choose the route

1. **The build tool's affected graph**, when the repository has one. Recognise it by a workspace or build
   configuration that declares the projects and their dependencies, plus a command that selects the projects
   affected since a git ref (monorepo task runners and build systems with a project graph, such as Nx, Bazel, Pants,
   or Gradle and Maven with a module graph). It follows real dependencies, including transitive ones, which a path
   map does not.
2. **A `changes` job with a tested detector script**, otherwise. It diffs the pull request, classifies each path and
   exposes one output per job (or a JSON list) to the jobs that depend on it.

The rules in "Fail open" and "Safety net" hold for both routes.

### Affected graph: the files outside every project

The graph knows projects, not the whole tree. Check what the tool reports when a pull request touches a file that
belongs to no project: root configuration, CI files, the lockfile, scripts outside the workspace, a new top-level
folder. Many tools then report "nothing affected".

- Declare the shared files as global inputs in the tool's configuration when it supports that, so that changing them
  affects every project.
- Add a guard step: if the diff contains a path outside every project and outside the explicit no-CI list, run
  everything.
- Verify it: run the tool's affected listing (dry run) against a branch that adds a file in a new top-level folder,
  and against one that changes only the lockfile.

## Detector route

### Step 1: inventory what each job reads

Before writing the map, list for every job the files it reads, not just its folder:

- the scripts it calls, followed through sourced helpers and imported modules to the files they open;
- fixtures, schemas, migrations, generated-code inputs, registration files and configuration outside its folder;
- files other jobs produce that it consumes (an API description a client is generated from);
- the source of generated code it compiles, even when the generated code is committed: a change to the source runs
  every consumer.

Write the result as a table, job → paths read. Every read outside the job's own area becomes a map entry and a
detector test case. A dependency found later in review is a dependency the inventory missed: add the test, then the
map entry.

### Step 2: classify every path

The classifier is total: each changed path falls into exactly one class, and the fall-through is "everything".

| Class | Paths | Runs |
|---|---|---|
| Run everything | pipeline files, the detector and its tests, shared configuration, lockfiles at any depth, toolchain version files, root build files | every job |
| Area | the paths in the inventory table | the jobs that read them |
| No CI | an explicit list: documentation, editor settings | nothing |
| Unknown | anything not matched above | every job |

"No CI" is a list, never a default: a path that matches no rule runs everything, including a new top-level folder.

### Fail open

Run everything when:

- a path matches no rule;
- the diff is empty, or the diff command fails, or the base commit cannot be fetched;
- the event is not a pull request: a push to the integration branch and a merge queue entry run everything.

### Jobs under a minute run always

Keep jobs with a p50 under a minute out of the map: skipping them saves less than the detector and the skip logic
cost, and they catch what the map misses. Without metrics, only lints and format checks count as short; a test or
build job stays in the map.

### The detector is a tested script

Put the detector in a file in the repository (for example `.github/scripts/changes.py`), not inline in the workflow,
with unit tests that run in CI whenever the detector, its tests or the workflow change. Minimum test cases:

- one changed file per area, expecting exactly that area's jobs;
- one per cross-area read from the inventory;
- a file in a new top-level folder, expecting everything;
- an empty diff, expecting everything;
- a documentation-only change, expecting the explicit `none`;
- a file moved from an area into the no-CI list, expecting that area's jobs;
- a pipeline file and a lockfile, each expecting everything.

The aggregate required check accepts `skipped` only for the path-selected jobs, and only when the `changes` job
itself succeeded: a failed detector skips its dependants, and a check that accepts those skips turns a broken
detector into a green pull request.

## Safety net

Run everything in the merge queue before each merge, or on the integration branch after it (the detector selects
everything for both events). A failure there that passed on the pull request is a scope miss. After the merge, the
metrics script lists it under "Skipped in PR, failed after merge". In the merge queue it does not: the entry never
merges, so no run exists on a merge commit, and the miss shows only as the failed queue entry. Fix the map and add
the test case for the path.

## Example: a weather telemetry platform

```text
ingest/            Go service that receives station readings
forecast/          Python forecasting models
dashboard/         web front end
stations/          station registry (stations.yaml) and calibration tables
db/migrations/     SQL migrations
tools/qa/          data-quality checks (Python)
docs/              documentation
```

Inventory, including the reads outside each folder:

| Job | Reads |
|---|---|
| `ingest-test` | `ingest/**`; `db/migrations/**` (integration tests apply them) |
| `forecast-test` | `forecast/**`; `stations/calibration/**` (loaded by a test fixture) |
| `qa-check` | `tools/qa/**`; `stations/stations.yaml` (opened by a helper module in `tools/qa/lib/`) |
| `dashboard-test` | `dashboard/**`; `ingest/api/openapi.yaml` (the client is generated from it) |
| `lint` | everything, 40 s p50: runs always, not in the map |

Detector sketch:

```python
import subprocess
import sys

ALL_JOBS = {"ingest-test", "forecast-test", "qa-check", "dashboard-test"}
RUN_ALL = (".github/", "go.work", ".tool-versions")
LOCKFILES = {"go.sum", "requirements.lock", "package-lock.json"}  # at any depth
NO_CI = ("docs/", ".vscode/")
AREAS = {
    "ingest/": {"ingest-test"},
    "ingest/api/openapi.yaml": {"ingest-test", "dashboard-test"},
    "db/migrations/": {"ingest-test"},
    "forecast/": {"forecast-test"},
    "stations/calibration/": {"forecast-test"},
    "stations/stations.yaml": {"qa-check"},
    "tools/qa/": {"qa-check"},
    "dashboard/": {"dashboard-test"},
}


def jobs_for(paths: list[str]) -> set[str]:
    if not paths:
        return set(ALL_JOBS)
    selected: set[str] = set()
    for path in paths:
        if path.startswith(RUN_ALL) or path.rsplit("/", 1)[-1] in LOCKFILES:
            return set(ALL_JOBS)
        if path.startswith(NO_CI):
            continue
        matched = [jobs for prefix, jobs in AREAS.items() if path.startswith(prefix)]
        if not matched:
            return set(ALL_JOBS)  # unknown path: fail open
        for jobs in matched:
            selected |= jobs
    return selected


def changed_paths(base: str, head: str) -> list[str]:
    # --no-renames lists both sides of a move, so the area a file leaves still runs
    out = subprocess.run(["git", "diff", "--name-only", "--no-renames", f"{base}...{head}"],
                         capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if line]


if __name__ == "__main__":
    refs = [arg for arg in sys.argv[1:3] if arg]
    try:
        selected = jobs_for(changed_paths(*refs)) if len(refs) == 2 else set(ALL_JOBS)
    except Exception as exc:  # base not fetched, diff failed, any detector error: fail open
        print(f"changes: {exc}; running everything", file=sys.stderr)
        selected = set(ALL_JOBS)
    print(" ".join(sorted(selected)) or "none")  # explicit token, never an empty answer
```

Test cases derived from the inventory:

| Changed paths | Expected jobs |
|---|---|
| `forecast/models/wind.py` | `forecast-test` |
| `db/migrations/0042_add_humidity.sql` | `ingest-test` |
| `stations/calibration/anemometer.csv` | `forecast-test` |
| `stations/stations.yaml` | `qa-check` |
| `ingest/api/openapi.yaml` | `ingest-test`, `dashboard-test` |
| `buoys/collector.c` (new top-level folder) | all |
| (empty diff) | all |
| `docs/stations.md` | none |
| `forecast/NOTES.md` moved to `docs/forecast-notes.md` (both sides listed) | `forecast-test` |
| `.github/workflows/ci.yml` | all |
| `requirements.lock` | all |
| `dashboard/package-lock.json` (nested lockfile) | all |
